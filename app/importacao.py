"""Importação de abastecimentos de gasóleo a partir de CSV/XLSX (extrato do cartão de frota).

Cabeçalho esperado (separador ';'):
Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado
"""
from __future__ import annotations

import sqlite3

from . import database as db
from . import odometro
from . import periodos
from .calculos import completar_valores, parse_data, parse_km, parse_numero, produto_combustivel, taxa_deduzida
from .leitura import chave, ler_tabela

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


def importar_gasoleo_csv(con: sqlite3.Connection, conteudo: bytes, nome_ficheiro: str = "") -> dict:
    linhas = ler_tabela(conteudo, nome_ficheiro)
    resultado = {"importados": 0, "duplicados": 0, "viaturas_criadas": [], "erros": [], "avisos_km": []}
    filtro_km = odometro.FiltroImportacao(con)

    cab = [MAPA_COLUNAS.get(chave(c)) for c in linhas[0]]
    obrigatorias = {"matricula", "data"}
    if not obrigatorias.issubset(cab) or not ({"valor_sem_iva", "valor_final"} & set(cab)):
        raise ValueError(
            "Cabeçalho não reconhecido. Esperado: Matrícula;DATA;Produto;Km;Quantidade;"
            "Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado"
        )

    for n, linha in enumerate(linhas[1:], start=2):
        try:
            bruto = {campo: linha[i].strip() for i, campo in enumerate(cab) if campo and i < len(linha)}
            m = db.resolver_matricula(con, bruto.get("matricula"))  # v6.11: '12rz06' = '12-RZ-06'
            if not m:
                raise ValueError("Matrícula em falta")
            if m == db.MATRICULA_GERAL:
                raise ValueError("A matrícula GERAL não pode ter abastecimentos")
            data = parse_data(bruto.get("data"))
            sem_iva = parse_numero(bruto.get("valor_sem_iva"))
            final = parse_numero(bruto.get("valor_final"))
            if sem_iva is None and final is None:
                raise ValueError("Valor S/IVA e Valor Final em falta")
            km = parse_km(bruto.get("km"))  # v6.11: '1.712.450' / '1 712 450 km'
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
                "taxa_iva": taxa_deduzida(parse_numero(bruto.get("iva")), sem_iva, final),
            })
            produto = produto_combustivel(bruto.get("produto"))

            dup = con.execute(
                "SELECT 1 FROM gasoleo WHERE matricula = ? AND data = ? AND produto = ? "
                "AND COALESCE(km, -1) = COALESCE(?, -1) AND ABS(valor_sem_iva - ?) < 0.005",
                (m, data, produto, km, reg["valor_sem_iva"]),
            ).fetchone()
            if dup:
                resultado["duplicados"] += 1
                continue

            periodos.verificar(con, data)  # v6.12: mês fechado -> 403 e rollback do ficheiro inteiro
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
