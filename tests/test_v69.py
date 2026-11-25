"""Testes da v6.9: km atual automático (registo, importação, descrição, recálculo) e resumo da Faturação filtrado."""
import pytest

from app import odometro
from tests.test_v61 import M1, M2, analisar, confirmar, contar, viatura
from tests.test_v68 import gasoleo, km_viatura


def oficina(c, data="2026-11-21", km=None, descricao="Revisão", **extra):
    corpo = {"matricula": M1, "data": data, "fornecedor": "Oficina X", "descricao": descricao,
             "valor_final": "100", **extra}
    if km is not None:
        corpo["km"] = km
    return c.post("/api/registos/oficina", json=corpo)


# ---------------------------------------------------------------- km escritos no texto
@pytest.mark.parametrize("texto, km", [
    ("Km: 1.704.500", 1_704_500),
    ("Odómetro 1704500", 1_704_500),
    ("Revisão geral 1704500 kms", 1_704_500),
    ("KM 1 704 500", 1_704_500),
    ("conta-quilómetros=812.300", 812_300),
    ("Portagem 12 km", None),            # distância, não conta-quilómetros
    ("Total 1.704,50 km", None),          # valor em euros
    ("Km 9.999.999", None),               # acima do limite de 3.500.000
    ("", None),
    (None, None),
])
def test_km_do_texto(texto, km):
    assert odometro.km_do_texto(texto) == km


# ---------------------------------------------------------------- registo manual
def test_registo_manual_atualiza_km_atual_na_mesma_transacao(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_700_000, "2026-11-10").status_code == 201
    assert km_viatura()["km_atual"] == 1_700_000
    assert cliente.get(f"/api/viaturas/{M1}/km").json()["km_atual"] == 1_700_000


def test_oficina_sem_km_le_os_km_da_descricao(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_700_000, "2026-11-10").status_code == 201
    r = oficina(cliente, descricao="Troca de óleo — Km: 1.704.500")
    assert r.status_code == 201, r.text
    assert km_viatura() == {"km_atual": 1_704_500, "km_origem": "Oficina", "km_atualizado_em": "2026-11-21"}


def test_km_da_descricao_so_conta_se_for_superior(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_700_000, "2026-11-10").status_code == 201
    # inferior ao atual: o registo grava-se, mas sem km e sem mexer no odómetro
    r = oficina(cliente, descricao="Odómetro 1690000")
    assert r.status_code == 201, r.text
    assert r.json().get("km") in (None, 0)
    assert km_viatura()["km_atual"] == 1_700_000
    # v6.11: um salto grande (+50.000) já não é descartado; só números corruptos (> 3.500.000)
    assert oficina(cliente, descricao="Odómetro 1750000").status_code == 201
    assert km_viatura()["km_atual"] == 1_750_000


def test_km_explicito_tem_prioridade_sobre_a_descricao(cliente):
    viatura(cliente, M1)
    assert oficina(cliente, km=1_700_500, descricao="Km: 1.704.500").status_code == 201
    assert km_viatura()["km_atual"] == 1_700_500


# ---------------------------------------------------------------- salto de 25.000 km
def test_salto_ate_25000_aceite_acima_bloqueado_e_forcavel(cliente):
    viatura(cliente, M1)
    assert gasoleo(cliente, 1_000_000, "2026-11-01").status_code == 201
    assert gasoleo(cliente, 1_024_000, "2026-11-02").status_code == 201  # +24.000
    r = gasoleo(cliente, 1_050_000, "2026-11-03")                         # +26.000
    assert r.status_code == 400 and r.json()["km_suspeito"] is True
    assert km_viatura()["km_atual"] == 1_024_000
    assert gasoleo(cliente, 1_050_000, "2026-11-03", forcar_km=True).status_code == 201
    assert km_viatura()["km_atual"] == 1_050_000
    r = gasoleo(cliente, 3_600_000, "2026-11-04")  # salto e acima do limite: bloqueado na mesma
    assert r.status_code == 400 and r.json()["km_suspeito"] is True


