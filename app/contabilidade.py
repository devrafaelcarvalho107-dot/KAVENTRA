"""Pacote para o contabilista: ZIP com o Excel do período e os comprovativos organizados por categoria.

Estrutura:
    KAVENTRA_2026-03.xlsx
    Comprovativos/Gasoleo/2026-03-14_00-AA-00_Gasoleo_120.50_EUR.jpg
    Comprovativos/Oficina/...
    Comprovativos/Outros_Gastos/...
    Comprovativos/IUC/...

Nome de cada ficheiro: AAAA-MM-DD_MATRICULA_Categoria_ValorSemIVA_EUR.<ext>
"""
from __future__ import annotations

import io
import re
import sqlite3
import unicodedata
import zipfile
from pathlib import Path

from . import custos_fixos, empresa, excel
from . import database as db

PASTAS = ("Gasoleo", "Oficina", "Outros_Gastos", "IUC")


def _limpo(texto: str | None) -> str:
    """Texto seguro para nome de ficheiro (sem acentos, espaços ou símbolos)."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-") or "Outros"


def nome_ficheiro(data: str, matricula: str, categoria: str, valor_sem_iva: float | None, extensao: str) -> str:
    valor = f"{float(valor_sem_iva or 0):.2f}"
    ext = extensao if extensao.startswith(".") else f".{extensao}"
    return f"{data}_{_limpo(matricula)}_{_limpo(categoria)}_{valor}_EUR{ext.lower()}"


def _periodo_sql(coluna: str, ano: int, mes: int | None) -> tuple[str, list]:
    if mes:
        return f"substr({coluna}, 1, 7) = ?", [f"{ano}-{mes:02d}"]
    return f"substr({coluna}, 1, 4) = ?", [str(ano)]


def _comprovativos(con: sqlite3.Connection, ano: int, mes: int | None) -> list[tuple[str, dict]]:
    """(pasta, linha) de todos os registos do período com ficheiro de comprovativo."""
    itens: list[tuple[str, dict]] = []
    onde, par = _periodo_sql("data", ano, mes)
    for tabela, pasta in (("gasoleo", "Gasoleo"), ("oficina", "Oficina"), ("outros_gastos", "Outros_Gastos")):
        for r in con.execute(
            f"SELECT * FROM {tabela} WHERE comprovativo_path IS NOT NULL AND comprovativo_path != '' "
            f"AND {onde} ORDER BY data, id", par):
            r = dict(r)
            r["_categoria"] = {"gasoleo": r.get("produto") or "Gasoleo", "oficina": "Oficina"}.get(
                tabela, r.get("categoria"))
            itens.append((pasta, r))
    # IUC: o período é o do pagamento (cai na data de pagamento; sem ela, no ano do registo)
    for r in con.execute(
            "SELECT * FROM iuc_registos WHERE comprovativo_path IS NOT NULL AND comprovativo_path != '' "
            "ORDER BY ano, id"):
        r = dict(r)
        data = r.get("data_pagamento") or r.get("data_limite") or f"{r['ano']}-01-01"
        if (data[:7] == f"{ano}-{mes:02d}") if mes else (data[:4] == str(ano)):
            r.update(data=data, valor_sem_iva=r.get("valor"), _categoria="IUC")
            itens.append(("IUC", r))
    return itens


def gerar_zip(con: sqlite3.Connection, ano: int, mes: int | None) -> tuple[bytes, str]:
    """Devolve (conteúdo do ZIP, nome do ficheiro)."""
    mes = mes or None
    custos_fixos.gerar_periodo(con, ano, mes)
    sufixo = f"{ano}-{mes:02d}" if mes else f"{ano}"
    base = f"KAVENTRA_{sufixo}"
    usados: set[str] = set()
    omitidos = 0

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{base}.xlsx", excel.gerar_excel(con, ano, mes))
        z.writestr("EMPRESA.txt", "\r\n".join(f"{r}: {v}" for r, v in empresa.linhas_cabecalho(empresa.ler(con)))
                   + f"\r\nPeríodo: {sufixo}\r\n")
        for pasta, r in _comprovativos(con, ano, mes):
            origem = db.comprovativos_dir() / Path(r["comprovativo_path"]).name
            if not origem.is_file():
                omitidos += 1
                continue
            nome = nome_ficheiro(r["data"], r["matricula"], r["_categoria"], r.get("valor_sem_iva"), origem.suffix or ".bin")
            destino = f"Comprovativos/{pasta}/{nome}"
            n = 2
            while destino in usados:  # dois documentos iguais no mesmo dia: acrescenta _2, _3…
                stem, ext = nome.rsplit(".", 1) if "." in nome else (nome, "")
                destino = f"Comprovativos/{pasta}/{stem}_{n}" + (f".{ext}" if ext else "")
                n += 1
            usados.add(destino)
            z.write(origem, destino, compress_type=zipfile.ZIP_STORED)
        if omitidos:
            z.writestr("Comprovativos/LEIA-ME.txt",
                       f"{omitidos} comprovativo(s) registado(s) não foram encontrados no disco e não foram incluídos.\n")
    return buf.getvalue(), f"KAVENTRA_Contabilidade_{sufixo}.zip"
