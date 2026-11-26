"""Testes da v6.12: cópia externa da BD, validades documentais, mapa ISP trimestral, tesouraria real,
meses fechados para contabilidade e modo motorista."""
import io
import json
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from app import auth, backup_zip, config, isp, periodos
from app import database as db
from app import relatorios as rel

ADMIN = "adm-teste-612"
CONTAB = "contab-teste-612"
M1, M2 = "12-AB-34", "56-CD-78"
HOJE = date.today()


def viatura(c, m, tipo="Pesado de Mercadorias", **extra):
    r = c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": tipo, **extra})
    assert r.status_code == 201, r.text


def linhas(sql, *params):
    con = db.ligar()
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def executar(sql, *params):
    con = db.ligar()
    try:
        cur = con.execute(sql, params)
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def contar(tabela):
    return linhas(f"SELECT COUNT(*) AS n FROM {tabela}")[0]["n"]


def entrar(c, segredo):
    c.cookies.clear()
    r = c.post("/api/login", json={"password": segredo})
    assert r.status_code == 200, r.text


# ================================================================ 1. cópia externa da base de dados
def test_copia_externa_da_bd_diaria_manual_e_retencao(cliente, tmp_path):
    ext = tmp_path / "onedrive"
    ext.mkdir()
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    viatura(cliente, M1)
    hoje = date(2026, 11, 25)
    antigo = ext / "KAVENTRA_db_2026-10-01.db"   # 55 dias: apagado
    recente = ext / "KAVENTRA_db_2026-11-10.db"  # 15 dias: fica
    alheio = ext / "outro_ficheiro.db"           # nunca tocado
    for f in (antigo, recente, alheio):
        f.write_bytes(b"x")

    r = backup_zip.copiar_bd_externa(hoje)
    assert r["copiado"] and r["erro"] is None and r["ficheiro"] == "KAVENTRA_db_2026-11-25.db.enc"
    assert r["removidos"] == ["KAVENTRA_db_2026-10-01.db"]
    assert not antigo.exists() and recente.exists() and alheio.exists()
    # v6.16: a cópia vai cifrada; desencriptada é uma base SQLite válida e completa
    import sqlite3

    from app import cifra
    assert cifra.esta_cifrado(ext / r["ficheiro"])
    claro = cifra.decifrar_ficheiro(ext / r["ficheiro"], tmp_path / "claro.db")
    copia = sqlite3.connect(claro)
    try:
        assert copia.execute("SELECT matricula FROM viaturas WHERE matricula = ?", (M1,)).fetchone()
    finally:
        copia.close()
    assert not list(ext.glob("*.part"))

    # automático: uma por dia (não volta a copiar); manual: nome com hora
    assert backup_zip.copiar_bd_externa(hoje)["copiado"] is False
    manual = backup_zip.copiar_bd_externa(hoje, manual=True)
    assert manual["copiado"] and manual["ficheiro"].startswith("KAVENTRA_db_2026-11-25_")


def test_copia_externa_com_pasta_desligada_nao_falha_nem_cria_pasta(cliente, tmp_path):
    ext = tmp_path / "usb_desligado"
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    viatura(cliente, M1)
    r = backup_zip.copiar_bd_externa(date(2026, 11, 25))
    assert r["copiado"] is False and "não está disponível" in r["erro"]
    assert not ext.exists()


def test_copia_externa_sem_pasta_configurada_nao_faz_nada(cliente):
    viatura(cliente, M1)
    assert backup_zip.copiar_bd_externa() == {"ficheiro": None, "copiado": False, "removidos": [], "erro": None}


def test_limpeza_externa_ignora_nomes_invalidos(tmp_path):
    (tmp_path / "KAVENTRA_db_lixo.db").write_bytes(b"x")
    (tmp_path / "KAVENTRA_db_2020-01-01_101010.db").write_bytes(b"x")
    removidos = backup_zip.limpar_bd_externa_antiga(tmp_path, date(2026, 11, 25))
    assert removidos == ["KAVENTRA_db_2020-01-01_101010.db"]
    assert (tmp_path / "KAVENTRA_db_lixo.db").exists()


