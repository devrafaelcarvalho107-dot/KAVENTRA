CSV = (
    "Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado\n"
    "11-aa-22;05/10/2026;GASOLEO;100000;400,5;520,65;640,40;23;1,40;1,30\n"
    "11-AA-22;12/10/2026;GASOLEO;101500;480;624,00;767,52;143,52;1,40;1,30\n"
    "11-AA-22;20/10/2026;ADBLUE;;40;26;31,98;5,98;;\n"
    "11-AA-22;05/10/2026;GASOLEO;100000;400,5;520,65;640,40;23;1,40;1,30\n"
    "GERAL;05/10/2026;Gasoleo;;;1;;;;\n"
    "11-AA-22;data má;Gasoleo;;;1;;;;\n"
)


def test_servidor_arranca_e_serve_frontend(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "KAVENTRA" in r.text
    assert cliente.get("/manifest.json").status_code == 200
    assert cliente.get("/sw.js").status_code == 200
    assert cliente.get("/api/config").json()["taxa_iva_padrao"] == 23.0


def test_crud_registo_com_iva(cliente):
    assert cliente.post("/api/viaturas", json={"matricula": " 12-ab-34 "}).json()["matricula"] == "12-AB-34"
    r = cliente.post("/api/registos/oficina", json={
        "matricula": "12-AB-34", "data": "15/03/2026", "valor_final": "123,00", "taxa_iva": 23,
        "estado_efatura": "Pedir 2ª Via",
    })
    assert r.status_code == 201, r.text
    reg = r.json()
    assert reg["valor_sem_iva"] == 100.0 and reg["valor_iva"] == 23.0 and reg["data"] == "2026-03-15"

    assert cliente.get("/api/efatura/pendentes").json()["total"] == 1
    r = cliente.put(f"/api/registos/oficina/{reg['id']}", json={"estado_efatura": "Confirmada e-Fatura"})
    assert r.status_code == 200
    assert cliente.get("/api/efatura/pendentes").json()["total"] == 0

    dash = cliente.get("/api/dashboard", params={"ano": 2026, "mes": 3}).json()
    assert dash["kpis"]["oficina"] == 100.0 and dash["kpis"]["resultado"] == -100.0

    assert cliente.delete("/api/viaturas/12-AB-34").status_code == 409
    assert cliente.delete(f"/api/registos/oficina/{reg['id']}").status_code == 200
    assert cliente.delete("/api/viaturas/12-AB-34").status_code == 200


def test_geral_so_em_outros_gastos_e_faturacao(cliente):
    for tabela in ("gasoleo", "oficina"):
        r = cliente.post(f"/api/registos/{tabela}", json={"matricula": "GERAL", "data": "2026-01-01", "valor_sem_iva": 1})
        assert r.status_code == 400
    r = cliente.post("/api/registos/faturacao", json={"matricula": "GERAL", "data": "2026-01-01", "valor_sem_iva": 1})
    assert r.status_code == 201  # fatura sem viatura específica (vários camiões)
    r = cliente.post("/api/registos/outros_gastos", json={
        "matricula": "GERAL", "data": "2026-01-01", "valor_sem_iva": 50, "estado_efatura": "Isento IVA"})
    assert r.status_code == 201 and r.json()["taxa_iva"] == 0 and r.json()["valor_final"] == 50


def test_comprovativo(cliente):
    cliente.post("/api/viaturas", json={"matricula": "12-AB-34"})
    reg = cliente.post("/api/registos/gasoleo", json={"matricula": "12-AB-34", "data": "2026-01-01", "valor_sem_iva": 10}).json()
    r = cliente.post(f"/api/registos/gasoleo/{reg['id']}/comprovativo",
                     files={"ficheiro": ("fatura.jpg", b"\xff\xd8\xff conteudo", "image/jpeg")})
    nome = r.json()["comprovativo_path"]
    assert cliente.get(f"/api/comprovativos/{nome}").content.startswith(b"\xff\xd8")
    assert cliente.get("/api/comprovativos/..%2Ftransportes.db").status_code == 404
    bad = cliente.post(f"/api/registos/gasoleo/{reg['id']}/comprovativo", files={"ficheiro": ("x.exe", b"MZ", "application/x-msdownload")})
    assert bad.status_code == 400


def test_importar_csv(cliente):
    r = cliente.post("/api/importar/gasoleo-csv", files={"ficheiro": ("g.csv", CSV.encode("cp1252"), "text/csv")}).json()
    assert r["importados"] == 3 and r["duplicados"] == 1
    assert r["viaturas_criadas"] == ["11-AA-22"]
    assert [e["linha"] for e in r["erros"]] == [6, 7]
    itens = cliente.get("/api/registos/gasoleo", params={"matricula": "11-AA-22"}).json()["itens"]
    assert {i["produto"] for i in itens} == {"Gasóleo", "AdBlue"}
    assert all(i["taxa_iva"] == 23 for i in itens)  # taxa ou montante na coluna Iva
    dash = cliente.get("/api/dashboard", params={"ano": 2026, "mes": 10}).json()
    assert dash["linhas"][0]["consumo_medio"] == 32.0  # 480 L / 1500 km

    again = cliente.post("/api/importar/gasoleo-csv", files={"ficheiro": ("g.csv", CSV.encode("utf-8"), "text/csv")}).json()
    assert again["importados"] == 0 and again["duplicados"] == 4


def test_demo_e_excel(cliente):
    assert cliente.post("/api/demo").json()["registos"] > 0
    assert cliente.get("/api/demo").json()["carregado"] is True
    r = cliente.get("/api/exportar/excel", params={"ano": 2026, "mes": 1})
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert cliente.delete("/api/demo").json()["apagados"] > 0
    assert cliente.get("/api/demo").json()["carregado"] is False
