"""Importador de extratos (Via Verde / portagens, cartão de frota, CSV personalizado).

Fluxo em dois passos sem estado no servidor:
1. analisar: lê o ficheiro (.csv com ';' ou ',', UTF-8 ou Latin-1, ou .xlsx), sugere o
   mapeamento das colunas e devolve uma pré-visualização com o estado de cada linha;
2. confirmar: o mesmo ficheiro + o mapeamento confirmado pelo utilizador -> grava.

Cada linha importada guarda import_hash = tipo + matrícula normalizada + data + valor final
(2 casas) + referência da linha. Um índice UNIQUE garante que reimportar o mesmo extrato
não duplica nada. Linhas iguais dentro do mesmo ficheiro (ex.: duas passagens na mesma
portagem sem referência) recebem um sufixo de ocorrência e são ambas importadas.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import sqlite3
from datetime import date, datetime, time

from . import database as db
from .calculos import arred, completar_valores, parse_data, parse_numero
from .importacao import _chave, _descodificar, _produto, _taxa

TIPOS = {
    "via_verde": {"nome": "Via Verde / Portagens", "destino": "outros_gastos", "taxa": 23.0},
    "cartao_frota": {"nome": "Cartão Frota / Gasóleo", "destino": "gasoleo", "taxa": 23.0},
    "personalizado": {"nome": "CSV Personalizado", "destino": None, "taxa": 23.0},
}
DESTINOS = {"gasoleo": "Gasóleo / AdBlue", "oficina": "Oficina", "outros_gastos": "Outros Gastos"}

# campo -> (nome visível, destinos onde existe, sinónimos normalizados do cabeçalho)
CAMPOS = {
    "matricula": ("Matrícula", None, ("matricula", "matriculas", "viatura", "veiculo", "placa", "matric")),
    "data": ("Data", None, ("data", "datahora", "datatransacao", "datadetransacao", "dataoperacao",
                            "datapassagem", "datasaida", "datamovimento", "datadocumento", "date", "dia")),
    "hora": ("Hora", None, ("hora", "horasaida", "horapassagem", "horatransacao", "time")),
    "valor_final": ("Valor c/ IVA", None, ("valorfinal", "total", "valortotal", "valor", "montante",
                                           "importancia", "valorcomiva", "totalcomiva", "valoreur",
                                           "valoreuros", "amount", "totaleur")),
    "valor_sem_iva": ("Valor S/IVA", None, ("valorsiva", "valorsemiva", "base", "baseincidencia",
                                            "valorliquido", "subtotal", "totalsemiva", "valorbase")),
    "iva": ("IVA (taxa ou montante)", None, ("iva", "taxaiva", "valoriva", "ivaperc", "tiva")),
    "referencia": ("Referência", None, ("referencia", "ref", "transacao", "numtransacao", "ntransacao",
                                        "idtransacao", "documento", "numdocumento", "ndocumento", "fatura",
                                        "nfatura", "numfatura", "talao", "recibo", "nsequencia", "id")),
    "descricao": ("Descrição / Local", ("oficina", "outros_gastos"),
                  ("descricao", "local", "posto", "estacao", "percurso", "portico", "saida", "descritivo",
                   "estabelecimento", "observacoes", "concessao", "lanco", "entradasaida")),
    "produto": ("Produto", ("gasoleo",), ("produto", "combustivel", "artigo", "tipocombustivel")),
    "km": ("Km", ("gasoleo", "oficina"), ("km", "kms", "quilometros", "contakm", "odometro",
                                          "quilometragem", "kilometros")),
    "quantidade": ("Quantidade (L)", ("gasoleo",), ("quantidade", "litros", "qtd", "volume", "lts", "qt")),
    "preco_base": ("Pr. Base", ("gasoleo",), ("prbase", "precobase")),
    "preco_acordado": ("Pr. Acordado", ("gasoleo",), ("pracordado", "precoacordado")),
    "fornecedor": ("Fornecedor", ("oficina",), ("fornecedor", "entidade", "oficina", "nomefornecedor")),
}
MAX_PREVISAO = 25


def _destino(tipo: str, destino: str | None) -> str:
    if tipo not in TIPOS:
        raise ValueError("Tipo de extrato inválido")
    d = TIPOS[tipo]["destino"] or destino or "outros_gastos"
    if d not in DESTINOS:
        raise ValueError("Destino inválido")
    return d


def campos_para(destino: str) -> list[dict]:
    return [
        {"campo": c, "nome": nome, "obrigatorio": c in ("matricula", "data")}
        for c, (nome, destinos, _) in CAMPOS.items()
        if destinos is None or destino in destinos
    ]


# ---------------------------------------------------------------- leitura do ficheiro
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
    if not conteudo:
        raise ValueError("O ficheiro está vazio")
    if nome_ficheiro.lower().endswith((".xlsx", ".xlsm")) or conteudo[:2] == b"PK":
        from openpyxl import load_workbook

        try:
            wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Não foi possível ler o Excel: {exc}") from None
        ws = wb.active
        linhas = [[_celula(v) for v in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        texto = _descodificar(conteudo)
        primeiras = [ln for ln in texto.splitlines()[:15] if ln.strip()]
        contagem = {d: sum(ln.count(d) for ln in primeiras) for d in (";", ",", "\t")}
        delim = max(contagem, key=contagem.get) if any(contagem.values()) else ";"
        linhas = [[c.strip() for c in row] for row in csv.reader(io.StringIO(texto), delimiter=delim)]
    linhas = [ln for ln in linhas if any(c for c in ln)]
    if not linhas:
        raise ValueError("O ficheiro não tem linhas")
    return linhas


def _sugerir(cabecalho: list[str], destino: str) -> dict[str, int]:
    """Coluna -> campo pelo nome do cabeçalho (primeiro por igualdade, depois por prefixo)."""
    validos = {c["campo"] for c in campos_para(destino)}
    chaves = [_chave(c) for c in cabecalho]
    mapa: dict[str, int] = {}
    for exato in (True, False):
        for campo, (_, _, sinonimos) in CAMPOS.items():
            if campo not in validos or campo in mapa:
                continue
            for i, k in enumerate(chaves):
                if not k or i in mapa.values():
                    continue
                if (k in sinonimos) if exato else any(k.startswith(s) for s in sinonimos if len(s) >= 4):
                    mapa[campo] = i
                    break
    return mapa


def _linha_cabecalho(linhas: list[list[str]], destino: str) -> int:
    melhor, pontos = 0, -1
    for i, ln in enumerate(linhas[:15]):
        p = len(_sugerir(ln, destino))
        if p > pontos:
            melhor, pontos = i, p
    return melhor


# ---------------------------------------------------------------- normalização
def _mat_chave(m: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(m or "").upper())


def gerar_hash(tipo: str, matricula: str, data: str, valor_final: float, referencia: str) -> str:
    base = f"{tipo}|{_mat_chave(matricula)}|{data}|{arred(valor_final, 2):.2f}|{(referencia or '').strip()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:40]


def _valor(v) -> float | None:
    n = parse_numero(v)
    return abs(n) if n is not None else None  # extratos mostram débitos com sinal negativo


def processar(con: sqlite3.Connection, conteudo: bytes, nome_ficheiro: str, tipo: str,
              mapeamento: dict | None = None, destino: str | None = None, categoria: str | None = None,
              gravar: bool = False) -> dict:
    destino = _destino(tipo, destino)
    categoria = db.CATEGORIA_PORTAGENS if tipo == "via_verde" else (categoria or "Outros")
    if destino == "outros_gastos" and categoria not in db.CATEGORIAS_OUTROS:
        raise ValueError("Categoria inválida")

    linhas = ler_tabela(conteudo, nome_ficheiro)
    i_cab = _linha_cabecalho(linhas, destino)
    cabecalho = linhas[i_cab]
    validos = {c["campo"] for c in campos_para(destino)}
    if mapeamento:
        mapa = {}
        for campo, col in mapeamento.items():
            if campo in validos and col not in (None, "", -1):
                col = int(col)
                if not 0 <= col < len(cabecalho):
                    raise ValueError(f"Coluna inválida para {campo}")
                mapa[campo] = col
    else:
        mapa = _sugerir(cabecalho, destino)
    em_falta = [CAMPOS[c][0] for c in ("matricula", "data") if c not in mapa]
    if not ({"valor_final", "valor_sem_iva"} & set(mapa)):
        em_falta.append("Valor c/ IVA ou Valor S/IVA")

    viaturas = {_mat_chave(r["matricula"]): r["matricula"] for r in con.execute(
        "SELECT matricula FROM viaturas WHERE matricula != ?", (db.MATRICULA_GERAL,))}
    resultado = {"importados": 0, "duplicados": 0, "desconhecidas": [], "linhas_desconhecidas": 0, "erros": []}
    previsao, vistos = [], {}
    agora = datetime.now().isoformat(timespec="seconds")
    taxa_padrao = TIPOS[tipo]["taxa"]

    for n, linha in enumerate(linhas[i_cab + 1:], start=i_cab + 2):
        if em_falta:
            break
        bruto = {c: (linha[i] if i < len(linha) else "") for c, i in mapa.items()}
        item = {"linha": n, "matricula": bruto.get("matricula", ""), "estado": "novo", "mensagem": None}
        try:
            mat_txt = str(bruto.get("matricula") or "").strip()
            if not mat_txt:
                raise ValueError("Matrícula em falta")
            data = parse_data(bruto.get("data"))
            sem = _valor(bruto.get("valor_sem_iva"))
            fin = _valor(bruto.get("valor_final"))
            if sem is None and fin is None:
                raise ValueError("Valor em falta")
            iva_col = parse_numero(bruto.get("iva")) if "iva" in mapa else None
            taxa = _taxa(iva_col, sem, fin) if (iva_col is not None or (sem and fin)) else taxa_padrao
            valores = completar_valores({"valor_sem_iva": sem, "valor_final": fin if sem is None else None,
                                         "taxa_iva": taxa})
            referencia = str(bruto.get("referencia") or bruto.get("hora") or "").strip()
            chave = (tipo, _mat_chave(mat_txt), data, f"{valores['valor_final']:.2f}", referencia)
            vistos[chave] = vistos.get(chave, 0) + 1
            ref_hash = referencia + (f"#{vistos[chave]}" if vistos[chave] > 1 else "")
            h = gerar_hash(tipo, mat_txt, data, valores["valor_final"], ref_hash)
            item.update(data=data, valor_sem_iva=valores["valor_sem_iva"], taxa_iva=valores["taxa_iva"],
                        valor_final=valores["valor_final"], referencia=referencia or None)

            m = viaturas.get(_mat_chave(mat_txt))
            if not m:
                item["estado"] = "matricula_desconhecida"
                resultado["linhas_desconhecidas"] += 1
                if mat_txt.upper() not in resultado["desconhecidas"]:
                    resultado["desconhecidas"].append(mat_txt.upper())
            elif con.execute(f"SELECT 1 FROM {destino} WHERE import_hash = ?", (h,)).fetchone():
                item["estado"] = "duplicado"
                resultado["duplicados"] += 1
            else:
                item["matricula"] = m
                reg = {"matricula": m, "data": data, **{k: valores[k] for k in
                       ("valor_sem_iva", "taxa_iva", "valor_iva", "valor_final")},
                       "import_hash": h, "criado_por": "admin", "criado_em": agora}
                texto = str(bruto.get("descricao") or "").strip() or None
                if referencia and destino != "gasoleo":
                    texto = " · ".join(p for p in (texto, f"Ref. {referencia}") if p)
                if destino == "gasoleo":
                    km = parse_numero(bruto.get("km"))
                    reg.update(produto=_produto(bruto.get("produto")),
                               km=int(round(km)) if km is not None else None,
                               quantidade=_valor(bruto.get("quantidade")),
                               preco_base=parse_numero(bruto.get("preco_base")),
                               preco_acordado=parse_numero(bruto.get("preco_acordado")),
                               documento_ref=referencia or None)
                elif destino == "oficina":
                    km = parse_numero(bruto.get("km"))
                    reg.update(fornecedor=str(bruto.get("fornecedor") or "").strip() or None, descricao=texto,
                               km=int(round(km)) if km is not None else None,
                               estado_efatura="Confirmada e-Fatura", documento_ref=referencia or None)
                else:
                    reg.update(categoria=categoria, descricao=texto, documento_ref=referencia or None,
                               estado_efatura="Isento IVA" if not valores["taxa_iva"] else "Confirmada e-Fatura")
                if gravar:
                    cur = con.execute(
                        f"INSERT OR IGNORE INTO {destino} ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})",
                        list(reg.values()),
                    )
                    if not cur.rowcount:
                        item["estado"] = "duplicado"
                        resultado["duplicados"] += 1
                        continue
                resultado["importados"] += 1
        except ValueError as exc:
            item.update(estado="erro", mensagem=str(exc))
            resultado["erros"].append({"linha": n, "erro": str(exc)})
        if len(previsao) < MAX_PREVISAO:
            previsao.append(item)

    z = len(resultado["desconhecidas"])
    verbo = "importados com sucesso" if gravar else "prontos a importar"
    return {
        **resultado,
        "tipo": tipo, "destino": destino, "categoria": categoria if destino == "outros_gastos" else None,
        "colunas": cabecalho, "linha_cabecalho": i_cab + 1, "mapeamento": mapa, "campos": campos_para(destino),
        "em_falta": em_falta, "previsao": previsao, "total_linhas": len(linhas) - i_cab - 1, "gravado": gravar,
        "mensagem": (f"{resultado['importados']} registos {verbo}, {resultado['duplicados']} duplicados "
                     f"ignorados, {z} matrículas desconhecidas"
                     + (f", {len(resultado['erros'])} linhas com erro" if resultado["erros"] else "")),
    }
