"""Testes da v6.16: escalões da tributação autónoma (37.500 € / 45.000 €), âmbito do IVA (nacional, UE,
intracomunitário), retenções na fonte nos pagamentos por conta, cópias externas cifradas, viatura habitual,
rentabilidade por cliente e rota, `gerar_css --check` e a faixa persistente da fila offline."""
import json
import sqlite3
from pathlib import Path

import pytest

from app import auth, backup_zip, cifra, config, fiscal
from app import database as db

RAIZ = Path(__file__).resolve().parent.parent
ANO = 2026
PESADO, PESADO_2 = "12-AB-34", "56-CD-78"
ADMIN = "adm-teste-616"


def viatura(c, m, tipo="Pesado de Mercadorias", **extra):
    r = c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": tipo, **extra})
    assert r.status_code == 201, r.text


def registo(c, tabela, **dados):
    r = c.post(f"/api/registos/{tabela}", json={"data": f"{ANO}-03-10", **dados})
    assert r.status_code == 201, r.text
    return r.json()


def linhas(sql, *params):
    con = db.ligar()
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


@pytest.fixture()
def com_auth(cliente):
    auth.definir(admin=ADMIN)
    cliente.cookies.clear()
    assert cliente.post("/api/login", json={"password": ADMIN}).status_code == 200
    yield cliente
    auth.definir()


# ================================================================ 1. tributação autónoma: escalões de 2025
@pytest.mark.parametrize("custo, taxa", [(36_000, 8.0), (37_499.99, 8.0), (37_500, 25.0), (40_000, 25.0),
                                         (45_000, 25.0), (45_000.01, 32.0), (50_000, 32.0)])
def test_escaloes_ta_combustao(custo, taxa):
    assert fiscal.taxa_ta_viatura(custo, "combustao", 10.0)[0] == taxa


@pytest.mark.parametrize("custo, taxa", [(30_000, 2.5), (40_000, 7.5), (50_000, 15.0)])
def test_escaloes_ta_hibrido_plug_in(custo, taxa):
    assert fiscal.taxa_ta_viatura(custo, "hibrido_plug_in", 10.0)[0] == taxa


def test_ta_eletrico_e_taxa_manual_mantem_se():
    assert fiscal.taxa_ta_viatura(60_000, "eletrico", 10.0)[0] == 0.0
    assert fiscal.taxa_ta_viatura(70_000, "eletrico", 10.0)[0] == 10.0
    assert fiscal.taxa_ta_viatura(0, "combustao", 12.0) == (12.0, "Taxa manual (sem custo de aquisição)")


# ================================================================ 2. âmbito do IVA
def test_ambito_iva_invalido_da_400(cliente):
    viatura(cliente, PESADO)
    base = {"data": f"{ANO}-03-10", "matricula": PESADO, "valor_sem_iva": 100, "taxa_iva": 23}
    assert cliente.post("/api/registos/oficina", json={**base, "ambito_iva": "marte"}).status_code == 400
    # a faturação não aceita «ue_estrangeiro» e as despesas não aceitam «isento_intracomunitario»
    assert cliente.post("/api/registos/faturacao", json={**base, "ambito_iva": "ue_estrangeiro"}).status_code == 400
    assert cliente.post("/api/registos/oficina", json={**base, "ambito_iva": "isento_intracomunitario"}).status_code == 400
    # omissão: nacional
    r = registo(cliente, "oficina", matricula=PESADO, valor_sem_iva=100, taxa_iva=23)
    assert linhas("SELECT ambito_iva FROM oficina WHERE id = ?", r["id"])[0]["ambito_iva"] == "nacional"


