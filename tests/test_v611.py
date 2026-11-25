"""Testes da v6.11: matrículas sem hífenes, km com separadores de milhares e km atual sempre sincronizado."""
import pytest

from app import database as db
from app.calculos import parse_km
from tests.test_v61 import analisar, confirmar, viatura
from tests.test_v68 import gasoleo, km_viatura, linhas

RZ = "12-RZ-06"


# ---------------------------------------------------------------- matrículas
@pytest.mark.parametrize("valor, esperado", [
    ("12rz06", RZ), ("12-RZ-06", RZ), ("12 RZ 06", RZ), (" 12.rz.06 ", RZ), ("12-rz 06", RZ),
    ("AA35PB", "AA-35-PB"), ("aa 00 01", "AA-00-01"), ("1234AB", "12-34-AB"),
    ("GERAL", "GERAL"), ("geral", "GERAL"),
    ("123456", "123456"), ("ABCDEF", "ABCDEF"),       # sem letras e algarismos misturados: não é matrícula PT
    ("1A2B3C", "1A2B3C"),                             # pares mistos
    ("AB-123-CD", "AB-123-CD"), ("L-123456", "L-123456"),
    ("", ""), (None, ""),
])
def test_normalizar_matricula(valor, esperado):
    assert db.normalizar_matricula(valor) == esperado


def test_registo_com_matricula_sem_hifenes_atualiza_a_viatura(cliente):
    viatura(cliente, RZ)
    r = gasoleo(cliente, 1_700_000, "2026-11-20", matricula="12rz06")
    assert r.status_code == 201, r.text
    assert r.json()["matricula"] == RZ
    r = gasoleo(cliente, 1_712_450, "2026-11-22", matricula="12 RZ 06")
    assert r.status_code == 201, r.text
    assert km_viatura(RZ) == {"km_atual": 1_712_450, "km_origem": "Gasóleo", "km_atualizado_em": "2026-11-22"}
    frota = {v["matricula"]: v for v in cliente.get("/api/viaturas").json()}
    assert frota[RZ]["km_atual"] == 1_712_450


def test_viatura_criada_sem_hifenes_fica_canonica(cliente):
    viatura(cliente, "12rz06")
    assert linhas("SELECT matricula FROM viaturas WHERE matricula LIKE '12%'") == [{"matricula": RZ}]


# ---------------------------------------------------------------- km com separadores
@pytest.mark.parametrize("valor, esperado", [
    (1712450, 1_712_450), (1712450.4, 1_712_450), ("1712450", 1_712_450),
    ("1.712.450", 1_712_450), ("1 712 450 km", 1_712_450), ("1 712 450", 1_712_450),
    ("1,712,450", 1_712_450), ("150.000", 150_000), ("150.000 kms", 150_000), ("90000 Km", 90_000),
    ("1 712 450 quilómetros", 1_712_450), ("", None), ("  ", None), (None, None),
])
def test_parse_km(valor, esperado):
    assert parse_km(valor) == esperado


def test_parse_km_rejeita_texto():
    with pytest.raises(ValueError):
        parse_km("muitos")


def test_km_formatado_no_registo_atualiza_km_atual(cliente):
    viatura(cliente, RZ)
    assert gasoleo(cliente, "1.700.000", "2026-11-20", matricula=RZ).status_code == 201
    r = gasoleo(cliente, "1 712 450 km", "2026-11-22", matricula=RZ)
    assert r.status_code == 201, r.text
    assert r.json()["km"] == 1_712_450
    assert km_viatura(RZ)["km_atual"] == 1_712_450


def test_km_no_fornecedor_ou_documento(cliente):
    viatura(cliente, RZ)
    assert gasoleo(cliente, 1_700_000, "2026-11-20", matricula=RZ).status_code == 201
    r = gasoleo(cliente, None, "2026-11-21", matricula=RZ, fornecedor="Prio Km: 1.705.000")
    assert r.status_code == 201, r.text
    assert km_viatura(RZ)["km_atual"] == 1_705_000
    r = gasoleo(cliente, None, "2026-11-22", matricula=RZ, documento_ref="FT 1 Quilómetros: 1712450")
    assert r.status_code == 201, r.text
    assert km_viatura(RZ)["km_atual"] == 1_712_450


