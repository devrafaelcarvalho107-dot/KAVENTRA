"""v6.17: bancada de testes de um ano fiscal completo (janeiro a dezembro de 2025, T1 a T4), conferida ao cêntimo.

Corre só numa base SQLite temporária (fixture `cliente` → `tmp_path`); nunca toca em `dados/transportes.db`, nos
backups reais nem nos comprovativos reais. Os valores esperados foram calculados à mão a partir dos dados abaixo.

Frota: 3 pesados ≥ 35 t (um criado como «12rz06»), 1 ligeiro de passageiros a combustão (tributação autónoma) e GERAL.
Cobre faturação nacional (Paga, A Vencer, Vencida) e intracomunitária com rota, gasóleo nacional e UE, um camião
acima do teto anual de 35 000 L de ISP, despesas sem fatura, custos fixos com início e fim, IUC Pago/Agendado/revertido,
IVA mensal, trimestral e de caixa, IRC com derrama, pagamentos por conta, escalões de TA 2025, €/km e L/100 km,
Desfazer, mês fechado e restauro de uma cópia cifrada.
"""
import pytest

from app import backup_zip, cifra, isp
from app import database as db

ANO = 2025
P1, P2, P3, LP, GERAL = "12-RZ-06", "34-AB-56", "78-CD-90", "AA-11-BB", "GERAL"
NIF_OK, NIF_MAU = "500000000", "500000001"


# ================================================================ dados do ano
def _criar(c, tabela, confirmar=False, **dados):
    if tabela in ("oficina", "outros_gastos") and dados.get("estado_pagamento", "Pago") == "Pago":
        dados.setdefault("data_pagamento", dados["data"])  # pago no próprio dia (conta para o IVA de caixa)
    r = c.post(f"/api/registos/{tabela}", json=dados)
    assert r.status_code == 201, r.text
    reg = r.json()
    if confirmar:
        assert c.post(f"/api/registos/{tabela}/{reg['id']}/confirmar").status_code == 200
    return reg


def _gasoleo(c, matricula, data, litros, km, valor, confirmar=True, **extra):
    dados = {"matricula": matricula, "data": data, "produto": "Gasóleo", "quantidade": litros,
             "valor_sem_iva": valor, "taxa_iva": 23, "documento_ref": f"FT {matricula} {data}",
             "nif_emitente": NIF_OK, **extra}
    if km is not None:
        dados["km"] = km
    return _criar(c, "gasoleo", confirmar=confirmar, **dados)


