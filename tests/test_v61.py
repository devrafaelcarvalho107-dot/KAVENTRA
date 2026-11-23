"""Testes da v6.1: extração seletiva de colunas, e-Fatura, confirmar todos os pagamentos e zerar o sistema."""
import json

import pytest

from app import auth
from app import database as db

M1, M2 = "12-AB-34", "56-CD-78"
SENHA_ZERAR = "senha-de-teste-zerar"


def viatura(c, m):
    assert c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": "Pesado de Mercadorias"}).status_code == 201


def contar(tabela):
    con = db.ligar()
    try:
        return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        con.close()


def analisar(c, tipo, texto, nome="f.csv", **extra):
    return c.post("/api/importar/extrato/analisar", data={"tipo": tipo, **extra},
                  files={"ficheiro": (nome, texto.encode("utf-8"), "text/csv")}).json()


def confirmar(c, tipo, texto, prev, nome="f.csv", **extra):
    return c.post("/api/importar/extrato/confirmar",
                  data={"tipo": tipo, "mapeamento": json.dumps(prev["mapeamento"]), **extra},
                  files={"ficheiro": (nome, texto.encode("utf-8"), "text/csv")}).json()


def usadas(prev):
    return {c: prev["colunas"][i] for c, i in prev["mapeamento"].items()}


# ---------------------------------------------------------------- extração seletiva
VIA_VERDE = (
    "IAI;OBU;License Plate;Entry Date;Exit Date;Entry Point;Exit Point;Value;Liquid Value;Is Payed;Invoice;Contract Number\n"
    f"1;9;{M1};2026-03-01;2026-03-01;Porto;Lisboa;4,30;3,50;1;FT 1;77\n"
    f"1;9;{M1};2026-03-02;2026-03-02;Lisboa;Porto;8,61;7,00;1;FT 2;77\n"
)


def test_via_verde_so_le_as_colunas_necessarias(cliente):
    viatura(cliente, M1)
    prev = analisar(cliente, "via_verde", VIA_VERDE)
    u = usadas(prev)
    assert u["matricula"] == "License Plate" and u["data"] == "Exit Date" and u["valor_final"] == "Liquid Value"
    assert "Value" not in u.values() and "OBU" not in u.values() and "Contract Number" not in u.values()
    assert prev["importados"] == 2
    r = confirmar(cliente, "via_verde", VIA_VERDE, prev)
    assert r["importados"] == 2
    itens = cliente.get("/api/registos/outros_gastos").json()["itens"]
    assert sorted(i["valor_final"] for i in itens) == [3.5, 7.0]
    assert {i["categoria"] for i in itens} == {db.CATEGORIA_PORTAGENS}
    assert confirmar(cliente, "via_verde", VIA_VERDE, prev)["duplicados"] == 2  # reimportar não duplica


def test_via_verde_colunas_trocadas_dao_o_mesmo_resultado(cliente):
    viatura(cliente, M1)
    campos = [l.split(";") for l in VIA_VERDE.strip().split("\n")]
    ordem = list(reversed(range(len(campos[0]))))
    trocado = "\n".join(";".join(l[i] for i in ordem) for l in campos) + "\n"
    prev = analisar(cliente, "via_verde", trocado)
    assert usadas(prev)["valor_final"] == "Liquid Value" and prev["importados"] == 2


CARTAO = (
    "Cliente;Matrícula;Transação Firme;Posto;Produto;Quantidade;Valor;Valor Final;Iva;Id Transação;Condutor;Km\n"
    f"1;{M1};2026-03-01 10:00;PRIO X;Gasóleo;100,00;250,00;246,00;46,00;T1;Zé;150000\n"
    f"1;{M2};2026-03-02 11:00;PRIO Y;Gasóleo;50,00;130,00;123,00;23,00;T2;Zé;90000\n"
)


