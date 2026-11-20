import pytest

from app.calculos import (
    completar_valores,
    consumo_medio,
    iva_a_partir_final,
    iva_a_partir_sem_iva,
    margem,
    parse_data,
    parse_numero,
    resumo_matricula,
)


def test_iva_a_partir_sem_iva_23():
    r = iva_a_partir_sem_iva(100, 23)
    assert r == {"valor_sem_iva": 100.0, "taxa_iva": 23.0, "valor_iva": 23.0, "valor_final": 123.0}


def test_iva_arredonda_meio_para_cima():
    r = iva_a_partir_sem_iva(100.50, 23)  # 23,115 -> 23,12
    assert r["valor_iva"] == 23.12 and r["valor_final"] == 123.62


def test_iva_inverso():
    r = iva_a_partir_final(123, 23)
    assert r["valor_sem_iva"] == 100.0 and r["valor_iva"] == 23.0


def test_iva_inverso_soma_bate_certo():
    r = iva_a_partir_final(100.50, 23)
    assert r["valor_sem_iva"] == 81.71
    assert round(r["valor_sem_iva"] + r["valor_iva"], 2) == 100.50


def test_iva_zero_e_manual():
    assert iva_a_partir_sem_iva(50, 0)["valor_final"] == 50.0
    assert iva_a_partir_sem_iva(100, 6)["valor_final"] == 106.0
    assert iva_a_partir_final(113, 13)["valor_sem_iva"] == 100.0


def test_iva_taxa_negativa_rejeitada():
    with pytest.raises(ValueError):
        iva_a_partir_sem_iva(10, -1)


def test_completar_valores_sem_iva_manda():
    r = completar_valores({"valor_sem_iva": 10, "valor_final": 999, "taxa_iva": 23})
    assert r["valor_final"] == 12.3


def test_completar_valores_so_final():
    assert completar_valores({"valor_final": "24,60", "taxa_iva": None})["valor_sem_iva"] == 20.0


def test_completar_valores_sem_valor():
    with pytest.raises(ValueError):
        completar_valores({"taxa_iva": 23})


def test_margem_e_resumo():
    assert margem(0, 10) is None
    r = resumo_matricula(1000, 300, 100, 50)
    assert r["total_gastos"] == 450 and r["resultado"] == 550 and r["margem"] == 55.0
    assert resumo_matricula(100, 150, 0, 0)["margem"] == -50.0


def test_consumo_medio():
    abast = [
        {"km": 100_000, "quantidade": 300, "produto": "Gasóleo"},
        {"km": 101_000, "quantidade": 320, "produto": "Gasóleo"},
        {"km": 102_000, "quantidade": 300, "produto": "Gasóleo"},
        {"km": None, "quantidade": 50, "produto": "Gasóleo"},
        {"km": 101_500, "quantidade": 40, "produto": "AdBlue"},
    ]
    assert consumo_medio(abast) == 31.0  # (320 + 300) / 2000 * 100
    assert consumo_medio(abast[:1]) is None


@pytest.mark.parametrize("entrada,esperado", [
    ("12,5", 12.5), ("1.234,56", 1234.56), ("1 234,56 €", 1234.56), (7, 7.0), ("", None), (None, None),
])
def test_parse_numero(entrada, esperado):
    assert parse_numero(entrada) == esperado


@pytest.mark.parametrize("entrada", ["2026-03-05", "05/03/2026", "05-03-2026", "05.03.2026", "05/03/26"])
def test_parse_data(entrada):
    assert parse_data(entrada) == "2026-03-05"


def test_parse_data_invalida():
    with pytest.raises(ValueError):
        parse_data("31/02/2026")