@pytest.fixture()
def ano(cliente):
    c = cliente
    viaturas = [
        {"matricula": "12rz06", "tipo_viatura": "Pesado de Mercadorias", "peso_bruto_kg": 40000},
        {"matricula": P2, "tipo_viatura": "Pesado de Mercadorias", "peso_bruto_kg": 40000},
        {"matricula": P3, "tipo_viatura": "Pesado de Mercadorias", "peso_bruto_kg": 44000, "cartao_frota_ativo": 0},
        {"matricula": LP, "tipo_viatura": "Ligeiro de Passageiros", "tipo_motorizacao": "combustao",
         "custo_aquisicao": 30000},
    ]
    for v in viaturas:
        r = c.post("/api/viaturas", json=v)
        assert r.status_code == 201, r.text
    assert c.get("/api/viaturas").json()  # «12rz06» gravada como 12-RZ-06
    matriculas = {v["matricula"] for v in c.get("/api/viaturas").json()}
    assert {P1, P2, P3, LP, GERAL} <= matriculas and "12rz06" not in matriculas

    ids = {}
    # ---- gasóleo (P1 passa o teto anual de 35 000 L no T3)
    ids["G1"] = _gasoleo(c, "12rz06", "2025-01-15", 12000, 1_700_000, 12000)["id"]
    _gasoleo(c, P1, "2025-04-15", 12000, 1_705_000, 12000)
    _gasoleo(c, P1, "2025-07-15", 12000, 1_710_000, 12000)
    _gasoleo(c, P1, "2025-10-15", 3000, "1.712.450", 3000)
    _gasoleo(c, P2, "2025-02-10", 500, 500_000, 500)
    _gasoleo(c, P2, "2025-03-10", 400, 501_000, 400, taxa_iva=21, ambito_iva="ue_estrangeiro")
    _gasoleo(c, P2, "2025-05-10", 300, None, 300)                       # sem km
    _gasoleo(c, P2, "2025-08-10", 200, 503_000, 200, nif_emitente=NIF_MAU)
    _gasoleo(c, P2, "2025-11-10", 100, 504_000, 100, confirmar=False, documento_ref="")
    _gasoleo(c, P2, "2025-11-10", 50, 504_000, 50, produto="AdBlue")
    _gasoleo(c, P3, "2025-06-20", 1000, 300_000, 1000)
    _gasoleo(c, P3, "2025-09-20", 1000, 310_000, 1000)
    _gasoleo(c, LP, "2025-04-05", 100, 50_000, 150)
    _gasoleo(c, LP, "2025-10-05", 100, 52_000, 150)

    # ---- oficina
    _criar(c, "oficina", matricula=P1, data="2025-02-20", fornecedor="Oficina Norte", valor_sem_iva=1000, taxa_iva=23)
    _criar(c, "oficina", matricula=P2, data="2025-05-20", fornecedor="Pneus Sul", valor_sem_iva=500, taxa_iva=23,
           estado_efatura="Pedir 2ª Via")
    _criar(c, "oficina", matricula=LP, data="2025-06-15", fornecedor="Stand", valor_sem_iva=200, taxa_iva=23)
    _criar(c, "oficina", matricula=P3, data="2025-09-25", fornecedor="Taller Madrid", valor_sem_iva=800,
           taxa_iva=21, ambito_iva="ue_estrangeiro")
    ids["O5"] = _criar(c, "oficina", matricula=P1, data="2025-12-10", fornecedor="Oficina Norte",
                       valor_sem_iva=300, taxa_iva=23, estado_efatura="Sem Fatura",
                       estado_pagamento="Pendente")["id"]

    # ---- outros gastos
    _criar(c, "outros_gastos", matricula=P1, data="2025-03-31", categoria="Portagens / Via Verde",
           valor_sem_iva=100, taxa_iva=23)
    _criar(c, "outros_gastos", matricula=LP, data="2025-07-31", categoria="Portagens / Via Verde",
           valor_sem_iva=50, taxa_iva=23)
    _criar(c, "outros_gastos", matricula=GERAL, data="2025-01-20", categoria="Escritório", valor_sem_iva=400,
           taxa_iva=23, estado_efatura="Pedir 2ª Via")
    _criar(c, "outros_gastos", matricula=GERAL, data="2025-08-05", categoria="Comunicações", valor_sem_iva=60,
           taxa_iva=23)
    _criar(c, "outros_gastos", matricula=GERAL, data="2025-11-15", categoria="Escritório", valor_sem_iva=1000,
           taxa_iva=23, estado_pagamento="Pendente")
    _criar(c, "outros_gastos", matricula=GERAL, data="2025-03-15", categoria="Escritório", valor_sem_iva=200,
           taxa_iva=23, data_pagamento="2025-04-10")

    # ---- custos fixos: renda com início e fim (março a agosto) e salários contínuos isentos
    for cf in ({"matricula": "", "categoria": "Instalações / Escritório", "descricao": "Renda armazém",
                "valor_sem_iva": 500, "taxa_iva": 23, "dia_vencimento": 5, "ativo": 1,
                "data_inicio": "2025-03-01", "data_fim": "2025-08-31"},
               {"matricula": "", "categoria": "Salários / Ordenados", "descricao": "Salários",
                "valor_sem_iva": 2000, "taxa_iva": 0, "dia_vencimento": 28, "ativo": 1,
                "data_inicio": "2025-01-01"}):
        r = c.post("/api/custos-fixos", json=cf)
        assert r.status_code == 201, r.text
    for mes in range(1, 13):
        r = c.post("/api/custos-fixos/gerar", json={"ano": ANO, "mes": mes})
        assert r.status_code == 200, r.text
        g = r.json()
        dentro = 3 <= mes <= 8
        assert (g["criados"], g["fora_vigencia"]) == ((2, 0) if dentro else (1, 1)), (mes, g)
    assert c.post("/api/custos-fixos/gerar", json={"ano": ANO, "mes": 5}).json()["existentes"] == 2  # idempotente

    # ---- IUC: P1 Pago, P2 Agendado, P3 Pago e revertido
    for m, valor, estado in ((P1, 600, "Pago"), (P2, 500, "Agendado"), (P3, 450, "Pago")):
        r = c.post("/api/iuc", json={"matricula": m, "ano": ANO, "mes_vencimento": 5, "valor": valor,
                                     "estado": estado, "data_pagamento": "2025-05-15" if estado == "Pago" else None})
        assert r.status_code == 201, r.text
        ids[f"IUC_{m}"] = r.json()["id"]

    # ---- faturação
    fat = [
        {"matricula": P1, "data": "2025-01-31", "cliente": "Cliente A", "valor_sem_iva": 10000,
         "estado_pagamento": "Paga", "data_recebimento": "2025-02-20"},
        {"matricula": P2, "data": "2025-04-30", "cliente": "Cliente B", "valor_sem_iva": 18000,
         "estado_pagamento": "Paga", "data_recebimento": "2025-04-30"},
        {"matricula": P3, "data": "2025-06-30", "cliente": "Cliente A", "valor_sem_iva": 6000,
         "data_vencimento": "2027-01-31"},                                   # a vencer
        {"matricula": GERAL, "data": "2025-09-30", "cliente": "Cliente C", "valor_sem_iva": 4000},  # vencida
        {"matricula": P1, "data": "2025-07-15", "cliente": "Cliente D", "valor_sem_iva": 5000, "taxa_iva": 23,
         "ambito_iva": "isento_intracomunitario", "rota": "Porto - Madrid", "estado_pagamento": "Paga",
         "data_recebimento": "2025-08-14"},
        {"matricula": P2, "data": "2025-12-15", "cliente": "Cliente D", "valor_sem_iva": 3000,
         "ambito_iva": "isento_intracomunitario", "rota": "Lisboa - Lyon", "data_vencimento": "2027-02-01"},
        {"matricula": P1, "data": "2025-10-31", "cliente": "Cliente B", "valor_sem_iva": 2000,
         "rota": "Porto - Lisboa", "estado_pagamento": "Paga", "data_recebimento": "2026-01-10"},
    ]
    for f in fat:
        f.setdefault("taxa_iva", 23)
        _criar(c, "faturacao", **f)

    # IUC da P3 volta a Agendado: a despesa isenta lançada em Outros Gastos desaparece
    assert _iuc_em_outros(c) == {P1: 600, P3: 450}
    r = c.put(f"/api/iuc/{ids['IUC_' + P3]}", json={"estado": "Agendado"})
    assert r.status_code == 200, r.text
    assert _iuc_em_outros(c) == {P1: 600}
    return c, ids


