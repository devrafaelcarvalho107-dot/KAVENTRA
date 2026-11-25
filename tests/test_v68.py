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


# ---------------------------------------------------------------- conta-quilómetros (v6.8)
from app import database as db  # noqa: E402
from app import manutencao, odometro  # noqa: E402
from tests.test_v6 import ADMIN, criar, entrar, linhas, sistema  # noqa: E402,F401


def gasoleo(c, km, data="2026-11-20", matricula=M1, **extra):
    return c.post("/api/registos/gasoleo", json={"matricula": matricula, "data": data, "km": km,
                                                 "quantidade": 100, "valor_final": "150,00", **extra})


def km_viatura(m=M1):
    return linhas("SELECT km_atual, km_origem, km_atualizado_em FROM viaturas WHERE matricula = ?", m)[0]


def test_salto_absurdo_bloqueado_sem_forcar_e_aceite_com_forcar_km(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_701_000, "2026-11-10").status_code == 201
    r = gasoleo(cliente, 7_000_000)
    assert r.status_code == 400
    corpo = r.json()
    assert corpo["detail"] == ("Salto suspeito de quilometragem: de 1.701.000 km para 7.000.000 km (+5.299.000 km). "
                               "Confirma se digitaste um zero a mais.")
    assert corpo["km_suspeito"] is True and corpo["anterior"]["km"] == 1_701_000
    assert contar("gasoleo") == 1 and km_viatura()["km_atual"] == 1_701_000
    r = gasoleo(cliente, 7_000_000, forcar_km=True)
    assert r.status_code == 201, r.text
    assert linhas("SELECT km_confirmado FROM gasoleo WHERE km = 7000000")[0]["km_confirmado"] == 1
    assert km_viatura()["km_atual"] == 7_000_000  # confirmada à força: passa a contar


def test_salto_maior_que_25000_e_valor_acima_do_limite(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 100_000, "2026-11-01").status_code == 201
    assert gasoleo(cliente, 124_000, "2026-11-05").status_code == 201  # +24.000: normal (v6.9: limite 25.000)
    assert gasoleo(cliente, 150_000, "2026-11-06").status_code == 400  # +26.000 num só intervalo
    viatura(cliente, M2)
    r = gasoleo(cliente, 3_600_000, matricula=M2)  # primeira leitura, mas acima de 3.500.000
    assert r.status_code == 400 and "3.500.000" in r.json()["detail"]


def test_quilometragem_regressiva_bloqueada(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_701_000, "2026-11-10").status_code == 201
    r = gasoleo(cliente, 1_650_000)
    assert r.status_code == 400
    assert r.json()["detail"] == "Quilometragem (1.650.000 km) inferior ao último registo válido (1.701.000 km)."
    assert gasoleo(cliente, 1_650_000, forcar_km="true").status_code == 201
    assert km_viatura()["km_atual"] == 1_701_000  # o km atual é sempre a maior leitura válida
    # um registo com data anterior compara-se com as leituras até essa data, não com a mais recente
    assert gasoleo(cliente, 1_690_000, "2026-11-01").status_code == 201
    # a oficina segue a mesma regra
    r = cliente.post("/api/registos/oficina", json={"matricula": M1, "data": "2026-11-21", "km": 1_600_000,
                                                    "fornecedor": "Oficina X", "valor_final": "100"})
    assert r.status_code == 400 and "inferior" in r.json()["detail"]


def test_km_atual_acompanha_criar_editar_e_apagar(cliente):
    viatura(cliente, M1)
    a = gasoleo(cliente, 1_701_000, "2026-11-10").json()
    b = gasoleo(cliente, 1_705_000, "2026-11-20").json()
    assert km_viatura() == {"km_atual": 1_705_000, "km_origem": "Gasóleo", "km_atualizado_em": "2026-11-20"}
    # editar sem mexer nos km não volta a validar; corrigir com um zero a mais é bloqueado
    assert cliente.put(f"/api/registos/gasoleo/{b['id']}", json={"quantidade": 90}).status_code == 200
    assert cliente.put(f"/api/registos/gasoleo/{b['id']}", json={"km": 17_050_000}).status_code == 400
    assert cliente.put(f"/api/registos/gasoleo/{b['id']}", json={"km": 1_706_000}).status_code == 200
    assert km_viatura()["km_atual"] == 1_706_000
    assert cliente.delete(f"/api/registos/gasoleo/{b['id']}").status_code == 200
    assert km_viatura()["km_atual"] == 1_701_000
    assert cliente.delete(f"/api/registos/gasoleo/{a['id']}").status_code == 200
    assert km_viatura()["km_atual"] == 0 and km_viatura()["km_origem"] is None


