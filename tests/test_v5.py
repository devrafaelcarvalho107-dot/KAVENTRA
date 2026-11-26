"""KAVENTRA 5.0: backup/restauro WAL, SAF-T, pacote de contabilidade, auditoria ISP, vários motoristas,
tributação autónoma e bibliotecas locais (offline)."""
import io
import re
import sqlite3
import zipfile
from pathlib import Path

import pytest

from app import auth, backup_zip, contabilidade, saft
from app import database as db

RAIZ = Path(__file__).resolve().parent.parent
ANO = 2026
ADMIN = "adm-teste-123"


def viatura(c, matricula, tipo="Pesado de Mercadorias"):
    r = c.post("/api/viaturas", json={"matricula": matricula, "tipo_viatura": tipo})
    assert r.status_code == 201, r.text


def contar(tabela):
    con = db.ligar()
    try:
        return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        con.close()


# ---------------------------------------------------------------- backup e restauro
def test_backup_zip_consistente_e_restauro_com_salvaguarda(cliente):
    viatura(cliente, "11-AA-22")
    for i in range(3):
        cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": f"{ANO}-01-0{i + 1}",
                                                    "km": 1000 + i, "valor_sem_iva": 50})
    (db.comprovativos_dir() / "foto_teste.jpg").write_bytes(b"\xff\xd8\xffdados")
    (db.DATA_DIR / "segredo.key").write_bytes(b"chave-de-teste")

    r = cliente.post("/api/backups/zip")
    assert r.status_code in (200, 201), r.text
    zips = cliente.get("/api/backups").json()["backups"]
    assert len(zips) == 1
    caminho = backup_zip.caminho_zip(zips[0]["origem"], zips[0]["nome"])
    with zipfile.ZipFile(caminho) as z:
        nomes = z.namelist()
    assert backup_zip.ENTRADA_BD in nomes and backup_zip.ENTRADA_CHAVE in nomes
    assert "dados/comprovativos/foto_teste.jpg" in nomes
    assert not any(n.endswith(("-wal", "-shm")) for n in nomes)  # nunca os ficheiros WAL

    # a BD dentro do ZIP é uma base válida com os 3 registos
    with zipfile.ZipFile(caminho) as z:
        dest = db.DATA_DIR / "extraida.db"
        dest.write_bytes(z.read(backup_zip.ENTRADA_BD))
    ligacao = sqlite3.connect(dest)
    try:
        assert ligacao.execute("SELECT COUNT(*) FROM gasoleo").fetchone()[0] == 3
    finally:
        ligacao.close()

    # estraga os dados e restaura
    con = db.ligar()
    con.execute("DELETE FROM gasoleo")
    con.commit()
    con.close()
    (db.comprovativos_dir() / "foto_teste.jpg").unlink()
    assert contar("gasoleo") == 0

    r = cliente.post("/api/backups/restaurar", json={"origem": zips[0]["origem"], "nome": zips[0]["nome"]})
    assert r.status_code == 200, r.text
    assert contar("gasoleo") == 3
    assert (db.comprovativos_dir() / "foto_teste.jpg").read_bytes() == b"\xff\xd8\xffdados"
    assert (db.DATA_DIR / "segredo.key").read_bytes() == b"chave-de-teste"  # a chave atual não é substituída
    assert r.json()["salvaguarda"].startswith("pre_restore_")
    assert (db.backups_dir() / r.json()["salvaguarda"]).is_file()


def test_restauro_recusa_zip_invalido_e_nome_malicioso(cliente):
    assert cliente.post("/api/backups/restaurar", json={"origem": "local", "nome": "../x.zip"}).status_code == 400
    lixo = db.backups_dir() / "KAVENTRA_backup_lixo.zip"
    lixo.write_bytes(b"isto nao e um zip")
    with pytest.raises(ValueError):
        backup_zip.restaurar_zip(lixo)
    sem_bd = db.backups_dir() / "KAVENTRA_backup_vazio.zip"
    with zipfile.ZipFile(sem_bd, "w") as z:
        z.writestr("ola.txt", "x")
    with pytest.raises(ValueError):
        backup_zip.restaurar_zip(sem_bd)