def _iuc_em_outros(c):
    itens = c.get(f"/api/registos/outros_gastos?ano={ANO}").json()
    itens = itens.get("itens", itens) if isinstance(itens, dict) else itens
    return {i["matricula"]: i["valor_sem_iva"] for i in itens if i["categoria"] == "IUC / Inspeção"}


def _iva(c, **periodo):
    r = c.get("/api/impostos/iva", params={"ano": ANO, **periodo})
    assert r.status_code == 200, r.text
    return r.json()


def _config(c, **valores):
    r = c.put("/api/impostos/config", json=valores)
    assert r.status_code == 200, r.text


# ================================================================ IVA
@pytest.mark.parametrize("trimestre, liquidado, dedutivel, saldo, retido, ue", [
    (1, 2300.0, 3289.0, -989.0, 92.0, 84.0),
    (2, 5520.0, 3421.25, 2098.75, 115.0, 0.0),
    (3, 920.0, 3279.8, -2359.8, 0.0, 168.0),
    (4, 460.0, 971.75, -511.75, 69.0, 0.0),
])
def test_iva_trimestral(ano, trimestre, liquidado, dedutivel, saldo, retido, ue):
    c, _ = ano
    iva = _iva(c, trimestre=trimestre)
    assert (iva["iva_liquidado"], iva["iva_dedutivel"], iva["saldo"]) == (liquidado, dedutivel, saldo)
    assert iva["iva_retido_falta_fatura"] == retido
    assert iva["iva_estrangeiro_ue"] == ue
    assert iva["situacao"] == ("a_entregar" if saldo > 0 else "credito")


