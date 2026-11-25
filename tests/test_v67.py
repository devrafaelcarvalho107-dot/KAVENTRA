"""Testes da v6.7: importação de CSV completa (cp1252, valores derivados, destinos, categorias, GERAL)."""
import json

from app import database as db

M1 = "12-AB-34"

# CSV típico do Excel português: separador ';', decimais com vírgula e codificação cp1252 (acentos).
CSV_MISTO = (
    "Data;Fornecedor;Descrição;Matrícula;Total\n"
    f"2026-03-05;Galp Energia;Gasóleo A;{M1};123,00\n"
    f"2026-03-06;Norauto;Pneus dianteiros;{M1};246,00\n"
    "2026-03-07;Staples Portugal;Papelaria;;61,50\n"
    "2026-03-08;Posto Desconhecido;Gasóleo;;50,00\n"
)


def viatura(c, m=M1, tipo="Pesado de Mercadorias"):
    assert c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": tipo}).status_code == 201


def _ficheiro(texto, codificacao="cp1252", nome="extrato.csv"):
    return {"ficheiro": (nome, texto.encode(codificacao), "text/csv")}


def analisar(c, texto, codificacao="cp1252", **dados):
    dados.setdefault("tipo", "personalizado")
    dados.setdefault("destino", "auto")
    r = c.post("/api/importar/extrato/analisar", data=dados, files=_ficheiro(texto, codificacao))
    assert r.status_code == 200, r.text
    return r.json()


def confirmar(c, texto, prev, codificacao="cp1252", atribuicoes=None, **dados):
    dados.setdefault("tipo", "personalizado")
    dados.setdefault("destino", "auto")
    dados["mapeamento"] = json.dumps(prev["mapeamento"])
    if atribuicoes is not None:
        dados["atribuicoes"] = json.dumps(atribuicoes)
    return c.post("/api/importar/extrato/confirmar", data=dados, files=_ficheiro(texto, codificacao))


def linha(prev, n):
    return next(i for i in prev["previsao"] if i["linha"] == n)


def test_csv_cp1252_ponto_e_virgula_nao_deixa_campos_vazios(cliente):
    viatura(cliente)
    prev = analisar(cliente, CSV_MISTO)
    assert prev["em_falta"] == []
    assert len(prev["previsao"]) == 4
    for i in prev["previsao"]:
        assert i["fornecedor"] and i["descricao"], i  # nunca vazios
        assert i["data"] and i["valor_sem_iva"] is not None and i["valor_iva"] is not None and i["taxa_iva"] is not None
    # acentos do cp1252 lidos corretamente
    assert "Descrição" in prev["colunas"]


def test_valores_derivados_a_partir_do_total(cliente):
    viatura(cliente)
    prev = analisar(cliente, CSV_MISTO)
    g = linha(prev, 2)  # 123,00 com IVA a 23 % (taxa assumida)
    assert (g["valor_sem_iva"], g["valor_iva"], g["valor_final"], g["taxa_iva"]) == (100.0, 23.0, 123.0, 23.0)


def test_valores_derivados_sem_e_final_dao_iva_e_taxa(cliente):
    viatura(cliente)
    csv = "Data;Fornecedor;Matrícula;Valor s/ IVA;Valor Final\n" f"2026-03-05;Prio;{M1};100,00;113,00\n"
    prev = analisar(cliente, csv, destino="gasoleo")
    i = prev["previsao"][0]
    assert (i["valor_sem_iva"], i["valor_iva"], i["taxa_iva"]) == (100.0, 13.0, 13.0)


def test_valores_derivados_sem_mais_taxa(cliente):
    viatura(cliente)
    csv = "Data;Fornecedor;Matrícula;Valor s/ IVA;IVA %\n" f"2026-03-05;Prio;{M1};100,00;6\n"
    i = analisar(cliente, csv, destino="gasoleo")["previsao"][0]
    assert (i["valor_iva"], i["valor_final"], i["taxa_iva"]) == (6.0, 106.0, 6.0)


def test_destinos_automaticos_e_categoria_escritorio_em_geral(cliente):
    viatura(cliente)
    prev = analisar(cliente, CSV_MISTO)
    assert linha(prev, 2)["destino"] == "gasoleo" and linha(prev, 2)["matricula"] == M1
    assert linha(prev, 3)["destino"] == "oficina" and linha(prev, 3)["matricula"] == M1
    esc = linha(prev, 4)
    assert (esc["destino"], esc["categoria"], esc["matricula"]) == ("outros_gastos", "Escritório", "GERAL")
    pend = linha(prev, 5)  # gasóleo sem viatura: nunca GERAL
    assert pend["destino"] == "gasoleo" and pend["estado"] == "pendente_matricula" and pend["precisa_viatura"]
    assert prev["pendentes"] == 1 and prev["importados"] == 3


def test_confirmar_grava_nos_tres_destinos(cliente):
    viatura(cliente)
    prev = analisar(cliente, CSV_MISTO)
    r = confirmar(cliente, CSV_MISTO, prev)
    assert r.status_code == 200, r.text
    assert (r.json()["importados_gasoleo"], r.json()["importados_oficina"], r.json()["importados_outros"]) == (1, 1, 1)
    gas = cliente.get("/api/registos/gasoleo").json()["itens"]
    ofi = cliente.get("/api/registos/oficina").json()["itens"]
    out = cliente.get("/api/registos/outros_gastos").json()["itens"]
    assert len(gas) == 1 and gas[0]["matricula"] == M1 and gas[0]["valor_sem_iva"] == 100.0
    assert len(ofi) == 1 and ofi[0]["matricula"] == M1 and ofi[0]["fornecedor"] == "Norauto"
    assert len(out) == 1 and out[0]["categoria"] == "Escritório" and out[0]["matricula"] == "GERAL"
    # reimportar não duplica
    r2 = confirmar(cliente, CSV_MISTO, prev).json()
    assert r2["importados"] == 0 and r2["duplicados"] == 3


