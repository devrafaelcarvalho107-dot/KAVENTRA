"""Registo de auditoria (`auditoria_log`): quem fez o quê, quando e de onde.

Só se acrescentam linhas; nada na aplicação as apaga ou altera. Um erro aqui nunca pode estragar o pedido.
Os valores de credenciais (passwords/PIN/hash) nunca são gravados.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime

from . import database as db

LIMITE_DETALHES = 4000
ACOES = ("CRIAR", "EDITAR", "APAGAR", "RESTAURAR_BACKUP", "CRIAR_BACKUP", "IMPORTAR", "ALTERAR_CREDENCIAL",
         "ALTERAR_VIATURAS", "ATIVAR", "DESATIVAR", "TERMINAR_SESSOES", "LOGIN", "LOGIN_FALHADO", "ACESSO_NEGADO", "ZERAR_SISTEMA",
         "FECHAR_MES", "REABRIR_MES", "EDITAR_EMPRESA", "EXPORTAR_RGPD", "ANONIMIZAR", "DESFAZER")

# Pedidos que apenas analisam/calculam (nada é gravado): não entram no registo
SEM_REGISTO = re.compile(r"^/api/(importar/extrato/analisar|faturacao/saft/analisar|qr-at/interpretar)$")
# (expressão do caminho, tabela, grupo com o id do registo)
ALVOS = (
    (re.compile(r"^/api/registos/(?P<t>\w+)/(?P<id>\d+)(/comprovativo)?$"), None),
    (re.compile(r"^/api/faturacao/(?P<id>\d+)/pagar$"), "faturacao"),
    (re.compile(r"^/api/iuc/(?P<id>\d+)"), "iuc_registos"),
    (re.compile(r"^/api/custos-fixos/(?P<id>\d+)(/gerar-em-falta)?$"), "custos_fixos"),
    (re.compile(r"^/api/manutencao/(?P<id>\d+)$"), "manutencao_planos"),
    (re.compile(r"^/api/utilizadores/(?P<id>\d+)"), "utilizadores"),
    (re.compile(r"^/api/viaturas/(?P<id>[^/]+)$"), "viaturas"),
    # criações (o caminho não traz o id; o handler pode acrescentá-lo com `_anotar`)
    (re.compile(r"^/api/registos/(?P<t>\w+)$"), None),
    (re.compile(r"^/api/viaturas$"), "viaturas"),
    (re.compile(r"^/api/custos-fixos$"), "custos_fixos"),
    (re.compile(r"^/api/manutencao$"), "manutencao_planos"),
    (re.compile(r"^/api/utilizadores$"), "utilizadores"),
)


def _json(detalhes) -> str | None:
    if detalhes in (None, "", {}):
        return None
    texto = json.dumps(detalhes, ensure_ascii=False, default=str)
    return texto if len(texto) <= LIMITE_DETALHES else texto[:LIMITE_DETALHES - 1] + "…"


def registar(utilizador: str, perfil: str | None, acao: str, tabela: str | None = None, registo_id=None,
             detalhes=None, ip: str | None = None) -> None:
    """Acrescenta uma linha. Nunca levanta exceções."""
    try:
        con = db.ligar()
        try:
            con.execute(
                "INSERT INTO auditoria_log (data_hora, utilizador, perfil, acao, tabela, registo_id, detalhes, origem_ip) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), utilizador or "?", perfil, acao, tabela,
                 None if registo_id is None else str(registo_id), _json(detalhes), ip),
            )
            con.commit()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        pass


def alvo_do_caminho(caminho: str) -> tuple[str | None, str | None]:
    """(tabela, id) apontados pelo caminho do pedido."""
    for regex, tabela in ALVOS:
        m = regex.match(caminho)
        if m:
            grupos = m.groupdict()
            return tabela or grupos.get("t"), grupos.get("id")
    return None, None


def acao_do_pedido(metodo: str, caminho: str) -> str:
    if caminho.startswith("/api/backups/restaurar"):
        return "RESTAURAR_BACKUP"
    if caminho == "/api/sistema/zerar":
        return "ZERAR_SISTEMA"
    if caminho == "/api/faturacao/pagar-todas":
        return "EDITAR"
    if caminho in ("/api/backup", "/api/backups/zip", "/api/backups/automatico"):
        return "CRIAR_BACKUP"
    if caminho.startswith("/api/importar/") or caminho == "/api/faturacao/saft/importar":
        return "IMPORTAR"
    if caminho.endswith("/pagar") or (caminho.endswith("/comprovativo") and metodo == "POST"):
        return "EDITAR"
    return {"POST": "CRIAR", "PUT": "EDITAR", "PATCH": "EDITAR", "DELETE": "APAGAR"}.get(metodo, metodo)


def listar(con: sqlite3.Connection, limite: int = 200, utilizador: str | None = None, acao: str | None = None,
           tabela: str | None = None, desde: str | None = None, ate: str | None = None) -> list[dict]:
    where, params = [], []
    if utilizador:
        where.append("utilizador = ? COLLATE NOCASE")
        params.append(utilizador)
    if acao:
        where.append("acao = ?")
        params.append(acao.upper())
    if tabela:
        where.append("tabela = ?")
        params.append(tabela)
    if desde:
        where.append("data_hora >= ?")
        params.append(desde)
    if ate:
        where.append("data_hora <= ?")
        params.append(ate + "T23:59:59" if len(ate) == 10 else ate)
    sql = "SELECT * FROM auditoria_log"
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = con.execute(sql + " ORDER BY id DESC LIMIT ?", (*params, max(1, min(int(limite), 1000))))
    saida = []
    for r in rows:
        d = dict(r)
        try:
            d["detalhes"] = json.loads(d["detalhes"]) if d["detalhes"] else None
        except ValueError:
            pass
        saida.append(d)
    return saida