def test_iva_anual_ue_intracomunitario_e_passageiros(ano):
    c, _ = ano
    iva = _iva(c)
    assert (iva["iva_liquidado"], iva["iva_dedutivel"], iva["saldo"]) == (9200.0, 10961.8, -1761.8)
    assert iva["iva_retido_falta_fatura"] == 276.0
    assert iva["iva_estrangeiro_ue"] == 252.0
    assert iva["ue"]["base"] == 1200.0 and iva["ue"]["documentos"] == 2
    assert iva["ue"]["por_origem"] == {"gasoleo": 84.0, "oficina": 168.0, "outros_gastos": 0.0}
    assert iva["intracomunitario"] == {"documentos": 2, "base": 8000.0}
    assert iva["iva_nao_dedutivel_passageiros"] == 57.5
    assert iva["iva_nao_dedutivel_gasoleo"] == 34.5
    assert iva["prazo"] is None or not iva["prazo"].get("data_limite")  # ano completo: sem prazo
    # trimestres somam o ano, ao cêntimo
    tri = [_iva(c, trimestre=t) for t in (1, 2, 3, 4)]
    assert round(sum(t["iva_dedutivel"] for t in tri), 2) == iva["iva_dedutivel"]
    assert round(sum(t["iva_liquidado"] for t in tri), 2) == iva["iva_liquidado"]


@pytest.mark.parametrize("mes, liquidado, dedutivel, retido, ue", [
    (1, 2300.0, 2760.0, 92.0, 0.0),
    (3, 0.0, 184.0, 0.0, 84.0),
    (4, 4140.0, 2892.25, 0.0, 0.0),
])
def test_iva_mensal(ano, mes, liquidado, dedutivel, retido, ue):
    c, _ = ano
    _config(c, regime_iva="mensal")
    iva = _iva(c, mes=mes)
    assert (iva["iva_liquidado"], iva["iva_dedutivel"], iva["iva_retido_falta_fatura"]) == (liquidado, dedutivel, retido)
    assert iva["iva_estrangeiro_ue"] == ue
    assert iva["saldo"] == round(liquidado - dedutivel, 2)
    # meses somam o ano
    if mes == 1:
        meses = [_iva(c, mes=m) for m in range(1, 13)]
        assert round(sum(m["iva_dedutivel"] for m in meses), 2) == 10961.8
        assert round(sum(m["iva_liquidado"] for m in meses), 2) == 9200.0


def test_prazos_do_iva(ano):
    c, _ = ano
    assert _iva(c, trimestre=1)["prazo"]["data_limite"] == "2025-05-20"
    assert _iva(c, trimestre=4)["prazo"]["data_limite"] == "2026-02-20"
    assert _iva(c, mes=1)["prazo"]["data_limite"] == "2025-03-20"


