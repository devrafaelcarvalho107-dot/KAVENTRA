"""Testes da v6.5: separador Impostos reformulado (regime mensal/trimestral, prazo legal, origens do IVA,
lista de faturas incluídas, IRC acumulado anual com média mensal, parâmetros fiscais inline)."""
from datetime import date
from pathlib import Path

import pytest

from app import auth, fiscal

RAIZ = Path(__file__).resolve().parent.parent
ANO = 2026
ADMIN = "adm-teste-123"
CONTAB = "contab-teste-1"
M_PESADO, M_LIGEIRO = "12-AB-34", "56-CD-78"


def viatura(c, matricula, tipo="Pesado de Mercadorias"):
    assert c.post("/api/viaturas", json={"matricula": matricula, "tipo_viatura": tipo}).status_code == 201


def registo(c, tabela, data, **dados):
    r = c.post(f"/api/registos/{tabela}", json={"data": data, **dados})
    assert r.status_code == 201, r.text
    return r.json()


def iva(c, **params):
    r = c.get("/api/impostos/iva", params={"ano": ANO, **params})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def frota(cliente):
    viatura(cliente, M_PESADO)
    viatura(cliente, M_LIGEIRO, "Ligeiro de Passageiros")
    return cliente


# ---------------------------------------------------------------- mensal vs trimestral
def test_mensal_e_trimestral_cobrem_primeiro_e_ultimo_dia(frota):
    # uma fatura em cada dia-fronteira dos 4 trimestres (IVA 23 € cada)
    for d in ("2026-01-01", "2026-03-31", "2026-04-01", "2026-06-30", "2026-07-01", "2026-09-30",
              "2026-10-01", "2026-12-31"):
        registo(frota, "faturacao", d, matricula=M_PESADO, valor_sem_iva=100)
    for t, (ini, fim) in enumerate([("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")], 1):
        r = iva(frota, trimestre=t)
        assert r["data_inicio"] == f"{ANO}-{ini}" and r["data_fim"] == f"{ANO}-{fim}"
        assert r["iva_liquidado"] == 46.0 and r["documentos"]["faturacao"] == 2, t
    # meses de fronteira
    assert iva(frota, mes=1)["iva_liquidado"] == 23.0
    assert iva(frota, mes=3)["iva_liquidado"] == 23.0
    assert iva(frota, mes=2)["iva_liquidado"] == 0.0
    assert iva(frota)["iva_liquidado"] == 184.0       # ano completo


def test_saldo_a_pagar_e_credito(frota):
    registo(frota, "faturacao", "2026-05-10", matricula=M_PESADO, valor_sem_iva=1000)    # 230
    registo(frota, "oficina", "2026-05-12", matricula=M_PESADO, valor_sem_iva=500)       # 115
    pagar = iva(frota, mes=5)
    assert pagar["situacao"] == "a_entregar" and pagar["saldo"] == 115.0

    registo(frota, "oficina", "2026-08-12", matricula=M_PESADO, valor_sem_iva=2000)      # 460
    credito = iva(frota, mes=8)
    assert credito["situacao"] == "credito" and credito["saldo"] == -460.0

    vazio = iva(frota, mes=11)
    assert vazio["situacao"] == "neutro" and vazio["saldo"] == 0.0