def test_estado_efatura_automatico(cliente):
    viatura(cliente)
    prev = analisar(cliente, CSV_MISTO)
    confirmar(cliente, CSV_MISTO, prev)
    ofi = cliente.get("/api/registos/oficina").json()["itens"][0]
    out = cliente.get("/api/registos/outros_gastos").json()["itens"][0]
    # sem nº de fatura: o IVA fica retido até ser confirmado no e-Fatura
    assert ofi["estado_efatura"] == "Pedir 2ª Via" and out["estado_efatura"] == "Pedir 2ª Via"


def test_geral_bloqueado_em_gasoleo_e_oficina(cliente):
    viatura(cliente)
    for destino in ("gasoleo", "oficina"):
        atrib = {"2": {"destino": destino, "matricula": "GERAL"}}
        r = cliente.post("/api/importar/extrato/analisar", data={
            "tipo": "personalizado", "destino": "auto", "atribuicoes": json.dumps(atrib)}, files=_ficheiro(CSV_MISTO))
        i = linha(r.json(), 2)
        assert i["estado"] == "pendente_matricula" and i["precisa_viatura"], i
    prev = analisar(cliente, CSV_MISTO)
    r = confirmar(cliente, CSV_MISTO, prev, atribuicoes={"4": {"destino": "gasoleo", "matricula": "GERAL"}})
    assert r.status_code == 200
    assert cliente.get("/api/registos/gasoleo").json()["total"] == 1  # a linha 4 ficou por importar
    assert db.MATRICULA_GERAL not in {i["matricula"] for i in cliente.get("/api/registos/gasoleo").json()["itens"]}


def test_mudar_destino_na_previsao_para_outros_gastos(cliente):
    viatura(cliente)
    atrib = {"5": {"destino": "outros_gastos", "matricula": "GERAL", "categoria": "Comunicações"}}
    prev = analisar(cliente, CSV_MISTO, atribuicoes=json.dumps(atrib))
    i = linha(prev, 5)
    assert (i["destino"], i["categoria"], i["matricula"], i["estado"]) == ("outros_gastos", "Comunicações", "GERAL", "novo")


def test_edicoes_da_previsao_data_fornecedor_documento_e_valores(cliente):
    viatura(cliente)
    atrib = {"2": {"data": "2026-04-01", "fornecedor": "Posto Novo", "documento": "FT 9/1", "valor_sem_iva": "200,00"}}
    prev = analisar(cliente, CSV_MISTO, atribuicoes=json.dumps(atrib))
    i = linha(prev, 2)
    assert i["data"] == "2026-04-01" and i["fornecedor"] == "Posto Novo" and i["referencia"] == "FT 9/1"
    assert (i["valor_sem_iva"], i["valor_iva"], i["valor_final"]) == (200.0, 46.0, 246.0)
    r = confirmar(cliente, CSV_MISTO, prev, atribuicoes=atrib)
    assert r.status_code == 200
    g = cliente.get("/api/registos/gasoleo").json()["itens"][0]
    assert g["data"] == "2026-04-01" and g["valor_sem_iva"] == 200.0


def test_destino_ou_categoria_invalidos_dao_400(cliente):
    viatura(cliente)
    for atrib in ({"2": {"destino": "faturacao"}}, {"2": {"categoria": "Inventada"}}):
        r = cliente.post("/api/importar/extrato/analisar", data={
            "tipo": "personalizado", "destino": "auto", "atribuicoes": json.dumps(atrib)}, files=_ficheiro(CSV_MISTO))
        assert r.status_code == 400, r.text
        r = confirmar(cliente, CSV_MISTO, analisar(cliente, CSV_MISTO), atribuicoes=atrib)
        assert r.status_code == 400
    assert cliente.get("/api/registos/gasoleo").json()["total"] == 0


def test_separadores_e_codificacoes(cliente):
    viatura(cliente)
    base = "Data{s}Fornecedor{s}Matrícula{s}Total\n2026-03-05{s}Galp Energia{s}" + M1 + "{s}123,00\n"
    for sep in (";", ",", "\t"):
        texto = base.format(s=sep)
        if sep == ",":
            texto = texto.replace("123,00", '"123,00"')
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1", "utf-16"):
            prev = analisar(cliente, texto, codificacao=enc)
            assert prev["em_falta"] == [], (sep, enc)
            i = prev["previsao"][0]
            assert i["valor_final"] == 123.0 and i["destino"] == "gasoleo", (sep, enc, i)


def test_cabecalhos_sem_acentos_e_maiusculas(cliente):
    viatura(cliente)
    csv = f"DATA;EMITENTE;MATRICULA;VALOR C/ IVA\n2026-03-05;Repsol;{M1};123,00\n"
    prev = analisar(cliente, csv)
    assert prev["em_falta"] == []
    assert prev["previsao"][0]["destino"] == "gasoleo"


def test_categorias_novas_existem_e_aceitam_gravacao(cliente):
    for c in ("Escritório", "Comunicações", "Impostos / Taxas"):
        assert c in db.CATEGORIAS_OUTROS
    cfg = cliente.get("/api/config").json()
    assert {"Escritório", "Comunicações", "Impostos / Taxas"} <= set(cfg["categorias_outros"])


def test_service_worker_na_versao_6_8():
    from pathlib import Path
    sw = (Path(__file__).resolve().parent.parent / "static" / "sw.js").read_text(encoding="utf-8")
    assert 'CACHE = "kaventra-v6-12"' in sw
