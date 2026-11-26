"""Testes da v6.3: vigência dos custos fixos (data_inicio/data_fim), geração de meses em falta e cache do SW."""
from datetime import date
from pathlib import Path


from app import custos_fixos
from app import database as db

RAIZ = Path(__file__).resolve().parent.parent
BASE = {"categoria": "Salários / Ordenados", "valor_sem_iva": 1000}


def _meses(con, cid):
    return [r[0] for r in con.execute(
        "SELECT periodo_ref FROM outros_gastos WHERE custo_fixo_id = ? ORDER BY periodo_ref", (cid,))]


# ---------------------------------------------------------------- criação e validação
def test_criar_com_data_inicio_e_data_fim(cliente):
    r = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-01-01", "data_fim": "2028-12-31"})
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["data_inicio"], c["data_fim"], c["inicio"]) == ("2026-01-01", "2028-12-31", "2026-01")


def test_data_fim_vazia_e_continuo(cliente):
    c = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-01-01", "data_fim": ""}).json()
    assert c["data_fim"] is None


def test_data_inicio_e_obrigatoria(cliente):
    r = cliente.post("/api/custos-fixos", json=BASE)
    assert r.status_code == 400 and "início" in r.json()["detail"].lower()


def test_data_fim_anterior_ao_inicio_e_recusada(cliente):
    r = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-06-01", "data_fim": "2026-05-31"})
    assert r.status_code == 400 and "anterior" in r.json()["detail"].lower()
    assert cliente.get("/api/custos-fixos").json()["itens"] == []


def test_editar_tambem_valida_as_datas(cliente):
    c = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-01-01"}).json()
    r = cliente.put(f"/api/custos-fixos/{c['id']}", json={"data_fim": "2025-12-31"})
    assert r.status_code == 400
    r = cliente.put(f"/api/custos-fixos/{c['id']}", json={"data_fim": "2026-12-31"})
    assert r.status_code == 200 and r.json()["data_fim"] == "2026-12-31"


def test_data_invalida_da_erro_claro(cliente):
    r = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-13-45"})
    assert r.status_code == 400 and "Traceback" not in r.text


def test_inicio_antigo_aaaa_mm_continua_a_funcionar(con):
    c = custos_fixos.criar(con, {**BASE, "inicio": "2026-03"})
    assert (c["data_inicio"], c["inicio"]) == ("2026-03-01", "2026-03")


# ---------------------------------------------------------------- geração do mês respeita a vigência
def test_gerar_mes_ignora_nao_iniciados_e_terminados(con):
    custos_fixos.criar(con, {**BASE, "descricao": "Contínuo", "data_inicio": "2026-01-01"})
    custos_fixos.criar(con, {**BASE, "descricao": "Futuro", "data_inicio": "2026-07-01"})
    custos_fixos.criar(con, {**BASE, "descricao": "Acabou", "data_inicio": "2026-01-01", "data_fim": "2026-04-30"})
    custos_fixos.criar(con, {**BASE, "descricao": "Termina em junho", "data_inicio": "2026-01-15",
                             "data_fim": "2026-06-10"})
    r = custos_fixos.gerar_mes(con, 2026, 6)
    assert r == {"periodo": "2026-06", "criados": 2, "existentes": 0, "fora_vigencia": 2}
    r = custos_fixos.gerar_mes(con, 2026, 6)
    assert (r["criados"], r["existentes"], r["fora_vigencia"]) == (0, 2, 2)
    # mês de início e mês de fim contam (comparação por AAAA-MM)
    assert custos_fixos.gerar_mes(con, 2026, 7)["criados"] == 2  # Contínuo + Futuro (Termina em junho já acabou)
    assert custos_fixos.gerar_mes(con, 2026, 1)["criados"] == 3  # Contínuo + Acabou + Termina em junho


def test_gerar_mes_via_api_devolve_fora_vigencia(cliente):
    cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-01-01"})
    cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-09-01"})
    r = cliente.post("/api/custos-fixos/gerar", json={"ano": 2026, "mes": 3}).json()
    assert (r["criados"], r["fora_vigencia"]) == (1, 1)


