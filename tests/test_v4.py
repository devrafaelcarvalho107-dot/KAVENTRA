"""KAVENTRA v4: custos fixos, cobranças, QR Code AT, extratos, manutenção e migração."""
import io
import json
import sqlite3
from datetime import date, timedelta

import pytest

from app import custos_fixos, database as db, extratos, manutencao, qr_at, relatorios as rel

QR_23 = ("A:509999999*B:999999990*C:PT*D:FT*E:N*F:20261015*G:FT A/123*H:CSDF7T5H-123*I1:PT"
         "*I7:100.00*I8:23.00*N:23.00*O:123.00*Q:aB1c*R:1234")
QR_MISTA = ("A:501234567*B:999999990*C:PT*D:FS*E:N*F:20260301*G:FS 1/9*H:0*I1:PT"
            "*I3:10.00*I4:0.60*I7:50.00*I8:11.50*N:12.10*O:72.10")


def _viatura(c, m="12-AB-34"):
    c.post("/api/viaturas", json={"matricula": m})
    return m


# ---------------------------------------------------------------- custos fixos
def test_custos_fixos_idempotentes(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    custos_fixos.criar(con, {"categoria": "Salários / Ordenados", "valor_sem_iva": 1500, "inicio": "2026-01",
                             "dia_vencimento": 28})
    custos_fixos.criar(con, {"categoria": "Seguro Frota", "matricula": "12-AB-34", "valor_sem_iva": 100,
                             "taxa_iva": 23, "inicio": "2026-01"})
    assert custos_fixos.gerar_mes(con, 2026, 3) == {"periodo": "2026-03", "criados": 2, "existentes": 0, "fora_vigencia": 0}
    assert custos_fixos.gerar_mes(con, 2026, 3) == {"periodo": "2026-03", "criados": 0, "existentes": 2, "fora_vigencia": 0}
    rows = con.execute("SELECT * FROM outros_gastos ORDER BY valor_sem_iva").fetchall()
    assert len(rows) == 2
    assert rows[0]["valor_final"] == 123.0 and rows[0]["estado_efatura"] == "Confirmada e-Fatura"
    assert rows[1]["data"] == "2026-03-28" and rows[1]["estado_efatura"] == "Isento IVA"
    # antes do início não gera; meses futuros nunca são gerados automaticamente
    assert custos_fixos.gerar_mes(con, 2025, 12)["criados"] == 0
    assert custos_fixos.gerar_periodo(con, 2026, None, hoje=date(2026, 4, 10))["criados"] == 6  # (jan, fev, abr) x 2


def test_custos_fixos_entram_no_resultado_e_custo_km(cliente):
    m = _viatura(cliente)
    hoje = date.today()
    ini = f"{hoje.year:04d}-{hoje.month:02d}"
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": f"{ini}-01", "valor_sem_iva": 5000})
    for km in (100_000, 101_000):
        cliente.post("/api/registos/gasoleo", json={"matricula": m, "data": f"{ini}-01", "km": km,
                                                   "quantidade": 300, "valor_sem_iva": 400})
    antes = cliente.get(f"/api/dashboard?ano={hoje.year}&mes={hoje.month}").json()["kpis"]
    r = cliente.post("/api/custos-fixos", json={"categoria": "Salários / Ordenados", "valor_sem_iva": 1000,
                                                "inicio": ini})
    assert r.status_code == 201
    dash = cliente.get(f"/api/dashboard?ano={hoje.year}&mes={hoje.month}").json()
    assert dash["custos_fixos_gerados"] == 1
    k = dash["kpis"]
    assert k["resultado"] == pytest.approx(antes["resultado"] - 1000)
    assert k["gastos_total"] == pytest.approx(antes["gastos_total"] + 1000)
    assert k["custo_km_global"] == pytest.approx((800 + 1000) / 1000, abs=1e-3)
    # abrir o Dashboard de novo não duplica
    assert cliente.get(f"/api/dashboard?ano={hoje.year}&mes={hoje.month}").json()["custos_fixos_gerados"] == 0
    # botão "Gerar Custos Fixos do Mês"
    assert cliente.post("/api/custos-fixos/gerar", json={"ano": hoje.year, "mes": hoje.month}).json()["criados"] == 0
    # o lançamento do mês é editável sem mexer no modelo
    og = cliente.get("/api/registos/outros_gastos").json()["itens"][0]
    assert og["custo_fixo_id"] and og["periodo_ref"] == ini
    cliente.put(f"/api/registos/outros_gastos/{og['id']}", json={"valor_sem_iva": 1200})
    assert cliente.get("/api/custos-fixos").json()["itens"][0]["valor_sem_iva"] == 1000
    assert cliente.get(f"/api/registos/outros_gastos/{og['id']}").json()["custo_fixo_id"] == og["custo_fixo_id"]
    # categoria inválida
    assert cliente.post("/api/custos-fixos", json={"categoria": "Combustível", "valor_sem_iva": 1}).status_code == 400


# ---------------------------------------------------------------- cobranças
def test_vencimento_automatico_e_pagar(cliente):
    m = _viatura(cliente)
    r = cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2026-01-10", "valor_sem_iva": 100}).json()
    assert r["prazo_dias"] == 30 and r["data_vencimento"] == "2026-02-09" and r["estado_pagamento"] == "Pendente"
    r = cliente.put(f"/api/registos/faturacao/{r['id']}", json={"prazo_dias": 60}).json()
    assert r["data_vencimento"] == "2026-03-11"
    paga = cliente.post(f"/api/faturacao/{r['id']}/pagar").json()
    assert paga["estado_pagamento"] == "Paga" and paga["data_recebimento"] == date.today().isoformat()
    assert paga["vencida"] is False
    volta = cliente.put(f"/api/registos/faturacao/{r['id']}", json={"estado_pagamento": "Pendente"}).json()
    assert volta["data_recebimento"] is None


def test_vencidas_e_tesouraria(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    hoje = date(2026, 6, 15)

    def fat(data, valor, prazo=30, estado="Pendente", rec=None):
        venc = (date.fromisoformat(data) + timedelta(days=prazo)).isoformat()
        con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva, taxa_iva, valor_iva, valor_final, "
                    "prazo_dias, data_vencimento, estado_pagamento, data_recebimento) "
                    "VALUES ('12-AB-34', ?, ?, 23, ?, ?, ?, ?, ?, ?)",
                    (data, valor, valor * .23, valor * 1.23, prazo, venc, estado, rec))

    fat("2026-06-01", 1000)                                # dentro do prazo (vence 01/07)
    fat("2026-04-01", 500)                                 # vencida (01/05)
    fat("2026-05-01", 300, prazo=30)                       # vencida (31/05)
    fat("2026-04-15", 800, estado="Paga", rec="2026-06-03")  # recebida em junho
    fat("2026-03-01", 200, estado="Paga", rec="2026-03-30")  # recebida noutro mês
    # linha antiga sem data_vencimento (ex.: dados antes da v4) usa data + prazo
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva, valor_final) VALUES ('12-AB-34','2026-01-01',50,61.5)")
    con.execute("UPDATE faturacao SET data_vencimento = NULL WHERE valor_sem_iva = 50")

    t = rel.tesouraria(con, "2026-06-01", "2026-06-30", hoje=hoje)
    assert t["recebido"] == 800 and t["n_recebidas"] == 1
    assert t["por_receber"] == 1000
    assert t["vencidas"] == 850 and t["n_vencidas"] == 3 and t["alerta"] is True

    vencidas = rel.listar(con, "faturacao", estado="Vencidas", hoje=hoje)
    assert sorted(i["valor_sem_iva"] for i in vencidas) == [50, 300, 500]
    assert all(i["vencida"] and i["dias_atraso"] > 0 for i in vencidas)
    assert len(rel.listar(con, "faturacao", estado="Pendentes", hoje=hoje)) == 4
    assert len(rel.listar(con, "faturacao", estado="Pagas", hoje=hoje)) == 2
    with pytest.raises(ValueError):
        rel.listar(con, "faturacao", estado="Qualquer", hoje=hoje)