def test_faturacao_intracomunitaria_sem_iva_liquidado(cliente):
    viatura(cliente, PESADO)
    registo(cliente, "faturacao", matricula=PESADO, cliente="Cliente PT", valor_sem_iva=1_000, taxa_iva=23)
    r = registo(cliente, "faturacao", matricula=PESADO, cliente="Cliente ES", valor_sem_iva=2_000, taxa_iva=23,
                ambito_iva="isento_intracomunitario")
    gravado = linhas("SELECT taxa_iva, ambito_iva FROM faturacao WHERE id = ?", r["id"])[0]
    assert gravado == {"taxa_iva": 0.0, "ambito_iva": "isento_intracomunitario"}
    iva = cliente.get(f"/api/impostos/iva?ano={ANO}&mes=3").json()
    assert iva["iva_liquidado"] == pytest.approx(230.0)
    assert iva["intracomunitario"] == {"documentos": 1, "base": pytest.approx(2_000.0)}


def test_config_tem_rotulos_dos_ambitos(cliente):
    cfg = cliente.get("/api/config").json()
    assert cfg["ambitos_despesa"] == ["nacional", "ue_estrangeiro"]
    assert cfg["ambitos_faturacao"] == ["nacional", "isento_intracomunitario"]
    assert cfg["rotulos_opcoes"]["nacional"] == "Nacional (PT)"
    assert cfg["rotulos_opcoes"]["ue_estrangeiro"] == "Internacional / UE"


# ================================================================ 3. retenções na fonte e pagamentos por conta
def test_retencoes_na_fonte_deduzidas_nos_pagamentos_por_conta(cliente):
    viatura(cliente, PESADO)
    r = cliente.post("/api/registos/faturacao", json={"data": f"{ANO - 1}-06-10", "matricula": PESADO,
                                                     "cliente": "Cliente", "valor_sem_iva": 100_000, "taxa_iva": 23})
    assert r.status_code == 201, r.text
    ppc = cliente.get(f"/api/impostos/irc?ano={ANO}").json()["pagamentos_por_conta"]
    coleta = ppc["coleta_ano_anterior"]
    assert coleta > 0 and ppc["retencoes_fonte_anterior"] == 0 and ppc["coleta_liquida"] == coleta

    assert cliente.put("/api/impostos/config", json={"retencoes_fonte_anterior": -1}).status_code == 400
    assert cliente.put("/api/impostos/config", json={"retencoes_fonte_anterior": 1_000}).status_code == 200
    assert cliente.get("/api/impostos/config").json()["retencoes_fonte_anterior"] == 1_000
    ppc = cliente.get(f"/api/impostos/irc?ano={ANO}").json()["pagamentos_por_conta"]
    assert ppc["retencoes_fonte_anterior"] == 1_000
    assert ppc["coleta_liquida"] == pytest.approx(coleta - 1_000)
    assert ppc["total"] == pytest.approx((coleta - 1_000) * ppc["percentagem"] / 100, abs=0.01)

    # retenções acima da coleta: base 0 e dispensa
    assert cliente.put("/api/impostos/config", json={"retencoes_fonte_anterior": coleta + 50}).status_code == 200
    ppc = cliente.get(f"/api/impostos/irc?ano={ANO}").json()["pagamentos_por_conta"]
    assert ppc["coleta_liquida"] == 0 and ppc["aplicavel"] is False and "retenções" in ppc["motivo"]


# ================================================================ 4. cifra das cópias externas
def test_cifra_ida_e_volta_chave_errada_e_adulteracao(tmp_path):
    claro = tmp_path / "a.zip"
    claro.write_bytes(b"PK" + bytes(range(256)) * 5_000)
    enc = cifra.cifrar_ficheiro(claro, tmp_path / "a.zip.enc", chave="segredo-1")
    assert cifra.esta_cifrado(enc) and not cifra.esta_cifrado(claro)
    assert claro.read_bytes() not in enc.read_bytes()
    volta = cifra.decifrar_ficheiro(enc, tmp_path / "volta.zip", chave="segredo-1")
    assert volta.read_bytes() == claro.read_bytes()

    with pytest.raises(cifra.ErroCifra):
        cifra.decifrar_ficheiro(enc, tmp_path / "x.zip", chave="segredo-2")
    dados = bytearray(enc.read_bytes())
    dados[cifra.CABECALHO + 10] ^= 0xFF
    (tmp_path / "mau.zip.enc").write_bytes(bytes(dados))
    with pytest.raises(cifra.ErroCifra):
        cifra.decifrar_ficheiro(tmp_path / "mau.zip.enc", tmp_path / "y.zip", chave="segredo-1")
    assert not (tmp_path / "y.zip").exists()


