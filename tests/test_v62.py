"""Testes da v6.2: ecrã de login (perfis públicos), confirmação do gasóleo, validações e cache do service worker."""
from pathlib import Path

import pytest

from app import auth

ADMIN = "adm-teste-123"
CONTAB = "contab-teste-1"
M1 = "12-AB-34"
RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture()
def sistema(cliente):
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    entrar(cliente, ADMIN)
    assert cliente.post("/api/viaturas", json={"matricula": M1}).status_code == 201
    yield cliente
    auth.limpar_falhas()
    cliente.cookies.clear()


def entrar(c, segredo, uid=None):
    c.cookies.clear()
    corpo = {"password": segredo}
    if uid is not None:
        corpo["utilizador_id"] = uid
    r = c.post("/api/login", json=corpo)
    assert r.status_code == 200, r.text
    return r.json()


def criar(c, nome, perfil, credencial):
    r = c.post("/api/utilizadores", json={"nome": nome, "perfil": perfil, "credencial": credencial})
    assert r.status_code == 201, r.text
    return next(u for u in r.json() if u["nome"] == nome)


def gasoleo(c, **extra):
    r = c.post("/api/registos/gasoleo", json={"matricula": M1, "data": "2026-03-01", "km": 1000,
                                              "valor_sem_iva": 50, **extra})
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- perfis públicos / login
def test_perfis_publicos_so_expoem_id_nome_e_perfil(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    criar(sistema, "Conta", "contabilidade", CONTAB)
    sistema.cookies.clear()  # sem sessão: é público
    r = sistema.get("/api/auth/perfis")
    assert r.status_code == 200
    assert r.json()["auth_ativa"] is True
    lista = r.json()["perfis"]
    assert {p["nome"] for p in lista} >= {"Rui", "Conta"}
    for p in lista:
        assert set(p) == {"id", "nome", "perfil"}
    texto = r.text
    assert "hash" not in texto and "pbkdf2" not in texto.lower() and "5555" not in texto and CONTAB not in texto
    assert any(p["id"] == u["id"] for p in lista)


def test_perfis_publicos_omitem_desativados(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    assert sistema.delete(f"/api/utilizadores/{u['id']}").status_code == 200
    sistema.cookies.clear()
    assert all(p["nome"] != "Rui" for p in sistema.get("/api/auth/perfis").json()["perfis"])


def test_login_com_utilizador_escolhido(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    quem = entrar(sistema, "5555", u["id"])
    assert quem["perfil"] == "motorista" and quem["nome"] == "Rui"


def test_login_credencial_errada_da_401_com_mensagem(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    sistema.cookies.clear()
    r = sistema.post("/api/login", json={"password": "0000", "utilizador_id": u["id"]})
    assert r.status_code == 401 and "incorreta" in r.json()["detail"].lower()


def test_login_nao_aceita_credencial_de_outro_utilizador(sistema):
    a = criar(sistema, "Rui", "motorista", "5555")
    criar(sistema, "Ana", "motorista", "6666")
    sistema.cookies.clear()
    assert sistema.post("/api/login", json={"password": "6666", "utilizador_id": a["id"]}).status_code == 401


def test_bloqueio_devolve_429_com_segundos(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    sistema.cookies.clear()
    codigos = [sistema.post("/api/login", json={"password": "0000", "utilizador_id": u["id"]}).status_code
               for _ in range(auth.MAX_FALHAS + 1)]
    assert codigos[-1] == 429
    r = sistema.post("/api/login", json={"password": "5555", "utilizador_id": u["id"]})
    assert r.status_code == 429
    assert r.json()["segundos"] > 0 and "Retry-After" in r.headers


def test_credencial_do_env_continua_a_entrar_como_recurso(sistema):
    sistema.cookies.clear()
    assert entrar(sistema, ADMIN)["perfil"] == "admin"


# ---------------------------------------------------------------- confirmação do gasóleo
def test_gasoleo_traz_confirmado_por_e_motorista_deixa_de_corrigir(sistema):
    criar(sistema, "Rui", "motorista", "5555")
    criar(sistema, "Conta", "contabilidade", CONTAB)
    entrar(sistema, "5555")
    reg = gasoleo(sistema)
    assert reg.get("confirmado_por") in (None, "")
    entrar(sistema, CONTAB)
    r = sistema.post(f"/api/registos/gasoleo/{reg['id']}/confirmar")
    assert r.status_code == 200 and r.json()["confirmado_por"] == "Conta"
    entrar(sistema, "5555")
    assert sistema.put(f"/api/registos/gasoleo/{reg['id']}", json={"valor_sem_iva": 1}).status_code == 403
    assert sistema.delete(f"/api/registos/gasoleo/{reg['id']}").status_code == 403


def test_motorista_nao_pode_confirmar(sistema):
    criar(sistema, "Rui", "motorista", "5555")
    entrar(sistema, "5555")
    reg = gasoleo(sistema)
    assert sistema.post(f"/api/registos/gasoleo/{reg['id']}/confirmar").status_code == 403


def test_so_admin_retira_confirmacao(sistema):
    criar(sistema, "Conta", "contabilidade", CONTAB)
    reg = gasoleo(sistema)
    entrar(sistema, CONTAB)
    assert sistema.post(f"/api/registos/gasoleo/{reg['id']}/confirmar").status_code == 200
    assert sistema.delete(f"/api/registos/gasoleo/{reg['id']}/confirmar").status_code == 403
    entrar(sistema, ADMIN)
    r = sistema.delete(f"/api/registos/gasoleo/{reg['id']}/confirmar")
    assert r.status_code == 200 and not r.json()["confirmado_por"]


def test_confirmar_tabela_desconhecida_da_404(sistema):
    assert sistema.post("/api/registos/faturacao/1/confirmar").status_code == 404


# ---------------------------------------------------------------- validações em português
def test_valores_invalidos_dao_erro_claro_sem_traceback(cliente):
    cliente.post("/api/viaturas", json={"matricula": M1})
    base = {"matricula": M1, "data": "2026-03-01"}
    for corpo in ({**base, "valor_sem_iva": -5}, {**base, "valor_sem_iva": "nan"},
                  {**base, "valor_sem_iva": "inf"}, {**base, "data": "1999-01-01", "valor_sem_iva": 5},
                  {**base, "data": "2026-13-45", "valor_sem_iva": 5}):
        r = cliente.post("/api/registos/gasoleo", json=corpo)
        assert r.status_code in (400, 422), corpo
        assert "Traceback" not in r.text
        assert isinstance(r.json().get("detail"), (str, list))


def test_ano_fora_do_intervalo_e_recusado(cliente):
    assert cliente.get("/api/dashboard?ano=1900").status_code in (400, 422)


# ---------------------------------------------------------------- service worker
def test_service_worker_network_first_para_a_shell():
    sw = (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
    assert "kaventra-v6-2" in sw
    assert "/app.js" in sw and "no-store" in sw
