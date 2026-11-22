"""Testes do módulo fiscal: IVA (dedução e faturas em falta), IRC progressivo, IUC e migração."""
import io
import sqlite3
from datetime import date

import pytest
from openpyxl import load_workbook

from app import auth
from app import database as db
from app import fiscal

ANO = 2026


def viatura(c, matricula, tipo="Pesado de Mercadorias", mes=None, iuc=None):
    r = c.post("/api/viaturas", json={"matricula": matricula, "tipo_viatura": tipo,
                                      "mes_matricula": mes, "valor_iuc_anual": iuc})
    assert r.status_code == 201, r.text


def registo(c, tabela, **dados):
    r = c.post(f"/api/registos/{tabela}", json={"data": f"{ANO}-02-10", **dados})
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- IVA
def test_iva_exclui_faturas_em_falta_e_aplica_50_por_cento_nos_ligeiros_de_passageiros(cliente):
    viatura(cliente, "AA-00-01")                                  # pesado: 100 %
    viatura(cliente, "BB-00-02", tipo="Ligeiro de Passageiros")   # 50 %
    registo(cliente, "faturacao", matricula="AA-00-01", valor_sem_iva=10_000)          # IVA 2300
    registo(cliente, "gasoleo", matricula="AA-00-01", valor_sem_iva=1_000)             # IVA 230 (100 %)
    registo(cliente, "gasoleo", matricula="BB-00-02", valor_sem_iva=1_000)             # IVA 230 (50 % = 115)
    registo(cliente, "oficina", matricula="AA-00-01", valor_sem_iva=500)               # IVA 115 confirmado
    registo(cliente, "oficina", matricula="AA-00-01", valor_sem_iva=200, estado_efatura="Sem Fatura")    # 46
    registo(cliente, "outros_gastos", matricula="GERAL", valor_sem_iva=100)            # IVA 23 confirmado
    registo(cliente, "outros_gastos", matricula="GERAL", valor_sem_iva=300, estado_efatura="Pedir 2ª Via")  # 69
    registo(cliente, "outros_gastos", matricula="GERAL", valor_sem_iva=50, estado_efatura="Isento IVA", taxa_iva=0)

    r = cliente.get("/api/impostos/iva", params={"ano": ANO, "trimestre": 1}).json()
    assert r["data_inicio"] == f"{ANO}-01-01" and r["data_fim"] == f"{ANO}-03-31"
    assert r["iva_liquidado"] == 2300.0
    assert r["iva_dedutivel"] == 230 + 115 + 115 + 23
    assert r["iva_retido_falta_fatura"] == 46 + 69
    assert r["iva_nao_dedutivel_gasoleo"] == 115.0
    assert r["saldo"] == 2300 - 483 and r["situacao"] == "a_entregar"

    det = {d["categoria"]: d for d in r["detalhe"]}
    assert det["Gasóleo / AdBlue"] == {"categoria": "Gasóleo / AdBlue", "base": 2000.0, "iva_total": 460.0,
                                       "iva_dedutivel": 345.0, "iva_nao_dedutivel": 115.0}
    assert det["Oficina"]["iva_dedutivel"] == 115.0 and det["Oficina"]["iva_nao_dedutivel"] == 46.0
    assert det["Outros Gastos"]["base"] == 450.0 and det["Outros Gastos"]["iva_nao_dedutivel"] == 69.0

    # outro trimestre: nada; mês 2: igual ao trimestre
    assert cliente.get("/api/impostos/iva", params={"ano": ANO, "trimestre": 2}).json()["iva_liquidado"] == 0
    assert cliente.get("/api/impostos/iva", params={"ano": ANO, "mes": 2}).json()["saldo"] == r["saldo"]


def test_credito_de_iva_quando_dedutivel_supera_liquidado(cliente):
    viatura(cliente, "AA-00-01")
    registo(cliente, "gasoleo", matricula="AA-00-01", valor_sem_iva=1_000)
    r = cliente.get("/api/impostos/iva", params={"ano": ANO}).json()
    assert r["saldo"] == -230.0 and r["situacao"] == "credito"


def test_percentagem_deducao_por_tipo():
    assert fiscal.percentagem_deducao("Pesado de Mercadorias") == 100
    assert fiscal.percentagem_deducao("Ligeiro de Mercadorias") == 100
    assert fiscal.percentagem_deducao("Ligeiro de Passageiros") == 50
    assert fiscal.percentagem_deducao(None) == 100


