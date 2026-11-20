"""Exportação mensal (ou anual) para Excel com fórmulas dinâmicas."""
from __future__ import annotations

import io
import sqlite3
from datetime import date

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import relatorios

MOEDA = '#,##0.00 "€"'
DATA = "DD/MM/YYYY"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
         "Setembro", "Outubro", "Novembro", "Dezembro"]

CAB_FILL = PatternFill("solid", fgColor="1E3A8A")
CAB_FONT = Font(bold=True, color="FFFFFF")
TOT_FILL = PatternFill("solid", fgColor="E5E7EB")
FINO = Side(style="thin", color="CBD5E1")
BORDA = Border(top=FINO, bottom=FINO, left=FINO, right=FINO)

# (titulo, campo|None, formato, largura). Campos especiais: "=IVA", "=FINAL"
FOLHAS = {
    "GASOLEO": ("gasoleo", [
        ("Matrícula", "matricula", None, 12), ("Data", "data", DATA, 12), ("Produto", "produto", None, 10),
        ("Km", "km", "#,##0", 11), ("Quantidade (L)", "quantidade", "#,##0.00", 13),
        ("Valor S/IVA", "valor_sem_iva", MOEDA, 14), ("Taxa IVA %", "taxa_iva", "0.##", 10),
        ("IVA", "=IVA", MOEDA, 12), ("Valor Final", "=FINAL", MOEDA, 14),
        ("Pr. Base", "preco_base", "0.0000", 10), ("Pr. Acordado", "preco_acordado", "0.0000", 12),
        ("Comprovativo", "comprovativo_path", None, 16),
    ]),
    "OFICINA": ("oficina", [
        ("Matrícula", "matricula", None, 12), ("Data", "data", DATA, 12), ("Fornecedor", "fornecedor", None, 22),
        ("Descrição", "descricao", None, 30), ("Valor S/IVA", "valor_sem_iva", MOEDA, 14),
        ("Taxa IVA %", "taxa_iva", "0.##", 10), ("IVA", "=IVA", MOEDA, 12), ("Valor Final", "=FINAL", MOEDA, 14),
        ("Estado e-Fatura", "estado_efatura", None, 20), ("Comprovativo", "comprovativo_path", None, 16),
    ]),
    "FATURACAO": ("faturacao", [
        ("Matrícula", "matricula", None, 12), ("Data", "data", DATA, 12), ("Cliente", "cliente", None, 22),
        ("Descrição", "descricao", None, 30), ("Nº Fatura", "num_fatura", None, 14),
        ("Valor S/IVA", "valor_sem_iva", MOEDA, 14), ("Taxa IVA %", "taxa_iva", "0.##", 10),
        ("IVA", "=IVA", MOEDA, 12), ("Valor Final", "=FINAL", MOEDA, 14),
    ]),
    "OUTROS_GASTOS": ("outros_gastos", [
        ("Matrícula", "matricula", None, 12), ("Data", "data", DATA, 12), ("Categoria", "categoria", None, 22),
        ("Descrição", "descricao", None, 30), ("Valor S/IVA", "valor_sem_iva", MOEDA, 14),
        ("Taxa IVA %", "taxa_iva", "0.##", 10), ("IVA", "=IVA", MOEDA, 12), ("Valor Final", "=FINAL", MOEDA, 14),
        ("Estado e-Fatura", "estado_efatura", None, 20), ("Comprovativo", "comprovativo_path", None, 16),
    ]),
}


