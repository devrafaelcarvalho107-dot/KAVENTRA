"""Testes da v6.15: ISP (≥ 35 t e teto anual de 35 000 L), tributação autónoma por escalões e agravamento de
10 pp, IVA a 0 % nas despesas de ligeiros de passageiros, comprovativos só com sessão, cópia mensal permanente,
estado da última cópia externa e migração logo a seguir ao restauro."""
import sqlite3
import zipfile
from datetime import date

import pytest

from app import auth, backup_zip, config, fiscal, isp
from app import database as db

ANO = 2026
PESADO, LEVE, CARRO = "12-AB-34", "56-CD-78", "90-EF-12"
ADMIN = "adm-teste-615"


def viatura(c, m, tipo="Pesado de Mercadorias", **extra):
    r = c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": tipo, **extra})
    assert r.status_code == 201, r.text


def registo(c, tabela, **dados):
    r = c.post(f"/api/registos/{tabela}", json={"data": f"{ANO}-03-10", **dados})
    assert r.status_code == 201, r.text
    return r.json()


def executar(sql, *params):
    con = db.ligar()
    try:
        cur = con.execute(sql, params)
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def abastecimento(m, data, litros):
    """Abastecimento que cumpre todos os requisitos do ISP (km, fatura, NIF válido, confirmado)."""
    return executar(
        "INSERT INTO gasoleo (matricula, data, produto, quantidade, valor_sem_iva, valor_final, km, documento_ref, "
        "nif_emitente, confirmado_por, fornecedor) VALUES (?, ?, 'Gasóleo', ?, ?, ?, 100000, 'FT 1', '500100209', "
        "'Contabilidade', 'PRIO')", m, data, litros, litros, litros)


def mapa_isp(c, trimestre):
    r = c.get(f"/api/relatorios/isp-trimestral?ano={ANO}&trimestre={trimestre}")
    assert r.status_code == 200, r.text
    return {v["matricula"]: v for v in r.json()["viaturas"]}, r.json()


# ================================================================ 1. ISP: peso bruto ≥ 35 t e teto anual
def test_isp_so_pesados_com_35_toneladas_ou_mais(cliente):
    viatura(cliente, PESADO)                              # 40 000 kg por omissão: elegível
    viatura(cliente, LEVE, peso_bruto_kg=26_000)          # pesado de 26 t: bloqueado
    abastecimento(PESADO, f"{ANO}-04-02", 100)
    abastecimento(LEVE, f"{ANO}-04-02", 100)
    viaturas, _ = mapa_isp(cliente, 2)
    assert viaturas[PESADO]["peso_bruto_kg"] == 40_000 and viaturas[PESADO]["litros_elegiveis"] == 100
    leve = viaturas[LEVE]
    assert leve["peso_elegivel"] is False and leve["litros_elegiveis"] == 0 and leve["litros_bloqueados"] == 100
    assert leve["valor_recuperar"] == 0
    assert leve["bloqueados"][0]["motivos"][0] == isp.MOTIVO_PESO


def test_isp_teto_anual_de_35000_litros_por_viatura(cliente):
    viatura(cliente, PESADO)
    abastecimento(PESADO, f"{ANO}-02-10", 30_000)          # 1.º trimestre: conta para o teto
    abastecimento(PESADO, f"{ANO}-04-10", 8_000)           # passa o teto: 5 000 L elegíveis + 3 000 excedente
    abastecimento(PESADO, f"{ANO}-05-10", 1_000)           # teto esgotado: tudo bloqueado
    viaturas, mapa = mapa_isp(cliente, 2)
    v = viaturas[PESADO]
    assert mapa["teto_anual"] == isp.TETO_ANUAL_LITROS == 35_000
    assert v["litros_anteriores"] == 30_000
    assert (v["litros_total"], v["litros_elegiveis"], v["litros_bloqueados"]) == (9_000, 5_000, 4_000)
    assert v["litros_excedente_teto"] == 4_000 and v["teto_restante"] == 0
    assert v["valor_recuperar"] == pytest.approx(5_000 * mapa["taxa"], abs=0.01)
    parcial = next(b for b in v["bloqueados"] if b["litros"] == 3_000)
    assert parcial["litros_elegiveis"] == 5_000 and parcial["motivos"] == [isp.MOTIVO_TETO]


def test_isp_aviso_sem_cartao_frota(cliente):
    viatura(cliente, PESADO, cartao_frota_ativo=0)
    abastecimento(PESADO, f"{ANO}-04-02", 100)
    viaturas, mapa = mapa_isp(cliente, 2)
    assert viaturas[PESADO]["aviso_cartao_frota"] == isp.AVISO_CARTAO_FROTA
    assert any(PESADO in a for a in mapa["avisos"])


