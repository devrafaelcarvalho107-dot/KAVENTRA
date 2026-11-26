"""Fluxos de ponta a ponta (v6.16), pela API e com autenticação ativa, como um utilizador real os faria:

1. motorista entra → registo de gasóleo guiado com a viatura habitual → odómetro atualizado → Desfazer;
2. despesa paga noutro país da UE fica fora do IVA dedutível português e aparece no IVA estrangeiro a recuperar;
3. fechar o mês → escrita recusada com 403 → reabrir, com tudo na auditoria;
4. cópia externa cifrada (.zip.enc) → restauro com migração de uma versão antiga.
"""
import sqlite3
import zipfile
from datetime import date

import pytest

from app import auth, backup_zip, cifra, config
from app import database as db

ADMIN = "adm-e2e-616"
PIN = "2468"
CAMIAO, CAMIAO_2 = "12-AB-34", "56-CD-78"


@pytest.fixture()
def com_auth(cliente):
    auth.definir(admin=ADMIN)
    yield cliente
    auth.definir()


def entrar(c, password, utilizador_id=None):
    c.cookies.clear()
    corpo = {"password": password}
    if utilizador_id is not None:
        corpo["utilizador_id"] = utilizador_id
    r = c.post("/api/login", json=corpo)
    assert r.status_code == 200, r.text
    return r.json()


def acoes_auditoria(c):
    entrar(c, ADMIN)
    r = c.get("/api/auditoria?limite=500")
    assert r.status_code == 200, r.text
    return [i["acao"] for i in r.json()["itens"]]


def km_atual(c, matricula):
    v = next(v for v in c.get("/api/motorista/painel").json()["viaturas"] if v["matricula"] == matricula)
    return v["km_atual"]


# ================================================================ 1. motorista: gasóleo guiado e Desfazer
def test_fluxo_motorista_gasoleo_com_viatura_habitual_e_desfazer(com_auth):
    c = com_auth
    entrar(c, ADMIN)
    for m in (CAMIAO, CAMIAO_2):
        assert c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": "Pesado de Mercadorias"}).status_code == 201
    r = c.post("/api/utilizadores", json={"nome": "Rui", "perfil": "motorista", "credencial": PIN,
                                          "viaturas_permitidas": [CAMIAO, CAMIAO_2], "matricula_habitual": CAMIAO_2})
    assert r.status_code in (200, 201), r.text
    uid = next(u["id"] for u in c.get("/api/auth/perfis").json()["perfis"] if u["nome"] == "Rui")

    # o login devolve a viatura habitual: é ela que o passo 1 do registo guiado pré-seleciona
    login = entrar(c, PIN, uid)
    assert login["perfil"] == "motorista" and login["matricula_habitual"] == CAMIAO_2
    assert c.get("/api/sessao").json()["matricula_habitual"] == CAMIAO_2

    base = {"matricula": login["matricula_habitual"], "produto": "Gasóleo", "quantidade": 300,
            "valor_sem_iva": 400, "taxa_iva": 23}
    assert c.post("/api/registos/gasoleo", json={**base, "data": "2026-03-02", "km": 100_000}).status_code == 201
    r = c.post("/api/registos/gasoleo", json={**base, "data": "2026-03-09", "km": 101_500})
    assert r.status_code == 201, r.text
    novo = r.json()
    assert km_atual(c, CAMIAO_2) == 101_500           # odómetro sincronizado na mesma transação
    assert km_atual(c, CAMIAO) in (None, 0)           # a outra viatura não mexe

    # «Desfazer» logo a seguir: o registo sai e o odómetro volta à leitura anterior
    r = c.delete(f"/api/registos/gasoleo/{novo['id']}?desfazer=1")
    assert r.status_code == 200, r.text
    assert km_atual(c, CAMIAO_2) == 100_000
    assert len(c.get("/api/meus-registos?limite=10").json()) == 1
    assert "DESFAZER" in acoes_auditoria(c)


# ================================================================ 2. IVA estrangeiro (UE)
def test_fluxo_despesa_ue_fora_do_iva_portugues_e_no_iva_ue(com_auth):
    c = com_auth
    entrar(c, ADMIN)
    assert c.post("/api/viaturas", json={"matricula": CAMIAO, "tipo_viatura": "Pesado de Mercadorias"}).status_code == 201
    comum = {"matricula": CAMIAO, "data": "2026-03-10", "estado_efatura": "Confirmada e-Fatura"}
    # portagem em Portugal (23 %) e portagem em Espanha (21 %, IVA espanhol)
    assert c.post("/api/registos/outros_gastos", json={**comum, "categoria": "Portagens / Via Verde",
                                                       "valor_sem_iva": 100, "taxa_iva": 23}).status_code == 201
    r = c.post("/api/registos/outros_gastos", json={**comum, "categoria": "Portagens / Via Verde", "valor_sem_iva": 100,
                                                    "taxa_iva": 21, "ambito_iva": "ue_estrangeiro"})
    assert r.status_code == 201, r.text
    # gasóleo atestado em Espanha
    r = c.post("/api/registos/gasoleo", json={"matricula": CAMIAO, "data": "2026-03-11", "produto": "Gasóleo",
                                              "quantidade": 500, "valor_sem_iva": 600, "taxa_iva": 21,
                                              "ambito_iva": "ue_estrangeiro"})
    assert r.status_code == 201, r.text

    iva = c.get("/api/impostos/iva?ano=2026&mes=3").json()
    assert iva["iva_dedutivel"] == pytest.approx(23.0)            # só a portagem portuguesa
    assert iva["iva_estrangeiro_ue"] == pytest.approx(21.0 + 126.0)
    assert iva["ue"]["documentos"] == 2 and iva["ue"]["base"] == pytest.approx(700.0)
    assert iva["ue"]["por_origem"] == {"gasoleo": pytest.approx(126.0), "oficina": 0,
                                       "outros_gastos": pytest.approx(21.0)}
    assert iva["saldo"] == pytest.approx(-23.0)                   # crédito só do IVA português


