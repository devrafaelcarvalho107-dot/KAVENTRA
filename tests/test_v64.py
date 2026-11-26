"""Testes da v6.4: backups automáticos diários com rotação, evolução mensal, alertas de fim de contrato,
vigilante, compressão de fotos e botão Duplicar (verificações estáticas do frontend)."""
import logging
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from app import backup_zip, config, relatorios
from app import database as db
from app import vigilante as vig

RAIZ = Path(__file__).resolve().parent.parent
HOJE = date(2026, 6, 15)


@pytest.fixture()
def ambiente(tmp_path, monkeypatch):
    """Base temporária + .env temporário (nunca toca no .env nem em dados/ reais)."""
    monkeypatch.delenv("KAVENTRA_BACKUP_DIR", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "env_teste")
    db.configurar(tmp_path / "dados")
    db.inicializar()
    return tmp_path


def _ficheiro(pasta: Path, nome: str) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    f = pasta / nome
    f.write_bytes(b"x")
    return f


# ---------------------------------------------------------------- backup automático diário
def test_cria_auto_zip_do_dia_com_base_e_e_idempotente(ambiente):
    r = backup_zip.backup_automatico_se_necessario(HOJE)
    assert r["ficheiro"] == "auto_2026-06-15.zip" and r["criado"] is True and r["erro"] is None
    zip_path = db.backups_dir() / "auto_2026-06-15.zip"
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path) as z:
        assert "transportes.db" in z.namelist() or any(n.endswith(".db") for n in z.namelist())
    r2 = backup_zip.backup_automatico_se_necessario(HOJE)
    assert r2["criado"] is False
    assert len(list(db.backups_dir().glob("auto_*.zip"))) == 1
    amanha = backup_zip.backup_automatico_se_necessario(HOJE + timedelta(days=1))
    assert amanha["criado"] is True


def test_rotacao_apaga_so_auto_com_mais_de_30_dias(ambiente):
    pasta = db.backups_dir()
    velho = _ficheiro(pasta, "auto_2026-05-01.zip")          # 45 dias
    limite = _ficheiro(pasta, "auto_2026-05-16.zip")         # exatamente 30 dias: fica
    recente = _ficheiro(pasta, "auto_2026-06-10.zip")
    manual = _ficheiro(pasta, "KAVENTRA_backup_2025-01-01_000000.zip")
    restore = _ficheiro(pasta, "pre_restore_2025-01-01_000000.db")
    zerar = _ficheiro(pasta, "pre_zerar_2025-01-01_000000.db")
    outro = _ficheiro(pasta, "auto_notas.zip")               # nome fora do padrão: nunca tocado
    r = backup_zip.backup_automatico_se_necessario(HOJE)
    assert not velho.exists()
    assert r["removidos"] == ["auto_2026-05-01.zip"]
    for f in (limite, recente, manual, restore, zerar, outro):
        assert f.exists(), f.name


def test_limpar_auto_antigos_devolve_nomes_removidos(ambiente):
    pasta = db.backups_dir()
    _ficheiro(pasta, "auto_2026-01-01.zip")
    _ficheiro(pasta, "auto_2026-02-01.zip")
    removidos = backup_zip.limpar_auto_antigos(pasta, HOJE)
    assert sorted(removidos) == ["auto_2026-01-01.zip", "auto_2026-02-01.zip"]
    assert backup_zip.limpar_auto_antigos(pasta, HOJE) == []


def test_copia_externa_em_kaventra_backup_dir(ambiente, tmp_path):
    ext = tmp_path / "onedrive" / "kaventra"
    config.gravar("KAVENTRA_BACKUP_DIR", str(ext))
    antigo_ext = _ficheiro(ext, "auto_2026-04-01.zip")
    manual_ext = _ficheiro(ext, "KAVENTRA_backup_2025-01-01_000000.zip")
    r = backup_zip.backup_automatico_se_necessario(HOJE)
    assert r["externa"] is True
    assert (ext / "auto_2026-06-15.zip.enc").is_file()  # v6.16: cifrada na pasta externa
    assert not (ext / "auto_2026-06-15.zip").exists()
    assert (db.backups_dir() / "auto_2026-06-15.zip").is_file()  # a cópia local mantém-se sempre
    assert not antigo_ext.exists() and manual_ext.exists()


def test_falha_da_pasta_externa_nao_perde_copia_local(ambiente, tmp_path):
    bloqueio = tmp_path / "ficheiro_nao_pasta"
    bloqueio.write_text("x")
    config.gravar("KAVENTRA_BACKUP_DIR", str(bloqueio / "sub"))  # não dá para criar uma pasta dentro de um ficheiro
    r = backup_zip.backup_automatico_se_necessario(HOJE)
    assert r["externa"] is False and r["erro"]
    assert (db.backups_dir() / "auto_2026-06-15.zip").is_file()