def test_migracao_ignora_leituras_acima_do_limite(cliente):
    viatura(cliente, M1)
    con = db.ligar()
    try:
        for data, km in (("2026-09-01", 1_700_000), ("2026-09-12", 7_014_061), ("2026-10-01", 1_701_000)):
            con.execute("INSERT INTO gasoleo (matricula, data, km, quantidade, valor_sem_iva, taxa_iva, valor_iva, "
                        "valor_final) VALUES (?, ?, ?, 100, 100, 23, 23, 123)", (M1, data, km))
        con.execute("UPDATE viaturas SET km_atual = 0, km_origem = NULL")
        db.migrar(con)
        con.commit()
        assert manutencao.km_atual(con, M1) == 1_701_000
    finally:
        con.close()
    assert km_viatura()["km_atual"] == 1_701_000 and km_viatura()["km_origem"] == "Gasóleo"


def test_importacao_ignora_numeros_que_nao_sao_do_conta_quilometros(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    assert gasoleo(cliente, 1_701_000, "2026-02-20").status_code == 201
    csv = (
        "Cliente;Matrícula;Transação Firme;Posto;Produto;Quantidade;Valor;Valor Final;Iva;Id Transação;Condutor;Km\n"
        f"1;{M1};2026-03-01 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T1;Zé;1702500\n"   # normal
        f"1;{M1};2026-03-02 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T2;Zé;17025000\n"  # zero a mais
        f"1;{M1};2026-03-03 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T3;Zé;1760000\n"   # +57.500 (v6.11: aceite)
        f"1;{M2};2026-03-04 10:00;PRIO Y;Gasóleo;50,00;130,00;123,00;23,00;T4;Zé;4500000\n"    # > 3.500.000
        f"1;{M2};2026-03-05 10:00;PRIO Y;Gasóleo;50,00;130,00;123,00;23,00;T5;Zé;90000\n"      # 1.ª leitura, normal
    )
    prev = analisar(cliente, "cartao_frota", csv)
    lin = por_linha(prev)
    assert prev["km_ignorados"] == 2
    assert [bool(lin[n].get("aviso_km")) for n in (2, 3, 4, 5, 6)] == [False, True, False, True, False]
    assert lin[2]["km"] == 1_702_500 and lin[3]["km"] is None
    r = confirmar(cliente, "cartao_frota", csv, prev)
    assert r["importados"] == 5 and r["km_ignorados"] == 2
    kms = sorted((x["km"] or 0) for x in linhas("SELECT km FROM gasoleo"))
    assert kms == [0, 0, 90_000, 1_701_000, 1_702_500, 1_760_000]
    assert km_viatura(M1)["km_atual"] == 1_760_000 and km_viatura(M2)["km_atual"] == 90_000


def test_rota_patch_atualiza_km_com_validacao_e_auditoria(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_701_000, "2026-11-10").status_code == 201
    r = cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 1_702_300})
    assert r.status_code == 200, r.text
    assert r.json()["km_atual"] == 1_702_300 and r.json()["km_origem"] == "Manual"
    assert km_viatura()["km_atual"] == 1_702_300
    r = cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 17_023_000})
    assert r.status_code == 400 and "Salto suspeito" in r.json()["detail"]
    assert cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 1_600_000}).status_code == 400
    assert cliente.patch(f"/api/viaturas/{M1}/km", json={"km": "abc"}).status_code == 400
    assert cliente.patch("/api/viaturas/GERAL/km", json={"km": 10}).status_code == 400
    assert cliente.patch("/api/viaturas/99-ZZ-99/km", json={"km": 10}).status_code == 404
    # forçar uma leitura fora do normal (p. ex. conta-quilómetros substituído)
    r = cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 1_750_000, "forcar_km": True})
    assert r.status_code == 200 and r.json()["km_atual"] == 1_750_000
    # a leitura manual também é referência para o formulário (GET) e para os registos seguintes
    resumo = cliente.get(f"/api/viaturas/{M1}/km").json()
    assert resumo["km_atual"] == 1_750_000 and resumo["anterior"]["origem"] == "Manual"
    assert gasoleo(cliente, 1_749_000, "2026-12-25").status_code == 400  # inferior à leitura manual
    log = linhas("SELECT * FROM auditoria_log WHERE tabela = 'viaturas' AND acao = 'EDITAR' ORDER BY id")
    assert len(log) == 2 and log[0]["registo_id"] == M1 and "1702300" in log[0]["detalhes"]


