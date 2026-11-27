"""v6.17: limpeza total só na rede local, notas legais (IVA UE, Declaração Recapitulativa) e aviso do .env."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth
from app import database as db

SENHA_ZERAR = "senha-de-teste-zerar"
RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture()
def zerar_ativo(monkeypatch):
    monkeypatch.setenv("KAVENTRA_RESET_PASSWORD", SENHA_ZERAR)


def _contar(tabela):
    con = db.ligar()
    try:
        return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        con.close()


@pytest.mark.parametrize("ip, esperado", [
    ("127.0.0.1", True), ("::1", True), ("::ffff:127.0.0.1", True),
    ("192.168.1.20", True), ("10.0.0.5", True),
    ("100.101.1.2", False),   # rede Tailscale (CGNAT) — acesso externo
    ("172.16.0.4", False), ("85.240.10.1", False), ("testclient", False), ("", False), (None, False),
])
def test_ip_rede_local(ip, esperado):
    assert auth.ip_rede_local(ip) is esperado


def _zerar(c, **cab):
    return c.post("/api/sistema/zerar", json={"password": SENHA_ZERAR, "confirmacao": "ZERAR"}, headers=cab)


def _criar_viatura(c):
    assert c.post("/api/viaturas", json={"matricula": "12-AB-34", "tipo_viatura": "Pesado de Mercadorias"}).status_code == 201


@pytest.mark.parametrize("cabecalhos", [
    {"cf-connecting-ip": "85.240.10.1"},
    {"cf-ray": "8a1b2c3d4e5f-LIS"},
    {"Tailscale-Funnel-Request": "?1"},
    {"x-forwarded-for": "85.240.10.1"},
    {"x-forwarded-for": "192.168.1.5, 85.240.10.1"},
])
def test_zerar_pelo_tunel_da_403_mesmo_com_admin(cliente, zerar_ativo, cabecalhos):
    auth.definir(admin="adm-teste-123")
    auth.limpar_falhas()
    assert cliente.post("/api/login", json={"password": "adm-teste-123"}).status_code == 200
    _criar_viatura(cliente)
    r = _zerar(cliente, **cabecalhos)
    assert r.status_code == 403 and "rede local" in r.json()["detail"]
    assert _contar("viaturas") == 2  # nada apagado (12-AB-34 + GERAL)
    con = db.ligar()
    try:
        acao = con.execute("SELECT acao, detalhes FROM auditoria_log WHERE acao='ACESSO_NEGADO' ORDER BY id DESC").fetchone()
    finally:
        con.close()
    assert acao is not None and "rede local" in acao[1]


def test_zerar_de_ip_externo_da_403(tmp_path, zerar_ativo):
    from app.main import app

    db.configurar(tmp_path / "dados")
    with TestClient(app, client=("100.101.1.2", 40000)) as c:
        _criar_viatura(c)
        assert _zerar(c).status_code == 403
        assert _contar("viaturas") == 2


def test_zerar_na_rede_local_continua_a_funcionar(tmp_path, zerar_ativo):
    from app.main import app

    db.configurar(tmp_path / "dados")
    with TestClient(app, client=("192.168.1.30", 40000)) as c:
        _criar_viatura(c)
        r = _zerar(c, **{"x-forwarded-for": "192.168.1.30"})
        assert r.status_code == 200, r.text
        assert _contar("viaturas") == 1  # só GERAL reposta


class _Pedido:
    def __init__(self, cliente, servidor, cabecalhos=None):
        self.client = type("C", (), {"host": cliente})()
        self.scope = {"server": (servidor, 8000)}
        self.headers = cabecalhos or {}


@pytest.mark.parametrize("cliente, servidor, cabecalhos, esperado", [
    ("100.82.115.93", "100.82.115.93", None, True),    # o próprio PC pelo seu IP Tailscale
    ("100.101.1.2", "100.82.115.93", None, False),     # outro aparelho da tailnet
    ("100.82.115.93", "100.82.115.93", {"tailscale-funnel-request": "?1"}, False),
    ("100.82.115.93", "100.82.115.93", {"x-forwarded-for": "85.240.10.1"}, False),
    ("127.0.0.1", "127.0.0.1", None, True),
])
def test_proprio_pc_pelo_ip_tailscale(cliente, servidor, cabecalhos, esperado):
    assert auth.pedido_rede_local(_Pedido(cliente, servidor, cabecalhos)) is esperado


def test_notas_legais_e_aviso_env_na_interface():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="nota-minimos-iva-ue"' in html and "400 €" in html and "50 €" in html and "30 de setembro" in html
    assert "Declaração Recapitulativa até ao dia 20 do mês seguinte" in html
    assert 'id="aviso-chave-backup"' in html and "cópia do ficheiro <code>.env</code>" in html
    assert "rede local da empresa" in html