def test_restauro_por_upload(cliente):
    viatura(cliente, "11-AA-22")
    cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": f"{ANO}-01-01", "valor_sem_iva": 10})
    destino = backup_zip.criar_zip()
    con = db.ligar()
    con.execute("DELETE FROM gasoleo")
    con.commit()
    con.close()
    r = cliente.post("/api/backups/restaurar-ficheiro", files={"ficheiro": (destino.name, destino.read_bytes())})
    assert r.status_code == 200, r.text
    assert contar("gasoleo") == 1


# ---------------------------------------------------------------- SAF-T
def _saft_xml():
    def fatura(no, estado, tipo, data, liquido, iva, bruto, desc, cliente_id="C1"):
        return f"""<Invoice><InvoiceNo>{no}</InvoiceNo><DocumentStatus><InvoiceStatus>{estado}</InvoiceStatus></DocumentStatus>
<InvoiceDate>{data}</InvoiceDate><InvoiceType>{tipo}</InvoiceType><CustomerID>{cliente_id}</CustomerID>
<Line><Description>{desc}</Description><CreditAmount>{liquido}</CreditAmount><Tax><TaxPercentage>23</TaxPercentage></Tax></Line>
<DocumentTotals><TaxPayable>{iva}</TaxPayable><NetTotal>{liquido}</NetTotal><GrossTotal>{bruto}</GrossTotal></DocumentTotals></Invoice>"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<AuditFile xmlns="urn:OECD:StandardAuditFile-Tax:PT_1.04_01"><MasterFiles>
<Customer><CustomerID>C1</CustomerID><CustomerTaxID>500100200</CustomerTaxID><CompanyName>Cliente Teste Lda</CompanyName></Customer>
</MasterFiles><SourceDocuments><SalesInvoices>
{fatura("FT 2026/1", "N", "FT", "2026-03-05", "1000.00", "230.00", "1230.00", "Transporte Porto-Lisboa 11-AA-22")}
{fatura("FT 2026/2", "A", "FT", "2026-03-06", "500.00", "115.00", "615.00", "Anulada 11-AA-22")}
{fatura("FT 2026/3", "N", "FT", "2026-03-07", "200.00", "46.00", "246.00", "Serviço sem matrícula")}
{fatura("NC 2026/1", "N", "NC", "2026-03-08", "100.00", "23.00", "123.00", "Nota de crédito 11-AA-22")}
</SalesInvoices></SourceDocuments></AuditFile>""".encode("utf-8")


def test_saft_ignora_anuladas_e_nao_duplica(cliente):
    viatura(cliente, "11-AA-22")
    r = cliente.post("/api/faturacao/saft/analisar", files={"ficheiro": ("saft.xml", _saft_xml())})
    assert r.status_code == 200, r.text
    prev = r.json()
    assert prev["resumo"]["anuladas"] == 1 and prev["resumo"]["notas_credito"] == 1
    assert prev["resumo"]["novas"] == 2 and prev["resumo"]["sem_matricula"] == 1
    por_no = {f["invoice_no"]: f for f in prev["faturas"]}
    f1 = por_no["FT 2026/1"]
    assert (f1["valor_sem_iva"], f1["valor_iva"], f1["valor_final"]) == (1000.0, 230.0, 1230.0)
    assert f1["matricula"] == "11-AA-22" and f1["cliente"] == "Cliente Teste Lda" and f1["nif_cliente"] == "500100200"
    assert "FT 2026/2" not in por_no and por_no["FT 2026/3"]["matricula"] is None

    # o utilizador escolhe a matrícula da fatura sem matrícula na previsão
    por_no["FT 2026/3"]["matricula"] = "11-AA-22"
    r = cliente.post("/api/faturacao/saft/importar", json={"faturas": list(por_no.values())})
    assert r.status_code == 200, r.text
    assert r.json()["importadas"] == 2
    assert contar("faturacao") == 2

    # reimportar o mesmo ficheiro não duplica
    prev2 = cliente.post("/api/faturacao/saft/analisar", files={"ficheiro": ("saft.xml", _saft_xml())}).json()
    assert prev2["resumo"]["duplicadas"] == 2 and prev2["resumo"]["novas"] == 0
    r = cliente.post("/api/faturacao/saft/importar", json={"faturas": prev2["faturas"]})
    assert r.json()["importadas"] == 0 and contar("faturacao") == 2