# ================================================================ 3. fechar e reabrir o mês
def test_fluxo_fechar_mes_bloqueia_e_reabrir_fica_na_auditoria(com_auth):
    c = com_auth
    entrar(c, ADMIN)
    registo = {"matricula": db.MATRICULA_GERAL, "data": "2026-03-15", "categoria": "Portagens / Via Verde",
               "valor_sem_iva": 10, "taxa_iva": 23}
    assert c.post("/api/periodos-fechados", json={"periodo": "2026-03", "nota": "IVA entregue"}).status_code in (200, 201)

    r = c.post("/api/registos/outros_gastos", json=registo)
    assert r.status_code == 403
    assert r.json()["periodo_fechado"] is True and r.json()["periodo"] == "2026-03"
    assert "fechado" in r.json()["detail"]

    assert c.delete("/api/periodos-fechados/2026-03").json() == {"ok": True, "periodo": "2026-03"}
    assert c.post("/api/registos/outros_gastos", json=registo).status_code == 201
    acoes = acoes_auditoria(c)
    assert "FECHAR_MES" in acoes and "REABRIR_MES" in acoes


# ================================================================ 4. cópia externa cifrada e restauro
def test_fluxo_backup_cifrado_e_restauro_com_migracao(com_auth, tmp_path):
    c = com_auth
    entrar(c, ADMIN)
    ext = tmp_path / "onedrive"
    ext.mkdir()
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    assert c.post("/api/viaturas", json={"matricula": CAMIAO, "tipo_viatura": "Pesado de Mercadorias"}).status_code == 201

    # backup diário: a cópia na pasta externa vai cifrada e a chave fica no .env
    backup_zip.backup_automatico_se_necessario(date(2026, 11, 26))
    cifrados = sorted(ext.glob("*.zip.enc"))
    assert cifrados, list(ext.iterdir())
    assert not list(ext.glob("*.zip"))                            # nada em claro fora do PC
    assert cifra.esta_cifrado(cifrados[0]) and config.obter(cifra.CHAVE_ENV)
    assert any(b["cifrado"] for b in c.get("/api/backups").json()["backups"])

    # simula um backup cifrado de uma versão antiga (sem as colunas da v6.16)
    local = tmp_path / "local"                                     # pasta local: ZIP em claro
    with zipfile.ZipFile(backup_zip.criar_zip(local)) as z:
        entradas = {n: z.read(n) for n in z.namelist()}
    bd = tmp_path / "antiga.db"
    bd.write_bytes(entradas[backup_zip.ENTRADA_BD])
    ligacao = sqlite3.connect(bd)
    try:
        for tabela, colunas in db.COLUNAS_V616.items():
            for coluna in colunas:
                ligacao.execute(f"ALTER TABLE {tabela} DROP COLUMN {coluna}")
        ligacao.commit()
    finally:
        ligacao.close()
    entradas[backup_zip.ENTRADA_BD] = bd.read_bytes()
    antigo = tmp_path / "KAVENTRA_backup_antigo.zip"
    with zipfile.ZipFile(antigo, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in entradas.items():
            z.writestr(nome, conteudo)
    enc = cifra.cifrar_ficheiro(antigo, tmp_path / "KAVENTRA_backup_antigo.zip.enc")

    # chave errada: recusado sem tocar nos dados
    outro = tmp_path / "outra_chave.zip.enc"
    cifra.cifrar_ficheiro(antigo, outro, chave="chave-que-nao-e-esta")
    with open(outro, "rb") as f:
        r = c.post("/api/backups/restaurar-ficheiro", files={"ficheiro": ("outra_chave.zip.enc", f)})
    assert r.status_code == 400, r.text

    with open(enc, "rb") as f:
        r = c.post("/api/backups/restaurar-ficheiro", files={"ficheiro": (enc.name, f)})
    assert r.status_code == 200, r.text
    assert r.json()["migrado"] is True

    con = db.ligar()
    try:
        for tabela, colunas in db.COLUNAS_V616.items():
            existentes = {x["name"] for x in con.execute(f"PRAGMA table_info({tabela})")}
            assert set(colunas) <= existentes, tabela
        assert con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (CAMIAO,)).fetchone()
    finally:
        con.close()
    entrar(c, ADMIN)                                               # a sessão de admin (.env) continua válida
    assert c.post("/api/registos/gasoleo", json={"matricula": CAMIAO, "data": "2026-03-01", "valor_sem_iva": 10,
                                                 "ambito_iva": "ue_estrangeiro"}).status_code == 201
