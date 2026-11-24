"""Importação de abastecimentos de gasóleo a partir de CSV (extrato do cartão de frota).

Cabeçalho esperado (separador ';'):
Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado
"""
from __future__ import annotations

import csv
import io
import sqlite3
import unicodedata

from . import database as db
from . import odometro
from .calculos import arred, completar_valores, parse_data, parse_numero

TAXAS_CONHECIDAS = (0.0, 6.0, 13.0, 23.0)

# chave normalizada do cabeçalho -> campo interno
MAPA_COLUNAS = {
    "matricula": "matricula",
    "data": "data",
    "produto": "produto",
    "km": "km",
    "kms": "km",
    "quilometros": "km",
    "quantidade": "quantidade",
    "litros": "quantidade",
    "valorsiva": "valor_sem_iva",
    "valorsemiva": "valor_sem_iva",
    "valorfinal": "valor_final",
    "iva": "iva",
    "taxaiva": "iva",
    "prbase": "preco_base",
    "precobase": "preco_base",
    "pracordado": "preco_acordado",
    "precoacordado": "preco_acordado",
}


def _chave(texto: str) -> str:
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return "".join(ch for ch in s if ch.isalnum())


def _descodificar(conteudo: bytes) -> str:
    if conteudo[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Excel «Unicode» (UTF-16 com BOM)
        return conteudo.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return conteudo.decode(enc)
        except UnicodeDecodeError:
            continue
    return conteudo.decode("latin-1")


def _ler_linhas(texto: str) -> list[list[str]]:
    primeira = texto.splitlines()[0] if texto.strip() else ""
    if ";" in primeira:
        delim = ";"
    else:
        try:
            delim = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t").delimiter
        except csv.Error:
            delim = ";"
    return list(csv.reader(io.StringIO(texto), delimiter=delim))


def _produto(valor: str | None) -> str:
    return "AdBlue" if (valor or "").strip().lower().startswith("ad") else "Gasóleo"


def _taxa(iva: float | None, sem_iva: float | None, final: float | None) -> float:
    """A coluna 'Iva' pode trazer a taxa (23) ou o montante (11,50)."""
    def ajustar(c: float) -> float | None:
        for t in TAXAS_CONHECIDAS:
            if abs(c - t) <= 0.5:
                return t
        return arred(c, 2) if 0 <= c <= 100 else None

    if sem_iva and final:  # o mais fiável: deduzir da relação entre valores
        t = ajustar((final / sem_iva - 1) * 100)
        if t is not None:
            return t
    if iva is not None:
        for t in TAXAS_CONHECIDAS:
            if abs(iva - t) <= 0.5:
                return t  # a coluna traz a taxa
        base = sem_iva if sem_iva else (final - iva if final else None)
        if base:
            t = ajustar(iva / base * 100)  # a coluna traz o montante
            if t is not None:
                return t
    return 23.0


def importar_gasoleo_csv(con: sqlite3.Connection, conteudo: bytes) -> dict:
    texto = _descodificar(conteudo)
    linhas = _ler_linhas(texto)
    resultado = {"importados": 0, "duplicados": 0, "viaturas_criadas": [], "erros": [], "avisos_km": []}
    filtro_km = odometro.FiltroImportacao(con)
    if not linhas:
        raise ValueError("O ficheiro está vazio")

    cab = [MAPA_COLUNAS.get(_chave(c)) for c in linhas[0]]
    obrigatorias = {"matricula", "data"}
    if not obrigatorias.issubset(cab) or not ({"valor_sem_iva", "valor_final"} & set(cab)):
        raise ValueError(
            "Cabeçalho não reconhecido. Esperado: Matrícula;DATA;Produto;Km;Quantidade;"
            "Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado"
        )

    for n, linha in enumerate(linhas[1:], start=2):
        if not any((c or "").strip() for c in linha):
            continue
        try:
            bruto = {campo: linha[i].strip() for i, campo in enumerate(cab) if campo and i < len(linha)}
            m = db.normalizar_matricula(bruto.get("matricula"))
            if not m:
                raise ValueError("Matrícula em falta")
            if m == db.MATRICULA_GERAL:
                raise ValueError("A matrícula GERAL não pode ter abastecimentos")
            data = parse_data(bruto.get("data"))
            sem_iva = parse_numero(bruto.get("valor_sem_iva"))
            final = parse_numero(bruto.get("valor_final"))
            if sem_iva is None and final is None:
                raise ValueError("Valor S/IVA e Valor Final em falta")
            km = parse_numero(bruto.get("km"))
            km = int(round(km)) if km is not None else None
            if km is not None and km < 0:
                raise ValueError("Km negativos")
            km, aviso_km = filtro_km.limpar(m, km, data)  # v6.8: zero a mais / salto irrealista -> km vazio
            if aviso_km:
                resultado["avisos_km"].append({"linha": n, "aviso": aviso_km})
            qtd = parse_numero(bruto.get("quantidade"))
            if qtd is not None and qtd < 0:
                raise ValueError("Quantidade negativa")
            reg = completar_valores({
                "valor_sem_iva": sem_iva,
                "valor_final": final,
                "taxa_iva": _taxa(parse_numero(bruto.get("iva")), sem_iva, final),
            })
            produto = _produto(bruto.get("produto"))

            dup = con.execute(
                "SELECT 1 FROM gasoleo WHERE matricula = ? AND data = ? AND produto = ? "
                "AND COALESCE(km, -1) = COALESCE(?, -1) AND ABS(valor_sem_iva - ?) < 0.005",
                (m, data, produto, km, reg["valor_sem_iva"]),
            ).fetchone()
            if dup:
                resultado["duplicados"] += 1
                continue

            if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
                con.execute("INSERT INTO viaturas (matricula, descricao, ativa) VALUES (?, NULL, 1)", (m,))
                resultado["viaturas_criadas"].append(m)

            con.execute(
                "INSERT INTO gasoleo (matricula, data, produto, km, quantidade, valor_sem_iva, taxa_iva, "
                "valor_iva, valor_final, preco_base, preco_acordado) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (m, data, produto, km, qtd, reg["valor_sem_iva"], reg["taxa_iva"], reg["valor_iva"],
                 reg["valor_final"], parse_numero(bruto.get("preco_base")),
                 parse_numero(bruto.get("preco_acordado"))),
            )
            resultado["importados"] += 1
        except ValueError as exc:
            resultado["erros"].append({"linha": n, "erro": str(exc)})
    return resultado