def test_saft_fatura_sem_viatura_fica_em_geral(cliente):
    """Fatura sem matrícula (ou com matrícula fora da frota) é importada em GERAL e conta nos totais."""
    viatura(cliente, "11-AA-22")
    prev = cliente.post("/api/faturacao/saft/analisar", files={"ficheiro": ("saft.xml", _saft_xml())}).json()
    por_no = {f["invoice_no"]: f for f in prev["faturas"]}
    por_no["FT 2026/3"]["matricula"] = "99-ZZ-99"  # matrícula desconhecida também cai em GERAL
    r = cliente.post("/api/faturacao/saft/importar", json={"faturas": list(por_no.values())})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["importadas"] == 2 and corpo["sem_viatura"] == 1 and not corpo["erros"]
    assert contar("faturacao") == 2

    lista = cliente.get("/api/registos/faturacao").json()["itens"]
    por_fatura = {x["num_fatura"]: x["matricula"] for x in lista}
    assert por_fatura == {"FT 2026/1": "11-AA-22", "FT 2026/3": "GERAL"}

    dash = cliente.get("/api/dashboard?ano=2026&mes=3").json()
    assert dash["kpis"]["faturacao_total"] == 1200.0  # 1000 (viatura) + 200 (GERAL), sem IVA
    assert any(ln["matricula"] == "GERAL" and ln["faturacao"] == 200.0 for ln in dash["linhas"])


def test_faturacao_manual_aceita_geral(cliente):
    r = cliente.post("/api/registos/faturacao", json={
        "matricula": "GERAL", "data": "2026-03-10", "cliente": "Cliente X", "num_fatura": "FT 1",
        "valor_sem_iva": 100, "taxa_iva": 23})
    assert r.status_code in (200, 201), r.text
    r = cliente.post("/api/registos/gasoleo", json={
        "matricula": "GERAL", "data": "2026-03-10", "litros": 10, "valor_sem_iva": 10, "taxa_iva": 23, "km": 100})
    assert r.status_code == 400  # GERAL continua proibida em gasóleo/oficina


def test_saft_recusa_xml_perigoso_e_invalido(cliente):
    for conteudo in (b"", b"<nao xml", b"<Outro/>",
                     b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><AuditFile/>'):
        assert cliente.post("/api/faturacao/saft/analisar", files={"ficheiro": ("s.xml", conteudo)}).status_code == 400


def test_detetar_matricula_generica():
    assert saft.detetar_matricula("Frete AB-12-CD Porto", {}) == "AB-12-CD"
    assert saft.detetar_matricula("Sem nada aqui", {}) is None


# ---------------------------------------------------------------- pacote de contabilidade
def test_pacote_contabilidade_nomes_dos_comprovativos(cliente):
    viatura(cliente, "11-AA-22")
    r = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-03-14", "km": 5000,
                                                    "valor_sem_iva": 120.5})
    gid = r.json()["id"]
    r = cliente.post("/api/registos/oficina", json={"matricula": "11-AA-22", "data": "2026-03-20", "fornecedor": "Oficina X",
                                                    "valor_sem_iva": 300})
    oid = r.json()["id"]
    cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-04-01", "valor_sem_iva": 9})
    con = db.ligar()
    for tabela, id_, nome in (("gasoleo", gid, "g1.jpg"), ("oficina", oid, "o1.png")):
        (db.comprovativos_dir() / nome).write_bytes(b"x")
        con.execute(f"UPDATE {tabela} SET comprovativo_path = ? WHERE id = ?", (nome, id_))
    con.commit()
    con.close()

    r = cliente.get(f"/api/exportar/contabilidade?ano={ANO}&mes=3")
    assert r.status_code == 200
    assert "KAVENTRA_Contabilidade_2026-03.zip" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        nomes = z.namelist()
    assert "KAVENTRA_2026-03.xlsx" in nomes
    assert "Comprovativos/Gasoleo/2026-03-14_11-AA-22_Gasoleo_120.50_EUR.jpg" in nomes
    assert "Comprovativos/Oficina/2026-03-20_11-AA-22_Oficina_300.00_EUR.png" in nomes
    assert len([n for n in nomes if n.startswith("Comprovativos/")]) == 2  # o registo de abril fica de fora


