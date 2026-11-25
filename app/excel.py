"""Exportação mensal (ou anual) para Excel com fórmulas dinâmicas."""
from __future__ import annotations

import io
import sqlite3
from datetime import date

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import custos_fixos, empresa, fiscal, manutencao, relatorios

MOEDA = '#,##0.00 "€"'
DATA = "DD/MM/YYYY"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
         "Setembro", "Outubro", "Novembro", "Dezembro"]

CAB_FILL = PatternFill("solid", fgColor="1E3A8A")
CAB_FONT = Font(bold=True, color="FFFFFF")
TOT_FILL = PatternFill("solid", fgColor="E5E7EB")
FINO = Side(style="thin", color="CBD5E1")
BORDA = Border(top=FINO, bottom=FINO, left=FINO, right=FINO)
PAGAMENTO_FILL = {
    "Paga": PatternFill("solid", fgColor="DCFCE7"),
    "Pendente": PatternFill("solid", fgColor="FEF9C3"),
    "vencida": PatternFill("solid", fgColor="FECACA"),
}
MANUT_FILL = {
    "ok": PatternFill("solid", fgColor="DCFCE7"),
    "aviso": PatternFill("solid", fgColor="FEF9C3"),
    "urgente": PatternFill("solid", fgColor="FECACA"),
}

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
        ("Prazo (dias)", "prazo_dias", "0", 9), ("Vencimento", "data_vencimento", DATA, 12),
        ("Estado Pagamento", "=PAGAMENTO", None, 18), ("Data Recebimento", "data_recebimento", DATA, 13),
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
            elif campo in ("data", "data_vencimento", "data_recebimento"):
                v = date.fromisoformat(item[campo]) if item.get(campo) else None
            elif campo == "=PAGAMENTO":
                if item.get("vencida"):
                    v = f"Vencida ({item.get('dias_atraso', 0)} d)"
                else:
                    v = item.get("estado_pagamento") or "Pendente"
            elif campo == "comprovativo_path":
                v = "Sim" if item.get(campo) else ""
            else:
                v = item.get(campo)
            c = ws.cell(row=r, column=i, value=v)
            c.border = BORDA
            if fmt:
                c.number_format = fmt
            if campo == "=PAGAMENTO":
                c.fill = PAGAMENTO_FILL.get("vencida" if item.get("vencida") else v, PatternFill())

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


def _identificacao(ws, texto: str, ultima_coluna: str) -> None:
    """Linha 2: Denominação · NIF · Morada · Alvará da empresa (v6.13)."""
    ws["A2"] = texto
    ws["A2"].font = Font(italic=True, size=10, color="334155")
    ws.merge_cells(f"A2:{ultima_coluna}2")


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
    dados_empresa = empresa.ler(con)
    identificacao = empresa.linha_identificacao(dados_empresa)
    ws["A1"] = f"KAVENTRA — {dados_empresa['nome']} · Resultados {periodo_txt} (valores S/IVA)"
    ws["A1"].font = Font(bold=True, size=14, color="1E3A8A")
    ws.merge_cells("A1:J1")
    _identificacao(ws, identificacao, "J")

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

    _folha_iuc(wb, con, ano)
    _folha_impostos(wb, con, ano, mes)
    _folha_manutencao(wb, con)
    _folha_custos_fixos(wb, con)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _escrever_linha(ws, linha: int, valores: list, formatos: dict[int, str] | None = None,
                    negrito: bool = False, preencher=None) -> None:
    for i, v in enumerate(valores, start=1):
        c = ws.cell(row=linha, column=i, value=v)
        c.border = BORDA
        if formatos and i in formatos:
            c.number_format = formatos[i]
        if negrito:
            c.font = Font(bold=True)
        if preencher is not None:
            c.fill = preencher