def test_chave_criada_no_env_e_reutilizada():
    assert not config.obter(cifra.CHAVE_ENV)
    chave = cifra.segredo()
    assert len(chave) >= 32 and config.obter(cifra.CHAVE_ENV) == chave
    assert cifra.segredo() == chave


def test_copias_externas_cifradas_e_listadas(cliente, tmp_path):
    ext = tmp_path / "usb"
    ext.mkdir()
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    r = cliente.post("/api/backups/zip")
    assert r.status_code == 200, r.text
    nomes = [f.name for f in ext.iterdir()]
    assert nomes and all(n.endswith(cifra.EXTENSAO) for n in nomes), nomes
    externos = [b for b in backup_zip.listar_zips() if b["pasta"] == str(ext)]
    assert externos and all(b["cifrado"] for b in externos)
    assert all(not b["cifrado"] for b in backup_zip.listar_zips() if b["pasta"] != str(ext))


# ================================================================ 5. viatura habitual
def test_viatura_habitual_validada(com_auth):
    c = com_auth
    viatura(c, PESADO)
    viatura(c, PESADO_2)
    novo = {"nome": "Ana", "perfil": "motorista", "credencial": "1357", "viaturas_permitidas": [PESADO]}
    for errada in (db.MATRICULA_GERAL, "99-ZZ-99", PESADO_2):
        r = c.post("/api/utilizadores", json={**novo, "matricula_habitual": errada})
        assert r.status_code == 400, (errada, r.text)
    r = c.post("/api/utilizadores", json={**novo, "matricula_habitual": "12ab34"})   # normalizada
    assert r.status_code in (200, 201), r.text
    ana = next(u for u in c.get("/api/utilizadores").json() if u["nome"] == "Ana")
    assert ana["matricula_habitual"] == PESADO


def test_viatura_habitual_auditada_e_segue_renomeacao(com_auth):
    c = com_auth
    viatura(c, PESADO)
    viatura(c, PESADO_2)
    assert c.post("/api/utilizadores", json={"nome": "Rui", "perfil": "motorista", "credencial": "2468",
                                             "viaturas_permitidas": "*"}).status_code in (200, 201)
    uid = next(u["id"] for u in c.get("/api/utilizadores").json() if u["nome"] == "Rui")
    r = c.put(f"/api/utilizadores/{uid}", json={"matricula_habitual": PESADO_2})
    assert r.status_code == 200, r.text
    log = linhas("SELECT detalhes FROM auditoria_log WHERE acao = 'ALTERAR_VIATURA_HABITUAL'")
    assert log and json.loads(log[-1]["detalhes"])["matricula_habitual"] == {"antes": "", "depois": PESADO_2}

    assert c.put(f"/api/viaturas/{PESADO_2}", json={"matricula": "77-XY-88"}).status_code == 200
    assert linhas("SELECT matricula_habitual FROM utilizadores WHERE id = ?", uid)[0]["matricula_habitual"] == "77-XY-88"

    # limitar as viaturas sem a habitual → 400 (nada fica a meio)
    r = c.put(f"/api/utilizadores/{uid}", json={"viaturas_permitidas": [PESADO]})
    assert r.status_code == 400, r.text
    # tirar a habitual
    assert c.put(f"/api/utilizadores/{uid}", json={"matricula_habitual": ""}).status_code == 200
    assert linhas("SELECT matricula_habitual FROM utilizadores WHERE id = ?", uid)[0]["matricula_habitual"] == ""