def test_nome_de_ficheiro_do_comprovativo():
    assert contabilidade.nome_ficheiro("2026-03-14", "11-AA-22", "Gasóleo", 120.5, "JPG") == \
        "2026-03-14_11-AA-22_Gasoleo_120.50_EUR.jpg"
    assert contabilidade.nome_ficheiro("2026-03-14", "GERAL", "Seguros / Outros", 10, ".pdf") == \
        "2026-03-14_GERAL_Seguros-Outros_10.00_EUR.pdf"


# ---------------------------------------------------------------- auditoria ISP
def test_auditoria_isp_so_em_pesados_de_mercadorias(cliente):
    viatura(cliente, "11-AA-22", "Pesado de Mercadorias")
    viatura(cliente, "33-CC-44", "Ligeiro de Passageiros")
    ok = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-02-01", "km": 100,
                                                     "valor_sem_iva": 10, "documento_ref": "FT 1"}).json()
    sem_km = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-02-02",
                                                         "valor_sem_iva": 10, "documento_ref": "FT 2"}).json()
    sem_fatura = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-02-03", "km": 120,
                                                             "valor_sem_iva": 10}).json()
    ligeiro = cliente.post("/api/registos/gasoleo", json={"matricula": "33-CC-44", "data": "2026-02-04",
                                                          "valor_sem_iva": 10}).json()
    itens = {i["id"]: i for i in cliente.get("/api/registos/gasoleo").json()["itens"]}
    assert not itens[ok["id"]]["isp_incompleto"]
    assert itens[sem_km["id"]]["isp_incompleto"] and itens[sem_km["id"]]["isp_em_falta"] == ["Km"]
    assert itens[sem_fatura["id"]]["isp_em_falta"] == ["Fatura"]
    assert not itens[ligeiro["id"]]["isp_incompleto"]  # só pesados de mercadorias


def test_etiqueta_isp_na_interface():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    assert "Faltam dados ISP (Km/Fatura)" in html


# ---------------------------------------------------------------- vários motoristas e rastreabilidade
def test_varios_pins_e_registado_por(cliente):
    auth.definir(admin=ADMIN, motoristas={"Rafael": "1111", "João": "2222"})
    try:
        for pin, nome in (("1111", "Rafael"), ("2222", "João")):
            cliente.cookies.clear()
            r = cliente.post("/api/login", json={"password": "x"})
            assert r.status_code in (401, 429)
            auth.limpar_falhas()
            r = cliente.post("/api/login", json={"password": pin})
            assert r.status_code == 200 and r.json()["perfil"] == "motorista" and r.json()["nome"] == nome
            if pin == "1111":
                cliente.cookies.clear()
                cliente.post("/api/login", json={"password": ADMIN})
                viatura(cliente, "11-AA-22")
                cliente.cookies.clear()
                cliente.post("/api/login", json={"password": pin})
            r = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-02-01",
                                                            "valor_sem_iva": 10, "km": 1})
            assert r.status_code == 201, r.text
            assert r.json()["registado_por"] == nome

        cliente.cookies.clear()
        cliente.post("/api/login", json={"password": ADMIN})
        autores = sorted(i["registado_por"] for i in cliente.get("/api/registos/gasoleo").json()["itens"])
        assert autores == ["João", "Rafael"]
        r = cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-02-02", "valor_sem_iva": 5})
        assert r.json()["registado_por"] == "Admin"
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_motoristas_na_base_de_dados(cliente):
    auth.definir(admin=ADMIN)
    try:
        cliente.post("/api/login", json={"password": ADMIN})
        r = cliente.post("/api/utilizadores", json={"nome": "Ana", "perfil": "motorista", "credencial": "9876"})
        assert r.status_code == 201, r.text
        assert cliente.post("/api/utilizadores", json={"nome": "Outra", "perfil": "motorista",
                                                       "credencial": "9876"}).status_code == 400  # PIN repetido
        assert cliente.post("/api/utilizadores", json={"nome": "ana", "perfil": "motorista",
                                                       "credencial": "5555"}).status_code == 400  # nome repetido
        ana = next(m for m in r.json() if m["nome"] == "Ana")
        # o hash nunca é devolvido
        assert not any(k in ana for k in ("pin_hash", "pin", "credencial_hash", "credencial"))

        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": "9876"}).json()["nome"] == "Ana"
        assert cliente.get("/api/utilizadores").status_code == 403  # o motorista não gere utilizadores

        cliente.cookies.clear()
        cliente.post("/api/login", json={"password": ADMIN})
        cliente.put(f"/api/utilizadores/{ana['id']}", json={"ativo": False})
        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": "9876"}).status_code == 401  # desativado
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