def _folha_iuc(wb: Workbook, con: sqlite3.Connection, ano: int) -> None:
    ws = wb.create_sheet("IUC")
    dados = fiscal.listar_iuc(con, ano)
    titulos = ["Matrícula", "Viatura", "Ano", "Prestação", "Mês", "Data Limite", "Valor (isento IVA)",
               "Estado", "Data Pagamento", "Comprovativo"]
    _cabecalho(ws, 1, titulos)
    cores = {
        "pago": PatternFill("solid", fgColor="DCFCE7"),
        "a_vencer": PatternFill("solid", fgColor="FEF9C3"),
        "atraso": PatternFill("solid", fgColor="FEE2E2"),
        "agendado": PatternFill("solid", fgColor="F1F5F9"),
    }
    formatos = {6: DATA, 7: MOEDA, 9: DATA}
    for r, i in enumerate(dados["itens"], start=2):
        _escrever_linha(ws, r, [
            i["matricula"], i.get("viatura_descricao") or "", i["ano"], i["prestacao"], i["mes_vencimento"],
            date.fromisoformat(i["data_limite"]), i["valor"], i["estado"],
            date.fromisoformat(i["data_pagamento"]) if i["data_pagamento"] else None,
            "Sim" if i["comprovativo_path"] else "",
        ], formatos)
        ws.cell(row=r, column=8).fill = cores[i["alerta"]]
    ultima = max(len(dados["itens"]) + 1, 2)
    tot = ultima + 1
    _escrever_linha(ws, tot, ["TOTAL PREVISTO", "", "", "", "", "", f"=SUM(G2:G{ultima})", "", "", ""],
                    {7: MOEDA}, negrito=True, preencher=TOT_FILL)
    _escrever_linha(ws, tot + 1, ["TOTAL PAGO", "", "", "", "", "", f'=SUMIFS(G2:G{ultima},H2:H{ultima},"Pago")',
                                  "", "", ""], {7: MOEDA}, negrito=True, preencher=TOT_FILL)
    _escrever_linha(ws, tot + 2, ["PENDENTE / A VENCER", "", "", "", "", "", f"=G{tot}-G{tot + 1}", "", "", ""],
                    {7: MOEDA}, negrito=True, preencher=TOT_FILL)
    for i, larg in enumerate([12, 24, 7, 14, 6, 12, 16, 12, 14, 12], start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "A2"


def _folha_impostos(wb: Workbook, con: sqlite3.Connection, ano: int, mes: int | None) -> None:
    ws = wb.create_sheet("IMPOSTOS")
    ws["A1"] = f"Resumo fiscal {ano} (estimativa interna de gestão)"
    ws["A1"].font = Font(bold=True, size=14, color="1E3A8A")
    ws.merge_cells("A1:E1")
    _identificacao(ws, empresa.linha_identificacao(empresa.ler(con)), "E")

    # --- IVA do período exportado e por trimestre
    iva = fiscal.apuramento_iva(con, ano, mes)
    periodo_txt = f"{MESES[int(mes) - 1]} {ano}" if mes else f"Ano {ano}"
    ws["A3"] = f"Apuramento de IVA · {periodo_txt}"
    ws["A3"].font = Font(bold=True, size=12)
    _cabecalho(ws, 4, ["Categoria", "Base Tributável S/IVA", "IVA Total", "IVA Dedutível",
                       "IVA Não Dedutível / Retido"])
    fm = {2: MOEDA, 3: MOEDA, 4: MOEDA, 5: MOEDA}
    linha = 5
    for d in iva["detalhe"]:
        _escrever_linha(ws, linha, [d["categoria"], d["base"], d["iva_total"],
                                    d["iva_dedutivel"] if d["categoria"] != "Faturação" else None,
                                    d["iva_nao_dedutivel"] if d["categoria"] != "Faturação" else None], fm)
        linha += 1
    resumo_iva = [
        ("IVA Liquidado (faturação)", iva["iva_liquidado"]),
        ("IVA Dedutível Confirmado", iva["iva_dedutivel"]),
        ("IVA Retido por Falta de Fatura", iva["iva_retido_falta_fatura"]),
        ("IVA Estimado a Entregar ao Estado" if iva["saldo"] >= 0 else "Crédito de IVA a Recuperar",
         abs(iva["saldo"])),
    ]
    linha += 1
    for nome, valor in resumo_iva:
        _escrever_linha(ws, linha, [nome, valor], {2: MOEDA}, negrito=True, preencher=TOT_FILL)
        linha += 1

    linha += 1
    ws.cell(row=linha, column=1, value=f"IVA por trimestre · {ano}").font = Font(bold=True, size=12)
    linha += 1
    _cabecalho(ws, linha, ["Trimestre", "IVA Liquidado", "IVA Dedutível", "Retido (falta fatura)", "Saldo"])
    linha += 1
    for t in range(1, 5):
        q = fiscal.apuramento_iva(con, ano, trimestre=t)
        _escrever_linha(ws, linha, [f"{t}º Trimestre", q["iva_liquidado"], q["iva_dedutivel"],
                                    q["iva_retido_falta_fatura"], q["saldo"]], fm)
        linha += 1

    # --- IRC estimado do ano
    irc = fiscal.irc_anual(con, ano)
    cfg = irc["configuracoes"]
    linha += 1
    ws.cell(row=linha, column=1, value=f"Estimativa de IRC · acumulado {ano}").font = Font(bold=True, size=12)
    linha += 1
    for nome, valor, fmt in (
        ("Faturação S/IVA", irc["faturacao"], MOEDA),
        ("Gastos S/IVA (inclui IUC pago)", irc["gastos"], MOEDA),
        ("Lucro Acumulado (S/IVA)", irc["lucro"], MOEDA),
        (f"IRC PME até 50 000 € ({cfg['taxa_irc_pme']:g} %)", irc["irc_escalao_pme"], MOEDA),
        (f"IRC acima de 50 000 € ({cfg['taxa_irc_normal']:g} %)", irc["irc_escalao_normal"], MOEDA),
        (f"Derrama Municipal ({cfg['derrama']:g} %)", irc["derrama"], MOEDA),
        ("Reserva Estimada de IRC", irc["reserva_irc"], MOEDA),
        ("Lucro Líquido Após IRC", irc["lucro_liquido"], MOEDA),
    ):
        destaque = nome.startswith(("Lucro", "Reserva"))
        _escrever_linha(ws, linha, [nome, valor], {2: fmt}, negrito=destaque,
                        preencher=TOT_FILL if destaque else None)
        linha += 1
    linha += 1
    ws.cell(row=linha, column=1, value=(
        "Nota: estimativa interna de gestão, sujeita a ajustes contabilísticos anuais "
        "(amortizações, salários, tributações autónomas, etc.). Não substitui o apuramento do contabilista."
    )).font = Font(italic=True, color="64748B")
    for i, larg in enumerate([40, 20, 16, 16, 24], start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg


def _folha_manutencao(wb: Workbook, con: sqlite3.Connection) -> None:
    """Planos de manutenção preventiva com os km em falta (situação atual, não depende do período)."""
    ws = wb.create_sheet("MANUTENCAO")
    titulos = ["Matrícula", "Viatura", "Serviço", "Km Última Revisão", "Data Última Revisão", "Intervalo (km)",
               "Próxima (km)", "Km Atual", "Km Restantes", "Estado", "Notas"]
    _cabecalho(ws, 1, titulos)
    nomes = {"ok": "OK", "aviso": "Aviso (≤ 2 500 km)", "urgente": "Urgente"}
    for r, p in enumerate(manutencao.listar(con), start=2):
        _escrever_linha(ws, r, [
            p["matricula"], p.get("viatura") or "", p["tipo_servico"], p["km_ultima_revisao"],
            date.fromisoformat(p["data_ultima_revisao"]) if p.get("data_ultima_revisao") else None,
            p["intervalo_km"], f"=D{r}+F{r}", p["km_atual"], f"=G{r}-H{r}", nomes.get(p["alerta"], p["alerta"]),
            p.get("notas") or "",
        ], {4: "#,##0", 5: DATA, 6: "#,##0", 7: "#,##0", 8: "#,##0", 9: "#,##0"})
        ws.cell(row=r, column=10).fill = MANUT_FILL.get(p["alerta"], PatternFill())
    for i, larg in enumerate([12, 22, 22, 14, 14, 12, 12, 12, 12, 18, 30], start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "A2"


def _folha_custos_fixos(wb: Workbook, con: sqlite3.Connection) -> None:
    ws = wb.create_sheet("CUSTOS_FIXOS")
    dados = custos_fixos.listar(con)
    titulos = ["Matrícula", "Categoria", "Descrição", "Valor S/IVA", "Taxa IVA %", "IVA", "Valor Final",
               "Dia", "Desde", "Ativo", "Meses Lançados"]
    _cabecalho(ws, 1, titulos)
    for r, c in enumerate(dados["itens"], start=2):
        _escrever_linha(ws, r, [
            c["matricula"], c["categoria"], c.get("descricao") or "", c["valor_sem_iva"], c["taxa_iva"],
            f"=ROUND(D{r}*E{r}/100,2)", f"=D{r}+F{r}", c["dia_vencimento"], c.get("inicio") or "",
            "Sim" if c["ativo"] else "Não", c["meses_lancados"],
        ], {4: MOEDA, 5: "0.##", 6: MOEDA, 7: MOEDA})
    ultima = max(len(dados["itens"]) + 1, 2)
    tot = ultima + 1
    _escrever_linha(ws, tot, ["TOTAL MENSAL (ativos)", "", "", f'=SUMIFS(D2:D{ultima},J2:J{ultima},"Sim")', "",
                              f'=SUMIFS(F2:F{ultima},J2:J{ultima},"Sim")', f'=SUMIFS(G2:G{ultima},J2:J{ultima},"Sim")',
                              "", "", "", ""], {4: MOEDA, 6: MOEDA, 7: MOEDA}, negrito=True, preencher=TOT_FILL)
    for i, larg in enumerate([12, 26, 30, 14, 10, 12, 14, 6, 10, 7, 10], start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    ws.freeze_panes = "A2"