def test_vigilante_reinicia_servidor_apos_duas_falhas_locais():
    import logging

    from app import vigilante

    estado = {"local": False}
    servidor, tunel = [], []
    v = vigilante.Vigilante("http://localhost:8000", lambda: None, lambda: tunel.append(1),
                            logging.getLogger("teste_v612"), verificar=lambda u, t: estado["local"],
                            reiniciar_servidor=lambda: servidor.append(1))
    assert vigilante.INTERVALO_S == 30
    assert v.verificar_uma_vez() == "local_falhou" and servidor == []
    assert v.verificar_uma_vez() == "servidor_reiniciado" and servidor == [1] and tunel == []
    estado["local"] = True
    assert v.verificar_uma_vez() == "sem_tunel" and v.falhas_local == 0
    # um erro ao reiniciar nunca mata o vigilante
    estado["local"] = False
    v.reiniciar_servidor = lambda: 1 / 0
    v.verificar_uma_vez()
    assert v.verificar_uma_vez() == "servidor_reiniciado" and v.reinicios_servidor == 1


# ================================================================ 2. validades documentais
def test_estado_validade():
    hoje = date(2026, 11, 25)
    assert rel.estado_validade(None, hoje) is None
    assert rel.estado_validade("lixo", hoje) is None
    assert rel.estado_validade("2026-11-20", hoje) == {"estado": "caducado", "dias": -5, "texto": "Caducado há 5 dia(s)"}
    assert rel.estado_validade("2026-11-25", hoje)["texto"] == "Expira hoje"
    assert rel.estado_validade("2026-12-10", hoje) == {"estado": "a_expirar", "dias": 15, "texto": "Expira em 15 dia(s)"}
    assert rel.estado_validade("2026-12-25", hoje)["estado"] == "a_expirar"  # 30 dias ainda avisa
    assert rel.estado_validade("2027-06-01", hoje)["estado"] == "em_dia"


def test_viaturas_devolvem_validades_incluindo_licenca(cliente):
    viatura(cliente, M1, validade_seguro=(HOJE - timedelta(days=3)).isoformat(),
            validade_ipo=(HOJE + timedelta(days=10)).isoformat(),
            validade_licenca=(HOJE + timedelta(days=400)).isoformat())
    v = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == M1)
    assert v["validades"]["validade_seguro"]["estado"] == "caducado"
    assert v["validades"]["validade_ipo"]["estado"] == "a_expirar"
    assert v["validades"]["validade_licenca"]["estado"] == "em_dia"
    assert "validade_iuc" not in v["validades"]
    geral = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == db.MATRICULA_GERAL)
    assert geral["validades"] == {}


# ================================================================ 3. mapa ISP trimestral
def test_nif_valido():
    assert isp.nif_valido("123456789") and isp.nif_valido("500100209") and isp.nif_valido("PT 500 100 209")
    assert not isp.nif_valido("123456780") and not isp.nif_valido("12345") and not isp.nif_valido("412345678")


def test_trimestre_atual():
    assert [isp.trimestre_atual(date(2026, m, 1)) for m in (1, 3, 4, 6, 7, 9, 10, 12)] == [1, 1, 2, 2, 3, 3, 4, 4]


def _abastecimento(m, data, litros, **campos):
    base = {"matricula": m, "data": data, "produto": "Gasóleo", "quantidade": litros, "valor_sem_iva": litros,
            "valor_final": litros, "km": None, "documento_ref": None, "nif_emitente": None,
            "confirmado_por": None, "fornecedor": "PRIO"}
    base.update(campos)
    cols = ", ".join(base)
    return executar(f"INSERT INTO gasoleo ({cols}) VALUES ({', '.join('?' * len(base))})", *base.values())