def test_cartao_prio_extrai_so_o_necessario(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    prev = analisar(cliente, "cartao_frota", CARTAO)
    u = usadas(prev)
    assert u["matricula"] == "Matrícula" and u["data"] == "Transação Firme" and u["valor_final"] == "Valor Final"
    assert "Condutor" not in u.values() and "Cliente" not in u.values()
    assert u["descricao"] == "Posto"  # v6.7: o posto já não se perde
    r = confirmar(cliente, "cartao_frota", CARTAO, prev)
    assert r["importados"] == 2
    itens = {i["matricula"]: i for i in cliente.get("/api/registos/gasoleo").json()["itens"]}
    assert itens[M1]["valor_final"] == 246.0 and itens[M1]["valor_sem_iva"] == 200.0  # IVA vem como valor em euros
    assert itens[M1]["quantidade"] == 100 and itens[M1]["km"] == 150000 and itens[M1]["fornecedor"] == "PRIO X"


# ---------------------------------------------------------------- e-Fatura
EFATURA = (
    "Nº Fatura / ATCUD;Emitente;Tipo;Data Emissão;Base Tributável;IVA;Total;Setor;Situação\n"
    "FT A/1 / ABC-1;500100100 - HIQ Posto Norte;Fatura;2026-03-05;200,00;46,00;246,00;Comb;Registado\n"
    "FT B/2 / ABC-2;500100200 - Brisa Autoestradas;Fatura;2026-03-06;10,00;2,30;12,30;Port;Registado\n"
    "NC C/3 / ABC-3;500100300 - Papelaria Central;Nota de Crédito;2026-03-07;10,00;2,30;12,30;Out;Registado\n"
    "FT D/4 / ABC-4;500100400 - Restaurante Sol;Fatura;2026-03-08;20,00;4,60;24,60;Rest;Registado\n"
    "FT E/5 / ABC-5;500100500 - Galp Energia Posto 9;Fatura;2026-03-09;100,00;23,00;123,00;Comb;Registado\n"
)


def test_efatura_classifica_combustivel_e_pede_matricula(cliente):
    viatura(cliente, M1)
    prev = analisar(cliente, "efatura", EFATURA)
    u = usadas(prev)
    assert u["fornecedor"] == "Emitente" and u["valor_final"] == "Total" and "Setor" not in u.values()
    por_linha = {i["linha"]: i for i in prev["previsao"]}
    assert por_linha[2]["destino"] == "gasoleo" and por_linha[2]["estado"] == "pendente_matricula"  # HIQ
    assert por_linha[3]["estado"] == "sobreposto"                                                   # Brisa
    assert por_linha[4]["estado"] == "ignorado"                                                     # nota de crédito
    assert por_linha[5]["destino"] == "outros_gastos" and por_linha[5]["estado"] == "novo"          # restaurante
    assert por_linha[6]["destino"] == "gasoleo"                                                     # Galp
    assert prev["pendentes"] == 2 and prev["importados"] == 1 and prev["matriculas"] == [M1]

    # sem atribuir matrícula, o gasóleo nunca é gravado (nem em GERAL)
    r = confirmar(cliente, "efatura", EFATURA, prev)
    assert r["importados"] == 1 and contar("gasoleo") == 0 and contar("outros_gastos") == 1
    geral = cliente.get("/api/registos/outros_gastos").json()["itens"][0]
    assert geral["matricula"] == db.MATRICULA_GERAL and geral["valor_final"] == 24.6


def test_efatura_atribuir_matricula_grava_gasoleo_com_zero_litros(cliente):
    viatura(cliente, M1)
    prev = analisar(cliente, "efatura", EFATURA)
    atrib = {"2": {"matricula": M1}, "6": {"matricula": M1}, "3": {"incluir": True}}
    r = confirmar(cliente, "efatura", EFATURA, prev, atribuicoes=json.dumps(atrib))
    assert r["importados_gasoleo"] == 2 and r["pendentes"] == 0
    itens = cliente.get("/api/registos/gasoleo").json()["itens"]
    assert {i["matricula"] for i in itens} == {M1} and {i["quantidade"] for i in itens} == {0}
    assert sorted(i["valor_final"] for i in itens) == [123.0, 246.0]
    # portagem marcada «Incluir» entra em Outros Gastos / Portagens
    portagem = [i for i in cliente.get("/api/registos/outros_gastos").json()["itens"] if i["valor_final"] == 12.3]
    assert portagem and portagem[0]["categoria"] == db.CATEGORIA_PORTAGENS
    # reimportar não duplica
    r2 = confirmar(cliente, "efatura", EFATURA, prev, atribuicoes=json.dumps(atrib))
    assert r2["importados"] == 0 and r2["duplicados"] >= 3


def test_efatura_matricula_fora_da_frota_e_recusada(cliente):
    viatura(cliente, M1)
    prev = analisar(cliente, "efatura", EFATURA, atribuicoes=json.dumps({"2": {"matricula": "99-ZZ-99"}}))
    assert prev["previsao"][0]["estado"] == "matricula_desconhecida" and "99-ZZ-99" in prev["desconhecidas"]


# ---------------------------------------------------------------- confirmar todos os pagamentos
def _saft(datas):
    faturas = "".join(
        f"""<Invoice><InvoiceNo>FT 2026/{n}</InvoiceNo><DocumentStatus><InvoiceStatus>N</InvoiceStatus></DocumentStatus>
<InvoiceDate>{d}</InvoiceDate><InvoiceType>FT</InvoiceType><CustomerID>C1</CustomerID>
<Line><Description>Serviço</Description><CreditAmount>100.00</CreditAmount><Tax><TaxPercentage>23</TaxPercentage></Tax></Line>
<DocumentTotals><TaxPayable>23.00</TaxPayable><NetTotal>100.00</NetTotal><GrossTotal>123.00</GrossTotal></DocumentTotals></Invoice>"""
        for n, d in enumerate(datas, start=1))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<AuditFile xmlns="urn:OECD:StandardAuditFile-Tax:PT_1.04_01"><MasterFiles>
<Customer><CustomerID>C1</CustomerID><CustomerTaxID>500100200</CustomerTaxID><CompanyName>Cliente</CompanyName></Customer>
</MasterFiles><SourceDocuments><SalesInvoices>{faturas}</SalesInvoices></SourceDocuments></AuditFile>""".encode("utf-8")


def _importar_saft(c, datas, marcar_pagas=False):
    prev = c.post("/api/faturacao/saft/analisar", files={"ficheiro": ("s.xml", _saft(datas))}).json()
    r = c.post("/api/faturacao/saft/importar", json={"faturas": prev["faturas"], "marcar_pagas": marcar_pagas})
    assert r.status_code == 200, r.text
    return r.json()


def estados():
    con = db.ligar()
    try:
        return [r["estado_pagamento"] for r in con.execute("SELECT estado_pagamento FROM faturacao ORDER BY id")]
    finally:
        con.close()


def test_saft_pode_importar_como_pagas(cliente):
    assert _importar_saft(cliente, ["2026-03-05", "2026-03-06"], marcar_pagas=True)["importadas"] == 2
    assert estados() == ["Paga", "Paga"]
    con = db.ligar()
    try:
        assert all(r["data_recebimento"] for r in con.execute("SELECT data_recebimento FROM faturacao"))
    finally:
        con.close()


def test_saft_por_omissao_fica_pendente(cliente):
    _importar_saft(cliente, ["2026-03-05"])
    assert estados() == ["Pendente"]


def test_pagar_todas_marca_o_periodo_e_regista_auditoria(cliente):
    _importar_saft(cliente, ["2026-03-05", "2026-03-20", "2026-04-02"])
    r = cliente.post("/api/faturacao/pagar-todas", json={"ano": 2026, "mes": 3})
    assert r.status_code == 200, r.text
    assert r.json()["marcadas"] == 2 and r.json()["valor_total"] == 246.0
    assert estados() == ["Paga", "Paga", "Pendente"]  # abril ficou de fora
    assert cliente.post("/api/faturacao/pagar-todas", json={"ano": 2026, "mes": 3}).json()["marcadas"] == 0
    con = db.ligar()
    try:
        log = [dict(x) for x in con.execute("SELECT * FROM auditoria_log WHERE tabela = 'faturacao' ORDER BY id")]
    finally:
        con.close()
    assert any("pagar_todas" in (x["detalhes"] or "") for x in log)
    # ano inteiro (mês vazio)
    assert cliente.post("/api/faturacao/pagar-todas", json={"ano": 2026}).json()["marcadas"] == 1
    assert estados() == ["Paga", "Paga", "Paga"]


# ---------------------------------------------------------------- zerar o sistema
@pytest.fixture()
def zerar_ativo(monkeypatch):
    monkeypatch.setenv("KAVENTRA_RESET_PASSWORD", SENHA_ZERAR)


def _povoar(c):
    viatura(c, M1)
    _importar_saft(c, ["2026-03-05"])
    assert c.post("/api/registos/outros_gastos", json={"matricula": M1, "data": "2026-03-01",
                                                      "valor_final": "50,00"}).status_code == 201
    (db.comprovativos_dir() / "x.pdf").write_bytes(b"%PDF")
    con = db.ligar()
    try:
        con.execute("INSERT INTO utilizadores (nome, perfil, credencial_hash, viaturas_permitidas, ativo, token_version, criado_em) "
                    "VALUES ('Rui', 'motorista', 'x', '*', 1, 0, '2026-01-01')")
        con.commit()
    finally:
        con.close()


def test_zerar_password_errada_ou_nao_configurada_da_403(cliente, monkeypatch):
    _povoar(cliente)
    monkeypatch.setenv("KAVENTRA_RESET_PASSWORD", "")
    assert cliente.post("/api/sistema/zerar", json={"password": "", "confirmacao": "ZERAR"}).status_code == 403
    monkeypatch.setenv("KAVENTRA_RESET_PASSWORD", SENHA_ZERAR)
    assert cliente.post("/api/sistema/zerar", json={"password": "errada", "confirmacao": "ZERAR"}).status_code == 403
    assert contar("viaturas") == 2 and contar("faturacao") == 1 and contar("outros_gastos") == 1  # M1 + GERAL


def test_zerar_exige_a_palavra_zerar(cliente, zerar_ativo):
    _povoar(cliente)
    r = cliente.post("/api/sistema/zerar", json={"password": SENHA_ZERAR, "confirmacao": "zerar já"})
    assert r.status_code == 400 and contar("viaturas") == 2


def test_zerar_apaga_operacional_mas_preserva_utilizadores(cliente, zerar_ativo):
    _povoar(cliente)
    r = cliente.post("/api/sistema/zerar", json={"password": SENHA_ZERAR, "confirmacao": "ZERAR"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["backup"].startswith("pre_zerar_") and (db.backups_dir() / corpo["backup"]).is_file()
    assert corpo["apagados"]["viaturas"] == 2 and corpo["apagados"]["faturacao"] == 1 and corpo["comprovativos"] == 1
    for t in ("gasoleo", "oficina", "outros_gastos", "faturacao", "iuc_registos", "custos_fixos", "manutencao_planos"):
        assert contar(t) == 0, t
    assert contar("viaturas") == 1  # só a GERAL, que tem de existir sempre
    # depois de zerar, despesas sem viatura (GERAL) continuam a poder ser lançadas
    assert cliente.post("/api/registos/outros_gastos", json={"matricula": db.MATRICULA_GERAL, "data": "2026-03-01",
                                                            "valor_final": "10,00"}).status_code == 201
    assert contar("utilizadores") == 1
    assert not list(db.comprovativos_dir().iterdir())
    con = db.ligar()
    try:
        assert con.execute("SELECT COUNT(*) FROM auditoria_log WHERE acao = 'ZERAR_SISTEMA'").fetchone()[0] == 1
    finally:
        con.close()
    # o backup automático contém os dados antes do apagamento
    import sqlite3
    bk = sqlite3.connect(db.backups_dir() / corpo["backup"])
    try:
        assert bk.execute("SELECT COUNT(*) FROM viaturas").fetchone()[0] == 2
    finally:
        bk.close()


def test_zerar_so_administrador(cliente, zerar_ativo):
    auth.definir(admin="adm-teste-123")
    auth.limpar_falhas()
    cliente.cookies.clear()
    assert cliente.post("/api/login", json={"password": "adm-teste-123"}).status_code == 200
    r = cliente.post("/api/utilizadores", json={"nome": "Conta", "perfil": "contabilidade", "credencial": "contab-teste-9"})
    assert r.status_code == 201, r.text
    cliente.cookies.clear()
    assert cliente.post("/api/login", json={"password": "contab-teste-9"}).status_code == 200
    r = cliente.post("/api/sistema/zerar", json={"password": SENHA_ZERAR, "confirmacao": "ZERAR"})
    assert r.status_code == 403
    auth.limpar_falhas()
    cliente.cookies.clear()