# ---------------------------------------------------------------- QR Code AT
def test_qr_parser():
    q = qr_at.interpretar(QR_23)
    assert q["data"] == "2026-10-15" and q["nif_emitente"] == "509999999"
    assert (q["valor_sem_iva"], q["valor_iva"], q["valor_final"], q["taxa_iva"]) == (100.0, 23.0, 123.0, 23.0)
    assert q["estado_efatura"] == "Confirmada e-Fatura" and "FT A/123" in q["referencia"]
    mista = qr_at.interpretar(QR_MISTA)
    assert mista["valor_sem_iva"] == 60.0 and mista["valor_iva"] == 12.1 and mista["taxa_mista"] is True
    assert qr_at.taxa_efetiva(100, 6) == (6.0, False) and qr_at.taxa_efetiva(100, 13.05) == (13.0, False)
    with pytest.raises(ValueError):
        qr_at.interpretar("https://exemplo.pt")
    with pytest.raises(ValueError):
        qr_at.interpretar("A:1*F:2026XX01*O:1")


def test_qr_no_registo_confirma_efatura(cliente):
    m = _viatura(cliente)
    r = cliente.post("/api/registos/oficina", json={"matricula": m, "data": "2026-01-01", "valor_final": 5,
                                                    "estado_efatura": "Pedir 2ª Via", "qr_at": QR_23}).json()
    assert r["estado_efatura"] == "Confirmada e-Fatura"
    assert (r["data"], r["valor_sem_iva"], r["valor_iva"], r["valor_final"]) == ("2026-10-15", 100, 23, 123)
    assert r["nif_emitente"] == "509999999" and r["fornecedor"] == "NIF 509999999"
    r = cliente.post("/api/registos/outros_gastos", json={"matricula": m, "categoria": "Outros",
                                                          "qr_at": QR_MISTA}).json()
    assert r["valor_final"] == 72.1 and r["valor_iva"] == 12.1 and r["estado_efatura"] == "Confirmada e-Fatura"
    g = cliente.post("/api/registos/gasoleo", json={"matricula": m, "qr_at": QR_23}).json()
    assert g["valor_final"] == 123 and g["documento_ref"].startswith("FT A/123")
    assert cliente.post("/api/qr-at/interpretar", json={"texto": QR_23}).json()["taxa_iva"] == 23


