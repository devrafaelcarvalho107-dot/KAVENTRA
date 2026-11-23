"""Testes da v6.8: a e-Fatura não volta a criar faturas já lançadas (cartão de frota, Via Verde, à mão)."""
import json

from tests.test_v61 import CARTAO, M1, M2, analisar, confirmar, contar, viatura

CABECALHO = "Nº Fatura / ATCUD;Emitente;Tipo;Data Emissão;Base Tributável;IVA;Total;Setor;Situação\n"


def efatura(*linhas):
    return CABECALHO + "".join(
        f"{doc} / AT;500100100 - {forn};Fatura;{data};{total / 1.23:.2f};{total - total / 1.23:.2f};{total:.2f};X;Registado\n"
        for doc, forn, data, total in linhas)


def por_linha(prev):
    return {i["linha"]: i for i in prev["previsao"]}


def test_efatura_ignora_gasoleo_ja_importado_do_cartao(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    prev = analisar(cliente, "cartao_frota", CARTAO)
    assert confirmar(cliente, "cartao_frota", CARTAO, prev)["importados"] == 2
    # as mesmas duas compras, agora vindas da e-Fatura (sem matrícula): 246,00 a 01-03 e 123,00 a 02-03
    ef = efatura(("FT 1", "Prio X", "2026-03-01", 246.0), ("FT 2", "Prio Y", "2026-03-02", 123.0),
                 ("FT 3", "Prio Z", "2026-03-03", 80.0))
    p = analisar(cliente, "efatura", ef)
    linhas = por_linha(p)
    assert linhas[2]["estado"] == "duplicado" and linhas[3]["estado"] == "duplicado"
    assert linhas[4]["estado"] == "pendente_matricula"  # essa sim é nova
    assert p["duplicados"] == 2 and p["pendentes"] == 1
    r = confirmar(cliente, "efatura", ef, p, atribuicoes=json.dumps({"4": {"matricula": M1}}))
    assert r["importados"] == 1 and r["duplicados"] == 2
    assert contar("gasoleo") == 3


def test_efatura_ignora_despesa_lancada_a_mao_ou_noutro_destino(cliente):
    r = cliente.post("/api/registos/outros_gastos", json={
        "matricula": "GERAL", "data": "2026-03-08", "categoria": "Outros", "descricao": "Restaurante",
        "valor_sem_iva": 20.0, "taxa_iva": 23.0, "estado_efatura": "Pedir 2ª Via"})
    assert r.status_code == 201, r.text
    ef = efatura(("FT D/4", "Restaurante Sol", "2026-03-08", 24.6))
    p = analisar(cliente, "efatura", ef)
    assert por_linha(p)[2]["estado"] == "duplicado"
    assert confirmar(cliente, "efatura", ef, p)["importados"] == 0
    assert contar("outros_gastos") == 1


def test_efatura_so_considera_repetidas_as_que_ja_existem(cliente):
    viatura(cliente, M1)
    # três faturas iguais no mesmo dia (documentos diferentes); só uma está registada
    ef = efatura(("FT 1", "Restaurante A", "2026-03-08", 24.6), ("FT 2", "Restaurante A", "2026-03-08", 24.6),
                 ("FT 3", "Restaurante A", "2026-03-08", 24.6))
    cliente.post("/api/registos/outros_gastos", json={
        "matricula": "GERAL", "data": "2026-03-08", "categoria": "Outros", "descricao": "Restaurante",
        "valor_sem_iva": 20.0, "taxa_iva": 23.0, "estado_efatura": "Pedir 2ª Via"})
    p = analisar(cliente, "efatura", ef)
    assert [por_linha(p)[n]["estado"] for n in (2, 3, 4)] == ["duplicado", "novo", "novo"]
    assert confirmar(cliente, "efatura", ef, p)["importados"] == 2
    # reenviar o mesmo ficheiro: as três já existem, nenhuma é criada de novo
    p2 = analisar(cliente, "efatura", ef)
    assert p2["duplicados"] == 3 and p2["importados"] == 0
    assert confirmar(cliente, "efatura", ef, p2)["importados"] == 0
    assert contar("outros_gastos") == 3


def test_efatura_data_ou_valor_diferentes_nao_sao_duplicadas(cliente):
    viatura(cliente, M1)
    prev = analisar(cliente, "cartao_frota", CARTAO)
    viatura(cliente, M2)
    confirmar(cliente, "cartao_frota", CARTAO, analisar(cliente, "cartao_frota", CARTAO))
    ef = efatura(("FT 1", "Prio X", "2026-03-04", 246.0), ("FT 2", "Prio X", "2026-03-01", 246.5))
    p = analisar(cliente, "efatura", ef)
    assert {por_linha(p)[2]["estado"], por_linha(p)[3]["estado"]} == {"pendente_matricula"}