def test_iva_de_caixa(ano):
    c, _ = ano
    _config(c, regime_iva_caixa=1)
    iva = _iva(c)
    assert iva["regime_caixa"] in (True, 1)
    assert (iva["iva_liquidado"], iva["iva_dedutivel"], iva["iva_retido_falta_fatura"]) == (6440.0, 10731.8, 207.0)
    assert iva["saldo"] == -4291.8
    t1, t2 = _iva(c, trimestre=1), _iva(c, trimestre=2)
    assert (t1["iva_liquidado"], t1["iva_dedutivel"]) == (2300.0, 3243.0)
    assert (t2["iva_liquidado"], t2["iva_dedutivel"]) == (4140.0, 3467.25)
    _config(c, regime_iva_caixa=0)
    assert _iva(c)["iva_dedutivel"] == 10961.8


# ================================================================ IRC, TA e pagamentos por conta
def test_irc_2025_com_prejuizo_e_tributacao_autonoma(ano):
    c, _ = ano
    irc = c.get("/api/impostos/irc", params={"ano": ANO}).json()
    assert irc["faturacao"] == 48000.0 and irc["gastos"] == 75060.0 and irc["iuc_pago"] == 600.0
    assert irc["lucro"] == -27060.0
    assert irc["irc_escalao_pme"] == 0 and irc["irc_escalao_normal"] == 0 and irc["derrama"] == 0
    ta = irc["tributacao_autonoma"]
    assert ta["base"] == 550.0 if "base" in ta else True
    v = next(x for x in ta["viaturas"] if x["matricula"] == LP)
    assert (v["taxa_base"], v["agravamento"], v["taxa"], v["valor"]) == (8.0, 10.0, 18.0, 99.0)
    assert ta["valor"] == 99.0 and irc["reserva_irc"] == 99.0  # TA devida mesmo sem lucro
    assert irc["pagamentos_por_conta"]["aplicavel"] is False
    assert "Sem coleta" in irc["pagamentos_por_conta"]["motivo"]

    _config(c, primeiros_dois_anos_atividade=1)  # dois primeiros anos: sem agravamento
    ta = c.get("/api/impostos/irc", params={"ano": ANO}).json()["tributacao_autonoma"]
    v = next(x for x in ta["viaturas"] if x["matricula"] == LP)
    assert (v["taxa"], v["agravamento"], v["valor"]) == (8.0, 0.0, 44.0)


@pytest.mark.parametrize("custo, taxa", [(30000, 8.0), (37499.99, 8.0), (37500, 25.0), (40000, 25.0),
                                         (45000, 25.0), (45000.01, 32.0), (50000, 32.0)])
def test_escaloes_ta_2025(ano, custo, taxa):
    c, _ = ano
    _config(c, primeiros_dois_anos_atividade=1)
    assert c.put(f"/api/viaturas/{LP}", json={"custo_aquisicao": custo}).status_code == 200
    ta = c.get("/api/impostos/irc", params={"ano": ANO}).json()["tributacao_autonoma"]
    v = next(x for x in ta["viaturas"] if x["matricula"] == LP)
    assert v["taxa"] == taxa and v["valor"] == round(550 * taxa / 100, 2)


def _ano_2024_com_lucro(c):
    _config(c, derrama=1.5)
    _criar(c, "faturacao", matricula=GERAL, data="2024-06-30", cliente="Cliente 2024", valor_sem_iva=120000,
           taxa_iva=23, estado_pagamento="Paga", data_recebimento="2024-07-30")
    _criar(c, "outros_gastos", matricula=GERAL, data="2024-06-30", categoria="Escritório", valor_sem_iva=20000,
           taxa_iva=23)


def test_irc_2024_escaloes_pme_normal_e_derrama(ano):
    c, _ = ano
    _ano_2024_com_lucro(c)
    irc = c.get("/api/impostos/irc", params={"ano": 2024}).json()
    assert irc["lucro"] == 100000.0
    assert (irc["irc_escalao_pme"], irc["irc_escalao_normal"], irc["derrama"]) == (7500.0, 9500.0, 1500.0)
    assert irc["reserva_irc"] == 18500.0
    assert irc["tributacao_autonoma"]["valor"] == 0  # LP sem despesas em 2024