def test_gasoleo_100_e_50_e_retido_exato(frota):
    registo(frota, "gasoleo", "2026-02-10", matricula=M_PESADO, valor_sem_iva=1000)      # 230 → 230
    registo(frota, "gasoleo", "2026-02-11", matricula=M_LIGEIRO, valor_sem_iva=1000)     # 230 → 115
    registo(frota, "oficina", "2026-02-12", matricula=M_PESADO, valor_sem_iva=200, estado_efatura="Sem Fatura")     # 46
    registo(frota, "outros_gastos", "2026-02-13", matricula="GERAL", valor_sem_iva=300, estado_efatura="Pedir 2ª Via")  # 69
    registo(frota, "outros_gastos", "2026-02-14", matricula="GERAL", valor_sem_iva=100)  # 23 dedutível

    r = iva(frota, mes=2)
    assert r["iva_dedutivel"] == 230 + 115 + 23
    assert r["iva_retido_falta_fatura"] == 46 + 69
    o = {x["id"]: x for x in r["origens"]}
    assert o["gasoleo_100"]["iva_dedutivel"] == 230.0 and o["gasoleo_100"]["documentos"] == 1
    assert o["gasoleo_50"]["aplicavel"] is True and o["gasoleo_50"]["iva_dedutivel"] == 115.0
    assert o["gasoleo_50"]["iva_nao_dedutivel"] == 115.0
    assert o["oficina"]["iva_retido"] == 46.0 and o["oficina"]["iva_dedutivel"] == 0.0
    assert o["outros"]["iva_retido"] == 69.0 and o["outros"]["iva_dedutivel"] == 23.0
    # a soma das origens bate com o total
    assert sum(x["iva_dedutivel"] for x in r["origens"]) == r["iva_dedutivel"]
    assert sum(x["iva_retido"] for x in r["origens"]) == r["iva_retido_falta_fatura"]


def test_gasoleo_50_nao_aplicavel_sem_ligeiros_de_passageiros(frota):
    registo(frota, "gasoleo", "2026-02-10", matricula=M_PESADO, valor_sem_iva=100)
    o = {x["id"]: x for x in iva(frota, mes=2)["origens"]}
    assert o["gasoleo_50"]["aplicavel"] is False and o["gasoleo_50"]["documentos"] == 0


# ---------------------------------------------------------------- prazo legal
@pytest.mark.parametrize("mes,trimestre,limite", [
    (1, None, "2026-03-20"), (11, None, "2027-01-20"), (12, None, "2027-02-20"),
    (None, 1, "2026-05-20"), (None, 2, "2026-08-20"), (None, 3, "2026-11-20"), (None, 4, "2027-02-20"),
])
def test_prazo_iva_dia_20_do_segundo_mes_seguinte(mes, trimestre, limite):
    p = fiscal.prazo_iva(ANO, mes, trimestre, hoje=date(2026, 1, 1))
    assert p["data_limite"] == limite


def test_prazo_estados_e_ano_completo():
    assert fiscal.prazo_iva(ANO) is None
    assert fiscal.prazo_iva(ANO, mes=1, hoje=date(2026, 3, 21))["estado"] == "em_atraso"
    assert fiscal.prazo_iva(ANO, mes=1, hoje=date(2026, 3, 20)) == {
        "data_limite": "2026-03-20", "dias": 0, "estado": "proximo"}
    assert fiscal.prazo_iva(ANO, mes=1, hoje=date(2026, 3, 5))["estado"] == "proximo"
    assert fiscal.prazo_iva(ANO, mes=1, hoje=date(2026, 2, 1))["estado"] == "no_prazo"


# ---------------------------------------------------------------- lista de documentos
def test_documentos_incluidos_batem_com_o_apuramento(frota):
    registo(frota, "faturacao", "2026-04-01", matricula=M_PESADO, valor_sem_iva=1000, cliente="Cliente X")
    registo(frota, "gasoleo", "2026-04-30", matricula=M_LIGEIRO, valor_sem_iva=1000)
    registo(frota, "oficina", "2026-04-15", matricula=M_PESADO, valor_sem_iva=100, estado_efatura="Sem Fatura")
    registo(frota, "oficina", "2026-05-15", matricula=M_PESADO, valor_sem_iva=999)       # fora do mês

    ap = iva(frota, mes=4)
    d = frota.get("/api/impostos/iva/documentos", params={"ano": ANO, "mes": 4}).json()
    assert [x["entidade"] for x in d["vendas"]] == ["Cliente X"]
    assert len(d["despesas"]) == 2
    assert round(sum(x["iva"] for x in d["vendas"]), 2) == ap["iva_liquidado"]
    assert round(sum(x["iva_dedutivel"] for x in d["despesas"]), 2) == ap["iva_dedutivel"]
    assert round(sum(x["iva_retido"] for x in d["despesas"]), 2) == ap["iva_retido_falta_fatura"]
    gasoleo = next(x for x in d["despesas"] if x["origem"] == "gasoleo")
    assert gasoleo["pct_deducao"] == 50.0 and gasoleo["iva_dedutivel"] == 115.0
    assert frota.get("/api/impostos/iva/documentos", params={"ano": 1999}).status_code == 400


