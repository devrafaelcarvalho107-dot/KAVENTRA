"""Testes da v6.13: dados oficiais da empresa (login, rodapé e cabeçalhos das exportações), RGPD (exportação e
anonimização de utilizadores) e marcas de acessibilidade na interface."""
import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from app import auth, isp, rgpd
from app import database as db

RAIZ = Path(__file__).resolve().parents[1]
ADMIN = "adm-teste-613"
CONTAB = "contab-teste-613"
PIN = "5813"
M1 = "12-AB-34"
NIF = "500000000"
EMPRESA = {"nome": "Rafael Transportes, Lda.", "nif": NIF, "morada": "Rua do Porto, 10, 4000-000 Porto",
           "alvara": "123456/2020"}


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


def viatura(c, m=M1):
    r = c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": "Pesado de Mercadorias"})
    assert r.status_code == 201, r.text


def guardar_empresa(c, **extra):
    r = c.put("/api/empresa", json={**EMPRESA, **extra})
    assert r.status_code == 200, r.text
    return r.json()


# ================================================================ dados da empresa
def test_empresa_por_omissao_e_gravacao(cliente):
    assert isp.nif_valido(NIF)
    r = cliente.get("/api/empresa")
    assert r.status_code == 200
    assert r.json() == {"nome": "Rafael Transportes", "nif": "", "morada": "", "alvara": ""}
    assert guardar_empresa(cliente) == EMPRESA
    assert cliente.get("/api/empresa").json() == EMPRESA
    # guardado em configuracoes (chaves empresa_*) e com auditoria das alterações
    chaves = {r["chave"]: r["valor"] for r in linhas("SELECT chave, valor FROM configuracoes WHERE chave LIKE 'empresa_%'")}
    assert chaves["empresa_nif"] == NIF and chaves["empresa_alvara"] == "123456/2020"
    log = linhas("SELECT detalhes FROM auditoria_log WHERE acao = 'EDITAR_EMPRESA'")
    assert log and json.loads(log[-1]["detalhes"])["alteracoes"]["nif"] == {"antes": "", "depois": NIF}


def test_empresa_validacao(cliente):
    for dados, mensagem in (
        ({**EMPRESA, "nif": "123456788"}, "NIF"),
        ({**EMPRESA, "nif": "12345"}, "NIF"),
        ({**EMPRESA, "nome": "   "}, "obrigatória"),
        ({**EMPRESA, "morada": "x" * 251}, "Morada"),
        ({**EMPRESA, "alvara": "9" * 61}, "Alvará"),
    ):
        r = cliente.put("/api/empresa", json=dados)
        assert r.status_code == 400, dados
        assert mensagem in r.json()["detail"]
    # nada foi gravado
    assert cliente.get("/api/empresa").json()["nome"] == "Rafael Transportes"
    # NIF vazio é aceite; quebras de linha e espaços repetidos são limpos
    r = cliente.put("/api/empresa", json={"nome": "  Rafael\nTransportes   Lda ", "nif": "", "morada": "", "alvara": ""})
    assert r.status_code == 200 and r.json()["nome"] == "Rafael Transportes Lda"


def test_empresa_publica_no_login_e_na_config(cliente):
    guardar_empresa(cliente)
    perfis = cliente.get("/api/auth/perfis").json()
    assert perfis["empresa"] == {"nome": EMPRESA["nome"], "nif": NIF}   # só nome e NIF sem sessão
    assert cliente.get("/api/config").json()["empresa"] == EMPRESA


