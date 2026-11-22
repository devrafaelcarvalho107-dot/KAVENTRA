"""Importador de extratos (Via Verde / portagens, cartão de frota, CSV personalizado).

Fluxo em dois passos sem estado no servidor:
1. analisar: lê o ficheiro (.csv com ';' ou ',', UTF-8 ou Latin-1, ou .xlsx), sugere o
   mapeamento das colunas e devolve uma pré-visualização com o estado de cada linha;
2. confirmar: o mesmo ficheiro + o mapeamento confirmado pelo utilizador -> grava.

Extração seletiva: só se localizam as colunas necessárias, pelo nome ou sinónimo do cabeçalho
(ver CAMPOS); todas as outras colunas (cartão, classe, horas, códigos internos...) são ignoradas
em silêncio e a ordem das colunas é irrelevante.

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
import unicodedata
from collections import Counter
from datetime import date, datetime, time

from . import database as db
from .calculos import arred, completar_valores, parse_data, parse_numero
from .importacao import _chave, _descodificar, _produto, _taxa

TIPOS = {
    "via_verde": {"nome": "Via Verde / Portagens", "destino": "outros_gastos", "taxa": 23.0},
    "cartao_frota": {"nome": "Cartão Frota / Gasóleo", "destino": "gasoleo", "taxa": 23.0},
    "efatura": {"nome": "e-Fatura (Portal das Finanças)", "destino": "efatura", "taxa": 23.0},
    "personalizado": {"nome": "CSV Personalizado", "destino": None, "taxa": 23.0},
}
DESTINOS = {"gasoleo": "Gasóleo / AdBlue", "oficina": "Oficina", "outros_gastos": "Outros Gastos",
            "efatura": "e-Fatura (gasóleo ou outros gastos)"}

# campo -> (nome visível, destinos onde existe, sinónimos normalizados do cabeçalho)
CAMPOS = {
    "matricula": ("Matrícula", None, ("matricula", "matriculas", "licenseplate", "viatura", "veiculo", "placa",
                                      "matric")),
    "data": ("Data", None, ("data", "datahora", "datatransacao", "datadetransacao", "dataoperacao",
                            "datapassagem", "datasaida", "datamovimento", "datadocumento", "dataemissao",
                            "transacaofirme", "exitdate", "entrydate", "date", "dia")),
    "hora": ("Hora", None, ("hora", "horasaida", "horapassagem", "horatransacao", "time")),
    "valor_final": ("Valor c/ IVA", None, ("valorfinal", "liquidvalue", "total", "valortotal", "totalcomiva",
                                           "valorcomiva", "valor", "value", "montante", "importancia",
                                           "valoreur", "valoreuros", "amount", "totaleur")),
    "valor_sem_iva": ("Valor S/IVA", None, ("valorsiva", "valorsemiva", "basetributavel", "base",
                                            "baseincidencia", "valorliquido", "subtotal", "totalsemiva",
                                            "valorbase")),
    "iva": ("IVA (taxa ou montante)", None, ("iva", "taxaiva", "valoriva", "ivaperc", "tiva")),
    "referencia": ("Referência / Nº documento", None,
                   ("nofaturaatcud", "nfaturaatcud", "referencia", "ref", "idtransacao", "transacao", "numtransacao",
                    "ntransacao", "numdocumento", "ndocumento", "nodocumento", "nofatura", "documento", "invoice", "nfatura", "numfatura",
                    "fatura", "talao", "recibo", "nsequencia", "id")),
    "descricao": ("Descrição / Local", ("oficina", "outros_gastos"),
                  ("descricao", "local", "posto", "estacao", "percurso", "portico", "exitpoint", "saida",
                   "descritivo", "estabelecimento", "observacoes", "concessao", "lanco", "entradasaida")),
    "produto": ("Produto", ("gasoleo",), ("produto", "combustivel", "artigo", "tipocombustivel")),
    "km": ("Km", ("gasoleo", "oficina"), ("km", "kms", "quilometros", "contakm", "odometro",
                                          "quilometragem", "kilometros")),
    "quantidade": ("Quantidade (L)", ("gasoleo",), ("quantidade", "litros", "qtd", "volume", "lts", "qt")),
    "preco_base": ("Pr. Base", ("gasoleo",), ("prbase", "precobase")),
    "preco_acordado": ("Pr. Acordado", ("gasoleo",), ("pracordado", "precoacordado")),
    "fornecedor": ("Fornecedor / Emitente", ("oficina", "efatura"),
                   ("emitente", "fornecedor", "nomeemitente", "nomefornecedor", "entidade", "oficina")),
    "tipo_doc": ("Tipo de documento", ("efatura",), ("tipo", "tipodocumento", "tipodoc")),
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
    # o e-Fatura não traz matrícula: atribui-se na pré-visualização (por isso só a data é obrigatória)
    obrigatorios = ("data",) if destino == "efatura" else ("matricula", "data")
    return [
        {"campo": c, "nome": nome, "obrigatorio": c in obrigatorios}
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
    """Campo -> coluna pelo cabeçalho. Os sinónimos têm prioridade pela ordem em CAMPOS (ex.: «Valor Final» ou
    «Liquid Value» ganham a «Valor»/«Value»); primeiro por igualdade, depois por prefixo."""
    validos = {c["campo"] for c in campos_para(destino)}
    chaves = [_chave(c) for c in cabecalho]
    mapa: dict[str, int] = {}
    for exato in (True, False):
        for campo, (_, _, sinonimos) in CAMPOS.items():
            if campo not in validos or campo in mapa:
                continue
            for s_ in sinonimos:
                if not exato and len(s_) < 4:
                    continue
                col = next((i for i, k in enumerate(chaves)
                            if k and i not in mapa.values() and ((k == s_) if exato else k.startswith(s_))), None)
                if col is not None:
                    mapa[campo] = col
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


def _conteudo_importado(con: sqlite3.Connection, destino: str, categoria: str | None) -> Counter:
    sql = f"SELECT matricula, data, valor_final FROM {destino} WHERE import_hash IS NOT NULL"
    par: tuple = ()
    if categoria:
        sql += " AND categoria = ?"
        par = (categoria,)
    return Counter((r["matricula"], r["data"], round(r["valor_final"] or 0, 2)) for r in con.execute(sql, par))


def _consumir(existentes: Counter, matricula: str, data: str, valor_final: float) -> bool:
    chave = (matricula, data, round(valor_final, 2))
    if existentes[chave] > 0:
        existentes[chave] -= 1
        return True
    return False


# ---------------------------------------------------------------- e-Fatura (Portal das Finanças)
MARCAS_COMBUSTIVEL = ("hiq", "galp", "repsol", "bp", "prio", "cepsa", "moeve", "alves bandeira", "oz energia",
                      "q8", "esso", "intermarche", "auchan")
PALAVRAS_COMBUSTIVEL = ("combustiv", "gasoleo", "posto", "abastecimento", "petroleos")
_RE_PORTAGENS = re.compile(r"\b(brisa|brisal|aedl|auto[ -]*estradas|via verde|ascendi|lusoponte|scutvias|"
                           r"norscut|autoestradas)\b")
_RE_SEGUROS = re.compile(r"\b(fidelidade|caravela|tranquilidade|ageas|seguros?|allianz|zurich)\b")


def _sem_acentos(txt) -> str:
    n = unicodedata.normalize("NFKD", str(txt or ""))
    return "".join(c for c in n if not unicodedata.combining(c)).lower()


def eh_combustivel(emitente: str) -> bool:
    """Posto/marca de combustível pelo nome do emitente (marcas e palavras-chave; sem acentos nem maiúsculas)."""
    t = _sem_acentos(emitente)
    return any(re.search(rf"\b{re.escape(m)}\b", t) for m in MARCAS_COMBUSTIVEL) or any(
        p in t for p in PALAVRAS_COMBUSTIVEL)


def _separar_emitente(txt) -> tuple[str | None, str]:
    """'510285406 - Greatest Distance, Lda' -> ('510285406', 'Greatest Distance, Lda')."""
    m = re.match(r"^\s*(\d{9})\s*[-–]\s*(.+)$", str(txt or ""))
    return (m.group(1), m.group(2).strip()) if m else (None, str(txt or "").strip())


def _processar_efatura(con: sqlite3.Connection, conteudo: bytes, nome_ficheiro: str, mapeamento: dict | None,
                       atribuicoes: dict | None, gravar: bool) -> dict:
    """Lista de faturas de compras do e-Fatura. Só se leem Data, Emitente, Nº documento, Base tributável, IVA e
    Total. O e-Fatura não traz matrícula nem litros: o gasóleo fica «pendente_matricula» até se atribuir uma
    viatura da frota (nunca GERAL) e grava-se com litros = 0; as restantes despesas vão para Outros Gastos
    (GERAL por omissão). As portagens (Brisa, Via Verde...) já vêm do extrato Via Verde: ficam «sobreposto»
    (não se importam) salvo indicação em contrário, para não contar a mesma despesa duas vezes.
    `atribuicoes` = {nº da linha: {matricula, destino, incluir}} escolhido na pré-visualização."""
    atrib = {str(k): v for k, v in (atribuicoes or {}).items() if isinstance(v, dict)}
    linhas = ler_tabela(conteudo, nome_ficheiro)
    i_cab = _linha_cabecalho(linhas, "efatura")
    cabecalho = linhas[i_cab]
    validos = {c["campo"] for c in campos_para("efatura")}
    if mapeamento:
        mapa = {}
        for campo, col in mapeamento.items():
            if campo in validos and col not in (None, "", -1):
                col = int(col)
                if not 0 <= col < len(cabecalho):
                    raise ValueError(f"Coluna inválida para {campo}")
                mapa[campo] = col
    else:
        mapa = _sugerir(cabecalho, "efatura")
    em_falta = [CAMPOS[c][0] for c in ("data", "fornecedor") if c not in mapa]
    if not ({"valor_final", "valor_sem_iva"} & set(mapa)):
        em_falta.append("Total ou Base tributável")

    viaturas = {_mat_chave(r["matricula"]): r["matricula"] for r in con.execute(
        "SELECT matricula FROM viaturas WHERE matricula != ?", (db.MATRICULA_GERAL,))}
    res = {"importados": 0, "importados_gasoleo": 0, "importados_outros": 0, "duplicados": 0, "pendentes": 0,
           "sobrepostos": 0, "ignorados": 0, "desconhecidas": [], "linhas_desconhecidas": 0, "erros": []}
    previsao = []
    agora = datetime.now().isoformat(timespec="seconds")

    for n, linha in enumerate(linhas[i_cab + 1:], start=i_cab + 2):
        if em_falta:
            break
        bruto = {c: (linha[i] if i < len(linha) else "") for c, i in mapa.items()}
        nif, nome = _separar_emitente(bruto.get("fornecedor"))
        ov = atrib.get(str(n), {})
        item = {"linha": n, "emitente": nome, "nif": nif, "estado": "novo", "mensagem": None,
                "destino": None, "matricula": None, "categoria": None}
        try:
            data = parse_data(bruto.get("data"))
            sem = _valor(bruto.get("valor_sem_iva"))
            fin = _valor(bruto.get("valor_final"))
            if sem is None and fin is None:
                raise ValueError("Valor em falta")
            iva_col = parse_numero(bruto.get("iva")) if "iva" in mapa else None
            if sem is None and fin is not None and iva_col is not None:
                sem = arred(fin - abs(iva_col), 2)
            taxa = _taxa(None, sem, fin) if (sem and fin) else 23.0
            valores = completar_valores({"valor_sem_iva": sem, "valor_final": fin if sem is None else None,
                                         "taxa_iva": taxa})
            if sem is not None and fin is not None:  # o total e o S/IVA do e-Fatura são os que valem
                valores["valor_final"] = arred(fin, 2)
                valores["valor_iva"] = arred(fin - sem, 2)
            doc = str(bruto.get("referencia") or "").split(" / ")[0].strip()
            h = gerar_hash("efatura", "", data, valores["valor_final"], doc)
            item.update(data=data, valor_sem_iva=valores["valor_sem_iva"], taxa_iva=valores["taxa_iva"],
                        valor_final=valores["valor_final"], referencia=doc or None)

            dest = ov.get("destino") if ov.get("destino") in ("gasoleo", "outros_gastos") else (
                "gasoleo" if eh_combustivel(nome) else "outros_gastos")
            tipo_doc = _sem_acentos(bruto.get("tipo_doc"))
            categoria = db.CATEGORIA_PORTAGENS if _RE_PORTAGENS.search(_sem_acentos(nome)) else (
                "Seguro" if _RE_SEGUROS.search(_sem_acentos(nome)) else "Outros")
            item.update(destino=dest, categoria=categoria if dest == "outros_gastos" else None)
            mat_txt = str(ov.get("matricula") or "").strip()
            mat = viaturas.get(_mat_chave(mat_txt)) if mat_txt else None

            if "credito" in tipo_doc:
                item.update(estado="ignorado", mensagem="Nota de crédito (não importada)")
                res["ignorados"] += 1
            elif ov.get("incluir") is False:
                item.update(estado="ignorado", mensagem="Excluída na pré-visualização")
                res["ignorados"] += 1
            elif any(con.execute(f"SELECT 1 FROM {t} WHERE import_hash = ?", (h,)).fetchone()
                     for t in ("gasoleo", "outros_gastos")):
                item["estado"] = "duplicado"
                res["duplicados"] += 1
            elif dest == "outros_gastos" and categoria == db.CATEGORIA_PORTAGENS and not ov.get("incluir"):
                item.update(estado="sobreposto",
                            mensagem="Portagens: já vêm do extrato Via Verde (marque «Incluir» para importar)")
                res["sobrepostos"] += 1
            elif mat_txt and not mat and not (dest == "outros_gastos" and mat_txt.upper() == db.MATRICULA_GERAL):
                item.update(estado="matricula_desconhecida",
                            mensagem=f"A matrícula {mat_txt.upper()} não existe na frota")
                res["linhas_desconhecidas"] += 1
                if mat_txt.upper() not in res["desconhecidas"]:
                    res["desconhecidas"].append(mat_txt.upper())
            elif dest == "gasoleo" and not mat:
                item.update(estado="pendente_matricula", mensagem="Falta atribuir a matrícula (gasóleo)")
                res["pendentes"] += 1
            else:
                mat = mat or db.MATRICULA_GERAL
                item["matricula"] = mat
                reg = {"matricula": mat, "data": data, **{k: valores[k] for k in
                       ("valor_sem_iva", "taxa_iva", "valor_iva", "valor_final")},
                       "import_hash": h, "nif_emitente": nif, "documento_ref": doc or None,
                       "criado_por": "admin", "criado_em": agora}
                if dest == "gasoleo":
                    reg.update(produto="Gasóleo", quantidade=0.0)
                else:
                    reg.update(categoria=categoria,
                               descricao=" · ".join(p for p in (nome, f"Doc. {doc}" if doc else "") if p),
                               estado_efatura="Isento IVA" if not valores["taxa_iva"] else "Confirmada e-Fatura")
                if gravar:
                    cur = con.execute(
                        f"INSERT OR IGNORE INTO {dest} ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})",
                        list(reg.values()))
                    if not cur.rowcount:
                        item["estado"] = "duplicado"
                        res["duplicados"] += 1
                        previsao.append(item)
                        continue
                res["importados"] += 1
                res["importados_gasoleo" if dest == "gasoleo" else "importados_outros"] += 1
        except ValueError as exc:
            item.update(estado="erro", mensagem=str(exc))
            res["erros"].append({"linha": n, "erro": str(exc)})
        previsao.append(item)

    verbo = "importados com sucesso" if gravar else "prontos a importar"
    return {
        **res, "tipo": "efatura", "destino": "efatura", "categoria": None, "colunas": cabecalho,
        "linha_cabecalho": i_cab + 1, "mapeamento": mapa, "campos": campos_para("efatura"), "em_falta": em_falta,
        "previsao": previsao, "total_linhas": len(linhas) - i_cab - 1, "gravado": gravar,
        "matriculas": sorted(viaturas.values()),
        "mensagem": (f"{res['importados']} registos {verbo} ({res['importados_gasoleo']} gasóleo, "
                     f"{res['importados_outros']} outros gastos), {res['pendentes']} pendentes de matrícula, "
                     f"{res['sobrepostos']} portagens sobrepostas ao Via Verde, {res['duplicados']} duplicados"
                     + (f", {len(res['erros'])} linhas com erro" if res["erros"] else "")),
    }


def processar(con: sqlite3.Connection, conteudo: bytes, nome_ficheiro: str, tipo: str,
              mapeamento: dict | None = None, destino: str | None = None, categoria: str | None = None,
              gravar: bool = False, atribuicoes: dict | None = None) -> dict:
    destino = _destino(tipo, destino)
    if destino == "efatura":
        return _processar_efatura(con, conteudo, nome_ficheiro, mapeamento, atribuicoes, gravar)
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
    # Registos já importados antes (mesmo conteúdo, mas sem o mesmo nº de fatura/referência no hash): cada
    # linha igual do ficheiro "consome" um destes, para um extrato novo que se sobrepõe a um antigo não duplicar.
    existentes = _conteudo_importado(con, destino, categoria if destino == "outros_gastos" else None)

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
            if sem is None and fin is not None and iva_col is not None and abs(iva_col - taxa) > 0.5:
                sem = arred(fin - abs(iva_col), 2)  # a coluna IVA traz o montante: usa-se o S/IVA real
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
            elif (con.execute(f"SELECT 1 FROM {destino} WHERE import_hash = ?", (h,)).fetchone()
                  or _consumir(existentes, m, data, valores["valor_final"])):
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