# ---------------------------------------------------------------- IRC
def test_irc_abaixo_e_acima_de_50_mil(frota):
    registo(frota, "faturacao", "2026-03-01", matricula=M_PESADO, valor_sem_iva=30_000)
    r = frota.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert r["periodo"] == "acumulado_anual" and r["lucro"] == 30_000.0
    assert r["irc_escalao_pme"] == 4500.0 and r["irc_escalao_normal"] == 0.0 and r["reserva_irc"] == 4500.0

    registo(frota, "faturacao", "2026-04-01", matricula=M_PESADO, valor_sem_iva=70_000)
    r = frota.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert r["lucro"] == 100_000.0
    assert r["irc_escalao_pme"] == 7500.0 and r["irc_escalao_normal"] == 9500.0 and r["reserva_irc"] == 17_000.0


def test_prejuizo_zera_irc_mas_mantem_tributacao_autonoma(frota):
    registo(frota, "oficina", "2026-03-01", matricula=M_LIGEIRO, valor_sem_iva=2000)
    r = frota.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert r["lucro"] == -2000.0
    assert r["irc_escalao_pme"] == 0.0 and r["irc_escalao_normal"] == 0.0 and r["derrama"] == 0.0
    # v6.15: prejuízo agrava a taxa em 10 pp (10 % + 10 pp = 20 % de 2000 €)
    assert r["tributacao_autonoma"]["aplicavel"] is True and r["tributacao_autonoma"]["valor"] == 400.0
    assert r["reserva_irc"] == 400.0


def test_irc_tabelas_vazias_sem_nan(frota):
    r = frota.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert r["faturacao"] == 0 and r["gastos"] == 0 and r["reserva_irc"] == 0
    assert r["tributacao_autonoma"]["aplicavel"] is False
    assert iva(frota)["saldo"] == 0


def test_reserva_mensal_media_usa_meses_decorridos(con):
    for ano, hoje, esperado in ((2025, date(2026, 3, 10), 12), (2026, date(2026, 3, 10), 3),
                                (2026, date(2026, 12, 31), 12), (2027, date(2026, 3, 10), 0)):
        assert fiscal.meses_decorridos(ano, hoje) == esperado
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva, taxa_iva, valor_iva, valor_final, estado_pagamento) "
                "VALUES ('GERAL', '2026-01-10', 12000, 23, 2760, 14760, 'Pendente')")
    con.commit()
    r = fiscal.irc_anual(con, 2026, hoje=date(2026, 3, 10))
    assert r["reserva_irc"] == 1800.0 and r["meses_decorridos"] == 3 and r["reserva_mensal_media"] == 600.0
    futuro = fiscal.irc_anual(con, 2027, hoje=date(2026, 3, 10))
    assert futuro["meses_decorridos"] == 0 and futuro["reserva_mensal_media"] == 0.0