def test_empresa_so_admin_altera(cliente):
    auth.definir(admin=ADMIN, motoristas={"Rui": PIN})
    auth.limpar_falhas()
    try:
        entrar(cliente, ADMIN)
        r = cliente.post("/api/utilizadores", json={"nome": "Contas", "perfil": "contabilidade", "credencial": CONTAB})
        assert r.status_code == 201, r.text
        guardar_empresa(cliente)
        entrar(cliente, CONTAB)
        assert cliente.get("/api/empresa").status_code == 200
        assert cliente.put("/api/empresa", json={**EMPRESA, "nome": "Outra"}).status_code == 403
        entrar(cliente, PIN)
        assert cliente.put("/api/empresa", json={**EMPRESA, "nome": "Outra"}).status_code == 403
        cliente.cookies.clear()
        # o ecrã de login (sem sessão) vê a denominação e o NIF, nunca a morada
        perfis = cliente.get("/api/auth/perfis").json()
        assert perfis["empresa"] == {"nome": EMPRESA["nome"], "nif": NIF}
        entrar(cliente, ADMIN)
        assert cliente.get("/api/empresa").json()["nome"] == EMPRESA["nome"]
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_identificacao_nas_exportacoes(cliente):
    guardar_empresa(cliente)
    viatura(cliente)
    hoje = date.today()
    r = cliente.post("/api/registos/gasoleo", json={"matricula": M1, "data": hoje.isoformat(), "valor_final": 100,
                                                    "quantidade": 60, "km": 100000, "documento_ref": "FT 1"})
    assert r.status_code == 201, r.text

    # Excel de resultados: linha 2 com a identificação completa
    r = cliente.get(f"/api/exportar/excel?ano={hoje.year}")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    assert EMPRESA["nome"] in ws["A1"].value
    for valor in (EMPRESA["nome"], f"NIF {NIF}", EMPRESA["morada"], f"Alvará {EMPRESA['alvara']}"):
        assert valor in ws["A2"].value

    # Mapa ISP em CSV e XLSX
    trimestre = (hoje.month - 1) // 3 + 1
    r = cliente.get(f"/api/relatorios/isp-trimestral?ano={hoje.year}&trimestre={trimestre}&formato=csv")
    assert r.status_code == 200
    texto = r.content.decode("utf-8-sig")
    topo = list(csv.reader(io.StringIO(texto), delimiter=";"))[:6]
    assert ["NIF", NIF] in topo and ["Alvará", EMPRESA["alvara"]] in topo
    r = cliente.get(f"/api/relatorios/isp-trimestral?ano={hoje.year}&trimestre={trimestre}&formato=xlsx")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    celulas = [str(c.value) for linha in ws.iter_rows(max_row=4) for c in linha if c.value]
    assert any(f"NIF {NIF}" in v and EMPRESA["morada"] in v for v in celulas)

    # Pacote do contabilista: EMPRESA.txt e linha 2 do Excel
    r = cliente.get(f"/api/exportar/contabilidade?ano={hoje.year}&mes={hoje.month}")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        texto = z.read("EMPRESA.txt").decode("utf-8")
        assert f"NIF: {NIF}" in texto and f"Morada: {EMPRESA['morada']}" in texto
        nome_xlsx = next(n for n in z.namelist() if n.endswith(".xlsx"))
        ws = load_workbook(io.BytesIO(z.read(nome_xlsx))).worksheets[0]
        assert f"NIF {NIF}" in ws["A2"].value


# ================================================================ RGPD
def _preparar_motorista(cliente):
    """Admin + motorista «Joana» (BD) com um abastecimento; devolve o id da Joana."""
    auth.definir(admin=ADMIN)
    auth.limpar_falhas()
    entrar(cliente, ADMIN)
    viatura(cliente)
    r = cliente.post("/api/utilizadores", json={"nome": "Joana", "perfil": "motorista", "credencial": PIN})
    assert r.status_code == 201, r.text
    id_ = linhas("SELECT id FROM utilizadores WHERE nome = 'Joana'")[0]["id"]
    entrar(cliente, PIN)
    r = cliente.post("/api/registos/gasoleo", json={"matricula": M1, "data": date.today().isoformat(),
                                                    "valor_final": 80, "quantidade": 50, "km": 120000})
    assert r.status_code == 201, r.text
    entrar(cliente, ADMIN)
    return id_


