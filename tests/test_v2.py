"""Testes da v2: permissões, idempotência, €/km, alertas de prazos, S/IVA e backup ZIP."""
import uuid
import zipfile
from datetime import date, timedelta

import pytest

from app import auth, backup_zip, calculos
from app import database as db
from app import relatorios

ADMIN = "adm-teste-123"
PIN = "4321"


@pytest.fixture()
def com_auth(cliente):
    auth.definir(admin=ADMIN, motorista=PIN)
    auth.limpar_falhas()
    yield cliente
    auth.limpar_falhas()
    cliente.cookies.clear()


def entrar(c, segredo):
    c.cookies.clear()
    r = c.post("/api/login", json={"password": segredo})
    assert r.status_code == 200, r.text
    return r.json()["perfil"]


# ---------------------------------------------------------------- permissões
def test_sem_sessao_da_401_mas_health_e_publico(com_auth):
    assert com_auth.get("/api/health").status_code == 200
    assert com_auth.get("/api/dashboard", params={"ano": 2026}).status_code == 401
    assert com_auth.post("/api/registos/gasoleo", json={}).status_code == 401
    s = com_auth.get("/api/sessao").json()
    assert s == {"auth_ativa": True, "perfil": None}


def test_login_errado_e_bloqueio(com_auth):
    assert com_auth.post("/api/login", json={"password": "errada"}).status_code == 401
    for _ in range(7):
        com_auth.post("/api/login", json={"password": "errada"})
    r = com_auth.post("/api/login", json={"password": ADMIN})
    assert r.status_code == 429  # bloqueado mesmo com a password certa


def test_cookie_httponly_longo(com_auth):
    r = com_auth.post("/api/login", json={"password": ADMIN})
    cab = r.headers["set-cookie"].lower()
    assert "httponly" in cab and "max-age=" in cab
    assert int(cab.split("max-age=")[1].split(";")[0]) >= 90 * 24 * 3600


def test_admin_tem_acesso_total(com_auth):
    assert entrar(com_auth, ADMIN) == "admin"
    assert com_auth.get("/api/dashboard", params={"ano": 2026}).status_code == 200
    assert com_auth.post("/api/registos/gasoleo", json={
        "matricula": "GERAL", "data": "2026-01-01", "valor_sem_iva": 1}).status_code == 400  # validação, não permissão
    assert com_auth.get("/api/alertas").status_code == 200


def test_motorista_so_lanca_gastos(com_auth):
    entrar(com_auth, ADMIN)
    com_auth.post("/api/viaturas", json={"matricula": "12-AB-34"})
    assert entrar(com_auth, PIN) == "motorista"

    for proibido in ("/api/dashboard?ano=2026", "/api/registos/faturacao", "/api/alertas",
                     "/api/efatura/pendentes", "/api/acesso"):
        assert com_auth.get(proibido).status_code == 403, proibido
    assert com_auth.post("/api/registos/faturacao", json={
        "matricula": "12-AB-34", "data": "2026-01-01", "valor_sem_iva": 1000}).status_code == 403
    assert com_auth.post("/api/viaturas", json={"matricula": "99-ZZ-99"}).status_code == 403

    for tabela in ("gasoleo", "oficina", "outros_gastos"):
        r = com_auth.post(f"/api/registos/{tabela}", json={
            "matricula": "12-AB-34", "data": "2026-02-01", "valor_final": "123,00"})
        assert r.status_code == 201, (tabela, r.text)
        assert r.json()["criado_por"] == "motorista"
    reg_id = r.json()["id"]
    # v6: o motorista corrige os seus próprios registos nas primeiras 24 h (ver tests/test_v6.py)
    assert com_auth.put(f"/api/registos/outros_gastos/{reg_id}", json={"valor_final": 1}).status_code == 200
    assert com_auth.put("/api/viaturas/12-AB-34", json={"marca": "X"}).status_code == 403

    meus = com_auth.get("/api/meus-registos")
    assert meus.status_code == 200
    itens = meus.json()
    itens = itens["itens"] if isinstance(itens, dict) else itens
    assert len(itens) == 3
    assert com_auth.get("/api/viaturas").status_code == 200


def test_logout_termina_sessao(com_auth):
    entrar(com_auth, ADMIN)
    com_auth.post("/api/logout")
    com_auth.cookies.clear()
    assert com_auth.get("/api/dashboard", params={"ano": 2026}).status_code == 401


def test_token_adulterado_rejeitado(com_auth):
    token = auth.emitir_token("motorista")
    assert auth.validar_token(token) == "motorista"
    assert auth.validar_token(token.replace("motorista", "admin", 1)) is None
    assert auth.validar_token("lixo") is None