def _cabecalho(ws, linha: int, titulos: list[str]) -> None:
    for i, t in enumerate(titulos, start=1):
        c = ws.cell(row=linha, column=i, value=t)
        c.fill, c.font, c.border = CAB_FILL, CAB_FONT, BORDA
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _folha_dados(wb: Workbook, nome: str, tabela: str, colunas: list, itens: list[dict]) -> dict:
    """Escreve uma folha de registos; devolve letras das colunas e a última linha de dados."""
    ws = wb.create_sheet(nome)
    _cabecalho(ws, 1, [c[0] for c in colunas])
    letra = {campo: get_column_letter(i) for i, (_, campo, _, _) in enumerate(colunas, start=1)}
    col_s, col_t, col_iva = letra["valor_sem_iva"], letra["taxa_iva"], letra["=IVA"]

    itens = sorted(itens, key=lambda d: (d["data"], d["matricula"], d["id"]))
    for r, item in enumerate(itens, start=2):
        for i, (_, campo, fmt, _) in enumerate(colunas, start=1):
            if campo == "=IVA":
                v = f"=ROUND({col_s}{r}*{col_t}{r}/100,2)"
            elif campo == "=FINAL":
                v = f"={col_s}{r}+{col_iva}{r}"
            elif campo == "data":
                v = date.fromisoformat(item["data"])
            elif campo == "comprovativo_path":
                v = "Sim" if item.get(campo) else ""
            else:
                v = item.get(campo)
            c = ws.cell(row=r, column=i, value=v)
            c.border = BORDA
            if fmt:
                c.number_format = fmt

    ultima = max(len(itens) + 1, 2)  # pelo menos uma linha (vazia) para as fórmulas
    tot = ultima + 1
    ws.cell(row=tot, column=1, value="TOTAL").font = Font(bold=True)
    for i, (_, campo, fmt, _) in enumerate(colunas, start=1):
        c = ws.cell(row=tot, column=i)
        c.fill, c.border = TOT_FILL, BORDA
        if campo in ("valor_sem_iva", "=IVA", "=FINAL", "quantidade"):
            L = get_column_letter(i)
            c.value = f"=SUM({L}2:{L}{ultima})"
            c.number_format = fmt
            c.font = Font(bold=True)

    for i, (_, _, _, larg) in enumerate(colunas, start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{ultima}"
    return {"folha": nome, "matricula": letra["matricula"], "sem_iva": col_s, "ultima": ultima}


def gerar_excel(con: sqlite3.Connection, ano: int, mes: int | None) -> bytes:
    ini, fim = relatorios.periodo(ano, mes)
    dash = relatorios.dashboard(con, ano, mes)

    wb = Workbook()
    ws = wb.active
    ws.title = "Resultados"

    refs = {}
    for nome, (tabela, colunas) in FOLHAS.items():
        itens = relatorios.listar(con, tabela, data_inicio=ini, data_fim=fim)
        refs[tabela] = _folha_dados(wb, nome, tabela, colunas, itens)

    periodo_txt = f"{MESES[int(mes) - 1]} {ano}" if mes else f"Ano completo {ano}"
    ws["A1"] = f"KAVENTRA — Rafael Transportes · Resultados {periodo_txt} (valores S/IVA)"
    ws["A1"].font = Font(bold=True, size=14, color="1E3A8A")
    ws.merge_cells("A1:J1")

    titulos = ["Matrícula", "Descrição", "Faturação", "Gasóleo/AdBlue", "Oficina", "Outros",
               "Total Gastos", "Resultado", "Margem %", "Consumo Médio (L/100km)"]
    _cabecalho(ws, 3, titulos)

    def sumifs(tabela: str, linha: int) -> str:
        r = refs[tabela]
        f, s, m, u = r["folha"], r["sem_iva"], r["matricula"], r["ultima"]
        return f"=SUMIFS('{f}'!${s}$2:${s}${u},'{f}'!${m}$2:${m}${u},$A{linha})"

    primeira = 4
    linhas = dash["linhas"]
    for idx, ln in enumerate(linhas):
        r = primeira + idx
        valores = [
            ln["matricula"], ln["descricao"] or "",
            sumifs("faturacao", r), sumifs("gasoleo", r), sumifs("oficina", r), sumifs("outros_gastos", r),
            f"=D{r}+E{r}+F{r}", f"=C{r}-G{r}", f'=IF(C{r}=0,"",H{r}/C{r})',
            ln["consumo_medio"] if ln["consumo_medio"] is not None else "",
        ]
        for i, v in enumerate(valores, start=1):
            c = ws.cell(row=r, column=i, value=v)
            c.border = BORDA
            if 3 <= i <= 8:
                c.number_format = MOEDA
            elif i == 9:
                c.number_format = "0.0%"
            elif i == 10:
                c.number_format = "0.00"

    ultima = primeira + max(len(linhas), 1) - 1
    tot = ultima + 1
    ws.cell(row=tot, column=1, value="TOTAL")
    for i in range(1, 11):
        c = ws.cell(row=tot, column=i)
        c.fill, c.border, c.font = TOT_FILL, BORDA, Font(bold=True)
        L = get_column_letter(i)
        if 3 <= i <= 8:
            c.value = f"=SUM({L}{primeira}:{L}{ultima})"
            c.number_format = MOEDA
        elif i == 9:
            c.value = f'=IF(C{tot}=0,"",H{tot}/C{tot})'
            c.number_format = "0.0%"

    verde = PatternFill("solid", fgColor="DCFCE7")
    vermelho = PatternFill("solid", fgColor="FEE2E2")
    for col in ("H", "I"):
        alvo = f"{col}{primeira}:{col}{tot}"
        ws.conditional_formatting.add(alvo, CellIsRule(operator="lessThan", formula=["0"],
                                                       fill=vermelho, font=Font(bold=True, color="B91C1C")))
        ws.conditional_formatting.add(alvo, CellIsRule(operator="greaterThanOrEqual", formula=["0"],
                                                       fill=verde, font=Font(bold=True, color="15803D")))

    ws.cell(row=tot + 2, column=1,
            value="Fórmulas dinâmicas: alterar valores nas folhas de dados atualiza esta folha.").font = Font(
        italic=True, color="64748B")
    for i, larg in enumerate([12, 24, 14, 15, 13, 13, 14, 14, 10, 14], start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "A4"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