# ---------------------------------------------------------------- IRC
def test_irc_progressivo_abaixo_e_acima_de_50k_e_derrama():
    abaixo = fiscal.estimativa_irc(40_000, 15, 19, 0)
    assert abaixo["reserva_irc"] == 6_000.0 and abaixo["lucro_liquido"] == 34_000.0

    acima = fiscal.estimativa_irc(80_000, 15, 19, 1.5)
    assert acima["irc_escalao_pme"] == 7_500.0           # 50 000 × 15 %
    assert acima["irc_escalao_normal"] == 5_700.0        # 30 000 × 19 %
    assert acima["derrama"] == 1_200.0                   # 80 000 × 1,5 %
    assert acima["reserva_irc"] == 14_400.0
    assert acima["lucro_liquido"] == 65_600.0

    for lucro in (0, -5_000):
        assert fiscal.estimativa_irc(lucro, 15, 19, 1.5)["reserva_irc"] == 0.0


def test_irc_anual_usa_configuracoes_e_inclui_iuc_pago(cliente):
    viatura(cliente, "AA-00-01")
    registo(cliente, "faturacao", matricula="AA-00-01", valor_sem_iva=60_000)
    registo(cliente, "gasoleo", matricula="AA-00-01", valor_sem_iva=5_000)
    r = cliente.post("/api/iuc", json={"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 3,
                                       "valor": 1_000, "estado": "Pago", "data_pagamento": f"{ANO}-03-05"})
    assert r.status_code == 201, r.text

    assert cliente.put("/api/configuracoes", json={"derrama": 2}).status_code == 400   # máx. 1,5 %
    cfg = cliente.put("/api/configuracoes", json={"derrama": "1,5"}).json()
    assert cfg == {"taxa_irc_pme": 15.0, "taxa_irc_normal": 19.0, "derrama": 1.5, "taxa_tributacao_autonoma": 10.0}

    irc = cliente.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert irc["gastos"] == 6_000.0 and irc["iuc_pago"] == 1_000.0
    assert irc["lucro"] == 54_000.0
    assert irc["reserva_irc"] == round(7_500 + 4_000 * 0.19 + 54_000 * 0.015, 2)


# ---------------------------------------------------------------- IUC
def _outros_iuc(con_ou_cliente):
    return con_ou_cliente.get("/api/registos/outros_gastos", params={"ano": ANO}).json()["itens"]


def test_iuc_pago_cria_outro_gasto_e_voltar_a_agendado_remove(cliente):
    viatura(cliente, "AA-00-01")
    iuc = cliente.post("/api/iuc", json={"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 12,
                                         "valor": 432.5}).json()
    assert iuc["estado"] == "Agendado" and iuc["data_limite"] == f"{ANO}-12-31"
    assert iuc["outro_gasto_id"] is None and _outros_iuc(cliente) == []

    pago = cliente.put(f"/api/iuc/{iuc['id']}", json={"estado": "Pago", "data_pagamento": "05/12/2026"}).json()
    gastos = _outros_iuc(cliente)
    assert len(gastos) == 1
    g = gastos[0]
    assert g["id"] == pago["outro_gasto_id"]
    assert (g["categoria"], g["valor_sem_iva"], g["taxa_iva"], g["valor_iva"], g["valor_final"],
            g["estado_efatura"], g["data"]) == ("IUC / Inspeção", 432.5, 0.0, 0.0, 432.5, "Isento IVA", f"{ANO}-12-05")

    # mudar o valor atualiza o mesmo lançamento (não duplica)
    cliente.put(f"/api/iuc/{iuc['id']}", json={"valor": 450})
    gastos = _outros_iuc(cliente)
    assert len(gastos) == 1 and gastos[0]["valor_final"] == 450.0

    volta = cliente.put(f"/api/iuc/{iuc['id']}", json={"estado": "Agendado"}).json()
    assert volta["outro_gasto_id"] is None and volta["data_pagamento"] is None
    assert _outros_iuc(cliente) == []


def test_apagar_iuc_pago_remove_outro_gasto(cliente):
    viatura(cliente, "AA-00-01")
    iuc = cliente.post("/api/iuc", json={"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 4,
                                         "valor": 300, "estado": "Pago"}).json()
    assert len(_outros_iuc(cliente)) == 1
    assert cliente.delete(f"/api/iuc/{iuc['id']}").status_code == 200
    assert _outros_iuc(cliente) == []
    assert cliente.delete(f"/api/iuc/{iuc['id']}").status_code == 404