# ---------------------------------------------------------------- tributação autónoma
def irc(c):
    return c.get(f"/api/impostos/irc?ano={ANO}").json()


def test_sem_ligeiros_de_passageiros_nao_ha_tributacao_autonoma(cliente):
    viatura(cliente, "11-AA-22")
    cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": f"{ANO}-02-01", "valor_sem_iva": 100})
    r = irc(cliente)
    assert r["tributacao_autonoma"]["aplicavel"] is False and r["tributacao_autonoma"]["valor"] == 0
    assert r["reserva_irc"] == r["reserva_irc_base"]


def test_ligeiro_de_passageiros_sem_despesas_nao_conta(cliente):
    viatura(cliente, "33-CC-44", "Ligeiro de Passageiros")
    assert irc(cliente)["tributacao_autonoma"]["aplicavel"] is False


def test_tributacao_autonoma_com_prejuizo_soma_a_reserva(cliente):
    viatura(cliente, "33-CC-44", "Ligeiro de Passageiros")
    cliente.post("/api/registos/gasoleo", json={"matricula": "33-CC-44", "data": f"{ANO}-02-01", "valor_sem_iva": 1000})
    r = irc(cliente)
    ta = r["tributacao_autonoma"]
    assert r["lucro"] < 0  # sem faturação: prejuízo
    # v6.15: com prejuízo (fora dos 2 primeiros anos de atividade) a taxa sobe 10 pp: 10 % + 10 pp = 20 %
    assert ta["aplicavel"] and ta["taxa"] == 10.0 and ta["base"] == 1000.0 and ta["valor"] == 200.0
    assert ta["agravamento"]["aplicado"] is True
    assert r["reserva_irc_base"] == 0 and r["reserva_irc"] == 200.0

    # taxa configurável (35 % + 10 pp)
    assert cliente.put("/api/configuracoes", json={"taxa_tributacao_autonoma": "35"}).status_code == 200
    assert irc(cliente)["tributacao_autonoma"]["valor"] == 450.0


def test_tributacao_autonoma_ignora_viaturas_inativas(cliente):
    viatura(cliente, "33-CC-44", "Ligeiro de Passageiros")
    cliente.post("/api/registos/gasoleo", json={"matricula": "33-CC-44", "data": f"{ANO}-02-01", "valor_sem_iva": 100})
    con = db.ligar()
    con.execute("UPDATE viaturas SET ativa = 0 WHERE matricula = '33-CC-44'")
    con.commit()
    con.close()
    assert irc(cliente)["tributacao_autonoma"]["aplicavel"] is False


# ---------------------------------------------------------------- offline: bibliotecas locais
def test_bibliotecas_locais_sem_chamadas_externas():
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    sw = (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
    assert not re.search(r"(?:src|href)=[\"']https?://", html)
    assert "https://cdn" not in html + js and "unpkg.com" not in html + js
    for f in ("alpine.min.js", "chart.umd.min.js", "jsQR.js"):
        assert (RAIZ / "static" / "vendor" / f).stat().st_size > 1000
        assert f"/static/vendor/{f}" in sw
    # v6.15: CSS pré-compilado; o Tailwind em tempo de execução já não é carregado nem guardado na cache
    assert (RAIZ / "static" / "styles.css").stat().st_size > 1000
    assert "/static/styles.css" in sw and "/static/styles.css" in html
    assert "tailwindcss.js" not in html and "tailwindcss.js" not in sw


def test_bibliotecas_locais_servidas(cliente):
    for f in ("alpine.min.js", "tailwindcss.js", "chart.umd.min.js", "jsQR.js"):
        assert cliente.get(f"/static/vendor/{f}").status_code == 200