def test_mapa_isp_separa_elegiveis_e_bloqueados(cliente):
    viatura(cliente, M1)                                       # pesado de mercadorias: entra no mapa
    viatura(cliente, M2, tipo="Ligeiro de Passageiros")        # nunca entra
    ok = dict(km=100_000, documento_ref="FT 1", nif_emitente="500100209", confirmado_por="Contabilidade")
    _abastecimento(M1, "2026-04-02", 100, **ok)
    _abastecimento(M1, "2026-04-03", 50, **{**ok, "km": None})                     # sem km
    _abastecimento(M1, "2026-04-04", 40, **{**ok, "nif_emitente": "123456780"})    # NIF inválido
    _abastecimento(M1, "2026-04-05", 30, **{**ok, "confirmado_por": None})         # sem confirmação e-Fatura
    _abastecimento(M1, "2026-04-06", 20, **{**ok, "documento_ref": None})          # sem fatura
    _abastecimento(M1, "2026-01-10", 999, **ok)                                    # outro trimestre
    _abastecimento(M1, "2026-04-07", 999, **{**ok, "produto": "AdBlue"})           # não é gasóleo
    _abastecimento(M2, "2026-04-02", 999, **ok)

    r = cliente.get("/api/relatorios/isp-trimestral?ano=2026&trimestre=2")
    assert r.status_code == 200
    mapa = r.json()
    assert (mapa["ini"], mapa["fim"]) == ("2026-04-01", "2026-06-30")
    assert [v["matricula"] for v in mapa["viaturas"]] == [M1]
    v = mapa["viaturas"][0]
    assert (v["abastecimentos"], v["litros_total"], v["litros_elegiveis"], v["litros_bloqueados"]) == (5, 240, 100, 140)
    assert v["valor_recuperar"] == pytest.approx(100 * mapa["taxa"], abs=0.01)
    motivos = {b["litros"]: b["motivos"] for b in v["bloqueados"]}
    assert motivos[50] == [isp.MOTIVO_KM]
    assert motivos[40] == [isp.MOTIVO_NIF]
    assert motivos[30] == [isp.MOTIVO_EFATURA]
    assert motivos[20] == [isp.MOTIVO_DOCUMENTO]
    assert mapa["totais"]["bloqueados"] == 4

    csv = cliente.get("/api/relatorios/isp-trimestral?ano=2026&trimestre=2&formato=csv")
    assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
    texto = csv.content.decode("utf-8-sig")
    assert "Matrícula" in texto and M1 in texto and isp.MOTIVO_NIF in texto

    xlsx = cliente.get("/api/relatorios/isp-trimestral?ano=2026&trimestre=2&formato=xlsx")
    assert xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx.content))
    assert any(M1 in str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)

    assert cliente.get("/api/relatorios/isp-trimestral?ano=2026&trimestre=5").status_code == 400
    assert cliente.get("/api/relatorios/isp-trimestral?ano=2026&formato=pdf").status_code == 400


# ================================================================ 4. tesouraria real
def test_despesa_pendente_vence_em_30_dias_e_marcar_paga(cliente):
    viatura(cliente, M1)
    r = cliente.post("/api/registos/oficina", json={"matricula": M1, "data": "2026-03-01", "valor_final": "123,00",
                                                    "estado_pagamento": "Pendente"})
    assert r.status_code == 201, r.text
    of = r.json()
    assert of["estado_pagamento"] == "Pendente" and of["data_vencimento"] == "2026-03-31"
    assert of["data_pagamento"] is None
    pago = cliente.post(f"/api/registos/oficina/{of['id']}/pagar", json={"data_pagamento": "2026-04-02"})
    assert pago.status_code == 200
    assert (pago.json()["estado_pagamento"], pago.json()["data_pagamento"]) == ("Pago", "2026-04-02")
    assert cliente.post("/api/registos/gasoleo/1/pagar").status_code == 404
    assert cliente.post("/api/registos/oficina", json={"matricula": M1, "data": "2026-03-01", "valor_final": 1,
                                                       "estado_pagamento": "Talvez"}).status_code == 400


def test_despesa_sem_estado_fica_paga_por_omissao(cliente):
    viatura(cliente, M1)
    og = cliente.post("/api/registos/outros_gastos", json={"matricula": M1, "data": "2026-03-01",
                                                           "categoria": "Portagens / Via Verde",
                                                           "valor_final": 10}).json()
    assert og["estado_pagamento"] == "Pago" and og["data_pagamento"]


def test_filtros_de_cobranca_e_fluxo_de_caixa(cliente):
    viatura(cliente, M1)
    ontem, futuro = (HOJE - timedelta(days=40)).isoformat(), HOJE.isoformat()

    def fatura(data, **extra):
        r = cliente.post("/api/registos/faturacao", json={"matricula": M1, "data": data, "cliente": "X",
                                                          "valor_sem_iva": 100, "taxa_iva": 23, **extra})
        assert r.status_code == 201, r.text
        return r.json()

    paga = fatura(futuro, estado_pagamento="Paga", data_recebimento=futuro)
    vencida = fatura(ontem, prazo_dias=30)
    a_vencer = fatura(futuro, prazo_dias=30)

    def ids(estado):
        return sorted(i["id"] for i in cliente.get(f"/api/registos/faturacao?estado={estado}").json()["itens"])

    assert ids("Recebidas") == [paga["id"]]
    assert ids("Vencidas") == [vencida["id"]]
    assert ids("A Vencer") == [a_vencer["id"]]
    assert ids("Pendentes") == sorted([vencida["id"], a_vencer["id"]])

    cliente.post("/api/registos/oficina", json={"matricula": M1, "data": ontem, "valor_final": 50,
                                                "estado_pagamento": "Pendente"})
    cliente.post("/api/registos/gasoleo", json={"matricula": M1, "data": futuro, "valor_final": 20})
    fc = cliente.get(f"/api/dashboard?ano={HOJE.year}&mes={HOJE.month}").json()["fluxo_caixa"]
    assert fc["recebido"] == pytest.approx(123) and fc["n_recebido"] == 1
    assert fc["por_receber_vencido"] == pytest.approx(123) and fc["por_receber_a_vencer"] == pytest.approx(123)
    assert fc["por_pagar_vencido"] == pytest.approx(50) and fc["n_por_pagar_vencido"] == 1
    assert fc["pago"] == pytest.approx(20)
    assert fc["saldo_periodo"] == pytest.approx(103)
    assert fc["saldo_previsto"] == pytest.approx(103 + 246 - 50)
    assert fc["resultado_economico"] is not None