def test_km_da_descricao_com_salto_grande_ja_nao_e_descartado(cliente):
    viatura(cliente, RZ)
    assert gasoleo(cliente, 1_682_278, "2026-11-10", matricula=RZ).status_code == 201
    r = cliente.post("/api/registos/oficina", json={
        "matricula": RZ, "data": "2026-11-23", "fornecedor": "Oficina X", "descricao": "Pneus — Km: 1.730.000",
        "valor_final": "100"})
    assert r.status_code == 201, r.text
    assert km_viatura(RZ) == {"km_atual": 1_730_000, "km_origem": "Oficina", "km_atualizado_em": "2026-11-23"}


# ---------------------------------------------------------------- arranque (migrar)
def test_arranque_corrige_matricula_sem_hifenes_e_recalcula_km(cliente):
    con = db.ligar()
    try:
        con.execute("INSERT INTO viaturas (matricula, ativa, km_atual) VALUES ('12RZ06', 1, 1700000)")
        con.execute("INSERT INTO gasoleo (matricula, data, km, quantidade, valor_sem_iva, taxa_iva, valor_iva, "
                    "valor_final) VALUES ('12RZ06', '2026-11-20', 1712450, 100, 100, 23, 23, 123)")
        con.commit()
        db.migrar(con)
        con.commit()
    finally:
        con.close()
    assert linhas("SELECT matricula FROM gasoleo") == [{"matricula": RZ}]
    assert linhas("SELECT matricula FROM viaturas WHERE matricula LIKE '12%'") == [{"matricula": RZ}]
    assert km_viatura(RZ)["km_atual"] == 1_712_450


def test_arranque_junta_variante_a_viatura_canonica_sem_apagar(cliente):
    viatura(cliente, RZ)
    con = db.ligar()
    try:
        con.execute("INSERT INTO viaturas (matricula, ativa) VALUES ('12 RZ 06', 1)")
        con.execute("INSERT INTO gasoleo (matricula, data, km, quantidade, valor_sem_iva, taxa_iva, valor_iva, "
                    "valor_final) VALUES ('12 RZ 06', '2026-11-20', 1712450, 100, 100, 23, 23, 123)")
        con.commit()
        db.migrar(con)
        con.commit()
    finally:
        con.close()
    assert linhas("SELECT matricula FROM gasoleo") == [{"matricula": RZ}]
    assert linhas("SELECT ativa FROM viaturas WHERE matricula = '12 RZ 06'") == [{"ativa": 0}]
    assert km_viatura(RZ)["km_atual"] == 1_712_450


def test_arranque_recalcula_km_desatualizado(cliente):
    viatura(cliente, RZ)
    assert gasoleo(cliente, 1_712_450, "2026-11-20", matricula=RZ).status_code == 201
    con = db.ligar()
    try:
        con.execute("UPDATE viaturas SET km_atual = 1700000, km_origem = NULL WHERE matricula = ?", (RZ,))
        con.commit()
        db.migrar(con)
        con.commit()
    finally:
        con.close()
    assert km_viatura(RZ)["km_atual"] == 1_712_450


# ---------------------------------------------------------------- importações
def test_csv_de_gasoleo_com_matricula_e_km_formatados(cliente):
    viatura(cliente, RZ)
    csv = ("Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado\n"
           "12rz06;2026-11-20;Gasóleo;1.700.000;100;150;184,5;23;;\n"
           "12 RZ 06;2026-11-22;Gasóleo;1 712 450 km;100;150;184,5;23;;\n")
    r = cliente.post("/api/importar/gasoleo-csv", files={"ficheiro": ("g.csv", csv.encode("utf-8"), "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["importados"] == 2 and r.json()["viaturas_criadas"] == []
    assert km_viatura(RZ)["km_atual"] == 1_712_450


def test_extrato_aceita_salto_grande_e_so_ignora_numeros_corruptos(cliente):
    viatura(cliente, RZ)
    assert gasoleo(cliente, 1_682_278, "2026-02-20", matricula=RZ).status_code == 201
    csv = (
        "Cliente;Matrícula;Transação Firme;Posto;Produto;Quantidade;Valor;Valor Final;Iva;Id Transação;Condutor;Km\n"
        "1;12RZ06;2026-03-01 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T1;Zé;1.712.450\n"   # +30.172
        "1;12 rz 06;2026-03-02 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T2;Zé;17124500\n"  # corrupto
    )
    prev = analisar(cliente, "cartao_frota", csv)
    assert prev["km_ignorados"] == 1
    r = confirmar(cliente, "cartao_frota", csv, prev)
    assert r["importados"] == 2, r
    assert km_viatura(RZ)["km_atual"] == 1_712_450
    assert sorted(x["matricula"] for x in linhas("SELECT matricula FROM gasoleo")) == [RZ] * 3
