"""Consultas de leitura: listagens com filtros, dashboard e faturas em falta."""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date

from . import database as db
from .calculos import arred, consumo_medio, resumo_matricula

# Campos editáveis de cada tabela de registos (comprovativo_path é gerido à parte)
TABELAS: dict[str, dict] = {
    "gasoleo": {
        "campos": ["matricula", "data", "produto", "km", "quantidade", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "preco_base", "preco_acordado"],
        "texto": ["produto"],
        "comprovativo": True,
    },
    "oficina": {
        "campos": ["matricula", "data", "fornecedor", "descricao", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "estado_efatura"],
        "texto": ["fornecedor", "descricao", "estado_efatura"],
        "comprovativo": True,
    },
    "faturacao": {
        "campos": ["matricula", "data", "cliente", "descricao", "num_fatura", "valor_sem_iva",
                   "taxa_iva", "valor_iva", "valor_final"],
        "texto": ["cliente", "descricao", "num_fatura"],
        "comprovativo": False,
    },
    "outros_gastos": {
        "campos": ["matricula", "data", "categoria", "descricao", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "estado_efatura"],
        "texto": ["categoria", "descricao", "estado_efatura"],
        "comprovativo": True,
    },
}

ESTADOS_PENDENTES = ("Pedir 2ª Via", "Sem Fatura")


def periodo(ano: int, mes: int | None) -> tuple[str, str]:
    if mes:
        if not 1 <= int(mes) <= 12:
            raise ValueError("Mês inválido")
        ini = date(int(ano), int(mes), 1)
        fim = date(int(ano), int(mes), monthrange(int(ano), int(mes))[1])
    else:
        ini, fim = date(int(ano), 1, 1), date(int(ano), 12, 31)
    return ini.isoformat(), fim.isoformat()


def listar(
    con: sqlite3.Connection,
    tabela: str,
    matricula: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    q: str | None = None,
    estado: str | None = None,
) -> list[dict]:
    cfg = TABELAS[tabela]
    where, args = [], []
    if matricula:
        where.append("matricula = ?")
        args.append(db.normalizar_matricula(matricula))
    if data_inicio:
        where.append("data >= ?")
        args.append(data_inicio)
    if data_fim:
        where.append("data <= ?")
        args.append(data_fim)
    if estado and "estado_efatura" in cfg["campos"]:
        where.append("estado_efatura = ?")
        args.append(estado)
    if q:
        campos = ["matricula", *cfg["texto"]]
        where.append("(" + " OR ".join(f"COALESCE({c},'') LIKE ?" for c in campos) + ")")
        args.extend([f"%{q.strip()}%"] * len(campos))
    sql = f"SELECT * FROM {tabela}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY data DESC, id DESC"
    return [dict(r) for r in con.execute(sql, args)]


def _somas(con: sqlite3.Connection, tabela: str, ini: str, fim: str) -> dict[str, float]:
    rows = con.execute(
        f"SELECT matricula, SUM(valor_sem_iva) AS total FROM {tabela} "
        "WHERE data BETWEEN ? AND ? GROUP BY matricula",
        (ini, fim),
    )
    return {r["matricula"]: r["total"] or 0.0 for r in rows}


def consumo_viatura(con: sqlite3.Connection, matricula: str, ini: str, fim: str) -> float | None:
    rows = con.execute(
        "SELECT id, km, quantidade, data, produto FROM gasoleo "
        "WHERE matricula = ? AND data BETWEEN ? AND ?",
        (matricula, ini, fim),
    )
    return consumo_medio([dict(r) for r in rows])


def dashboard(con: sqlite3.Connection, ano: int, mes: int | None) -> dict:
    ini, fim = periodo(ano, mes)
    fat = _somas(con, "faturacao", ini, fim)
    gas = _somas(con, "gasoleo", ini, fim)
    ofi = _somas(con, "oficina", ini, fim)
    out = _somas(con, "outros_gastos", ini, fim)

    viaturas = con.execute(
        "SELECT matricula, descricao, ativa FROM viaturas "
        "ORDER BY matricula = ?, matricula",
        (db.MATRICULA_GERAL,),
    ).fetchall()
    linhas = []
    for v in viaturas:
        m = v["matricula"]
        tem_mov = any(m in d for d in (fat, gas, ofi, out))
        if not tem_mov and (not v["ativa"] or m == db.MATRICULA_GERAL):
            continue
        linha = resumo_matricula(fat.get(m, 0), gas.get(m, 0), ofi.get(m, 0), out.get(m, 0))
        linha["consumo_medio"] = None if m == db.MATRICULA_GERAL else consumo_viatura(con, m, ini, fim)
        linha.update(matricula=m, descricao=v["descricao"], ativa=bool(v["ativa"]))
        linhas.append(linha)

    tot = resumo_matricula(sum(fat.values()), sum(gas.values()), sum(ofi.values()), sum(out.values()))
    return {
        "ano": int(ano),
        "mes": int(mes) if mes else None,
        "data_inicio": ini,
        "data_fim": fim,
        "kpis": {
            "faturacao_total": tot["faturacao"],
            "gastos_total": tot["total_gastos"],
            "resultado": tot["resultado"],
            "margem": tot["margem"],
            "gasoleo": tot["gasoleo"],
            "oficina": tot["oficina"],
            "outros": tot["outros"],
        },
        "linhas": linhas,
    }


def anos_disponiveis(con: sqlite3.Connection) -> list[int]:
    anos = {date.today().year}
    for t in TABELAS:
        for r in con.execute(f"SELECT DISTINCT substr(data, 1, 4) AS a FROM {t}"):
            if r["a"] and r["a"].isdigit():
                anos.add(int(r["a"]))
    return sorted(anos, reverse=True)


def faturas_pendentes(con: sqlite3.Connection, matricula: str | None = None) -> dict:
    marcas = ",".join("?" for _ in ESTADOS_PENDENTES)
    filtro = " AND matricula = ?" if matricula else ""
    extra = [db.normalizar_matricula(matricula)] if matricula else []
    itens = []
    for tabela, fornecedor in (("oficina", "fornecedor"), ("outros_gastos", "categoria")):
        rows = con.execute(
            f"SELECT id, matricula, data, {fornecedor} AS entidade, descricao, valor_sem_iva, "
            f"valor_final, estado_efatura, comprovativo_path FROM {tabela} "
            f"WHERE estado_efatura IN ({marcas}){filtro} ORDER BY data",
            (*ESTADOS_PENDENTES, *extra),
        )
        for r in rows:
            d = dict(r)
            d["tabela"] = tabela
            itens.append(d)
    itens.sort(key=lambda d: (d["data"], d["matricula"]))
    return {
        "itens": itens,
        "total": len(itens),
        "valor_sem_iva": arred(sum(i["valor_sem_iva"] or 0 for i in itens)),
    }