# ---------------------------------------------------------------- configuração fiscal
def test_config_fiscal_regime_e_taxas_inline(frota):
    c = frota.get("/api/impostos/config").json()
    assert c["regime_iva"] == "trimestral" and c["derrama"] == 0.0 and c["taxa_tributacao_autonoma"] == 10.0

    r = frota.put("/api/impostos/config", json={"regime_iva": "mensal", "derrama": "1,5",
                                                "taxa_tributacao_autonoma": "20"})
    assert r.status_code == 200
    c = frota.get("/api/impostos/config").json()
    assert c["regime_iva"] == "mensal" and c["derrama"] == 1.5 and c["taxa_tributacao_autonoma"] == 20.0

    # as taxas recalculam o IRC; /api/configuracoes continua só com as taxas numéricas
    registo(frota, "faturacao", "2026-03-01", matricula=M_PESADO, valor_sem_iva=10_000)
    registo(frota, "oficina", "2026-03-02", matricula=M_LIGEIRO, valor_sem_iva=1000)
    irc = frota.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert irc["lucro"] == 9000.0 and irc["derrama"] == 135.0 and irc["tributacao_autonoma"]["valor"] == 200.0
    assert irc["reserva_irc"] == 1350.0 + 135.0 + 200.0
    assert "regime_iva" not in frota.get("/api/configuracoes").json()


def test_config_fiscal_validacoes_nao_gravam_nada(frota):
    assert frota.put("/api/impostos/config", json={"regime_iva": "semestral"}).status_code == 400
    assert frota.put("/api/impostos/config", json={"regime_iva": "mensal", "derrama": 9}).status_code == 400
    assert frota.get("/api/impostos/config").json()["regime_iva"] == "trimestral"   # nada gravado
    assert frota.put("/api/impostos/config", json={"taxa_irc_pme": -1}).status_code == 400
    assert frota.get("/api/impostos/iva", params={"ano": 1999}).status_code == 400
    assert frota.get("/api/impostos/iva", params={"ano": 2101}).status_code == 400


# ---------------------------------------------------------------- perfis
def test_perfis_contabilidade_le_mas_nao_altera_e_motorista_nao_entra(cliente):
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    assert cliente.post("/api/login", json={"password": ADMIN}).status_code == 200
    viatura(cliente, M_PESADO)
    u = {"nome": "Conta", "perfil": "contabilidade", "credencial": CONTAB}
    assert cliente.post("/api/utilizadores", json=u).status_code == 201
    m = {"nome": "Rui", "perfil": "motorista", "credencial": "5555"}
    assert cliente.post("/api/utilizadores", json=m).status_code == 201

    cliente.cookies.clear()
    assert cliente.post("/api/login", json={"password": CONTAB}).status_code == 200
    for ok in ("/api/impostos/iva?ano=2026&mes=1", "/api/impostos/iva/documentos?ano=2026&trimestre=1",
               "/api/impostos/config", "/api/impostos/irc?ano=2026", "/api/iuc?ano=2026"):
        assert cliente.get(ok).status_code == 200, ok
    assert cliente.put("/api/impostos/config", json={"regime_iva": "mensal"}).status_code == 403

    cliente.cookies.clear()
    assert cliente.post("/api/login", json={"password": "5555"}).status_code == 200
    assert cliente.get("/api/impostos/iva/documentos?ano=2026").status_code == 403
    assert cliente.put("/api/impostos/config", json={"regime_iva": "mensal"}).status_code == 403
    auth.limpar_falhas()
    cliente.cookies.clear()


# ---------------------------------------------------------------- frontend (verificações estáticas)
def test_frontend_impostos_sincronizado_e_sem_restos():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    for texto in ("Resolver Faturas em Falta", "Ver faturas incluídas neste apuramento", "Gerir IUC na Frota",
                  "Acumulado Anual", "Reserva Total Recomendada de IRC", "IVA a Pagar ao Estado",
                  "Crédito de IVA a Recuperar", "1.º Trimestre", "Tributação Autónoma Ligeiros", "Taxa de Derrama"):
        assert texto in html or texto in js, texto
    assert "irDespesas('falta')" in html
    for resto in ("mudarModoImpostos", "periodosImpostos", "impostos.periodo"):
        assert resto not in html and resto not in js, resto
    assert "this.impostos.trimestre = null" in js          # o cabeçalho volta a mandar no trimestre
    assert 'CACHE = "kaventra-v6-15"' in (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