# ================================================================ 2. tributação autónoma
@pytest.mark.parametrize("custo, motorizacao, taxa", [
    # v6.16: escalões de 37.500 € e 45.000 € (o 2.º escalão inclui os 45.000 €)
    (20_000, "combustao", 8.0), (37_500, "combustao", 25.0), (45_000, "combustao", 25.0),
    (45_001, "combustao", 32.0), (20_000, "hibrido_plug_in", 2.5), (40_000, "hibrido_plug_in", 7.5),
    (50_000, "hibrido_plug_in", 15.0), (62_500, "eletrico", 0.0), (70_000, "eletrico", 10.0),
    (0, "combustao", 10.0), (None, "eletrico", 10.0),          # sem custo de aquisição: taxa manual
])
def test_taxas_de_tributacao_autonoma_por_escalao(custo, motorizacao, taxa):
    assert fiscal.taxa_ta_viatura(custo, motorizacao, 10.0)[0] == taxa


def _ta(c):
    r = c.get(f"/api/impostos/irc?ano={ANO}")
    assert r.status_code == 200, r.text
    return r.json()["tributacao_autonoma"]


def test_tributacao_autonoma_agravada_10_pontos_com_prejuizo(cliente):
    viatura(cliente, CARRO, tipo="Ligeiro de Passageiros", custo_aquisicao=40_000, tipo_motorizacao="combustao")
    registo(cliente, "oficina", matricula=CARRO, valor_final=1_230, taxa_iva=23)   # 1 000 € S/IVA; sem faturação

    ta = _ta(cliente)                                       # prejuízo: 25 % + 10 pp
    v = ta["viaturas"][0]
    assert (v["taxa_base"], v["agravamento"], v["taxa"], v["valor"]) == (25.0, 10.0, 35.0, 350.0)
    assert ta["agravamento"]["aplicado"] is True and ta["valor"] == 350.0

    # nos dois primeiros anos de atividade não há agravamento
    assert cliente.put("/api/impostos/config", json={"primeiros_dois_anos_atividade": 1}).status_code == 200
    ta = _ta(cliente)
    assert ta["viaturas"][0]["taxa"] == 25.0 and ta["valor"] == 250.0 and ta["agravamento"]["aplicado"] is False
    assert "dois primeiros anos" in ta["agravamento"]["motivo"]

    # com lucro também não
    assert cliente.put("/api/impostos/config", json={"primeiros_dois_anos_atividade": 0}).status_code == 200
    registo(cliente, "faturacao", matricula="GERAL", cliente="Cliente", valor_final=123_000, taxa_iva=23)
    ta = _ta(cliente)
    assert ta["viaturas"][0]["taxa"] == 25.0 and ta["agravamento"]["prejuizo"] is False


def test_opcao_primeiros_anos_invalida_da_400(cliente):
    assert cliente.put("/api/impostos/config", json={"primeiros_dois_anos_atividade": "talvez"}).status_code == 400


# ================================================================ 3. IVA a 0 % nas despesas de ligeiros de passageiros
def test_iva_de_oficina_e_outros_gastos_de_ligeiros_de_passageiros_nao_deduz(cliente):
    viatura(cliente, PESADO)
    viatura(cliente, CARRO, tipo="Ligeiro de Passageiros")
    registo(cliente, "oficina", matricula=PESADO, valor_final=123, taxa_iva=23, estado_efatura="Confirmada e-Fatura")
    registo(cliente, "oficina", matricula=CARRO, valor_final=246, taxa_iva=23, estado_efatura="Confirmada e-Fatura")
    r = cliente.get(f"/api/impostos/iva?ano={ANO}&mes=3")
    assert r.status_code == 200, r.text
    iva = r.json()
    assert iva["iva_dedutivel"] == 23.0                    # só o do pesado
    assert iva["iva_nao_dedutivel_passageiros"] == 46.0

    docs = cliente.get(f"/api/impostos/iva/documentos?ano={ANO}&mes=3").json()["despesas"]
    carro = next(d for d in docs if d["matricula"] == CARRO)
    assert carro["iva_dedutivel"] == 0 and carro["pct_deducao"] == 0 and carro.get("passageiros") is True


# ================================================================ 4. comprovativos só com sessão
def test_comprovativos_so_pela_rota_autenticada(cliente):
    db.garantir_pastas()
    (db.comprovativos_dir() / "fatura_teste.jpg").write_bytes(b"\xff\xd8\xffdados")
    auth.definir(admin=ADMIN, motorista="4815")
    try:
        cliente.cookies.clear()
        assert cliente.get("/api/comprovativos/fatura_teste.jpg").status_code == 401
        # a pasta dos dados nunca é servida como estática
        for caminho in ("/dados/comprovativos/fatura_teste.jpg", "/comprovativos/fatura_teste.jpg",
                        "/static/comprovativos/fatura_teste.jpg"):
            assert cliente.get(caminho).status_code in (401, 404), caminho
        assert cliente.post("/api/login", json={"password": ADMIN}).status_code == 200
        r = cliente.get("/api/comprovativos/fatura_teste.jpg")
        assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")
        assert r.headers["x-content-type-options"] == "nosniff"
        assert cliente.get("/api/comprovativos/..%2Fsegredo.key").status_code in (400, 404)
        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": "4815"}).status_code == 200   # motorista
        assert cliente.get("/api/comprovativos/fatura_teste.jpg").status_code == 403
    finally:
        auth.definir()
        cliente.cookies.clear()