# ================================================================ 5. meses fechados para contabilidade
MSG = "O mês 2026-03 está fechado para contabilidade. Reabra o período na aba Impostos se precisar de efetuar alterações."


def fechar(c, periodo="2026-03"):
    r = c.post("/api/periodos-fechados", json={"periodo": periodo, "nota": "IVA entregue"})
    assert r.status_code == 200, r.text
    return r.json()


def test_validar_periodo():
    assert periodos.validar_periodo(" 2026-03 ") == "2026-03"
    for mau in ("2026-13", "2026-3", "1999-01", "março", None):
        with pytest.raises(ValueError):
            periodos.validar_periodo(mau)
    assert periodos.periodo_de("2026-03-15T10:00") == "2026-03" and periodos.periodo_de("") is None


def test_mes_fechado_bloqueia_criar_editar_e_apagar(cliente):
    viatura(cliente, M1)
    corpo = {"matricula": M1, "data": "2026-03-10", "valor_final": "123,00"}
    reg = cliente.post("/api/registos/oficina", json=corpo).json()
    abril = cliente.post("/api/registos/oficina", json={**corpo, "data": "2026-04-10"}).json()
    f = fechar(cliente)
    assert f["periodo"] == "2026-03" and f["fechado_por"] and f["nota"] == "IVA entregue"
    assert cliente.post("/api/periodos-fechados", json={"periodo": "2026-03"}).status_code == 400  # já fechado

    r = cliente.post("/api/registos/oficina", json=corpo)
    assert r.status_code == 403
    assert r.json() == {"detail": MSG, "periodo": "2026-03", "periodo_fechado": True}
    assert cliente.put(f"/api/registos/oficina/{reg['id']}", json={"valor_final": 1}).status_code == 403
    assert cliente.delete(f"/api/registos/oficina/{reg['id']}").status_code == 403
    # nem mover um registo de um mês aberto para o mês fechado
    assert cliente.put(f"/api/registos/oficina/{abril['id']}", json={"data": "2026-03-20"}).status_code == 403
    assert cliente.put(f"/api/registos/oficina/{abril['id']}", json={"valor_final": 5}).status_code == 200
    assert contar("oficina") == 2

    assert [p["periodo"] for p in cliente.get("/api/periodos-fechados").json()] == ["2026-03"]
    assert cliente.delete("/api/periodos-fechados/2026-03").json() == {"ok": True, "periodo": "2026-03"}
    assert cliente.delete("/api/periodos-fechados/2026-03").status_code == 404
    assert cliente.put(f"/api/registos/oficina/{reg['id']}", json={"valor_final": 1}).status_code == 200
    assert cliente.delete(f"/api/registos/oficina/{reg['id']}").status_code == 200
    acoes = [r["acao"] for r in linhas("SELECT acao FROM auditoria_log WHERE tabela = 'periodos_fechados' ORDER BY id")]
    assert acoes == ["FECHAR_MES", "REABRIR_MES"]


def test_mes_fechado_bloqueia_csv_de_gasoleo_inteiro(cliente):
    viatura(cliente, M1)
    fechar(cliente)
    csv = ("Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado\n"
           f"{M1};2026-04-01;Gasóleo;100000;100;150;184,5;23;;\n"
           f"{M1};2026-03-20;Gasóleo;100500;100;150;184,5;23;;\n")
    r = cliente.post("/api/importar/gasoleo-csv", files={"ficheiro": ("g.csv", csv.encode("utf-8"), "text/csv")})
    assert r.status_code == 403 and r.json()["periodo"] == "2026-03"
    assert contar("gasoleo") == 0  # rollback: nem a linha de abril ficou


