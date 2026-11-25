"""Identificação oficial da empresa (v6.13): denominação, NIF, morada e alvará.

Guardados como linhas da tabela `configuracoes` (chaves `empresa_*`), inseridas no arranque com valores por omissão
(INSERT OR IGNORE: mudança aditiva). Só o administrador altera; os relatórios exportados incluem-nos no cabeçalho.
"""
from __future__ import annotations

import sqlite3
import unicodedata

from . import database as db
from .isp import nif_valido

CAMPOS = {  # chave -> (rótulo, comprimento máximo)
    "nome": ("Denominação", 120),
    "nif": ("NIF", 9),
    "morada": ("Morada", 250),
    "alvara": ("Alvará", 60),
}


def _chave(campo: str) -> str:
    return f"empresa_{campo}"


def ler(con: sqlite3.Connection) -> dict:
    """Devolve {nome, nif, morada, alvara}; campos em falta ficam com o valor por omissão."""
    linhas = {r["chave"]: r["valor"] for r in con.execute(
        "SELECT chave, valor FROM configuracoes WHERE chave LIKE 'empresa\\_%' ESCAPE '\\'")}
    return {c: str(linhas.get(_chave(c), db.EMPRESA_PADRAO[_chave(c)]) or "") for c in CAMPOS}


def _limpar(valor) -> str:
    """Remove caracteres de controlo (quebras de linha incluídas) e espaços repetidos."""
    texto = "".join(" " if unicodedata.category(ch).startswith("C") else ch for ch in str(valor or ""))
    return " ".join(texto.split())


def validar(dados: dict) -> dict:
    """Valida tudo antes de gravar; erros levantam ValueError com mensagem em português."""
    if not isinstance(dados, dict):
        raise ValueError("Dados da empresa inválidos.")
    out = {}
    for campo, (rotulo, maximo) in CAMPOS.items():
        valor = _limpar(dados.get(campo))
        if campo == "nif" and valor:
            valor = valor.replace(" ", "")
            if not (valor.isdigit() and nif_valido(valor)):
                raise ValueError("NIF da empresa inválido (9 algarismos com dígito de controlo).")
        if campo == "nome" and not valor:
            raise ValueError("A denominação da empresa é obrigatória.")
        if len(valor) > maximo:
            raise ValueError(f"{rotulo} demasiado longo (máximo {maximo} caracteres).")
        out[campo] = valor
    return out


def guardar(con: sqlite3.Connection, dados: dict) -> dict:
    novos = validar(dados)
    con.executemany(
        "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        [(_chave(c), v) for c, v in novos.items()],
    )
    return novos


def publico(con: sqlite3.Connection) -> dict:
    """Só denominação e NIF (ecrã de login, sem sessão)."""
    e = ler(con)
    return {"nome": e["nome"], "nif": e["nif"]}


def linha_identificacao(e: dict) -> str:
    """«Denominação · NIF 123456789 · Morada · Alvará n.º X» (campos vazios omitidos)."""
    partes = [e.get("nome") or ""]
    if e.get("nif"):
        partes.append(f"NIF {e['nif']}")
    if e.get("morada"):
        partes.append(e["morada"])
    if e.get("alvara"):
        partes.append(f"Alvará {e['alvara']}")
    return " · ".join(p for p in partes if p)


def linhas_cabecalho(e: dict) -> list[list[str]]:
    """Linhas «Rótulo; valor» para o topo de CSV/XLSX e do ficheiro de identificação do pacote."""
    return [[rotulo, e.get(campo) or "—"] for campo, (rotulo, _) in CAMPOS.items()]
