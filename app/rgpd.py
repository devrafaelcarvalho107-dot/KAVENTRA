"""RGPD (v6.13): exportação dos dados de um utilizador e anonimização.

A anonimização troca o nome e a credencial do perfil e revoga o acesso, mas **não altera** os registos históricos
(gasóleo, oficina, outros gastos, faturação, quilómetros) nem o `auditoria_log`: a lei fiscal obriga a conservá-los
(art. 52.º do CIVA e art. 123.º do CIRC, 10 anos) e o RGPD (art. 17.º, n.º 3, al. b)) admite essa exceção.
"""
from __future__ import annotations

import csv
import io
import secrets
import sqlite3
from datetime import datetime

from . import auth

PREFIXO_ANONIMO = "Utilizador Anonimizado #"

# tabela -> colunas exportadas (nada de caminhos de comprovativos nem identificadores internos)
TABELAS = {
    "gasoleo": ("id", "data", "matricula", "produto", "km", "quantidade", "valor_final"),
    "oficina": ("id", "data", "matricula", "fornecedor", "descricao", "km", "valor_final"),
    "outros_gastos": ("id", "data", "matricula", "categoria", "descricao", "valor_final"),
    "faturacao": ("id", "data", "matricula", "cliente", "num_fatura", "valor_final"),
}
COM_CONFIRMACAO = ("gasoleo", "oficina", "outros_gastos")


def nome_anonimo(id_: int) -> str:
    return f"{PREFIXO_ANONIMO}{id_}"


def _perfil(u: dict) -> dict:
    return {"id": u["id"], "nome": u["nome"], "perfil": u["perfil"], "viaturas_permitidas": u["viaturas_permitidas"],
            "ativo": bool(u["ativo"]), "criado_em": u["criado_em"], "anonimizado_em": u.get("anonimizado_em")}


def exportar(con: sqlite3.Connection, u: dict) -> dict:
    """Perfil (sem credenciais) + registos que o utilizador lançou ou confirmou + o seu histórico de auditoria."""
    nome = u["nome"]
    registos = []
    for tabela, colunas in TABELAS.items():
        papel = "CASE WHEN registado_por = ? COLLATE NOCASE THEN 'registou' ELSE 'confirmou' END" \
            if tabela in COM_CONFIRMACAO else "'registou'"
        filtro = "registado_por = ? COLLATE NOCASE" + (
            " OR confirmado_por = ? COLLATE NOCASE" if tabela in COM_CONFIRMACAO else "")
        params = [nome, nome, nome] if tabela in COM_CONFIRMACAO else [nome]
        for r in con.execute(f"SELECT {', '.join(colunas)}, {papel} AS papel FROM {tabela} "
                             f"WHERE {filtro} ORDER BY data, id", params):
            registos.append({"tabela": tabela, **dict(r)})
    auditoria = [dict(r) for r in con.execute(
        "SELECT data_hora, acao, tabela, registo_id, origem_ip FROM auditoria_log "
        "WHERE utilizador = ? COLLATE NOCASE ORDER BY id", (nome,))]
    return {
        "exportado_em": datetime.now().isoformat(timespec="seconds"),
        "perfil": _perfil(u),
        "registos": registos,
        "auditoria": auditoria,
        "nota": "Dados conservados por obrigação fiscal (registos e auditoria). Credenciais nunca são exportadas.",
    }


def exportar_csv(dados: dict) -> bytes:
    """CSV para Excel PT (separador `;`, UTF-8 com BOM) com três blocos: perfil, registos e auditoria."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["Exportação RGPD", dados["exportado_em"]])
    w.writerow([])
    w.writerow(["PERFIL"])
    for chave, valor in dados["perfil"].items():
        w.writerow([chave, "" if valor is None else valor])
    w.writerow([])
    w.writerow(["REGISTOS", len(dados["registos"])])
    w.writerow(["tabela", "id", "data", "matricula", "papel", "descricao", "valor_final"])
    for r in dados["registos"]:
        descricao = r.get("descricao") or r.get("produto") or r.get("cliente") or r.get("categoria") or ""
        w.writerow([r["tabela"], r["id"], r["data"], r["matricula"], r["papel"], descricao,
                    "" if r.get("valor_final") is None else f"{float(r['valor_final']):.2f}".replace(".", ",")])
    w.writerow([])
    w.writerow(["AUDITORIA", len(dados["auditoria"])])
    w.writerow(["data_hora", "acao", "tabela", "registo_id", "origem_ip"])
    for a in dados["auditoria"]:
        w.writerow([a["data_hora"], a["acao"], a["tabela"] or "", a["registo_id"] or "", a["origem_ip"] or ""])
    w.writerow([])
    w.writerow([dados["nota"]])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def anonimizar(con: sqlite3.Connection, u: dict) -> str:
    """Troca nome e credencial, revoga sessões e mantém o utilizador inativo. Devolve o novo nome."""
    if u.get("anonimizado_em"):
        raise ValueError("Este utilizador já foi anonimizado")
    if u["ativo"]:
        raise ValueError("Desative o utilizador antes de anonimizar")
    novo = nome_anonimo(u["id"])
    if con.execute("SELECT 1 FROM utilizadores WHERE nome = ? COLLATE NOCASE AND id != ?", (novo, u["id"])).fetchone():
        raise ValueError("Já existe um utilizador com o nome reservado para a anonimização")
    con.execute(
        "UPDATE utilizadores SET nome = ?, credencial_hash = ?, ativo = 0, "
        "token_version = token_version + 1, anonimizado_em = ? WHERE id = ?",
        (novo, auth.hash_pin(secrets.token_urlsafe(32)), datetime.now().isoformat(timespec="seconds"), u["id"]),
    )
    return novo