def test_mes_fechado_bloqueia_extrato_e_saft(cliente):
    viatura(cliente, M1)
    fechar(cliente)
    via_verde = ("IAI;OBU;License Plate;Entry Date;Exit Date;Entry Point;Exit Point;Value;Liquid Value;Is Payed;"
                 "Invoice;Contract Number\n"
                 f"1;9;{M1};2026-03-01;2026-03-01;Porto;Lisboa;4,30;3,50;1;FT 1;77\n")
    ficheiro = {"ficheiro": ("v.csv", via_verde.encode("utf-8"), "text/csv")}
    prev = cliente.post("/api/importar/extrato/analisar", data={"tipo": "via_verde"}, files=ficheiro).json()
    r = cliente.post("/api/importar/extrato/confirmar",
                     data={"tipo": "via_verde", "mapeamento": json.dumps(prev["mapeamento"])}, files=ficheiro)
    assert r.status_code == 403 and r.json()["detail"] == MSG
    assert contar("outros_gastos") == 0

    saft = """<?xml version="1.0" encoding="UTF-8"?>
<AuditFile xmlns="urn:OECD:StandardAuditFile-Tax:PT_1.04_01"><MasterFiles>
<Customer><CustomerID>C1</CustomerID><CustomerTaxID>500100209</CustomerTaxID><CompanyName>Cliente</CompanyName></Customer>
</MasterFiles><SourceDocuments><SalesInvoices><Invoice><InvoiceNo>FT 2026/1</InvoiceNo>
<DocumentStatus><InvoiceStatus>N</InvoiceStatus></DocumentStatus><InvoiceDate>2026-03-05</InvoiceDate>
<InvoiceType>FT</InvoiceType><CustomerID>C1</CustomerID>
<Line><Description>Serviço</Description><CreditAmount>100.00</CreditAmount><Tax><TaxPercentage>23</TaxPercentage></Tax></Line>
<DocumentTotals><TaxPayable>23.00</TaxPayable><NetTotal>100.00</NetTotal><GrossTotal>123.00</GrossTotal></DocumentTotals>
</Invoice></SalesInvoices></SourceDocuments></AuditFile>""".encode("utf-8")
    prev = cliente.post("/api/faturacao/saft/analisar", files={"ficheiro": ("s.xml", saft)}).json()
    r = cliente.post("/api/faturacao/saft/importar", json={"faturas": prev["faturas"]})
    assert r.status_code == 403 and r.json()["periodo_fechado"] is True
    assert contar("faturacao") == 0


def test_mes_fechado_custos_fixos_nao_lancam_e_iuc_pago_bloqueado(cliente):
    viatura(cliente, M1)
    cliente.post("/api/custos-fixos", json={"categoria": "Salários / Ordenados", "valor_sem_iva": 1000,
                                            "data_inicio": "2026-01-01"})
    fechar(cliente)
    r = cliente.post("/api/custos-fixos/gerar", json={"ano": 2026, "mes": 3})
    assert r.status_code == 200 and r.json()["criados"] == 0
    assert linhas("SELECT COUNT(*) AS n FROM outros_gastos WHERE periodo_ref = '2026-03'")[0]["n"] == 0
    assert cliente.post("/api/custos-fixos/gerar", json={"ano": 2026, "mes": 4}).json()["criados"] == 1

    iuc = cliente.post("/api/iuc", json={"matricula": M1, "ano": 2026, "mes_vencimento": 3, "valor": 400}).json()
    r = cliente.put(f"/api/iuc/{iuc['id']}", json={"estado": "Pago", "data_pagamento": "2026-03-15"})
    assert r.status_code == 403
    assert linhas("SELECT estado FROM iuc_registos WHERE id = ?", iuc["id"])[0]["estado"] != "Pago"
    assert cliente.put(f"/api/iuc/{iuc['id']}", json={"estado": "Pago", "data_pagamento": "2026-04-15"}).status_code == 200


