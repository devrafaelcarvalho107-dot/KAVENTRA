"""Testes da v6.14: modo de interface por utilizador (Dia a Dia | Avançado), formulário guiado e marcas da nova
interface (saldo operacional, atalhos, últimos movimentos, listas com «Ver detalhes»)."""
import json
from pathlib import Path

from app import auth
from app import database as db

RAIZ = Path(__file__).resolve().parents[1]
ADMIN = "adm-teste-614"
CONTAB = "contab-teste-614"
PIN = "6142"
URL = "/api/utilizadores/me/interface"


def linhas(sql, *params):
    con = db.ligar()
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def entrar(c, segredo):
    c.cookies.clear()
    r = c.post("/api/login", json={"password": segredo})
    assert r.status_code == 200, r.text
    return r.json()


def test_coluna_modo_interface(con):
    colunas = {r["name"]: r for r in con.execute("PRAGMA table_info(utilizadores)")}
    assert "modo_interface" in colunas
    assert "simples" in str(colunas["modo_interface"]["dflt_value"])
    assert db.MODOS_INTERFACE == ("simples", "avancado")


def test_modo_por_omissao_e_gravacao_utilizador(cliente):
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    try:
        entrar(cliente, ADMIN)
        r = cliente.post("/api/utilizadores", json={"nome": "Contas", "perfil": "contabilidade", "credencial": CONTAB})
        assert r.status_code == 201, r.text
        r = cliente.post("/api/utilizadores", json={"nome": "Joana", "perfil": "motorista", "credencial": PIN,
                                                    "viaturas_permitidas": "*"})
        assert r.status_code == 201, r.text
        # utilizador novo começa no Modo Dia a Dia (login e sessão)
        assert entrar(cliente, CONTAB)["modo_interface"] == "simples"
        assert cliente.get("/api/sessao").json()["modo_interface"] == "simples"
        # a contabilidade (só consulta) pode mudar a própria interface
        r = cliente.patch(URL, json={"modo_interface": "avancado"})
        assert r.status_code == 200, r.text
        assert r.json() == {"modo_interface": "avancado"}
        assert cliente.get("/api/sessao").json()["modo_interface"] == "avancado"
        assert linhas("SELECT modo_interface FROM utilizadores WHERE nome = 'Contas'")[0]["modo_interface"] == "avancado"
        # mantém-se depois de sair e voltar a entrar
        cliente.post("/api/logout")
        assert entrar(cliente, CONTAB)["modo_interface"] == "avancado"
        # cada utilizador tem a sua preferência: o motorista continua em «simples» e pode mudar
        assert entrar(cliente, PIN)["modo_interface"] == "simples"
        assert cliente.patch(URL, json={"modo": "avancado"}).status_code == 200
        assert cliente.patch(URL, json={"modo_interface": "simples"}).json() == {"modo_interface": "simples"}
        assert linhas("SELECT modo_interface FROM utilizadores WHERE nome = 'Joana'")[0]["modo_interface"] == "simples"
        # auditoria com antes/depois
        log = linhas("SELECT utilizador, detalhes FROM auditoria_log WHERE acao = 'MODO_INTERFACE' ORDER BY id")
        assert len(log) == 3
        assert log[0]["utilizador"] == "Contas"
        det = json.loads(log[0]["detalhes"])
        assert (det["antes"], det["depois"]) == ("simples", "avancado")
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_modo_admin_do_env_fica_nas_configuracoes(cliente):
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    try:
        assert entrar(cliente, ADMIN)["modo_interface"] == "simples"
        assert cliente.patch(URL, json={"modo_interface": "avancado"}).status_code == 200
        chaves = {r["chave"]: r["valor"] for r in linhas("SELECT chave, valor FROM configuracoes WHERE chave LIKE 'modo_interface_env:%'")}
        assert list(chaves.values()) == ["avancado"]
        assert next(iter(chaves)).startswith("modo_interface_env:admin:")
        assert entrar(cliente, ADMIN)["modo_interface"] == "avancado"
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_modo_invalido_e_sem_sessao(cliente):
    for corpo in ({"modo_interface": "idoso"}, {"modo_interface": ""}, {}):
        r = cliente.patch(URL, json=corpo)
        assert r.status_code == 400, corpo
        assert "Modo de interface inválido" in r.json()["detail"]
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    try:
        cliente.cookies.clear()
        assert cliente.patch(URL, json={"modo_interface": "avancado"}).status_code == 401
        assert not linhas("SELECT 1 FROM configuracoes WHERE chave LIKE 'modo_interface_env:%'")
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_interface_v614():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    sw = (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
    assert 'CACHE = "kaventra-v6-16"' in sw
    for marca in ('id="seletor-modo"', 'id="saldo-operacional"', 'id="atalhos-rapidos"', 'id="ultimos-movimentos"',
                  'id="faixa-alertas"', 'data-dialogo="movimento"', 'id="resumo-registo"', 'id="form-mais-opcoes"',
                  "Dia a Dia", "Avançado", "Valores sem IVA referentes a", "Guardar Registo", "Mais opções",
                  "Camião e Data", "Quilómetros atuais deste camião", "vista-cartoes", "vista-tabela", "Ver detalhes",
                  "Quilómetros atuais"):
        assert marca in html, marca
    for marca in ("mudarModo(", "modoSimples()", "resumoRegisto()", "tituloForm()", "camposForm(extra)",
                  "verDetalhes(k)", "revisaoViatura(v)", "etiquetasViatura(v)", "Registo guardado com sucesso",
                  "function escHtml(", "/api/utilizadores/me/interface"):
        assert marca in js, marca
    # o modo Dia a Dia esconde o técnico por CSS, sem duplicar dados
    assert ".modo-simples .so-avancado" in html and "body:not(.modo-simples) .so-simples" in html
    # o resumo em x-html só usa texto escapado
    assert "escHtml(t)" in js