# ---------------------------------------------------------------- idempotência
def test_client_uuid_nao_duplica(cliente):
    cliente.post("/api/viaturas", json={"matricula": "12-AB-34"})
    uid = str(uuid.uuid4())
    corpo = {"matricula": "12-AB-34", "data": "2026-03-01", "valor_final": 61.5, "client_uuid": uid}
    r1 = cliente.post("/api/registos/gasoleo", json=corpo)
    r2 = cliente.post("/api/registos/gasoleo", json=corpo)
    assert r1.status_code == 201 and r1.json()["duplicado"] is False
    assert r2.status_code == 200 and r2.json()["duplicado"] is True
    assert r1.json()["id"] == r2.json()["id"]
    con = db.ligar()
    try:
        assert con.execute("SELECT COUNT(*) FROM gasoleo WHERE client_uuid = ?", (uid,)).fetchone()[0] == 1
    finally:
        con.close()
    assert cliente.post("/api/registos/gasoleo", json={**corpo, "client_uuid": "x'; DROP"}).status_code == 400


# ---------------------------------------------------------------- €/km e S/IVA
def test_custo_por_km_e_km_percorridos():
    assert calculos.km_percorridos([{"km": 100000}, {"km": 101500}, {"km": None}]) == 1500
    assert calculos.km_percorridos([{"km": 100000}]) is None
    assert calculos.custo_por_km(750, 1500) == 0.5
    assert calculos.custo_por_km(100, 0) is None
    assert calculos.custo_por_km(None, 100) is None


def test_iva_sem_iva():
    r = calculos.iva_a_partir_final(123, 23)
    assert r["valor_sem_iva"] == 100 and r["valor_iva"] == 23
    r = calculos.iva_a_partir_sem_iva(100, 23)
    assert r["valor_final"] == 123 and r["valor_iva"] == 23
    r = calculos.iva_a_partir_final(50, 0)
    assert r["valor_sem_iva"] == 50 and r["valor_iva"] == 0


def test_dashboard_custo_km_usa_sem_iva(cliente):
    cliente.post("/api/viaturas", json={"matricula": "12-AB-34"})
    for dia, km, final in (("2026-04-01", 200000, 123), ("2026-04-20", 201000, 246)):
        cliente.post("/api/registos/gasoleo", json={
            "matricula": "12-AB-34", "data": dia, "km": km, "litros": 100, "valor_final": final, "taxa_iva": 23})
    cliente.post("/api/registos/oficina", json={
        "matricula": "12-AB-34", "data": "2026-04-10", "valor_final": 123, "taxa_iva": 23})
    dash = cliente.get("/api/dashboard", params={"ano": 2026, "mes": 4}).json()
    linha = next(ln for ln in dash["linhas"] if ln["matricula"] == "12-AB-34")
    assert linha["total_gastos"] == 400.0  # 100 + 200 + 100 S/IVA
    assert linha["km_percorridos"] == 1000
    assert linha["custo_km"] == 0.4
    assert dash["kpis"]["km_total"] == 1000 and dash["kpis"]["custo_km"] == 0.4


# ---------------------------------------------------------------- alertas
def test_alertas_prazos(con):
    hoje = date(2026, 6, 1)
    d = lambda n: (hoje + timedelta(days=n)).isoformat()  # noqa: E731
    con.execute("INSERT INTO viaturas (matricula, ativa, validade_seguro, validade_ipo, validade_iuc, validade_tacografo) "
                "VALUES ('11-AA-11', 1, ?, ?, ?, NULL)", (d(-3), d(10), d(31)))
    con.execute("INSERT INTO viaturas (matricula, ativa, validade_seguro) VALUES ('22-BB-22', 0, ?)", (d(-1),))
    con.execute("UPDATE viaturas SET validade_ipo = ? WHERE matricula = ?", (d(1), db.MATRICULA_GERAL))
    con.commit()
    alertas = relatorios.alertas_prazos(con, hoje=hoje)
    assert [(a["matricula"], a["campo"], a["estado"], a["dias"]) for a in alertas] == [
        ("11-AA-11", "validade_seguro", "expirado", -3),
        ("11-AA-11", "validade_ipo", "a_vencer", 10),
    ]


def test_viatura_guarda_prazos(cliente):
    cliente.post("/api/viaturas", json={"matricula": "12-AB-34"})
    r = cliente.put("/api/viaturas/12-AB-34", json={"validade_ipo": "2026-12-31", "validade_seguro": "31/01/2027"})
    assert r.status_code == 200, r.text
    v = next(v for v in cliente.get("/api/viaturas").json() if v["matricula"] == "12-AB-34")
    assert v["validade_ipo"] == "2026-12-31" and v["validade_seguro"] == "2027-01-31"


# ---------------------------------------------------------------- backup
def test_backup_zip(cliente, tmp_path):
    cliente.post("/api/viaturas", json={"matricula": "12-AB-34"})
    reg = cliente.post("/api/registos/gasoleo", json={"matricula": "12-AB-34", "data": "2026-01-01", "valor_sem_iva": 10}).json()
    cliente.post(f"/api/registos/gasoleo/{reg['id']}/comprovativo",
                 files={"ficheiro": ("f.jpg", b"\xff\xd8\xff foto", "image/jpeg")})
    zipf = backup_zip.criar_zip(tmp_path / "onedrive")
    assert zipf.exists() and zipf.suffix == ".zip"
    with zipfile.ZipFile(zipf) as z:
        nomes = z.namelist()
    assert "dados/transportes.db" in nomes
    assert any(n.startswith("dados/comprovativos/") for n in nomes)