def test_fechar_mes_so_admin(cliente):
    viatura(cliente, M1)
    auth.definir(admin=ADMIN, motoristas={"Rui": "4321"})
    auth.limpar_falhas()
    try:
        entrar(cliente, ADMIN)
        r = cliente.post("/api/utilizadores", json={"nome": "Contas", "perfil": "contabilidade", "credencial": CONTAB})
        assert r.status_code == 201, r.text
        entrar(cliente, CONTAB)
        assert cliente.post("/api/periodos-fechados", json={"periodo": "2026-03"}).status_code == 403
        assert cliente.get("/api/periodos-fechados").status_code == 200
        entrar(cliente, "4321")
        assert cliente.post("/api/periodos-fechados", json={"periodo": "2026-03"}).status_code == 403
        assert cliente.get("/api/periodos-fechados").status_code == 200
        entrar(cliente, ADMIN)
        fechar(cliente)
        assert cliente.post("/api/periodos-fechados", json={"periodo": "2026-3"}).status_code == 400
        entrar(cliente, CONTAB)
        assert cliente.delete("/api/periodos-fechados/2026-03").status_code == 403
        # o motorista recebe a mensagem do mês fechado (a fila offline mostra-a)
        entrar(cliente, "4321")
        r = cliente.post("/api/registos/gasoleo", json={"matricula": M1, "data": "2026-03-10", "valor_final": 10})
        assert r.status_code == 403 and r.json()["detail"] == MSG
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


# ================================================================ 6. modo motorista
def test_painel_motorista_documentos_manutencao_e_estado(cliente):
    viatura(cliente, M1, validade_seguro=(HOJE - timedelta(days=1)).isoformat())
    viatura(cliente, M2, validade_ipo=(HOJE + timedelta(days=500)).isoformat())
    cliente.post("/api/registos/gasoleo", json={"matricula": M2, "data": HOJE.isoformat(), "km": 118_000,
                                                "valor_final": 10})
    cliente.post("/api/manutencao", json={"matricula": M2, "tipo_servico": "Mudança de óleo",
                                          "km_ultima_revisao": 100_000, "intervalo_km": 20_000})
    painel = cliente.get("/api/motorista/painel").json()["viaturas"]
    assert [v["matricula"] for v in painel] == [M1, M2]  # sem GERAL
    v1, v2 = painel
    seguro = next(d for d in v1["documentos"] if d["campo"] == "validade_seguro")
    assert seguro["estado"] == "caducado" and v1["estado"] == "alerta"
    assert {d["campo"] for d in v1["documentos"]} == set(db.PRAZOS_VIATURA)
    assert next(d for d in v1["documentos"] if d["campo"] == "validade_iuc")["estado"] == "sem_data"
    assert v2["km_atual"] == 118_000
    assert v2["manutencao"] == [{"tipo_servico": "Mudança de óleo", "km_proxima": 120_000, "km_restantes": 2_000,
                                 "alerta": "aviso"}]
    assert v2["estado"] == "aviso"


def test_painel_motorista_so_viaturas_permitidas_e_km(cliente):
    viatura(cliente, M1)
    viatura(cliente, M2)
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    try:
        entrar(cliente, ADMIN)
        r = cliente.post("/api/utilizadores", json={"nome": "Rui", "perfil": "motorista", "credencial": "5555",
                                                    "viaturas_permitidas": [M1]})
        assert r.status_code == 201, r.text
        entrar(cliente, "5555")
        assert [v["matricula"] for v in cliente.get("/api/motorista/painel").json()["viaturas"]] == [M1]
        # 🛣️ Atualizar Quilómetros: só nas suas viaturas, com a validação de saltos
        assert cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 150_000}).status_code == 200
        assert cliente.patch(f"/api/viaturas/{M2}/km", json={"km": 150_000}).status_code == 403
        salto = cliente.patch(f"/api/viaturas/{M1}/km", json={"km": 250_000})
        assert salto.status_code == 400 and salto.json()["km_suspeito"] is True
        # últimos 10 registos
        for i in range(12):
            assert cliente.post("/api/registos/outros_gastos", json={
                "matricula": M1, "data": HOJE.isoformat(), "categoria": "Portagens / Via Verde",
                "valor_final": i + 1}).status_code == 201
        assert len(cliente.get("/api/meus-registos?limite=10").json()) == 10
        # o motorista não vê o resto da gestão
        assert cliente.get("/api/dashboard").status_code == 403
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_tabela_periodos_fechados_criada_de_forma_aditiva(con):
    cols = {r[1] for r in con.execute("PRAGMA table_info(periodos_fechados)")}
    assert cols == {"periodo", "fechado_em", "fechado_por", "nota"}
    for t, c in (("oficina", "estado_pagamento"), ("outros_gastos", "data_vencimento"),
                 ("oficina", "data_pagamento"), ("viaturas", "validade_licenca")):
        assert c in {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