@pytest.mark.parametrize("retencoes, total, prestacoes", [
    (0, 13600.0, [4533.33, 4533.33, 4533.34]),
    (1000, 12800.0, [4266.67, 4266.67, 4266.66]),
    (16850, 0.0, []),                       # coleta líquida 150 € < 200 €: dispensa
])
def test_pagamentos_por_conta_2025(ano, retencoes, total, prestacoes):
    c, _ = ano
    _ano_2024_com_lucro(c)
    _config(c, retencoes_fonte_anterior=retencoes)
    ppc = c.get("/api/impostos/irc", params={"ano": ANO}).json()["pagamentos_por_conta"]
    assert ppc["ano_base"] == 2024 and ppc["coleta_ano_anterior"] == 17000.0 and ppc["percentagem"] == 80.0
    assert ppc["total"] == total
    assert [p["valor"] for p in ppc["prestacoes"]] == prestacoes
    assert ppc["aplicavel"] is bool(prestacoes)
    if prestacoes:
        assert [p["data_limite"] for p in ppc["prestacoes"]] == ["2025-07-31", "2025-09-30", "2025-12-15"]
        assert round(sum(prestacoes), 2) == total
    else:
        assert ppc["motivo"]


# ================================================================ ISP
def _isp(c, trimestre):
    r = c.get("/api/relatorios/isp-trimestral", params={"ano": ANO, "trimestre": trimestre})
    assert r.status_code == 200, r.text
    m = r.json()
    return m, {v["matricula"]: v for v in m["viaturas"]}


def test_isp_t1_bloqueia_abastecimento_na_ue(ano):
    c, _ = ano
    m, v = _isp(c, 1)
    assert v[P1]["litros_elegiveis"] == 12000.0
    assert v[P2]["litros_elegiveis"] == 500.0 and v[P2]["litros_bloqueados"] == 400.0
    assert v[P2]["bloqueados"][0]["motivos"] == [isp.MOTIVO_UE]
    assert (m["totais"]["litros_elegiveis"], m["totais"]["valor_recuperar"]) == (12500.0, 1875.0)
    assert m["totais"]["litros_bloqueados"] == 400.0
    assert LP not in v  # ligeiros de passageiros nunca entram


def test_isp_t2_sem_km_e_aviso_cartao_frota(ano):
    c, _ = ano
    m, v = _isp(c, 2)
    assert v[P1]["litros_elegiveis"] == 12000.0 and v[P1]["litros_anteriores"] == 12000.0
    assert v[P2]["bloqueados"][0]["motivos"] == [isp.MOTIVO_KM] and v[P2]["litros_bloqueados"] == 300.0
    assert v[P3]["litros_elegiveis"] == 1000.0 and v[P3]["aviso_cartao_frota"] == isp.AVISO_CARTAO_FROTA
    assert any(P3 in a for a in m["avisos"])
    assert (m["totais"]["litros_elegiveis"], m["totais"]["valor_recuperar"]) == (13000.0, 1950.0)
    assert m["totais"]["litros_bloqueados"] == 300.0


def test_isp_t3_divide_no_teto_anual_e_nif_invalido(ano):
    c, _ = ano
    m, v = _isp(c, 3)
    p1 = v[P1]
    assert (p1["litros_elegiveis"], p1["litros_excedente_teto"], p1["teto_restante"]) == (11000.0, 1000.0, 0.0)
    assert p1["bloqueados"][0]["motivos"] == [isp.MOTIVO_TETO] and p1["bloqueados"][0]["litros_elegiveis"] == 11000.0
    assert v[P2]["bloqueados"][0]["motivos"] == [isp.MOTIVO_NIF]
    assert (m["totais"]["litros_elegiveis"], m["totais"]["valor_recuperar"]) == (12000.0, 1800.0)
    assert (m["totais"]["litros_bloqueados"], m["totais"]["litros_excedente_teto"]) == (1200.0, 1000.0)


