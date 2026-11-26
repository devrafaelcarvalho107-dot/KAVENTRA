"""KAVENTRA 4.2: 5 separadores, km atual nas viaturas e arranque via Agendador de Tarefas."""
import re
from pathlib import Path


from app import arranque, auth

RAIZ = Path(__file__).resolve().parent.parent
ADMIN, PIN = "adm-teste-123", "4321"


def test_km_atual_na_lista_de_viaturas_do_admin(cliente):
    cliente.post("/api/viaturas", json={"matricula": "11-AA-22", "descricao": "Teste"})
    cliente.post("/api/registos/gasoleo", json={"matricula": "11-AA-22", "data": "2026-01-01", "km": 118_000,
                                                "valor_sem_iva": 10})
    v = next(x for x in cliente.get("/api/viaturas").json() if x["matricula"] == "11-AA-22")
    assert v["km_atual"] == 118_000


def test_motorista_nao_recebe_km_atual_nem_iuc(cliente):
    auth.definir(admin=ADMIN, motorista=PIN)
    try:
        cliente.post("/api/viaturas", json={"matricula": "11-AA-22"}, cookies={})
        cliente.cookies.clear()
        assert cliente.post("/api/login", json={"password": PIN}).status_code == 200
        for v in cliente.get("/api/viaturas").json():
            assert "km_atual" not in v and "valor_iuc_anual" not in v
    finally:
        auth.limpar_falhas()
        cliente.cookies.clear()


def test_navegacao_tem_exatamente_5_separadores():
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    bloco = js[js.index("const TABS = ["):js.index("];", js.index("const TABS = ["))]
    assert re.findall(r'id: "(\w+)"', bloco) == ["dashboard", "despesas", "faturacao", "frota", "impostos"]
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    for tab in ("dashboard", "despesas", "faturacao", "frota", "impostos"):
        assert f"tab === '{tab}'" in html
    assert "verLancamentosFixos" not in html + js
    assert "kaventra-v6-15" in (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")


def test_script_de_registo_da_tarefa(tmp_path):
    base = tmp_path / "Pasta com espacos"
    (base / "venv" / "Scripts").mkdir(parents=True)
    (base / "venv" / "Scripts" / "pythonw.exe").write_text("")
    assert arranque.pythonw_do_projeto(base) == base / "venv" / "Scripts" / "pythonw.exe"
    (base / ".venv" / "Scripts").mkdir(parents=True)
    (base / ".venv" / "Scripts" / "pythonw.exe").write_text("")
    assert arranque.pythonw_do_projeto(base) == base / ".venv" / "Scripts" / "pythonw.exe"  # .venv tem prioridade

    ps = arranque.script_registo(pythonw=base / ".venv" / "Scripts" / "pythonw.exe",
                                 script=base / "servidor_tray.py", base=base)
    assert "KAVENTRA_Servidor" in ps
    assert "-AtLogOn" in ps and "PT10S" in ps
    assert f"-WorkingDirectory '{base}'" in ps
    assert f"pythonw.exe' -Argument '\"{base / 'servidor_tray.py'}\"'" in ps


def test_literal_powershell_escapa_plicas():
    assert arranque._lit("D'Avila") == "'D''Avila'"


def test_ficheiros_de_arranque_existem():
    bat = (RAIZ / "ATIVAR_ARRANQUE_WINDOWS.bat").read_text(encoding="utf-8", errors="replace")
    assert "app.arranque" in bat
    claude = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.count("ATUALIZAR CLAUDE.md") >= 2  # regra obrigatória no topo e no fim
    gi = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    for item in ("dados/", ".env", "bin/", ".venv/", "venv/"):
        assert item in gi