def test_sem_base_de_dados_nao_faz_nada(tmp_path, monkeypatch):
    monkeypatch.delenv("KAVENTRA_BACKUP_DIR", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "env_teste")
    db.configurar(tmp_path / "vazio")
    r = backup_zip.backup_automatico_se_necessario(HOJE)
    assert r["ficheiro"] is None and r["criado"] is False


def test_auto_zip_aparece_na_listagem_e_e_restauravel(ambiente):
    backup_zip.backup_automatico_se_necessario(HOJE)
    nomes = [i["nome"] for i in backup_zip.listar_zips()]
    assert "auto_2026-06-15.zip" in nomes
    assert backup_zip.caminho_zip("local", "auto_2026-06-15.zip").is_file()


# ---------------------------------------------------------------- API
def test_api_destino_e_automatico(cliente, tmp_path, monkeypatch):
    monkeypatch.delenv("KAVENTRA_BACKUP_DIR", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "env_teste")
    ext = tmp_path / "extra"
    r = cliente.put("/api/backups/destino", json={"pasta": str(ext)})
    assert r.status_code == 200 and r.json()["pasta_configurada"] == str(ext)
    assert ext.is_dir()
    lista = cliente.get("/api/backups").json()
    assert lista["pasta_configurada"] == str(ext) and lista["retencao_auto_dias"] == 30
    auto = cliente.post("/api/backups/automatico")
    assert auto.status_code == 200 and auto.json()["ficheiro"].startswith("auto_")
    assert list(ext.glob("auto_*.zip.enc"))
    # limpar a pasta extra
    r = cliente.put("/api/backups/destino", json={"pasta": ""})
    assert r.status_code == 200 and r.json()["pasta_configurada"] == ""


def test_api_destino_invalido_da_400(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "env_teste")
    ficheiro = tmp_path / "f"
    ficheiro.write_text("x")
    r = cliente.put("/api/backups/destino", json={"pasta": str(ficheiro / "sub")})
    assert r.status_code == 400


# ---------------------------------------------------------------- vigilante
def _vigilante(tarefa, intervalo=1800):
    return vig.Vigilante("http://x", lambda: None, lambda: None, logging.getLogger("teste_v64"),
                         verificar=lambda *_: True, tarefa_diaria=tarefa, intervalo_tarefa=intervalo)


def test_vigilante_corre_tarefa_no_arranque_e_depois_limitada():
    chamadas = []
    v = _vigilante(lambda: chamadas.append(1) or {"criado": True, "ficheiro": "auto_x.zip", "removidos": [], "erro": None})
    assert v.correr_tarefa_diaria(agora=100) is True
    assert v.correr_tarefa_diaria(agora=200) is False          # dentro do intervalo
    assert v.correr_tarefa_diaria(agora=100 + 1800) is True    # passou o intervalo
    assert len(chamadas) == 2


def test_vigilante_sobrevive_a_excecao_da_tarefa():
    def falha():
        raise RuntimeError("disco cheio")
    v = _vigilante(falha)
    assert v.correr_tarefa_diaria(agora=1) is True   # não levanta


def test_vigilante_sem_tarefa_nao_faz_nada():
    assert _vigilante(None).correr_tarefa_diaria(agora=1) is False


# ---------------------------------------------------------------- evolução mensal
def _viatura(c, m="11-AA-22"):
    c.post("/api/viaturas", json={"matricula": m, "tipo_viatura": "Pesado de Mercadorias"})
    return m


def test_evolucao_mensal_tem_12_meses_e_somas_sem_iva(cliente):
    m = _viatura(cliente)
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2026-01-10", "cliente": "A",
                                                  "valor_sem_iva": 1000, "taxa_iva": 23})
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2026-03-05", "cliente": "B",
                                                  "valor_sem_iva": 500, "taxa_iva": 23})
    cliente.post("/api/registos/gasoleo", json={"matricula": m, "data": "2026-01-12", "valor_sem_iva": 200, "taxa_iva": 23})
    cliente.post("/api/registos/oficina", json={"matricula": m, "data": "2026-01-20", "valor_sem_iva": 100, "taxa_iva": 23,
                                                "estado_efatura": "Confirmada e-Fatura"})
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2025-12-31", "cliente": "C",
                                                  "valor_sem_iva": 9999, "taxa_iva": 23})   # outro ano: fora
    ev = cliente.get("/api/dashboard", params={"ano": 2026}).json()["evolucao"]
    assert [x["mes"] for x in ev["meses"]] == list(range(1, 13))
    jan, fev, mar = ev["meses"][0], ev["meses"][1], ev["meses"][2]
    assert (jan["faturacao"], jan["despesas"], jan["resultado"]) == (1000, 300, 700)
    assert (fev["faturacao"], fev["despesas"], fev["resultado"]) == (0, 0, 0)
    assert (mar["faturacao"], mar["resultado"]) == (500, 500)
    assert (ev["total_faturacao"], ev["total_despesas"], ev["total_resultado"]) == (1500, 300, 1200)