def test_isp_t4_teto_esgotado_sem_fatura_e_adblue_excluido(ano):
    c, _ = ano
    m, v = _isp(c, 4)
    assert (v[P1]["litros_elegiveis"], v[P1]["litros_excedente_teto"], v[P1]["litros_anteriores"]) == (0.0, 3000.0, 35000.0)
    p2 = v[P2]
    assert p2["litros_total"] == 100.0  # o AdBlue não tem ISP
    assert p2["bloqueados"][0]["motivos"] == [isp.MOTIVO_DOCUMENTO, isp.MOTIVO_EFATURA]
    assert (m["totais"]["litros_elegiveis"], m["totais"]["valor_recuperar"], m["totais"]["litros_bloqueados"]) == (0.0, 0.0, 3100.0)


def test_isp_peso_inferior_a_35t_bloqueia(ano):
    c, _ = ano
    assert c.put(f"/api/viaturas/{P3}", json={"peso_bruto_kg": 26000}).status_code == 200
    _, v = _isp(c, 2)
    assert v[P3]["litros_elegiveis"] == 0.0 and v[P3]["bloqueados"][0]["motivos"][0] == isp.MOTIVO_PESO


def test_auditoria_isp_ignora_gasoleo_da_ue(ano):
    c, _ = ano
    itens = c.get("/api/registos/gasoleo", params={"ano": ANO}).json()
    itens = itens.get("itens", itens) if isinstance(itens, dict) else itens
    ue = next(i for i in itens if i.get("ambito_iva") == "ue_estrangeiro")
    sem_km = next(i for i in itens if i["matricula"] == P2 and i["data"].startswith("2025-05-10"))
    assert ue["isp_em_falta"] == [] and sem_km["isp_em_falta"] == ["Km"]


# ================================================================ dashboard, km e rentabilidade
def test_dashboard_kpis_consumo_e_custo_por_km(ano):
    c, _ = ano
    d = c.get("/api/dashboard", params={"ano": ANO}).json()
    k = d["kpis"]
    assert (k["faturacao_total"], k["gastos_total"], k["resultado"]) == (48000.0, 75060.0, -27060.0)
    assert (k["gasoleo"], k["oficina"], k["outros"]) == (42850.0, 2800.0, 29410.0)
    linhas = {ln["matricula"]: ln for ln in d["linhas"]}
    esperado = {P1: (12450, 216.87, 41000.0, 3.293), P3: (10000, 10.0, 2800.0, 0.28), LP: (2000, 5.0, 550.0, 0.275)}
    for m, (km, consumo, gastos, custo_km) in esperado.items():
        ln = linhas[m]
        assert (ln["km_percorridos"], ln["consumo_medio"], ln["total_gastos"], ln["custo_km"]) == \
            (km, consumo, gastos, custo_km), m
    # o dashboard também lança custos fixos: já estavam todos, nada é duplicado
    assert c.get("/api/dashboard", params={"ano": ANO}).json()["kpis"]["outros"] == 29410.0


def test_km_formatado_atualiza_odometro(ano):
    c, _ = ano
    v = {x["matricula"]: x for x in c.get("/api/viaturas").json()}
    assert v[P1]["km_atual"] == 1_712_450


def test_rentabilidade_e_tesouraria(ano):
    c, _ = ano
    r = c.get("/api/dashboard", params={"ano": ANO}).json()["rentabilidade"]
    assert (r["total_sem_iva"], r["faturas"], r["ticket_medio"]) == (48000.0, 7, 6857.14)
    assert r["clientes"][0]["nome"] == "Cliente B" and r["clientes"][0]["faturado"] == 20000.0
    rotas = {x["nome"]: x["faturado"] for x in r["rotas"]}
    assert rotas["Porto - Madrid"] == 5000.0 and rotas["Lisboa - Lyon"] == 3000.0 and rotas["Porto - Lisboa"] == 2000.0
    t = c.get("/api/faturacao/resumo", params={"ano": ANO}).json()
    assert (t["recebido"], t["n_recebidas"]) == (33000.0, 3)       # F7 só foi recebida em 2026
    assert (t["por_receber"], t["n_por_receber"]) == (9000.0, 2)   # a vencer
    assert (t["vencidas"], t["n_vencidas"]) == (4000.0, 1) and t["alerta"] is True