# ---------------------------------------------------------------- recálculo ao editar e apagar
def test_recalculo_apos_editar_e_apagar(cliente):
    viatura(cliente, M1)
    a = gasoleo(cliente, 1_700_000, "2026-11-10").json()
    b = gasoleo(cliente, 1_710_000, "2026-11-20").json()
    assert km_viatura()["km_atual"] == 1_710_000
    # corrigir o último para baixo faz descer o km atual
    r = cliente.put(f"/api/registos/gasoleo/{b['id']}", json={"km": 1_705_000})
    assert r.status_code == 200, r.text
    assert km_viatura()["km_atual"] == 1_705_000
    # apagar o mais alto devolve o km atual à leitura seguinte
    assert cliente.delete(f"/api/registos/gasoleo/{b['id']}").status_code in (200, 204)
    assert km_viatura() == {"km_atual": 1_700_000, "km_origem": "Gasóleo", "km_atualizado_em": "2026-11-10"}
    assert cliente.delete(f"/api/registos/gasoleo/{a['id']}").status_code in (200, 204)
    assert km_viatura()["km_atual"] == 0


# ---------------------------------------------------------------- importações
CARTAO_SEM_KM = (
    "Cliente;Matrícula;Transação Firme;Posto;Produto;Quantidade;Valor;Valor Final;Iva;Id Transação;Condutor;Km\n"
    f"1;{M1};2026-03-01 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T1;Zé;150000\n"
    f"1;{M1};2026-03-05 10:00;PRIO X Km: 151.200;Gasóleo;80,00;200,00;196,80;36,80;T2;Zé;\n"
    f"1;{M2};2026-03-02 11:00;PRIO Y;Gasóleo;50,00;130,00;123,00;23,00;T3;Zé;90000\n"
)


def test_importacao_atualiza_odometro_e_resume(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    prev = analisar(cliente, "cartao_frota", CARTAO_SEM_KM)
    r = confirmar(cliente, "cartao_frota", CARTAO_SEM_KM, prev)
    assert r["importados"] == 3, r
    assert km_viatura(M1)["km_atual"] == 151_200   # vindo do texto do posto
    assert km_viatura(M2)["km_atual"] == 90_000
    msgs = {o["matricula"]: o["mensagem"] for o in r["odometros_atualizados"]}
    assert msgs[M1] == f"{M1}: odómetro atualizado automaticamente para 151.200 km"
    assert msgs[M2] == f"{M2}: odómetro atualizado automaticamente para 90.000 km"
    assert "2 odómetro(s) atualizado(s)" in r["mensagem"]
    # reimportar não duplica nem anuncia subidas que não aconteceram
    r2 = confirmar(cliente, "cartao_frota", CARTAO_SEM_KM, analisar(cliente, "cartao_frota", CARTAO_SEM_KM))
    assert r2["importados"] == 0 and r2["odometros_atualizados"] == []
    assert contar("gasoleo") == 3


def test_importacao_descarta_km_do_texto_inferior(cliente):
    viatura(cliente, M1)
    texto = CARTAO_SEM_KM.replace("Km: 151.200", "Km: 120.000")
    r = confirmar(cliente, "cartao_frota", texto, analisar(cliente, "cartao_frota", texto))
    assert r["importados"] == 2  # M2 não existe na frota
    assert km_viatura(M1)["km_atual"] == 150_000


# ---------------------------------------------------------------- resumo da Faturação
def fatura(c, matricula, valor, estado="Pendente"):
    r = c.post("/api/registos/faturacao", json={
        "matricula": matricula, "data": "2026-11-05", "cliente": "Cliente", "valor_sem_iva": valor,
        "taxa_iva": 23.0, "estado_pagamento": estado})
    assert r.status_code == 201, r.text


def test_resumo_faturacao_respeita_a_matricula(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    fatura(cliente, M1, 100.0)
    fatura(cliente, M2, 300.0)
    todos = cliente.get("/api/faturacao/resumo", params={"ano": 2026, "mes": 11}).json()
    so_m1 = cliente.get("/api/faturacao/resumo", params={"ano": 2026, "mes": 11, "matricula": M1}).json()
    assert todos != so_m1
    assert so_m1 == cliente.get("/api/faturacao/resumo",
                                params={"ano": 2026, "mes": 11, "matricula": M1.lower()}).json()
    assert so_m1["por_receber"] + so_m1["vencidas"] == 100.0
    assert todos["por_receber"] + todos["vencidas"] == 400.0
    # «por receber» é o saldo de hoje (todas as datas); o «recebido» é que depende do período
    assert cliente.get("/api/faturacao/resumo", params={"ano": 2026, "mes": 10}).json()["recebido"] == 0