def test_evolucao_do_dashboard_ignora_o_filtro_de_mes(cliente):
    m = _viatura(cliente)
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2026-01-10", "cliente": "A",
                                                  "valor_sem_iva": 100, "taxa_iva": 23})
    cliente.post("/api/registos/faturacao", json={"matricula": m, "data": "2026-02-10", "cliente": "A",
                                                  "valor_sem_iva": 200, "taxa_iva": 23})
    ev = cliente.get("/api/dashboard", params={"ano": 2026, "mes": 2}).json()["evolucao"]
    assert ev["total_faturacao"] == 300


# ---------------------------------------------------------------- alertas de fim de contrato
def _custo(con, descricao, data_fim, ativo=1):
    con.execute(
        "INSERT INTO custos_fixos (matricula, categoria, descricao, valor_sem_iva, taxa_iva, data_inicio, data_fim, ativo, criado_em) "
        "VALUES ('GERAL', 'Salários / Ordenados', ?, 100, 0, '2025-01-01', ?, ?, '2025-01-01T00:00:00')",
        (descricao, data_fim, ativo))
    con.commit()


def test_alertas_contratos_janelas(ambiente):
    con = db.ligar()
    try:
        d = lambda n: (HOJE + timedelta(days=n)).isoformat()  # noqa: E731
        _custo(con, "em 30 dias", d(30))
        _custo(con, "em 31 dias", d(31))                 # fora
        _custo(con, "hoje", d(0))
        _custo(con, "terminou há 15 dias", d(-15))
        _custo(con, "terminou há 16 dias", d(-16))       # fora
        _custo(con, "contínuo", None)
        _custo(con, "desativado", d(5), ativo=0)         # fora
        r = relatorios.alertas_contratos(con, HOJE)
    finally:
        con.close()
    assert [a["descricao"] for a in r] == ["terminou há 15 dias", "hoje", "em 30 dias"]
    estados = {a["descricao"]: a["estado"] for a in r}
    assert estados["terminou há 15 dias"] == "terminado" and estados["em 30 dias"] == "a_terminar"
    assert estados["hoje"] == "a_terminar"


def test_dashboard_devolve_alertas_contratos(cliente):
    fim = (date.today() + timedelta(days=10)).isoformat()
    r = cliente.post("/api/custos-fixos", json={"categoria": "Salários / Ordenados", "valor_sem_iva": 100,
                                                "data_inicio": "2025-01-01", "data_fim": fim})
    assert r.status_code == 201
    dash = cliente.get("/api/dashboard", params={"ano": date.today().year}).json()
    assert [a["data_fim"] for a in dash["alertas_contratos"]] == [fim]
    assert dash["alertas_contratos"][0]["dias"] == 10


# ---------------------------------------------------------------- frontend (verificações estáticas)
def test_frontend_compressao_e_duplicar():
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    html = (RAIZ / "static" / "index.html").read_text(encoding="utf-8")
    assert "IMG_LADO_MAX = 1600" in js and "IMG_QUALIDADE = 0.78" in js
    assert "Math.max(fonte.width, fonte.height)" in js          # lado maior
    assert 'ficheiro.type.startsWith("image/")' in js            # PDFs não são tocados
    assert "duplicar(tabela, r)" in js and "duplicarMeu(r)" in js
    assert "Foto otimizada" in js
    assert html.count('@click="duplicar(') == 4                  # Despesas e Faturação: tabela e cartões
    assert 'duplicarMeu(r)' in html                              # motorista
    assert "grafico-evolucao" in html and "alertas_contratos" in html


def test_duplicar_nao_copia_documento_nem_comprovativo():
    js = "\n".join(p.read_text(encoding="utf-8") for p in [RAIZ / "static" / "app.js", *sorted((RAIZ / "static" / "js").glob("*.js"))])
    bloco = js.split("duplicar(tabela, r) {", 1)[1].split("async duplicarMeu", 1)[0]
    assert "data: hojeISO()" in bloco
    assert 'f.num_fatura = ""' in bloco
    assert "comprovativoAtual" not in bloco and "this.form.qr" not in bloco and "form.id" not in bloco


def test_cache_do_service_worker_v6_5():
    assert 'CACHE = "kaventra-v6-17"' in (RAIZ / "static" / "sw.js").read_text(encoding="utf-8")