def test_apagar_outro_gasto_ligado_desfaz_a_ligacao(cliente):
    viatura(cliente, "AA-00-01")
    iuc = cliente.post("/api/iuc", json={"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 4,
                                         "valor": 300, "estado": "Pago"}).json()
    cliente.delete(f"/api/registos/outros_gastos/{iuc['outro_gasto_id']}")
    itens = cliente.get("/api/iuc", params={"ano": ANO}).json()["itens"]
    assert itens[0]["outro_gasto_id"] is None and itens[0]["estado"] == "Pago"


def test_gerar_calendario_e_resumo(cliente):
    viatura(cliente, "AA-00-01", mes=1, iuc=500)
    viatura(cliente, "BB-00-02", mes=11, iuc="320,40")
    viatura(cliente, "CC-00-03")  # sem dados de IUC
    r = cliente.post("/api/iuc/gerar", json={"ano": ANO}).json()
    assert r["criados"] == ["AA-00-01", "BB-00-02"] and r["sem_dados"] == ["CC-00-03"]
    # repetir não duplica
    assert cliente.post("/api/iuc/gerar", json={"ano": ANO}).json()["existentes"] == ["AA-00-01", "BB-00-02"]

    lista = cliente.get("/api/iuc", params={"ano": ANO}).json()
    assert [i["data_limite"] for i in lista["itens"]] == [f"{ANO}-01-31", f"{ANO}-11-30"]
    assert lista["resumo"]["previsto"] == 820.4
    assert lista["resumo"]["pago"] == 0 and lista["resumo"]["pendente"] == 820.4
    # nenhum IUC gerado cria gastos
    assert _outros_iuc(cliente) == []


def test_estado_em_atraso_e_alertas(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('AA-00-01')")
    hoje = date(ANO, 7, 5)  # maio já passou; 31 de julho fica a 26 dias; setembro ainda longe
    for mes in (5, 7, 9):
        fiscal.criar_iuc(con, {"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": mes, "valor": 100,
                               "prestacao": {5: "Única", 7: "1ª Prestação", 9: "2ª Prestação"}[mes]})
    dados = fiscal.listar_iuc(con, ANO, hoje=hoje)
    assert [(i["estado"], i["alerta"]) for i in dados["itens"]] == [
        ("Em Atraso", "atraso"), ("Agendado", "a_vencer"), ("Agendado", "agendado")]
    assert dados["resumo"]["em_atraso"] == 100 and dados["resumo"]["a_vencer_30d"] == 100


def test_iuc_duplicado_e_validacoes(cliente):
    viatura(cliente, "AA-00-01")
    base = {"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 3, "valor": 100}
    assert cliente.post("/api/iuc", json=base).status_code == 201
    assert cliente.post("/api/iuc", json=base).status_code == 400
    assert cliente.post("/api/iuc", json={**base, "prestacao": "2ª Prestação"}).status_code == 201
    assert cliente.post("/api/iuc", json={**base, "prestacao": "3ª"}).status_code == 400
    assert cliente.post("/api/iuc", json={**base, "matricula": "GERAL"}).status_code == 400
    assert cliente.post("/api/iuc", json={**base, "mes_vencimento": 13, "prestacao": "1ª Prestação"}).status_code == 400


def test_comprovativo_iuc(cliente):
    viatura(cliente, "AA-00-01")
    iuc = cliente.post("/api/iuc", json={"matricula": "AA-00-01", "ano": ANO, "mes_vencimento": 3,
                                         "valor": 100}).json()
    r = cliente.post(f"/api/iuc/{iuc['id']}/comprovativo",
                     files={"ficheiro": ("guia.pdf", b"%PDF-1.4 teste", "application/pdf")})
    assert r.status_code == 200, r.text
    nome = r.json()["comprovativo_path"]
    assert cliente.get(f"/api/comprovativos/{nome}").content == b"%PDF-1.4 teste"
    cliente.delete(f"/api/iuc/{iuc['id']}")
    assert not (db.comprovativos_dir() / nome).exists()


# ---------------------------------------------------------------- viaturas, permissões, Excel
def test_viatura_campos_fiscais(cliente):
    viatura(cliente, "AA-00-01", tipo="Ligeiro de Passageiros", mes=7, iuc="150,5")
    v = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == "AA-00-01")
    assert (v["tipo_viatura"], v["mes_matricula"], v["valor_iuc_anual"]) == ("Ligeiro de Passageiros", 7, 150.5)
    # PUT parcial mantém os campos fiscais
    cliente.put("/api/viaturas/AA-00-01", json={"descricao": "Carro"})
    v = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == "AA-00-01")
    assert (v["tipo_viatura"], v["mes_matricula"], v["valor_iuc_anual"]) == ("Ligeiro de Passageiros", 7, 150.5)
    assert cliente.put("/api/viaturas/AA-00-01", json={"tipo_viatura": "Avião"}).status_code == 400
    assert cliente.put("/api/viaturas/AA-00-01", json={"mes_matricula": 0}).status_code == 400
    cliente.put("/api/viaturas/AA-00-01", json={"mes_matricula": "", "valor_iuc_anual": None})
    v = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == "AA-00-01")
    assert v["mes_matricula"] is None and v["valor_iuc_anual"] is None