# ---------------------------------------------------------------- gerar meses em falta
def test_gerar_meses_em_falta_sem_duplicados(con):
    hoje = date(2026, 5, 20)
    c = custos_fixos.criar(con, {**BASE, "data_inicio": "2026-01-01"})
    custos_fixos.gerar_mes(con, 2026, 3)  # um mês já lançado
    r = custos_fixos.gerar_meses_em_falta(con, c["id"], hoje)
    assert r["meses"] == ["2026-01", "2026-02", "2026-04", "2026-05"] and r["criados"] == 4
    assert _meses(con, c["id"]) == ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05"]
    assert custos_fixos.gerar_meses_em_falta(con, c["id"], hoje)["criados"] == 0  # idempotente
    assert len(_meses(con, c["id"])) == 5


def test_gerar_meses_em_falta_para_no_data_fim(con):
    hoje = date(2026, 12, 1)
    c = custos_fixos.criar(con, {**BASE, "data_inicio": "2026-02-10", "data_fim": "2026-04-05"})
    r = custos_fixos.gerar_meses_em_falta(con, c["id"], hoje)
    assert r["meses"] == ["2026-02", "2026-03", "2026-04"]


def test_gerar_meses_em_falta_nunca_lanca_meses_futuros(con):
    hoje = date(2026, 5, 20)
    c = custos_fixos.criar(con, {**BASE, "data_inicio": "2026-03-01"})  # contínuo
    assert custos_fixos.gerar_meses_em_falta(con, c["id"], hoje)["meses"] == ["2026-03", "2026-04", "2026-05"]
    futuro = custos_fixos.criar(con, {**BASE, "data_inicio": "2027-01-01"})
    assert custos_fixos.gerar_meses_em_falta(con, futuro["id"], hoje)["criados"] == 0


def test_gerar_meses_em_falta_via_api_e_inexistente_da_404(cliente):
    c = cliente.post("/api/custos-fixos", json={**BASE, "data_inicio": "2026-01-01"}).json()
    r = cliente.post(f"/api/custos-fixos/{c['id']}/gerar-em-falta")
    assert r.status_code == 200 and r.json()["criados"] >= 1
    assert cliente.post(f"/api/custos-fixos/{c['id']}/gerar-em-falta").json()["criados"] == 0
    assert cliente.post("/api/custos-fixos/9999/gerar-em-falta").status_code == 404


def test_listar_traz_estado_de_vigencia_e_meses_em_falta(cliente):
    hoje = date.today()
    cliente.post("/api/custos-fixos", json={**BASE, "descricao": "A", "data_inicio": "2020-01-01"})
    cliente.post("/api/custos-fixos", json={**BASE, "descricao": "B", "data_inicio": f"{hoje.year + 1}-01-01"})
    cliente.post("/api/custos-fixos", json={**BASE, "descricao": "C", "data_inicio": "2020-01-01",
                                            "data_fim": "2020-12-31"})
    itens = {i["descricao"]: i for i in cliente.get("/api/custos-fixos").json()["itens"]}
    assert itens["A"]["estado_vigencia"] == "Ativo" and itens["A"]["meses_em_falta"] > 0
    assert itens["B"]["estado_vigencia"] == "Agendado" and itens["B"]["meses_em_falta"] == 0
    assert itens["C"]["estado_vigencia"] == "Terminado" and itens["C"]["meses_em_falta"] == 12


# ---------------------------------------------------------------- migração de BDs existentes
def test_migracao_preenche_data_inicio_dos_custos_antigos(tmp_path):
    import sqlite3
    pasta = tmp_path / "dados"
    db.configurar(pasta)
    db.inicializar()
    con = db.ligar()
    try:
        con.execute("INSERT INTO custos_fixos (matricula, categoria, valor_sem_iva, taxa_iva, valor_iva, valor_final, "
                    "dia_vencimento, ativo, inicio, criado_em) VALUES ('GERAL','Seguro Frota',100,0,0,100,1,1,"
                    "'2025-08','2025-08-14T10:00:00')")
        con.execute("UPDATE custos_fixos SET data_inicio = NULL, data_fim = NULL")
        db.migrar(con)
        row = con.execute("SELECT data_inicio, data_fim FROM custos_fixos").fetchone()
        assert (row["data_inicio"], row["data_fim"]) == ("2025-08-01", None)
        assert isinstance(con, sqlite3.Connection)
    finally:
        con.close()


# ---------------------------------------------------------------- service worker
def test_service_worker_cache_v6_3():
    sw = (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
    assert "kaventra-v6-" in sw


def test_leitor_qr_pede_alta_resolucao_e_foco_continuo():
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    assert "focusMode" in js and "continuous" in js
    assert "ideal: 1920" in js
    assert "trocarCamara" in js