# ================================================================ Desfazer, mês fechado e backup
def test_desfazer_remove_registo_e_fica_na_auditoria(ano):
    c, _ = ano
    reg = _criar(c, "outros_gastos", matricula=GERAL, data="2025-12-01", categoria="Outros", valor_sem_iva=10,
                 taxa_iva=23)
    antes = _iva(c, trimestre=4)["iva_dedutivel"]
    assert c.delete(f"/api/registos/outros_gastos/{reg['id']}?desfazer=1").status_code == 200
    assert _iva(c, trimestre=4)["iva_dedutivel"] == round(antes - 2.3, 2) == 971.75
    acoes = [i["acao"] for i in c.get("/api/auditoria", params={"limite": 500}).json()["itens"]]
    assert "DESFAZER" in acoes


def test_mes_fechado_recusa_escrita_e_reabre(ano):
    c, ids = ano
    assert c.post("/api/periodos-fechados", json={"periodo": "2025-12"}).status_code in (200, 201)
    r = c.post("/api/registos/oficina", json={"matricula": P1, "data": "2025-12-20", "valor_sem_iva": 50})
    assert r.status_code == 403 and r.json()["periodo_fechado"] is True
    r = c.put(f"/api/registos/oficina/{ids['O5']}", json={"valor_sem_iva": 999})
    assert r.status_code == 403
    assert c.delete(f"/api/registos/oficina/{ids['O5']}").status_code == 403
    assert _iva(c, trimestre=4)["iva_retido_falta_fatura"] == 69.0  # nada mudou
    # novembro continua aberto
    assert c.post("/api/registos/oficina", json={"matricula": P1, "data": "2025-11-20", "valor_sem_iva": 50,
                                                 "data_pagamento": "2025-11-20"}).status_code == 201
    assert c.delete("/api/periodos-fechados/2025-12").status_code == 200
    assert c.put(f"/api/registos/oficina/{ids['O5']}", json={"estado_efatura": "Confirmada e-Fatura"}).status_code == 200
    assert _iva(c, trimestre=4)["iva_retido_falta_fatura"] == 0.0


def test_backup_cifrado_adulterado_chave_errada_e_restauro(ano, tmp_path):
    c, _ = ano
    antes = _iva(c)
    zip_local = backup_zip.criar_zip(tmp_path / "local")
    enc = cifra.cifrar_ficheiro(zip_local, tmp_path / "copia.zip.enc")
    assert cifra.esta_cifrado(enc)

    # um byte alterado: o HMAC falha e nada é tocado
    adulterado = tmp_path / "adulterado.zip.enc"
    dados = bytearray(enc.read_bytes())
    dados[len(dados) // 2] ^= 0xFF
    adulterado.write_bytes(bytes(dados))
    # chave errada
    outra = cifra.cifrar_ficheiro(zip_local, tmp_path / "outra.zip.enc", chave="chave-que-nao-e-esta")
    for f in (adulterado, outra):
        with open(f, "rb") as fh:
            r = c.post("/api/backups/restaurar-ficheiro", files={"ficheiro": (f.name, fh)})
        assert r.status_code == 400, r.text
    assert _iva(c) == antes

    # entretanto alguém apaga dados; o restauro repõe-nos e corre a migração
    con = db.ligar()
    try:
        con.execute("DELETE FROM oficina")
        con.commit()
    finally:
        con.close()
    assert _iva(c)["iva_dedutivel"] != antes["iva_dedutivel"]
    with open(enc, "rb") as fh:
        r = c.post("/api/backups/restaurar-ficheiro", files={"ficheiro": (enc.name, fh)})
    assert r.status_code == 200, r.text
    assert r.json()["migrado"] is True
    depois = _iva(c)
    for campo in ("iva_liquidado", "iva_dedutivel", "saldo", "iva_retido_falta_fatura", "iva_estrangeiro_ue"):
        assert depois[campo] == antes[campo], campo