def test_motorista_nao_acede_a_iuc_nem_impostos(cliente):
    auth.definir(admin="adm-teste-123", motorista="4321")
    try:
        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": "4321"}).status_code == 200
        for caminho in ("/api/iuc?ano=2026", "/api/impostos/iva?ano=2026", "/api/impostos/irc?ano=2026",
                        "/api/configuracoes"):
            assert cliente.get(caminho).status_code == 403, caminho
        assert cliente.post("/api/iuc/gerar", json={"ano": ANO}).status_code == 403
        assert cliente.put("/api/configuracoes", json={"derrama": 1}).status_code == 403
        viaturas = cliente.get("/api/viaturas").json()
        assert all("valor_iuc_anual" not in v for v in viaturas)
    finally:
        auth.definir()
        cliente.cookies.clear()


def test_excel_tem_folhas_iuc_e_impostos(cliente):
    viatura(cliente, "AA-00-01", mes=3, iuc=200)
    cliente.post("/api/iuc/gerar", json={"ano": ANO})
    registo(cliente, "faturacao", matricula="AA-00-01", valor_sem_iva=1_000)
    r = cliente.get("/api/exportar/excel", params={"ano": ANO})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert {"IUC", "IMPOSTOS"} <= set(wb.sheetnames)
    assert wb["IUC"]["A2"].value == "AA-00-01" and wb["IUC"]["G2"].value == 200
    textos = [c.value for c in wb["IMPOSTOS"]["A"] if c.value]
    assert "Reserva Estimada de IRC" in textos and "IVA Liquidado (faturação)" in textos


# ---------------------------------------------------------------- migração
def test_migracao_de_base_antiga_mantem_dados(tmp_path):
    pasta = tmp_path / "dados"
    pasta.mkdir()
    antiga = sqlite3.connect(pasta / "transportes.db")
    antiga.executescript("""
        CREATE TABLE viaturas (matricula TEXT PRIMARY KEY, descricao TEXT,
                               ativa BOOLEAN NOT NULL DEFAULT 1, demo INTEGER NOT NULL DEFAULT 0);
        INSERT INTO viaturas VALUES ('GERAL', 'Despesas gerais', 1, 0), ('AA-00-01', 'Volvo', 1, 0);
        CREATE TABLE gasoleo (id INTEGER PRIMARY KEY AUTOINCREMENT, matricula TEXT NOT NULL REFERENCES viaturas(matricula),
            data DATE NOT NULL, produto TEXT NOT NULL DEFAULT 'Gasóleo', km INTEGER, quantidade REAL,
            valor_sem_iva REAL NOT NULL, taxa_iva REAL NOT NULL DEFAULT 23.0, valor_iva REAL, valor_final REAL,
            preco_base REAL, preco_acordado REAL, comprovativo_path TEXT, demo INTEGER NOT NULL DEFAULT 0);
        INSERT INTO gasoleo (matricula, data, valor_sem_iva, valor_iva, valor_final)
            VALUES ('AA-00-01', '2026-01-05', 100, 23, 123);
    """)
    antiga.commit()
    antiga.close()

    db.configurar(pasta)
    db.inicializar()
    db.inicializar()  # idempotente
    con = db.ligar()
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(viaturas)")}
        assert {"tipo_viatura", "mes_matricula", "valor_iuc_anual", "validade_ipo"} <= cols
        v = con.execute("SELECT * FROM viaturas WHERE matricula = 'AA-00-01'").fetchone()
        assert v["descricao"] == "Volvo" and v["tipo_viatura"] == "Pesado de Mercadorias"
        assert con.execute("SELECT valor_final FROM gasoleo").fetchone()[0] == 123
        tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"iuc_registos", "configuracoes"} <= tabelas
        assert fiscal.ler_configuracoes(con) == {"taxa_irc_pme": 15.0, "taxa_irc_normal": 19.0, "derrama": 0.0, "taxa_tributacao_autonoma": 10.0}
    finally:
        con.close()