def test_exportar_rgpd_json_e_csv(cliente):
    try:
        id_ = _preparar_motorista(cliente)
        r = cliente.get(f"/api/utilizadores/{id_}/exportar-rgpd")
        assert r.status_code == 200
        assert "attachment" in r.headers["content-disposition"]
        dados = r.json()
        assert dados["perfil"]["nome"] == "Joana" and dados["perfil"]["perfil"] == "motorista"
        assert "credencial_hash" not in json.dumps(dados) and PIN not in json.dumps(dados["perfil"])
        assert [(x["tabela"], x["papel"]) for x in dados["registos"]] == [("gasoleo", "registou")]
        assert any(a["acao"] == "LOGIN" for a in dados["auditoria"])

        r = cliente.get(f"/api/utilizadores/{id_}/exportar-rgpd?formato=csv")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        texto = r.content.decode("utf-8-sig")
        assert "PERFIL" in texto and "REGISTOS;1" in texto and "AUDITORIA" in texto and "80,00" in texto

        assert cliente.get(f"/api/utilizadores/{id_}/exportar-rgpd?formato=pdf").status_code == 400
        assert cliente.get("/api/utilizadores/9999/exportar-rgpd").status_code == 404
        # cada exportação fica na auditoria
        exportacoes = linhas("SELECT registo_id, detalhes FROM auditoria_log WHERE acao = 'EXPORTAR_RGPD'")
        assert len(exportacoes) == 2 and all(str(e["registo_id"]) == str(id_) for e in exportacoes)
        assert [json.loads(e["detalhes"])["formato"] for e in exportacoes] == ["json", "csv"]
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_exportar_rgpd_so_admin(cliente):
    try:
        id_ = _preparar_motorista(cliente)
        r = cliente.post("/api/utilizadores", json={"nome": "Contas", "perfil": "contabilidade", "credencial": CONTAB})
        assert r.status_code == 201, r.text
        entrar(cliente, CONTAB)
        assert cliente.get(f"/api/utilizadores/{id_}/exportar-rgpd").status_code == 403
        assert cliente.post(f"/api/utilizadores/{id_}/anonimizar").status_code == 403
        entrar(cliente, PIN)
        assert cliente.get(f"/api/utilizadores/{id_}/exportar-rgpd").status_code == 403
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_anonimizar_utilizador(cliente):
    try:
        id_ = _preparar_motorista(cliente)
        # só depois de desativado
        r = cliente.post(f"/api/utilizadores/{id_}/anonimizar")
        assert r.status_code == 400 and "Desative" in r.json()["detail"]
        assert cliente.delete(f"/api/utilizadores/{id_}").status_code == 200
        antes = linhas("SELECT id, registado_por, valor_final FROM gasoleo")
        auditoria_antes = linhas("SELECT COUNT(*) AS n FROM auditoria_log WHERE utilizador = 'Joana'")[0]["n"]

        r = cliente.post(f"/api/utilizadores/{id_}/anonimizar")
        assert r.status_code == 200, r.text
        novo = rgpd.nome_anonimo(id_)
        assert any(u["nome"] == novo and u.get("anonimizado_em") for u in r.json())
        u = linhas("SELECT * FROM utilizadores WHERE id = ?", id_)[0]
        assert u["nome"] == novo and not u["ativo"] and u["anonimizado_em"]
        assert u["perfil"] == "motorista"

        # registos e auditoria históricos intactos (conservação fiscal)
        assert linhas("SELECT id, registado_por, valor_final FROM gasoleo") == antes
        assert linhas("SELECT COUNT(*) AS n FROM auditoria_log WHERE utilizador = 'Joana'")[0]["n"] == auditoria_antes
        assert linhas("SELECT acao FROM auditoria_log WHERE acao = 'ANONIMIZAR'")

        # o PIN antigo deixou de entrar e o perfil não sai no ecrã de login
        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": PIN}).status_code == 401
        assert all(p["nome"] != novo for p in cliente.get("/api/auth/perfis").json()["perfis"])
        entrar(cliente, ADMIN)

        # não pode ser reativado, receber credencial nem ser anonimizado outra vez
        assert cliente.put(f"/api/utilizadores/{id_}", json={"ativo": True}).status_code == 400
        assert cliente.put(f"/api/utilizadores/{id_}", json={"credencial": "9999"}).status_code == 400
        r = cliente.post(f"/api/utilizadores/{id_}/anonimizar")
        assert r.status_code == 400 and "já foi anonimizado" in r.json()["detail"]
        assert cliente.post("/api/utilizadores/9999/anonimizar").status_code == 404

        # o prefixo é reservado
        r = cliente.post("/api/utilizadores", json={"nome": f"{rgpd.PREFIXO_ANONIMO}77", "perfil": "motorista",
                                                    "credencial": "7777"})
        assert r.status_code == 400 and "reservado" in r.json()["detail"]
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_migracao_coluna_anonimizado(con):
    colunas = {r["name"] for r in con.execute("PRAGMA table_info(utilizadores)")}
    assert "anonimizado_em" in colunas
    chaves = {r["chave"] for r in con.execute("SELECT chave FROM configuracoes")}
    assert set(db.EMPRESA_PADRAO) <= chaves


# ================================================================ interface (acessibilidade, RGPD, rodapé)
def test_interface_v613():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    sw = (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
    assert 'CACHE = "kaventra-v6-16"' in sw
    for marca in ('id="nota-rgpd-login"', 'id="rodape"', 'id="cartao-empresa"', 'data-dialogo="rgpd"',
                  '@keydown.escape.window="fecharTopo()"', ":focus-visible"):
        assert marca in html, marca
    # todos os modais são diálogos acessíveis
    assert html.count('role="dialog"') == html.count("data-dialogo=") >= 10
    assert html.count('aria-modal="true"') >= 10
    # contraste AA: sem cinzento claro em texto sobre o fundo
    assert "text-slate-500" not in html and "text-slate-400" not in html and "text-slate-500" not in js
    for metodo in ("fecharTopo()", "prenderTab(e)", "focarModal(atual, anterior)", "anonimizarUtilizador(", "guardarEmpresa("):
        assert metodo in js, metodo
    # nenhum pedido externo nem rastreio
    for proibido in ("googletagmanager", "google-analytics", "cdn.", "http://", "https://"):
        assert proibido not in html.replace("http://localhost", ""), proibido
