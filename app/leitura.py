"""Leitura de ficheiros tabulares (CSV/XLSX) e normalização de texto, partilhadas por todas as importações.

Usado por `extratos.py` (Via Verde, cartões, e-Fatura, CSV/XLSX personalizado), `importacao.py` (CSV de gasóleo)
e `saft.py`. CSV: separador `;`, `,` ou tabulação (o mais frequente nas primeiras linhas); codificação UTF-8 (com ou
sem BOM), UTF-16 com BOM (Excel «Unicode»), Windows-1252 ou Latin-1. XLSX: primeira folha, valores calculados.
"""
from __future__ import annotations

import csv
import io
import unicodedata
from datetime import date, datetime, time


def sem_acentos(texto) -> str:
    """'Matrícula' -> 'matricula' (minúsculas, sem diacríticos)."""
    n = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in n if not unicodedata.combining(c)).lower()


def chave(texto) -> str:
    """Chave de comparação de cabeçalhos: sem acentos, minúsculas e só letras/algarismos ('Valor S/IVA' -> 'valorsiva')."""
    return "".join(c for c in sem_acentos(texto) if c.isalnum())


def descodificar(conteudo: bytes) -> str:
    if conteudo[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Excel «Unicode» (UTF-16 com BOM)
        return conteudo.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return conteudo.decode(enc)
        except UnicodeDecodeError:
            continue
    return conteudo.decode("latin-1")


def _celula(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S") if (v.hour or v.minute or v.second) else v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    return str(v).strip()


def ler_tabela(conteudo: bytes, nome_ficheiro: str = "") -> list[list[str]]:
    """Linhas não vazias do ficheiro, com as células já aparadas. ValueError (PT) se não houver nada para ler."""
    if not conteudo:
        raise ValueError("O ficheiro está vazio")
    if nome_ficheiro.lower().endswith((".xlsx", ".xlsm")) or conteudo[:2] == b"PK":
        from openpyxl import load_workbook

        try:
            wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001 - qualquer falha do openpyxl vira mensagem para o utilizador
            raise ValueError(f"Não foi possível ler o Excel: {exc}") from None
        ws = wb.active
        linhas = [[_celula(v) for v in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        texto = descodificar(conteudo)
        primeiras = [ln for ln in texto.splitlines()[:15] if ln.strip()]
        contagem = {d: sum(ln.count(d) for ln in primeiras) for d in (";", ",", "\t")}
        delim = max(contagem, key=contagem.get) if any(contagem.values()) else ";"
        linhas = [[c.strip() for c in row] for row in csv.reader(io.StringIO(texto), delimiter=delim)]
    linhas = [ln for ln in linhas if any(c for c in ln)]
    if not linhas:
        raise ValueError("O ficheiro não tem linhas")
    return linhas