# ================================================================ 5. cópia mensal permanente
def test_backup_mensal_criado_uma_vez_por_mes_e_nunca_apagado(cliente):
    viatura(cliente, PESADO)
    r = backup_zip.backup_automatico_se_necessario(date(2026, 11, 5))
    assert r["mensal"] == "kaventra_2026-11.zip"
    mensal = backup_zip.pasta_mensal() / "kaventra_2026-11.zip"
    assert mensal.is_file() and zipfile.ZipFile(mensal).testzip() is None
    assert backup_zip.ENTRADA_BD in zipfile.ZipFile(mensal).namelist()

    # outro dia do mesmo mês: o mensal não é repetido
    assert backup_zip.backup_automatico_se_necessario(date(2026, 11, 20))["mensal"] is None
    # meses depois: os auto_* antigos saem pela retenção, o mensal fica para sempre
    r = backup_zip.backup_automatico_se_necessario(date(2027, 3, 1))
    assert "auto_2026-11-05.zip" in r["removidos"] and r["mensal"] == "kaventra_2027-03.zip"
    assert mensal.is_file()

    lista = cliente.get("/api/backups").json()
    nomes = {(b["origem"], b["nome"]) for b in lista["backups"]}
    assert ("mensal", "kaventra_2026-11.zip") in nomes and ("mensal", "kaventra_2027-03.zip") in nomes
    assert lista["pasta_mensal"] == str(backup_zip.pasta_mensal())


def test_estado_da_ultima_copia_externa(cliente, tmp_path):
    assert cliente.get("/api/backups").json()["ultima_copia_externa"] is None
    ext = tmp_path / "onedrive"
    ext.mkdir()
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    viatura(cliente, PESADO)
    backup_zip.copiar_bd_externa(date(2026, 11, 26))
    estado = cliente.get("/api/backups").json()["ultima_copia_externa"]
    assert estado["estado"] == "OK" and estado["erro"] is None
    assert estado["ficheiro"] == "KAVENTRA_db_2026-11-26.db.enc" and estado["data"][:4].isdigit()

    config.gravar("KAVENTRA_BACKUP_DIR", str(tmp_path / "disco_desligado"))   # pasta ausente
    backup_zip.copiar_bd_externa(date(2026, 11, 27))
    estado = cliente.get("/api/backups").json()["ultima_copia_externa"]
    assert estado["estado"] == "Erro" and estado["erro"]


# ================================================================ 6. migração logo a seguir ao restauro
def test_restauro_de_backup_antigo_corre_a_migracao(cliente):
    viatura(cliente, PESADO)
    zip_novo = backup_zip.criar_zip()
    # simula um backup de uma versão antiga: sem as colunas da v6.15 nem a tabela dos meses fechados
    antigo = db.backups_dir() / "KAVENTRA_backup_antigo.zip"
    with zipfile.ZipFile(zip_novo) as z:
        entradas = {n: z.read(n) for n in z.namelist()}
    bd = db.DATA_DIR / "antiga.db"
    bd.write_bytes(entradas[backup_zip.ENTRADA_BD])
    ligacao = sqlite3.connect(bd)
    try:
        for coluna in db.COLUNAS_V615["viaturas"]:
            ligacao.execute(f"ALTER TABLE viaturas DROP COLUMN {coluna}")
        ligacao.execute("DROP TABLE periodos_fechados")
        ligacao.commit()
    finally:
        ligacao.close()
    entradas[backup_zip.ENTRADA_BD] = bd.read_bytes()
    with zipfile.ZipFile(antigo, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in entradas.items():
            z.writestr(nome, conteudo)

    r = backup_zip.restaurar_zip(antigo)
    assert r["migrado"] is True
    con = db.ligar()
    try:
        colunas = {x["name"] for x in con.execute("PRAGMA table_info(viaturas)")}
        assert set(db.COLUNAS_V615["viaturas"]) <= colunas
        assert con.execute("SELECT name FROM sqlite_master WHERE name = 'periodos_fechados'").fetchone()
        assert con.execute("SELECT peso_bruto_kg FROM viaturas WHERE matricula = ?", (PESADO,)).fetchone()[0] == 40_000
    finally:
        con.close()
    viaturas, _ = mapa_isp(cliente, 2)                    # a aplicação continua a funcionar com a BD restaurada
    assert PESADO in viaturas
