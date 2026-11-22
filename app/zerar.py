"""Zerar o sistema: apaga os dados operacionais (para recomeçar com dados reais), depois de um backup automático.

Apaga: gasoleo, oficina, outros_gastos, faturacao, iuc_registos, custos_fixos, manutencao_planos, viaturas e os
ficheiros de `dados/comprovativos/`. Mantém: utilizadores (e perfis/credenciais), configuracoes e auditoria_log
(o próprio apagamento fica registado). A password de limpeza vem de KAVENTRA_RESET_PASSWORD (.env local); sem ela
configurada a operação fica desativada.
"""
from __future__ import annotations

import hmac
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from . import database as db

# Ordem de apagamento: primeiro os registos que referem viaturas, por fim as viaturas
TABELAS_OPERACIONAIS = ("gasoleo", "oficina", "outros_gastos", "faturacao", "iuc_registos",
                        "custos_fixos", "manutencao_planos", "viaturas")
CONFIRMACAO = "ZERAR"


def password_valida(password: str | None) -> bool:
    """Comparação em tempo constante; falso se a password não estiver configurada ou vier vazia."""
    esperada = config.obter("KAVENTRA_RESET_PASSWORD")
    if not esperada or not password:
        return False
    return hmac.compare_digest(str(password).encode("utf-8"), esperada.encode("utf-8"))


def backup_antes_de_zerar() -> Path:
    """`dados/backups/pre_zerar_AAAA-MM-DD_HHMMSS.db`, cópia consistente com `Connection.backup()`."""
    pasta = db.backups_dir()
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"pre_zerar_{datetime.now():%Y-%m-%d_%H%M%S}.db"
    n = 1
    while destino.exists():
        n += 1
        destino = pasta / f"pre_zerar_{datetime.now():%Y-%m-%d_%H%M%S}_{n}.db"
    origem = db.ligar()
    copia = sqlite3.connect(destino)
    try:
        origem.backup(copia)
    finally:
        copia.close()
        origem.close()
    return destino


def contagens(con: sqlite3.Connection) -> dict[str, int]:
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABELAS_OPERACIONAIS}


def apagar_comprovativos() -> int:
    pasta = db.comprovativos_dir()
    apagados = 0
    if pasta.is_dir():
        for f in pasta.iterdir():
            if f.is_file():
                try:
                    f.unlink()
                    apagados += 1
                except OSError:
                    pass
    return apagados


def zerar(con: sqlite3.Connection) -> dict:
    """Apaga as tabelas operacionais na transação da ligação recebida (o chamador faz o commit)."""
    antes = contagens(con)
    for tabela in TABELAS_OPERACIONAIS:
        con.execute(f"DELETE FROM {tabela}")
    # A viatura GERAL (despesas e faturas sem viatura) tem de existir sempre: as outras tabelas referem-na
    con.execute("INSERT OR IGNORE INTO viaturas (matricula, descricao, ativa) VALUES (?, ?, 1)",
                (db.MATRICULA_GERAL, "Despesas gerais da empresa"))
    return antes
