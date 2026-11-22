"""Testes da v6: utilizadores na base de dados, três perfis, revogação instantânea e auditoria."""
from datetime import datetime, timedelta

import pytest

from app import auth, backup_zip
from app import database as db

ADMIN = "adm-teste-123"
CONTAB = "contab-teste-1"
M1, M2 = "12-AB-34", "56-CD-78"


@pytest.fixture()
def sistema(cliente):
    """Autenticação ligada, administrador do .env e duas viaturas."""
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    entrar(cliente, ADMIN)
    for m in (M1, M2):
        assert cliente.post("/api/viaturas", json={"matricula": m}).status_code == 201
    yield cliente
    auth.limpar_falhas()
    cliente.cookies.clear()


def entrar(c, segredo):
    c.cookies.clear()
    r = c.post("/api/login", json={"password": segredo})
    assert r.status_code == 200, r.text
    return r.json()


def criar(c, nome, perfil, credencial, viaturas=None):
    corpo = {"nome": nome, "perfil": perfil, "credencial": credencial}
    if viaturas is not None:
        corpo["viaturas_permitidas"] = viaturas
    r = c.post("/api/utilizadores", json=corpo)
    assert r.status_code == 201, r.text
    return next(u for u in r.json() if u["nome"] == nome)


def lancar(c, tabela="outros_gastos", matricula=M1, **extra):
    r = c.post(f"/api/registos/{tabela}", json={"matricula": matricula, "data": "2026-03-01",
                                                "valor_final": "123,00", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def linhas(sql, *params):
    con = db.ligar()
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


# ---------------------------------------------------------------- tabela e credenciais
def test_utilizadores_guardam_hash_e_nunca_devolvem_credenciais(sistema):
    u = criar(sistema, "Rui", "motorista", "5555", [M1])
    assert not any(k in u for k in ("credencial", "credencial_hash", "pin", "pin_hash"))
    linha = linhas("SELECT * FROM utilizadores WHERE nome = 'Rui'")[0]
    assert linha["credencial_hash"].startswith("pbkdf2$") and "5555" not in linha["credencial_hash"]
    assert linha["viaturas_permitidas"] == M1 and linha["ativo"] == 1 and linha["token_version"] == 1


def test_validacoes_de_criacao(sistema):
    criar(sistema, "Rui", "motorista", "5555")
    mau = lambda **kw: sistema.post("/api/utilizadores", json=kw).status_code  # noqa: E731
    assert mau(nome="rui", perfil="motorista", credencial="6666") == 400          # nome repetido
    assert mau(nome="Ana", perfil="motorista", credencial="5555") == 400          # PIN repetido
    assert mau(nome="Ana", perfil="motorista", credencial="12") == 400            # PIN curto
    assert mau(nome="Ana", perfil="contabilidade", credencial="curta") == 400     # password curta
    assert mau(nome="Ana", perfil="chefe", credencial="12345678") == 400          # perfil inválido
    assert mau(nome="Ana", perfil="motorista", credencial="7777", viaturas_permitidas=["99-ZZ-99"]) == 400
    assert mau(nome="Ana", perfil="motorista", credencial="7777", viaturas_permitidas=["GERAL"]) == 400


def test_so_o_admin_gere_utilizadores(sistema):
    criar(sistema, "Conta", "contabilidade", CONTAB)
    criar(sistema, "Rui", "motorista", "5555")
    for segredo in (CONTAB, "5555"):
        entrar(sistema, segredo)
        assert sistema.get("/api/utilizadores").status_code == 403
        assert sistema.get("/api/auditoria").status_code == 403
        assert sistema.post("/api/utilizadores", json={"nome": "X", "perfil": "admin",
                                                       "credencial": "12345678"}).status_code == 403


def test_ultimo_admin_da_bd_nao_se_desativa(cliente):
    auth.definir()  # sem administrador no .env
    try:
        auth.limpar_falhas()
        con = db.ligar()
        con.execute("INSERT INTO utilizadores (nome, perfil, credencial_hash) VALUES ('Dono', 'admin', ?)",
                    (auth.hash_pin("dono-12345"),))
        con.commit()
        con.close()
        assert auth.ativa()
        entrar(cliente, "dono-12345")
        uid = linhas("SELECT id FROM utilizadores WHERE nome = 'Dono'")[0]["id"]
        assert cliente.delete(f"/api/utilizadores/{uid}").status_code == 400
        assert cliente.put(f"/api/utilizadores/{uid}", json={"ativo": False}).status_code == 400
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


# ---------------------------------------------------------------- contabilidade
def test_contabilidade_le_exporta_mas_nao_administra(sistema):
    criar(sistema, "Conta", "contabilidade", CONTAB)
    reg = lancar(sistema, "oficina", estado_efatura="Pedir 2ª Via")
    fat = sistema.post("/api/registos/faturacao", json={"matricula": M1, "data": "2026-03-01",
                                                        "valor_sem_iva": 100}).json()
    assert entrar(sistema, CONTAB)["perfil"] == "contabilidade"

    for ok in ("/api/dashboard?ano=2026", "/api/registos/faturacao", "/api/registos/gasoleo", "/api/alertas",
               "/api/viaturas", "/api/impostos/irc?ano=2026", "/api/efatura/pendentes"):
        assert sistema.get(ok).status_code == 200, ok
    assert sistema.get("/api/exportar/contabilidade?ano=2026&mes=3").status_code == 200
    for proibido in ("/api/utilizadores", "/api/auditoria", "/api/backups", "/api/acesso"):
        assert sistema.get(proibido).status_code == 403, proibido

    # só pode mudar o estado e-Fatura; valores já lançados ficam intactos
    r = sistema.put(f"/api/registos/oficina/{reg['id']}", json={"estado_efatura": "Confirmada e-Fatura"})
    assert r.status_code == 200 and r.json()["estado_efatura"] == "Confirmada e-Fatura"
    assert r.json()["confirmado_por"] == "Conta"
    assert sistema.put(f"/api/registos/oficina/{reg['id']}", json={"valor_final": 1}).status_code == 403
    assert sistema.put(f"/api/registos/oficina/{reg['id']}", json={
        "estado_efatura": "Confirmada e-Fatura", "valor_final": 1}).status_code == 403
    assert linhas("SELECT valor_final FROM oficina WHERE id = ?", reg["id"])[0]["valor_final"] == 123

    # marcar fatura paga, mas não apagar nem criar registos
    assert sistema.post(f"/api/faturacao/{fat['id']}/pagar").status_code == 200
    assert sistema.delete(f"/api/registos/oficina/{reg['id']}").status_code == 403
    assert sistema.delete(f"/api/registos/faturacao/{fat['id']}").status_code == 403
    assert sistema.post("/api/registos/oficina", json={"matricula": M1, "data": "2026-03-01",
                                                       "valor_final": 5}).status_code == 403
    # sem restauro, sem configuração, sem viaturas
    assert sistema.post("/api/backups/restaurar", json={"nome": "x.zip"}).status_code == 403
    assert sistema.post("/api/viaturas", json={"matricula": "99-ZZ-99"}).status_code == 403
    assert sistema.put("/api/configuracoes", json={"taxa_tributacao_autonoma": 20}).status_code == 403


# ---------------------------------------------------------------- motorista
def test_motorista_so_ve_e_lanca_nas_viaturas_permitidas(sistema):
    criar(sistema, "Rui", "motorista", "5555", [M1])
    criar(sistema, "Zé", "motorista", "6666")  # '*'
    entrar(sistema, "5555")
    assert [v["matricula"] for v in sistema.get("/api/viaturas").json()] == [M1]
    assert sistema.post("/api/registos/gasoleo", json={"matricula": M2, "data": "2026-03-01",
                                                       "valor_final": 50}).status_code == 403
    assert sistema.post("/api/registos/outros_gastos", json={"matricula": "GERAL", "data": "2026-03-01",
                                                             "valor_final": 50}).status_code == 403
    assert sistema.post("/api/registos/gasoleo", json={"matricula": M1, "data": "2026-03-01",
                                                       "valor_final": 50}).status_code == 201
    entrar(sistema, "6666")
    assert {v["matricula"] for v in sistema.get("/api/viaturas").json()} == {M1, M2}


def test_motorista_corrige_so_os_seus_registos_em_24h(sistema):
    criar(sistema, "Rui", "motorista", "5555", [M1])
    criar(sistema, "Zé", "motorista", "6666")
    entrar(sistema, "5555")
    meu = lancar(sistema)
    entrar(sistema, "6666")
    assert sistema.put(f"/api/registos/outros_gastos/{meu['id']}", json={"valor_final": 1}).status_code == 403
    assert sistema.delete(f"/api/registos/outros_gastos/{meu['id']}").status_code == 403
    assert sistema.get(f"/api/registos/outros_gastos/{meu['id']}").status_code == 403

    entrar(sistema, "5555")
    meus = sistema.get("/api/meus-registos").json()
    itens = meus["itens"] if isinstance(meus, dict) else meus
    assert itens[0]["editavel"] is True and itens[0]["editavel_ate"]
    assert sistema.put(f"/api/registos/outros_gastos/{meu['id']}", json={"valor_final": 99}).status_code == 200
    # não escolhe uma matrícula que não lhe foi atribuída
    assert sistema.put(f"/api/registos/outros_gastos/{meu['id']}", json={"matricula": M2}).status_code == 403

    # passadas 24 h fica bloqueado
    antigo = (datetime.now() - timedelta(hours=25)).isoformat(timespec="seconds")
    con = db.ligar()
    con.execute("UPDATE outros_gastos SET criado_em = ? WHERE id = ?", (antigo, meu["id"]))
    con.commit()
    con.close()
    assert sistema.put(f"/api/registos/outros_gastos/{meu['id']}", json={"valor_final": 1}).status_code == 403
    assert sistema.delete(f"/api/registos/outros_gastos/{meu['id']}").status_code == 403
    itens = sistema.get("/api/meus-registos").json()
    itens = itens["itens"] if isinstance(itens, dict) else itens
    assert itens[0]["editavel"] is False


def test_motorista_nao_corrige_depois_da_contabilidade_confirmar(sistema):
    criar(sistema, "Rui", "motorista", "5555")
    criar(sistema, "Conta", "contabilidade", CONTAB)
    entrar(sistema, "5555")
    reg = lancar(sistema, "oficina")
    entrar(sistema, CONTAB)
    assert sistema.put(f"/api/registos/oficina/{reg['id']}", json={"estado_efatura": "Confirmada e-Fatura"}).status_code == 200
    entrar(sistema, "5555")
    assert sistema.put(f"/api/registos/oficina/{reg['id']}", json={"valor_final": 1}).status_code == 403
    assert sistema.delete(f"/api/registos/oficina/{reg['id']}").status_code == 403


def test_motorista_apaga_o_proprio_registo(sistema):
    criar(sistema, "Rui", "motorista", "5555")
    entrar(sistema, "5555")
    reg = lancar(sistema)
    assert sistema.delete(f"/api/registos/outros_gastos/{reg['id']}").status_code == 200
    assert linhas("SELECT id FROM outros_gastos WHERE id = ?", reg["id"]) == []


# ---------------------------------------------------------------- revogação instantânea
def _cookie(c):
    return c.cookies.get(auth.COOKIE)


def test_alterar_pin_termina_a_sessao_antiga(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    entrar(sistema, "5555")
    antigo = _cookie(sistema)
    assert sistema.get("/api/meus-registos").status_code == 200

    entrar(sistema, ADMIN)
    r = sistema.put(f"/api/utilizadores/{u['id']}", json={"credencial": "7788"})
    assert r.status_code == 200
    assert linhas("SELECT token_version FROM utilizadores WHERE id = ?", u["id"])[0]["token_version"] == 2

    sistema.cookies.clear()
    sistema.cookies.set(auth.COOKIE, antigo)
    assert sistema.get("/api/meus-registos").status_code == 401
    assert sistema.post("/api/login", json={"password": "5555"}).status_code == 401
    assert sistema.post("/api/login", json={"password": "7788"}).status_code == 200


def test_terminar_sessoes_e_desativar(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    entrar(sistema, "5555")
    antigo = _cookie(sistema)

    entrar(sistema, ADMIN)
    assert sistema.post(f"/api/utilizadores/{u['id']}/terminar-sessoes").status_code == 200
    sistema.cookies.clear()
    sistema.cookies.set(auth.COOKIE, antigo)
    assert sistema.get("/api/meus-registos").status_code == 401
    novo = entrar(sistema, "5555")  # o PIN continua válido: só as sessões caíram
    assert novo["nome"] == "Rui"
    ativo = _cookie(sistema)
    assert sistema.get("/api/meus-registos").status_code == 200

    entrar(sistema, ADMIN)
    assert sistema.put(f"/api/utilizadores/{u['id']}", json={"ativo": False}).status_code == 200
    sistema.cookies.clear()
    sistema.cookies.set(auth.COOKIE, ativo)
    assert sistema.get("/api/meus-registos").status_code == 401  # desativado: cai no pedido seguinte
    assert sistema.post("/api/login", json={"password": "5555"}).status_code == 401

    entrar(sistema, ADMIN)
    assert sistema.put(f"/api/utilizadores/{u['id']}", json={"ativo": True}).status_code == 200
    assert sistema.post("/api/login", json={"password": "5555"}).status_code == 200


def test_viaturas_permitidas_mudam_logo(sistema):
    u = criar(sistema, "Rui", "motorista", "5555", [M1])
    entrar(sistema, "5555")
    assert sistema.post("/api/registos/gasoleo", json={"matricula": M2, "data": "2026-03-01",
                                                       "valor_final": 5}).status_code == 403
    cookie = _cookie(sistema)
    entrar(sistema, ADMIN)
    sistema.put(f"/api/utilizadores/{u['id']}", json={"viaturas_permitidas": f"{M1},{M2}"})
    sistema.cookies.clear()
    sistema.cookies.set(auth.COOKIE, cookie)  # mesma sessão: não é preciso voltar a entrar
    assert sistema.post("/api/registos/gasoleo", json={"matricula": M2, "data": "2026-03-01",
                                                       "valor_final": 5}).status_code == 201


# ---------------------------------------------------------------- auditoria
def test_auditoria_regista_quem_fez_o_que(sistema):
    u = criar(sistema, "Rui", "motorista", "5555")
    entrar(sistema, "5555")
    reg = lancar(sistema)
    sistema.put(f"/api/registos/outros_gastos/{reg['id']}", json={"valor_final": 99})
    sistema.delete(f"/api/registos/outros_gastos/{reg['id']}")
    entrar(sistema, ADMIN)
    sistema.put(f"/api/utilizadores/{u['id']}", json={"credencial": "7788"})

    log = sistema.get("/api/auditoria?limite=500").json()["itens"]
    por = lambda **kw: [i for i in log if all(i[k] == v for k, v in kw.items())]  # noqa: E731
    criar_reg = por(utilizador="Rui", acao="CRIAR", tabela="outros_gastos")[0]
    assert criar_reg["perfil"] == "motorista" and criar_reg["registo_id"] == str(reg["id"])
    editar = por(utilizador="Rui", acao="EDITAR", tabela="outros_gastos")[0]
    assert editar["detalhes"]["antes"]["valor_final"] == 123 and editar["detalhes"]["depois"]["valor_final"] == 99
    apagar = por(utilizador="Rui", acao="APAGAR", tabela="outros_gastos")[0]
    assert apagar["detalhes"]["apagado"]["valor_final"] == 99
    assert por(acao="ALTERAR_CREDENCIAL", tabela="utilizadores")
    assert por(acao="LOGIN", utilizador="Rui")
    assert por(acao="CRIAR", tabela="utilizadores")

    texto = str(log)
    for segredo in ("5555", "7788", ADMIN, "pbkdf2$"):
        assert segredo not in texto, segredo
    assert sistema.get("/api/auditoria?utilizador=Rui&acao=APAGAR").json()["itens"][0]["acao"] == "APAGAR"


def test_login_falhado_fica_registado(sistema):
    sistema.cookies.clear()
    sistema.post("/api/login", json={"password": "errada-1234"})
    entrar(sistema, ADMIN)
    log = sistema.get("/api/auditoria?acao=LOGIN_FALHADO").json()["itens"]
    assert log and "errada-1234" not in str(log)


def test_leituras_nao_entram_na_auditoria(sistema):
    antes = len(linhas("SELECT id FROM auditoria_log"))
    sistema.get("/api/dashboard?ano=2026")
    sistema.get("/api/viaturas")
    assert len(linhas("SELECT id FROM auditoria_log")) == antes


# ---------------------------------------------------------------- restauro
def test_restauro_preserva_utilizadores_e_auditoria(sistema):
    zip_antigo = backup_zip.criar_zip()  # ainda sem o utilizador Rui
    u = criar(sistema, "Rui", "motorista", "5555")
    sistema.put(f"/api/utilizadores/{u['id']}", json={"credencial": "7788"})  # token_version = 2
    n_log = len(linhas("SELECT id FROM auditoria_log"))

    backup_zip.restaurar_zip(zip_antigo)

    rui = linhas("SELECT * FROM utilizadores WHERE nome = 'Rui'")
    assert len(rui) == 1 and rui[0]["token_version"] == 2  # não regressa a um estado anterior
    assert len(linhas("SELECT id FROM auditoria_log")) >= n_log
    assert sistema.post("/api/login", json={"password": "5555"}).status_code == 401
    assert sistema.post("/api/login", json={"password": "7788"}).status_code == 200


# ---------------------------------------------------------------- migração
def test_motoristas_antigos_passam_para_utilizadores(cliente):
    con = db.ligar()
    try:
        con.execute("DELETE FROM utilizadores")
        con.execute("INSERT INTO motoristas (nome, pin_hash, ativo) VALUES ('Velho', ?, 1)", (auth.hash_pin("4444"),))
        con.commit()
        db.inicializar()
        antigo = con.execute("SELECT * FROM utilizadores WHERE nome = 'Velho'").fetchone()
    finally:
        con.close()
    assert antigo["perfil"] == "motorista" and antigo["viaturas_permitidas"] == "*" and antigo["ativo"] == 1
    assert antigo["credencial_hash"].startswith("pbkdf2$")
