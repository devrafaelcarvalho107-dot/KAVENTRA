"""Meses fechados para contabilidade (v6.12).

Depois de o contabilista fechar um mês (AAAA-MM), nenhum registo com data nesse mês pode ser criado, editado,
apagado ou importado (CSV, extratos, e-Fatura, SAF-T, sincronização offline): a API responde 403 com a mensagem
`MENSAGEM`. A verificação é feita em Python, na mesma transação da escrita (sem triggers SQLite, para não
interferir com migrações, limpeza total nem a correção de matrículas). Reabrir o período volta a permitir
alterações. Fechar e reabrir ficam no registo de auditoria.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

MENSAGEM = ("O mês {periodo} está fechado para contabilidade. Reabra o período na aba Impostos "
            "se precisar de efetuar alterações.")
_RE_PERIODO = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class PeriodoFechado(Exception):
    """Escrita num mês fechado. Não é ValueError de propósito: as importações apanham ValueError por linha e
    este erro tem de interromper a importação inteira (rollback) e chegar à API como 403."""

    def __init__(self, periodo: str):
        self.periodo = periodo
        super().__init__(MENSAGEM.format(periodo=periodo))


def validar_periodo(periodo) -> str:
    p = str(periodo or "").strip()
    m = _RE_PERIODO.match(p)
    if not m or not 2000 <= int(m.group(1)) <= 2100:
        raise ValueError("Período inválido (use AAAA-MM, p. ex. 2026-03)")
    return p


def periodo_de(data) -> str | None:
    """'2026-03-15' ou '2026-03-15T10:00' -> '2026-03'. Sem data -> None."""
    s = str(data or "").strip()
    return s[:7] if len(s) >= 7 and _RE_PERIODO.match(s[:7]) else None


def fechados(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT periodo FROM periodos_fechados")}


def esta_fechado(con: sqlite3.Connection, data) -> bool:
    p = periodo_de(data)
    return bool(p) and con.execute("SELECT 1 FROM periodos_fechados WHERE periodo = ?", (p,)).fetchone() is not None


def verificar(con: sqlite3.Connection, *datas) -> None:
    """Lança PeriodoFechado se alguma das datas cair num mês fechado."""
    for d in datas:
        if esta_fechado(con, d):
            raise PeriodoFechado(periodo_de(d))


def listar(con: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT periodo, fechado_em, fechado_por, nota FROM periodos_fechados ORDER BY periodo DESC")]


def fechar(con: sqlite3.Connection, periodo, por: str, nota: str | None = None) -> dict:
    p = validar_periodo(periodo)
    if con.execute("SELECT 1 FROM periodos_fechados WHERE periodo = ?", (p,)).fetchone():
        raise ValueError(f"O mês {p} já está fechado")
    nota = (str(nota).strip()[:300] or None) if nota else None
    reg = {"periodo": p, "fechado_em": datetime.now().isoformat(timespec="seconds"), "fechado_por": por, "nota": nota}
    con.execute("INSERT INTO periodos_fechados (periodo, fechado_em, fechado_por, nota) VALUES (?, ?, ?, ?)",
                tuple(reg.values()))
    return reg


def reabrir(con: sqlite3.Connection, periodo) -> dict:
    p = validar_periodo(periodo)
    row = con.execute("SELECT periodo, fechado_em, fechado_por, nota FROM periodos_fechados WHERE periodo = ?",
                      (p,)).fetchone()
    if row is None:
        raise LookupError(f"O mês {p} não está fechado")
    con.execute("DELETE FROM periodos_fechados WHERE periodo = ?", (p,))
    return dict(row)
