import sqlite3

import pytest
from openpyxl import load_workbook
import io

from app import database as db
from app import demo


def test_pastas_criadas(con):
    for pasta in (db.DATA_DIR, db.backups_dir(), db.comprovativos_dir()):
        assert pasta.is_dir()
    assert db.db_path().is_file()


def test_geral_existe(con):
    assert con.execute("SELECT 1 FROM viaturas WHERE matricula = 'GERAL'").fetchone()


def test_chave_estrangeira_impede_matricula_inexistente(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO gasoleo (matricula, data, valor_sem_iva) VALUES ('XX-00-XX', '2026-01-01', 10)")


def test_check_produto(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('11-AA-11')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(
            "INSERT INTO gasoleo (matricula, data, produto, valor_sem_iva) VALUES ('11-AA-11', '2026-01-01', 'Gasolina', 1)"
        )


def test_apagar_viatura_com_registos_bloqueado(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('11-AA-11')")
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva) VALUES ('11-AA-11', '2026-01-01', 10)")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM viaturas WHERE matricula = '11-AA-11'")


def test_mudar_matricula_em_cascata(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('11-AA-11')")
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva) VALUES ('11-AA-11', '2026-01-01', 10)")
    con.execute("UPDATE viaturas SET matricula = '22-BB-22' WHERE matricula = '11-AA-11'")
    assert con.execute("SELECT matricula FROM faturacao").fetchone()[0] == "22-BB-22"


def test_backup(con):
    con.commit()
    destino = db.fazer_backup()
    assert destino and destino.is_file()
    assert db.fazer_backup() is None  # só um por dia
    assert db.fazer_backup(forcar=True).is_file()


def test_demo_carregar_e_limpar(con):
    con.execute("INSERT INTO viaturas (matricula) VALUES ('11-AA-11')")
    con.execute("INSERT INTO faturacao (matricula, data, valor_sem_iva) VALUES ('11-AA-11', '2026-01-01', 10)")
    r = demo.carregar(con)
    assert r["registos"] > 0 and demo.contar(con) == r["registos"]
    assert demo.carregar(con)["registos"] == r["registos"]  # recarregar não duplica
    demo.limpar(con)
    assert demo.contar(con) == 0
    assert con.execute("SELECT COUNT(*) FROM viaturas WHERE demo = 1").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM faturacao").fetchone()[0] == 1  # dados reais intactos


def test_excel_tem_9_folhas_e_formulas(con):
    from app.excel import gerar_excel

    demo.carregar(con)
    from datetime import date

    wb = load_workbook(io.BytesIO(gerar_excel(con, date.today().year, None)))
    assert wb.sheetnames == ["Resultados", "GASOLEO", "OFICINA", "FATURACAO", "OUTROS_GASTOS", "IUC", "IMPOSTOS",
                             "MANUTENCAO", "CUSTOS_FIXOS"]
    res = wb["Resultados"]
    assert str(res["C4"].value).startswith("=SUMIFS(")
    assert str(res["H4"].value) == "=C4-G4"
    assert str(wb["GASOLEO"]["H2"].value).startswith("=ROUND(")