# ---------------------------------------------------------------- extratos
VIA_VERDE = (
    "Extrato Via Verde\n"
    "Matrícula;Data Saída;Hora Saída;Saída;Valor (€)\n"
    "12-AB-34;03/02/2026;08:15;A1 Porto;-12,30\n"
    "12AB34;03/02/2026;18:40;A1 Lisboa;-12,30\n"
    "99-ZZ-99;04/02/2026;09:00;A2;-5,00\n"
    "99-ZZ-99;05/02/2026;09:00;A2;-5,00\n"
)


def test_extrato_via_verde_duplicados(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    prev = extratos.processar(con, VIA_VERDE.encode("cp1252"), "vv.csv", "via_verde")
    assert prev["linha_cabecalho"] == 2 and not prev["em_falta"]
    assert set(prev["mapeamento"]) >= {"matricula", "data", "hora", "valor_final", "descricao"}
    assert con.execute("SELECT COUNT(*) FROM outros_gastos").fetchone()[0] == 0  # análise não grava
    r = extratos.processar(con, VIA_VERDE.encode("cp1252"), "vv.csv", "via_verde", prev["mapeamento"], gravar=True)
    assert r["mensagem"] == "2 registos importados com sucesso, 0 duplicados ignorados, 1 matrículas desconhecidas"
    rows = con.execute("SELECT * FROM outros_gastos").fetchall()
    assert {x["categoria"] for x in rows} == {db.CATEGORIA_PORTAGENS}
    assert rows[0]["valor_final"] == 12.3 and rows[0]["valor_sem_iva"] == 10.0
    again = extratos.processar(con, VIA_VERDE.encode("utf-8"), "vv.csv", "via_verde", prev["mapeamento"], gravar=True)
    assert again["importados"] == 0 and again["duplicados"] == 2
    assert con.execute("SELECT COUNT(*) FROM outros_gastos").fetchone()[0] == 2


def test_extrato_linhas_iguais_no_mesmo_ficheiro(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    csv_ = "matricula,data,valor\n12-AB-34,2026-02-03,5.00\n12-AB-34,2026-02-03,5.00\n"
    r = extratos.processar(con, csv_.encode(), "x.csv", "via_verde", gravar=True)
    assert r["importados"] == 2
    assert extratos.processar(con, csv_.encode(), "x.csv", "via_verde", gravar=True)["duplicados"] == 2
    h = extratos.gerar_hash("via_verde", "12ab34", "2026-02-03", 5, "")
    assert h == extratos.gerar_hash("via_verde", "12-AB-34", "2026-02-03", 5.0, "")


def test_extrato_cartao_frota_xlsx(cliente):
    from openpyxl import Workbook

    _viatura(cliente)
    wb = Workbook()
    ws = wb.active
    ws.append(["Data", "Matrícula", "Produto", "Litros", "Km", "Total", "Nº Transação"])
    ws.append([date(2026, 2, 1), "12-AB-34", "GASOLEO", 200, 150000, 300.12, "T1"])
    ws.append([date(2026, 2, 8), "12-AB-34", "ADBLUE", 20, None, 15.0, "T2"])
    buf = io.BytesIO()
    wb.save(buf)
    ficheiro = {"ficheiro": ("frota.xlsx", buf.getvalue(), "application/octet-stream")}
    prev = cliente.post("/api/importar/extrato/analisar", data={"tipo": "cartao_frota"}, files=ficheiro).json()
    assert prev["destino"] == "gasoleo" and prev["importados"] == 2
    r = cliente.post("/api/importar/extrato/confirmar", files=ficheiro,
                     data={"tipo": "cartao_frota", "mapeamento": json.dumps(prev["mapeamento"])}).json()
    assert r["importados"] == 2
    itens = cliente.get("/api/registos/gasoleo").json()["itens"]
    assert {i["produto"] for i in itens} == {"Gasóleo", "AdBlue"}
    assert any(i["km"] == 150000 and i["quantidade"] == 200 for i in itens)
    r = cliente.post("/api/importar/extrato/confirmar", files=ficheiro,
                     data={"tipo": "cartao_frota", "mapeamento": json.dumps(prev["mapeamento"])}).json()
    assert r["duplicados"] == 2 and r["importados"] == 0


def test_extrato_personalizado_oficina(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    csv_ = "Viatura;Dia;Base;IVA;Fornecedor\n12-AB-34;01-03-2026;100;23;Pneus X\n"
    r = extratos.processar(con, csv_.encode(), "p.csv", "personalizado", destino="oficina", gravar=True)
    assert r["importados"] == 1
    row = con.execute("SELECT * FROM oficina").fetchone()
    assert row["valor_final"] == 123 and row["fornecedor"] == "Pneus X" and row["data"] == "2026-03-01"
    with pytest.raises(ValueError):
        extratos.processar(con, csv_.encode(), "p.csv", "personalizado", destino="faturacao")


# ---------------------------------------------------------------- manutenção
def test_km_restantes_e_alertas(cliente):
    m = _viatura(cliente)
    cliente.post("/api/registos/gasoleo", json={"matricula": m, "data": "2026-01-01", "km": 118_000,
                                                "valor_sem_iva": 10})
    oleo = cliente.post("/api/manutencao", json={"matricula": m, "tipo_servico": "Mudança de óleo e filtros",
                                                 "km_ultima_revisao": 100_000, "intervalo_km": 20_000}).json()
    assert (oleo["km_atual"], oleo["km_proxima"], oleo["km_restantes"], oleo["alerta"]) == (118_000, 120_000, 2_000, "aviso")
    pneus = cliente.post("/api/manutencao", json={"matricula": m, "tipo_servico": "Pneus",
                                                  "km_ultima_revisao": 50_000, "intervalo_km": 60_000}).json()
    assert pneus["km_restantes"] == -8_000 and pneus["alerta"] == "urgente"
    filtro = cliente.post("/api/manutencao", json={"matricula": m, "tipo_servico": "Filtro de ar",
                                                   "km_ultima_revisao": 110_000, "intervalo_km": 30_000}).json()
    assert filtro["alerta"] == "ok"
    assert manutencao.estado(2500) == "aviso" and manutencao.estado(2501) == "ok" and manutencao.estado(0) == "urgente"
    alertas = cliente.get(f"/api/dashboard?ano=2026&mes=1").json()["alertas_manutencao"]
    assert [a["tipo_servico"] for a in alertas] == ["Pneus", "Mudança de óleo e filtros"]

    # serviço na oficina atualiza os planos escolhidos
    r = cliente.post("/api/registos/oficina", json={"matricula": m, "data": "2026-02-01", "km": 119_000,
                                                    "valor_sem_iva": 300, "atualizar_planos": [oleo["id"], pneus["id"]]})
    assert sorted(r.json()["planos_atualizados"]) == sorted([oleo["id"], pneus["id"]])
    planos = {p["id"]: p for p in cliente.get("/api/manutencao").json()["itens"]}
    assert planos[oleo["id"]]["km_ultima_revisao"] == 119_000 and planos[oleo["id"]]["km_restantes"] == 20_000
    assert planos[pneus["id"]]["data_ultima_revisao"] == "2026-02-01" and planos[pneus["id"]]["alerta"] == "ok"
    # sem km não dá para atualizar
    r = cliente.post("/api/registos/oficina", json={"matricula": m, "data": "2026-02-02", "valor_sem_iva": 1,
                                                    "atualizar_planos": [oleo["id"]]})
    assert r.status_code == 400
    assert cliente.post("/api/manutencao", json={"matricula": m, "tipo_servico": "X", "km_ultima_revisao": 1,
                                                 "intervalo_km": 0}).status_code == 400


# ---------------------------------------------------------------- permissões e migração
def test_motorista_sem_acesso_as_rotas_novas(cliente):
    from app import auth

    auth.definir(admin="adm-pass-1", motorista="1234")
    r = cliente.post("/api/login", json={"password": "1234"})
    assert r.status_code == 200
    for metodo, url in (("get", "/api/custos-fixos"), ("get", "/api/manutencao"),
                        ("post", "/api/faturacao/1/pagar"), ("post", "/api/importar/extrato/analisar")):
        assert getattr(cliente, metodo)(url).status_code == 403


def test_migracao_de_base_antiga(tmp_path):
    """BD com o esquema v2/v3 (CHECK de categorias antigo, sem colunas v4) migra sem perder dados."""
    pasta = tmp_path / "dados"
    pasta.mkdir()
    c = sqlite3.connect(pasta / "transportes.db")
    c.executescript("""
    CREATE TABLE viaturas (matricula TEXT PRIMARY KEY, descricao TEXT, ativa INTEGER NOT NULL DEFAULT 1);
    INSERT INTO viaturas VALUES ('GERAL','Geral',1), ('12-AB-34','Camião',1);
    CREATE TABLE outros_gastos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        matricula TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE,
        data DATE NOT NULL,
        categoria TEXT NOT NULL CHECK (categoria IN ('Portagens / Via Verde','Seguro','Outros')),
        descricao TEXT, valor_sem_iva REAL NOT NULL, taxa_iva REAL, valor_iva REAL, valor_final REAL,
        estado_efatura TEXT NOT NULL DEFAULT 'Confirmada e-Fatura');
    CREATE INDEX ix_outros_mat_data ON outros_gastos(matricula, data);
    INSERT INTO outros_gastos (matricula, data, categoria, valor_sem_iva, valor_final) VALUES
        ('12-AB-34','2025-05-01','Seguro',100,123), ('GERAL','2025-06-01','Outros',50,61.5);
    CREATE TABLE faturacao (id INTEGER PRIMARY KEY AUTOINCREMENT, matricula TEXT NOT NULL REFERENCES viaturas(matricula),
        data DATE NOT NULL, cliente TEXT, descricao TEXT, num_fatura TEXT, valor_sem_iva REAL NOT NULL,
        taxa_iva REAL, valor_iva REAL, valor_final REAL);
    INSERT INTO faturacao (matricula, data, valor_sem_iva, valor_final) VALUES ('12-AB-34','2025-05-10',1000,1230);
    """)
    c.commit()
    c.close()
    db.configurar(pasta)
    db.inicializar()
    db.inicializar()
    con = db.ligar()
    try:
        assert con.execute("SELECT COUNT(*), SUM(valor_final) FROM outros_gastos").fetchone()[:] == (2, 184.5)
        f = dict(con.execute("SELECT * FROM faturacao").fetchone())
        assert f["estado_pagamento"] == "Pendente" and f["data_vencimento"] == "2025-06-09"
        con.execute("INSERT INTO outros_gastos (matricula, data, categoria, valor_sem_iva) "
                    "VALUES ('GERAL','2026-01-01','Segurança Social (TSU)',10)")
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("SELECT name FROM sqlite_master WHERE name = 'ix_outros_mat_data'").fetchone()
    finally:
        con.close()


# ---------------------------------------------------------------- vigilante (watchdog)
def test_vigilante_reinicia_tunel_apos_duas_falhas(tmp_path):
    from app import vigilante

    log = vigilante.configurar_log(tmp_path / "servidor.log")
    estado = {"local": True, "publico": False}
    reinicios = []

    def verificar(url, timeout):
        assert timeout in (5, vigilante.TIMEOUT_PUBLICO_S)
        return estado["local"] if url.startswith("http://localhost") else estado["publico"]

    v = vigilante.Vigilante("http://localhost:8000", lambda: "https://pc.exemplo.ts.net",
                            lambda: reinicios.append(1), log, verificar=verificar)
    assert v.verificar_uma_vez() == "publico_falhou"
    assert v.verificar_uma_vez() == "tunel_reiniciado" and reinicios == [1]
    estado["publico"] = True
    assert v.verificar_uma_vez() == "ok" and v.falhas_publico == 0
    estado["local"] = False
    assert v.verificar_uma_vez() == "local_falhou" and reinicios == [1]  # sem API local não mexe no túnel
    sem_tunel = vigilante.Vigilante("http://localhost:8000", lambda: None, lambda: reinicios.append(1), log,
                                    verificar=lambda u, t: True)
    assert sem_tunel.verificar_uma_vez() == "sem_tunel"
    for h in log.handlers:
        h.flush()
    texto = (tmp_path / "servidor.log").read_text(encoding="utf-8")
    assert "Túnel reiniciado" in texto and "A API local não responde" in texto
    h = next(h for h in log.handlers if getattr(h, "baseFilename", "").endswith("servidor.log"))
    assert h.maxBytes == 5 * 1024 * 1024 and h.backupCount == 3
    log.removeHandler(h)
    h.close()


# ---------------------------------------------------------------- Excel
def test_excel_pagamentos_manutencao_e_custos_fixos(con):
    from openpyxl import load_workbook

    from app.excel import gerar_excel

    con.execute("INSERT INTO viaturas (matricula) VALUES ('12-AB-34')")
    con.execute("INSERT INTO gasoleo (matricula, data, km, quantidade, valor_sem_iva, taxa_iva, valor_iva, valor_final) "
                "VALUES ('12-AB-34', '2026-02-01', 98000, 100, 150, 23, 34.5, 184.5)")
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva, taxa_iva, valor_iva, valor_final, prazo_dias, "
                "data_vencimento, estado_pagamento) VALUES ('12-AB-34', '2026-01-05', 1000, 23, 230, 1230, 30, "
                "'2026-02-04', 'Pendente')")
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva, taxa_iva, valor_iva, valor_final, prazo_dias, "
                "data_vencimento, estado_pagamento, data_recebimento) VALUES ('12-AB-34', '2026-01-10', 500, 23, 115, "
                "615, 30, '2026-02-09', 'Paga', '2026-02-01')")
    manutencao.criar(con, {"matricula": "12-AB-34", "tipo_servico": "Mudança de óleo", "km_ultima_revisao": 70000,
                           "intervalo_km": 30000})
    custos_fixos.criar(con, {"categoria": "Salários / Ordenados", "valor_sem_iva": 1500, "inicio": "2026-01"})

    wb = load_workbook(io.BytesIO(gerar_excel(con, 2026, 1)))
    ws = wb["FATURACAO"]
    cab = [c.value for c in ws[1]]
    assert cab[-4:] == ["Prazo (dias)", "Vencimento", "Estado Pagamento", "Data Recebimento"]
    estados = sorted(ws.cell(row=r, column=cab.index("Estado Pagamento") + 1).value for r in (2, 3))
    assert estados[0] == "Paga" and estados[1].startswith("Vencida (")

    m = wb["MANUTENCAO"]
    assert m["C2"].value == "Mudança de óleo" and m["H2"].value == 98000
    assert m["I2"].value == "=G2-H2" and m["J2"].value.startswith("Aviso")

    cf = wb["CUSTOS_FIXOS"]
    assert cf["B2"].value == "Salários / Ordenados" and cf["D2"].value == 1500
    assert cf["A3"].value == "TOTAL MENSAL (ativos)"


# ---------------------------------------------------------------- custos fixos: regime de IVA por categoria
ISENTAS = ("Salários / Ordenados", "Segurança Social (TSU)", "Crédito / Financiamento Viatura", "Seguro Frota")
SUJEITAS_23 = ("Leasing / ALD Viatura", "Instalações / Escritório", "Outros Fixos")


def test_categorias_custos_fixos_e_regras_no_config(cliente):
    cfg = cliente.get("/api/config").json()
    assert cfg["categorias_fixos"] == list(db.CATEGORIAS_FIXOS)
    assert set(cfg["categorias_fixos"]) == set(ISENTAS) | set(SUJEITAS_23)
    assert "Leasing / Crédito Viatura" not in cfg["categorias_fixos"]  # separada em Leasing/ALD e Crédito
    assert cfg["categorias_fixos_antigas"] == ["Leasing / Crédito Viatura"]
    regras = cfg["regras_custos_fixos"]
    for cat in cfg["categorias_fixos"]:
        assert regras[cat]["exemplo"].startswith("ex: ")
    assert regras["Salários / Ordenados"]["exemplo"] == "ex: Salário Motorista João + Subsídio Alimentação"
    for cat in ("Salários / Ordenados", "Segurança Social (TSU)", "Instalações / Escritório"):
        assert regras[cat]["matricula"] == "GERAL"
    for cat in ("Leasing / ALD Viatura", "Crédito / Financiamento Viatura", "Seguro Frota"):
        assert regras[cat]["matricula"] == "viatura"


@pytest.mark.parametrize("categoria", ISENTAS)
def test_custo_fixo_isento_por_omissao(con, categoria):
    c = custos_fixos.criar(con, {"categoria": categoria, "valor_sem_iva": "1.250,00", "data_inicio": "2026-01-01"})
    assert (c["taxa_iva"], c["valor_iva"], c["valor_sem_iva"], c["valor_final"]) == (0, 0, 1250, 1250)
    custos_fixos.gerar_mes(con, int(c["inicio"][:4]), int(c["inicio"][5:]))
    o = con.execute("SELECT * FROM outros_gastos WHERE custo_fixo_id = ?", (c["id"],)).fetchone()
    assert o["valor_final"] == o["valor_sem_iva"] == 1250 and o["estado_efatura"] == "Isento IVA"


@pytest.mark.parametrize("categoria", SUJEITAS_23)
def test_custo_fixo_sujeito_a_23_por_omissao(con, categoria):
    c = custos_fixos.criar(con, {"categoria": categoria, "valor_sem_iva": 450, "data_inicio": "2026-01-01"})
    assert (c["taxa_iva"], c["valor_sem_iva"], c["valor_iva"], c["valor_final"]) == (23, 450, 103.5, 553.5)


def test_custo_fixo_regime_escolhido_manda_sobre_a_categoria(cliente):
    _viatura(cliente)
    # valor C/ IVA: o servidor calcula o S/ IVA pelo método inverso
    r = cliente.post("/api/custos-fixos", json={"categoria": "Leasing / ALD Viatura", "matricula": "12-AB-34",
                                                "valor_final": 553.5, "taxa_iva": 23, "data_inicio": "2026-01-01"})
    assert r.status_code == 201
    c = r.json()
    assert (c["valor_sem_iva"], c["valor_iva"], c["valor_final"]) == (450, 103.5, 553.5)
    # leasing marcado à mão como isento
    r = cliente.post("/api/custos-fixos", json={"categoria": "Leasing / ALD Viatura", "valor_sem_iva": 300,
                                                "taxa_iva": 0, "data_inicio": "2026-01-01"})
    assert (r.json()["taxa_iva"], r.json()["valor_final"]) == (0, 300)
    # seguro (isento por omissão) passado a 23 %
    r = cliente.post("/api/custos-fixos", json={"categoria": "Seguro Frota", "valor_sem_iva": 100, "taxa_iva": 23,
                                                "data_inicio": "2026-01-01"})
    assert r.json()["valor_final"] == 123
    # editar: passar de 23 % a isento, e depois a 23 % indicando o valor C/ IVA
    r = cliente.put(f"/api/custos-fixos/{c['id']}", json={"taxa_iva": 0, "valor_sem_iva": 500})
    assert (r.json()["taxa_iva"], r.json()["valor_iva"], r.json()["valor_final"]) == (0, 0, 500)
    r = cliente.put(f"/api/custos-fixos/{c['id']}", json={"taxa_iva": 23, "valor_final": 615})
    assert (r.json()["valor_sem_iva"], r.json()["valor_final"]) == (500, 615)
    assert cliente.post("/api/custos-fixos", json={"categoria": "Outros Fixos", "valor_sem_iva": 1,
                                                   "taxa_iva": 150}).status_code == 400


def test_categoria_antiga_leasing_credito_continua_valida(tmp_path):
    """BD da v4.0: CHECK com a categoria antiga 'Leasing / Crédito Viatura' (e '(TSU)' com parênteses)."""
    antigas = ("'Salários / Ordenados','Segurança Social (TSU)','Leasing / Crédito Viatura','Seguro Frota',"
               "'Instalações / Escritório','Outros Fixos'")
    pasta = tmp_path / "dados"
    pasta.mkdir()
    c = sqlite3.connect(pasta / "transportes.db")
    c.executescript(f"""
    CREATE TABLE viaturas (matricula TEXT PRIMARY KEY, descricao TEXT, ativa INTEGER NOT NULL DEFAULT 1);
    INSERT INTO viaturas VALUES ('GERAL','Geral',1), ('12-AB-34','Camião',1);
    CREATE TABLE outros_gastos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        matricula TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE,
        data DATE NOT NULL,
        categoria TEXT NOT NULL CHECK (categoria IN ('Portagens / Via Verde','Seguro','Outros',{antigas})),
        descricao TEXT, valor_sem_iva REAL NOT NULL, taxa_iva REAL, valor_iva REAL, valor_final REAL,
        estado_efatura TEXT NOT NULL DEFAULT 'Confirmada e-Fatura');
    CREATE TABLE custos_fixos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        matricula TEXT NOT NULL DEFAULT 'GERAL' REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
        categoria TEXT NOT NULL CHECK (categoria IN ({antigas})),
        descricao TEXT, valor_sem_iva REAL NOT NULL CHECK (valor_sem_iva >= 0), taxa_iva REAL NOT NULL DEFAULT 0.0,
        valor_iva REAL, valor_final REAL,
        dia_vencimento INTEGER NOT NULL DEFAULT 1 CHECK (dia_vencimento BETWEEN 1 AND 28),
        ativo INTEGER NOT NULL DEFAULT 1, inicio TEXT, criado_em TEXT);
    INSERT INTO custos_fixos (matricula, categoria, descricao, valor_sem_iva, taxa_iva, valor_iva, valor_final, inicio)
        VALUES ('12-AB-34', 'Leasing / Crédito Viatura', 'Leasing camião', 450, 23, 103.5, 553.5, '2026-01');
    INSERT INTO outros_gastos (matricula, data, categoria, valor_sem_iva, taxa_iva, valor_iva, valor_final)
        VALUES ('12-AB-34', '2026-01-01', 'Leasing / Crédito Viatura', 450, 23, 103.5, 553.5);
    """)
    c.commit()
    c.close()
    db.configurar(pasta)
    db.inicializar()
    db.inicializar()
    con = db.ligar()
    try:
        assert con.execute("SELECT COUNT(*) FROM custos_fixos").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM outros_gastos").fetchone()[0] == 1
        antigo = custos_fixos.listar(con)["itens"][0]
        assert antigo["categoria"] == "Leasing / Crédito Viatura" and antigo["valor_final"] == 553.5
        # o registo antigo pode ser editado mantendo a categoria, e gera meses normalmente
        assert custos_fixos.editar(con, antigo["id"], {"descricao": "Leasing camião 2"})["categoria"] == antigo["categoria"]
        assert custos_fixos.gerar_mes(con, 2026, 2)["criados"] == 1
        # ...e pode passar para uma das categorias novas (que a BD migrada já aceita)
        assert custos_fixos.editar(con, antigo["id"], {"categoria": "Leasing / ALD Viatura"})["taxa_iva"] == 23
        assert custos_fixos.criar(con, {"categoria": "Crédito / Financiamento Viatura", "valor_sem_iva": 800,
                                         "data_inicio": "2026-01-01"})
        con.execute("INSERT INTO outros_gastos (matricula, data, categoria, valor_sem_iva) "
                    "VALUES ('GERAL','2026-03-01','Crédito / Financiamento Viatura',10)")
        # mas já não se criam custos novos com a categoria antiga
        with pytest.raises(ValueError):
            custos_fixos.criar(con, {"categoria": "Leasing / Crédito Viatura", "valor_sem_iva": 1})
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        con.close()