# ================================================================ 6. rota e rentabilidade
def test_rota_e_rentabilidade_por_cliente_e_rota(cliente):
    viatura(cliente, PESADO)
    for cli, rota, valor in (("Sonae", "Porto-Lisboa", 1_000), ("sonae ", "Porto-Lisboa", 500),
                             ("Jerónimo", "Lisboa-Faro", 1_500), ("", "", 1_000)):
        registo(cliente, "faturacao", matricula=PESADO, cliente=cli, rota=rota, valor_sem_iva=valor, taxa_iva=23)
    rent = cliente.get(f"/api/dashboard?ano={ANO}&mes=3").json()["rentabilidade"]
    assert rent["total_sem_iva"] == 4_000 and rent["faturas"] == 4 and rent["ticket_medio"] == 1_000
    clientes = {g["nome"].strip().lower(): g for g in rent["clientes"]}
    assert clientes["sonae"]["faturado"] == 1_500 and clientes["sonae"]["faturas"] == 2
    assert clientes["sonae"]["ticket_medio"] == 750 and clientes["sonae"]["percentagem"] == 37.5
    assert "(sem cliente)" in clientes
    rotas = [g["nome"] for g in rent["rotas"]]
    assert rotas[0] in ("Porto-Lisboa", "Lisboa-Faro") and "(sem rota)" in rotas
    assert sum(g["percentagem"] for g in rent["rotas"]) == pytest.approx(100.0)


# ================================================================ 7. migração aditiva
def test_migracao_acrescenta_colunas_sem_perder_dados(tmp_path):
    db.configurar(tmp_path / "dados")
    db.inicializar()
    caminho = db.db_path()
    con = sqlite3.connect(caminho)
    con.execute("INSERT INTO viaturas (matricula, tipo_viatura) VALUES ('12-AB-34', 'Pesado de Mercadorias')")
    con.execute("INSERT INTO faturacao (matricula, data, cliente, valor_sem_iva, taxa_iva, valor_iva, valor_final) "
                "VALUES ('12-AB-34', '2026-01-05', 'X', 100, 23, 23, 123)")
    for tabela, colunas in db.COLUNAS_V616.items():
        for coluna in colunas:
            con.execute(f"ALTER TABLE {tabela} DROP COLUMN {coluna}")
    con.commit()
    con.close()

    db.inicializar()
    con = db.ligar()
    try:
        for tabela, colunas in db.COLUNAS_V616.items():
            assert set(colunas) <= {x["name"] for x in con.execute(f"PRAGMA table_info({tabela})")}, tabela
        f = con.execute("SELECT cliente, valor_final, ambito_iva, rota FROM faturacao").fetchone()
        assert (f["cliente"], f["valor_final"], f["ambito_iva"], f["rota"]) == ("X", 123, "nacional", "")
    finally:
        con.close()


# ================================================================ 8. CSS, CI, frontend e cache
def test_gerar_css_check_compara_seletores():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gerar_css", RAIZ / "ferramentas" / "gerar_css.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    css = "/* x */ .a{color:red} .b, .c:hover{x:y} @media (min-width:1px){.md\\:d{e:f}}"
    assert {".a", ".b", ".c:hover", ".md\\:d"} <= modulo.seletores(css)
    assert ".a" not in modulo.seletores(".b{x:y}")
    ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "gerar_css.py --check" in ci


def test_frontend_v616():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    js = "".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js",
                                                          *sorted((RAIZ / "static" / "js").glob("*.js"))])
    for marca in ('id="faixa-fila-offline"', 'id="cartao-iva-ue"', 'id="painel-rentabilidade"', 'id="imp-retencoes"',
                  'id="aviso-chave-backup"', ".zip,.enc"):
        assert marca in html, marca
    assert "não limpe os dados do navegador até sincronizar" in js
    assert "textoFilaOffline" in js and "matricula_habitual" in js and "retencoes_fonte_anterior" in js
    assert "kaventra-v6-16" in (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
