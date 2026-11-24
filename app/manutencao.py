"""Manutenção preventiva por quilometragem (óleo, filtros, pneus, travões...).

km atual da viatura = viaturas.km_atual (maior leitura válida, ver odometro.py) ou a última revisão do plano.
km próxima = km da última revisão + intervalo; km restantes = km próxima - km atual.
Alerta amarelo a 2500 km ou menos, vermelho quando chega a 0 (revisão em atraso).
"""
from __future__ import annotations

import sqlite3

from . import database as db
from .calculos import parse_data, parse_numero

LIMIAR_AVISO_KM = 2500
CAMPOS = ("matricula", "tipo_servico", "km_ultima_revisao", "data_ultima_revisao", "intervalo_km", "notas")
SERVICOS_SUGERIDOS = ("Mudança de óleo e filtros", "Filtro de ar", "Filtro de gasóleo", "Pneus",
                      "Travões (pastilhas/discos)", "Correia de distribuição", "Revisão geral")


def km_atual(con: sqlite3.Connection, matricula: str) -> int | None:
    # v6.8: só leituras válidas do conta-quilómetros (um zero a mais já não estraga os planos)
    from . import odometro
    top = odometro.anterior(con, matricula)
    row = con.execute("SELECT MAX(km_ultima_revisao) FROM manutencao_planos WHERE matricula = ?",
                      (matricula,)).fetchone()
    valores = [v for v in (top["km"] if top else None, row[0] if row else None) if v is not None]
    return int(max(valores)) if valores else None


def estado(km_restantes: int | None) -> str:
    if km_restantes is None:
        return "ok"
    if km_restantes <= 0:
        return "urgente"
    if km_restantes <= LIMIAR_AVISO_KM:
        return "aviso"
    return "ok"


def _calcular(plano: dict, km: int | None) -> dict:
    proxima = int(plano["km_ultima_revisao"]) + int(plano["intervalo_km"])
    atual = km if km is not None else int(plano["km_ultima_revisao"])
    restantes = proxima - atual
    return {**plano, "km_atual": atual, "km_proxima": proxima, "km_restantes": restantes,
            "alerta": estado(restantes)}


def listar(con: sqlite3.Connection, matricula: str | None = None) -> list[dict]:
    from . import odometro
    # sem uma consulta por viatura: maior leitura válida de todas as viaturas de uma vez e, na mesma consulta dos
    # planos, a maior revisão registada da viatura (o mesmo que km_atual() calcula viatura a viatura)
    sql = ("SELECT p.*, v.descricao AS viatura, v.ativa, "
           "MAX(p.km_ultima_revisao) OVER (PARTITION BY p.matricula) AS _km_revisao "
           "FROM manutencao_planos p JOIN viaturas v ON v.matricula = p.matricula")
    args: list = []
    if matricula:
        sql += " WHERE p.matricula = ?"
        args.append(db.normalizar_matricula(matricula))
    leituras = odometro.maior_por_viatura(con)
    itens = []
    for r in con.execute(sql, args).fetchall():
        plano = dict(r)
        valores = [v for v in (leituras.get(plano["matricula"]), plano.pop("_km_revisao")) if v is not None]
        itens.append(_calcular(plano, int(max(valores)) if valores else None))
    itens.sort(key=lambda p: (p["km_restantes"], p["matricula"], p["tipo_servico"]))
    return itens


def alertas(con: sqlite3.Connection) -> list[dict]:
    return [p for p in listar(con) if p["alerta"] != "ok" and p["ativa"]]


def obter(con: sqlite3.Connection, id_: int) -> dict:
    row = con.execute("SELECT * FROM manutencao_planos WHERE id = ?", (id_,)).fetchone()
    if not row:
        raise LookupError("Plano de manutenção não encontrado")
    return _calcular(dict(row), km_atual(con, row["matricula"]))


def _inteiro(valor, nome: str, minimo: int) -> int:
    n = parse_numero(valor)
    if n is None:
        raise ValueError(f"Indique {nome}")
    n = int(round(n))
    if n < minimo:
        raise ValueError(f"{nome[0].upper() + nome[1:]} inválido")
    return n


def preparar(con: sqlite3.Connection, dados: dict, atual: dict | None = None) -> dict:
    base = {k: (atual or {}).get(k) for k in CAMPOS}
    base.update({k: v for k, v in dados.items() if k in CAMPOS})
    m = db.normalizar_matricula(base.get("matricula"))
    if not m or m == db.MATRICULA_GERAL:
        raise ValueError("Escolha a viatura")
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe")
    servico = str(base.get("tipo_servico") or "").strip()
    if not servico:
        raise ValueError("Indique o tipo de serviço")
    return {
        "matricula": m,
        "tipo_servico": servico,
        "km_ultima_revisao": _inteiro(base.get("km_ultima_revisao"), "os km da última revisão", 0),
        "data_ultima_revisao": parse_data(base["data_ultima_revisao"]) if base.get("data_ultima_revisao") else None,
        "intervalo_km": _inteiro(base.get("intervalo_km"), "o intervalo em km", 1),
        "notas": str(base.get("notas") or "").strip() or None,
    }


def criar(con: sqlite3.Connection, dados: dict) -> dict:
    reg = preparar(con, dados)
    cur = con.execute(f"INSERT INTO manutencao_planos ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})",
                      list(reg.values()))
    return obter(con, cur.lastrowid)


def editar(con: sqlite3.Connection, id_: int, dados: dict) -> dict:
    reg = preparar(con, dados, obter(con, id_))
    con.execute(f"UPDATE manutencao_planos SET {', '.join(f'{c} = ?' for c in reg)} WHERE id = ?",
                (*reg.values(), id_))
    return obter(con, id_)


def apagar(con: sqlite3.Connection, id_: int) -> None:
    obter(con, id_)
    con.execute("DELETE FROM manutencao_planos WHERE id = ?", (id_,))


def registar_revisao(con: sqlite3.Connection, ids: list, matricula: str, km, data: str) -> list[int]:
    """Serviço feito na oficina: os planos escolhidos passam a contar a partir destes km/data."""
    km_n = parse_numero(km)
    if km_n is None:
        raise ValueError("Indique os km na oficina para atualizar o plano de manutenção")
    atualizados = []
    for id_ in ids or []:
        plano = con.execute("SELECT matricula FROM manutencao_planos WHERE id = ?", (int(id_),)).fetchone()
        if not plano or plano["matricula"] != matricula:
            raise ValueError("Plano de manutenção inválido para esta viatura")
        con.execute("UPDATE manutencao_planos SET km_ultima_revisao = ?, data_ultima_revisao = ? WHERE id = ?",
                    (int(round(km_n)), data, int(id_)))
        atualizados.append(int(id_))
    return atualizados