def test_get_km_exclui_o_proprio_registo_em_edicao(cliente):
    viatura(cliente, M1)
    gasoleo(cliente, 1_701_000, "2026-11-10")
    b = gasoleo(cliente, 1_705_000, "2026-11-20").json()
    r = cliente.get(f"/api/viaturas/{M1}/km", params={"data": "2026-11-20", "tabela": "gasoleo", "id": b["id"]})
    assert r.status_code == 200 and r.json()["anterior"]["km"] == 1_701_000
    assert cliente.get(f"/api/viaturas/{M1}/km", params={"data": "2026-11-15"}).json()["anterior"]["km"] == 1_701_000
    assert cliente.get(f"/api/viaturas/{M1}/km").json()["anterior"]["km"] == 1_705_000


def test_motorista_atualiza_km_so_nas_viaturas_permitidas(sistema):
    criar(sistema, "Rui", "motorista", "5555", [M1])
    entrar(sistema, "5555")
    assert sistema.get(f"/api/viaturas/{M1}/km").status_code == 200
    assert sistema.patch(f"/api/viaturas/{M1}/km", json={"km": 250_000}).status_code == 200
    assert sistema.patch(f"/api/viaturas/{M2}/km", json={"km": 250_000}).status_code == 403
    assert sistema.get(f"/api/viaturas/{M2}/km").status_code == 403
    log = linhas("SELECT utilizador, perfil FROM auditoria_log WHERE tabela = 'viaturas' AND acao = 'EDITAR'")
    assert log == [{"utilizador": "Rui", "perfil": "motorista"}]
    # a contabilidade não altera km
    entrar(sistema, ADMIN)
    criar(sistema, "Conta", "contabilidade", "contab-1234")
    entrar(sistema, "contab-1234")
    assert sistema.patch(f"/api/viaturas/{M1}/km", json={"km": 260_000}).status_code == 403


def test_constantes_do_conta_quilometros():
    assert odometro.KM_MAXIMO == 3_500_000 and odometro.SALTO_MAXIMO == 25_000
    assert odometro.SALTO_MAXIMO_IMPORTACAO == 25_000
    assert odometro.formatar(1_701_000) == "1.701.000"


# ------------------------------------------- km percorridos e L/100 km com leituras erradas (v6.8)
def test_km_percorridos_ignora_zero_a_mais_matricula_trocada_e_recuos():
    from app import calculos
    abast = [
        {"id": 1, "data": "2026-09-01", "km": 1_696_599, "quantidade": 600},
        {"id": 2, "data": "2026-09-12", "km": 1_701_406, "quantidade": 340},
        {"id": 3, "data": "2026-09-12", "km": 7_014_061, "quantidade": 260},  # zero a mais
        {"id": 4, "data": "2026-10-15", "km": 1_280_955, "quantidade": 150},  # km de outro camião
        {"id": 5, "data": "2026-11-05", "km": 1_682_278, "quantidade": 150},  # recua
        {"id": 6, "data": "2026-11-23", "km": 1_720_000, "quantidade": 200},
        {"id": 7, "data": "2026-11-24", "km": None, "quantidade": 50},
    ]
    assert calculos.km_percorridos(abast) == 1_720_000 - 1_696_599
    assert calculos.consumo_medio(abast) == round((340 + 200) / 23_401 * 100, 2)
    # a primeira leitura também pode ser a errada
    abast2 = [{"data": "2026-09-01", "km": 1_710_600}] + [
        {"data": f"2026-09-{d:02d}", "km": 1_285_000 + d * 500, "quantidade": 100} for d in range(2, 8)]
    assert calculos.km_percorridos(abast2) == 2_500
    assert calculos.km_percorridos([{"km": 7_014_061}, {"km": 1_280_955}]) is None


def test_resultados_nao_mostram_milhoes_de_km(cliente):
    viatura(cliente, M1)
    for data, km, forcar in (("2026-09-01", 1_696_599, False), ("2026-09-12", 1_701_406, False),
                             ("2026-09-13", 7_014_061, True), ("2026-10-15", 1_280_955, True),
                             ("2026-11-23", 1_714_000, True)):
        assert gasoleo(cliente, km, data, forcar_km=forcar).status_code == 201
    dash = cliente.get("/api/dashboard", params={"ano": 2026}).json()
    linha = next(ln for ln in dash["linhas"] if ln["matricula"] == M1)
    assert linha["km_percorridos"] == 1_714_000 - 1_696_599
