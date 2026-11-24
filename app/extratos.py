"""Importador de extratos (Via Verde / portagens, cartão de frota, e-Fatura, CSV/XLSX personalizado).

Fluxo em dois passos sem estado no servidor:
1. analisar: lê o ficheiro (.csv com ';', ',' ou tabulação, UTF-8 / Windows-1252 / Latin-1, ou .xlsx), sugere o
   mapeamento das colunas e devolve uma pré-visualização com o estado de cada linha;
2. confirmar: o mesmo ficheiro + o mapeamento confirmado pelo utilizador + as correções linha a linha
   (`atribuicoes`) -> grava.

Extração seletiva: só se localizam as colunas necessárias, pelo nome ou sinónimo do cabeçalho (sem acentos nem
maiúsculas; ver CAMPOS); todas as outras colunas são ignoradas em silêncio e a ordem das colunas é irrelevante.

Cada linha tem o seu próprio destino (Gasóleo / AdBlue, Oficina ou Outros Gastos), categoria (Outros Gastos),
matrícula e valores. O destino sugere-se pelo tipo de extrato ou, no modo «auto» e no e-Fatura, pelo nome do
fornecedor (ver `detetar`); o utilizador corrige tudo na pré-visualização. Nenhum campo útil fica vazio: os valores
em falta deduzem-se (S/IVA, IVA, taxa e total) e o fornecedor/descrição nunca ficam em branco.

Cada linha importada guarda import_hash = tipo + matrícula normalizada + data + valor final (2 casas) + referência
da linha, calculado com os valores ORIGINAIS do ficheiro (por isso corrigir uma linha na pré-visualização não
cria duplicados ao reimportar). Um índice UNIQUE garante que reimportar o mesmo extrato não duplica nada. Linhas
iguais dentro do mesmo ficheiro (ex.: duas passagens na mesma portagem sem referência) recebem um sufixo de
ocorrência e são ambas importadas.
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
from . import odometro
from .calculos import arred, completar_valores, parse_data, parse_numero
from .importacao import _chave, _descodificar, _produto, _taxa

TIPOS = {
    "via_verde": {"nome": "Via Verde / Portagens", "destino": "outros_gastos", "taxa": 23.0},
    "cartao_frota": {"nome": "Cartão Frota / Gasóleo", "destino": "gasoleo", "taxa": 23.0},
    "efatura": {"nome": "e-Fatura (Portal das Finanças)", "destino": "efatura", "taxa": 23.0},
    "personalizado": {"nome": "CSV Personalizado", "destino": None, "taxa": 23.0},
}
DESTINOS = {"auto": "Automático (por linha)", "gasoleo": "Gasóleo / AdBlue", "oficina": "Oficina",
            "outros_gastos": "Outros Gastos", "efatura": "e-Fatura (gasóleo, oficina ou outros gastos)"}
DESTINOS_LINHA = ("gasoleo", "oficina", "outros_gastos")  # destinos válidos numa linha
ORIGEM_PADRAO = {"via_verde": "Extrato Via Verde", "cartao_frota": "Extrato cartão de frota",
                 "efatura": "Fatura e-Fatura", "personalizado": "Importação"}

# campo -> (nome visível, destinos onde existe (None = todos), sinónimos normalizados do cabeçalho)
CAMPOS = {
    "matricula": ("Matrícula", None, ("matricula", "matriculas", "licenseplate", "viatura", "veiculo", "placa",
                                      "camiao", "matric")),
    "data": ("Data", None, ("data", "datahora", "datatransacao", "datadetransacao", "dataoperacao",
                            "datapassagem", "datasaida", "datamovimento", "datadocumento", "dataemissao",
                            "datafatura", "datavalor", "datadevalor", "transacaofirme", "exitdate", "entrydate",
                            "date", "dia")),
    "hora": ("Hora", None, ("hora", "horasaida", "horapassagem", "horatransacao", "time")),
    "valor_final": ("Valor c/ IVA", None, ("valorfinal", "liquidvalue", "total", "valortotal", "totalcomiva",
                                           "valorcomiva", "totalfatura", "valorapagar", "montantetotal",
                                           "precototal", "valor", "value", "montante", "importancia",
                                           "valoreur", "valoreuros", "amount", "totaleur")),
    "valor_sem_iva": ("Valor S/IVA", None, ("valorsiva", "valorsemiva", "semiva", "basetributavel", "base",
                                            "baseincidencia", "valorliquido", "subtotal", "totalsemiva",
                                            "valorbase", "valorantesiva")),
    "iva": ("IVA (taxa ou montante)", None, ("iva", "taxaiva", "valoriva", "montanteiva", "ivaperc", "tiva",
                                             "ivaeur")),
    "referencia": ("Referência / Nº documento", None,
                   ("nofaturaatcud", "nfaturaatcud", "referencia", "ref", "idtransacao", "transacao", "numtransacao",
                    "ntransacao", "numdocumento", "numerodocumento", "ndocumento", "nodocumento", "nrdocumento",
                    "numdoc", "nrdoc", "ndoc", "nodoc", "nofatura", "documento", "invoice", "nfatura", "numfatura",
                    "nrfatura", "fatura", "talao", "recibo", "nsequencia", "id")),
    "produto": ("Produto", None, ("produto", "combustivel", "artigo", "tipocombustivel")),
    "descricao": ("Descrição / Local", None,
                  ("descricao", "designacao", "detalhe", "movimento", "pontosaida", "local", "posto", "estacao",
                   "percurso", "portico", "exitpoint", "saida", "descritivo", "estabelecimento", "observacoes",
                   "concessao", "lanco", "entradasaida")),
    "km": ("Km", None, ("km", "kms", "quilometros", "contakm", "contaquilometros", "odometro",
                        "quilometragem", "kilometros")),
    "quantidade": ("Quantidade (L)", None, ("quantidade", "litros", "litro", "quantidadelitros", "qtd", "volume",
                                            "lts", "qt")),
    "preco_base": ("Pr. Base", ("gasoleo",), ("prbase", "precobase")),
    "preco_acordado": ("Pr. Acordado", ("gasoleo",), ("pracordado", "precoacordado")),
    "fornecedor": ("Fornecedor / Emitente", None,
                   ("emitente", "fornecedor", "nomeemitente", "nomefornecedor", "entidade", "comerciante",
                    "merchant", "beneficiario", "oficina", "nome")),
    "tipo_doc": ("Tipo de documento", ("efatura",), ("tipo", "tipodocumento", "tipodoc")),
}
MAX_PREVISAO = 2000

# ---------------------------------------------------------------- deteção automática do destino
MARCAS_COMBUSTIVEL = ("hiq", "galp", "repsol", "bp", "prio", "cepsa", "moeve", "alves bandeira", "oz energia",
                      "q8", "esso", "intermarche", "auchan")
PALAVRAS_COMBUSTIVEL = ("combustiv", "gasoleo", "adblue", "posto", "abastecimento", "petroleos")
_RE_PORTAGENS = re.compile(r"\b(brisa|brisal|aedl|auto[ -]*estradas|via verde|ascendi|lusoponte|scutvias|"
                           r"norscut|autoestradas|portagens?)\b")
_RE_SEGUROS = re.compile(r"\b(fidelidade|caravela|tranquilidade|ageas|seguros?|allianz|zurich)\b")
_RE_OFICINA = re.compile(r"\b(oficinas?|pneus?|pneumaticos?|mecanica|pecas?|auto ?pecas|norauto|feu vert|midas|"
                         r"bosch|iveco|scania|volvo|mercedes|man|daf|renault trucks|reparacao|revisao)\b")
_RE_COMUNICACOES = re.compile(r"\b(meo|nos|vodafone|altice|telecomunicacoes|telemovel|internet)\b")
_RE_ESCRITORIO = re.compile(r"\b(escritorio|papelaria|staples|edp|endesa|software|contabilidade|contabilista|"
                            r"eletricidade|microsoft|office)\b")
_RE_IMPOSTOS = re.compile(r"\b(impostos?|iuc|taxas?|imposto de selo|financas|autoridade tributaria|coimas?)\b")


def _sem_acentos(txt) -> str:
    n = unicodedata.normalize("NFKD", str(txt or ""))
    return "".join(c for c in n if not unicodedata.combining(c)).lower()


def eh_combustivel(emitente: str) -> bool:
    """Posto/marca de combustível pelo nome do emitente (marcas e palavras-chave; sem acentos nem maiúsculas)."""
    t = _sem_acentos(emitente)
    return any(re.search(rf"\b{re.escape(m)}\b", t) for m in MARCAS_COMBUSTIVEL) or any(
        p in t for p in PALAVRAS_COMBUSTIVEL)


def detetar(texto: str) -> tuple[str | None, str | None]:
    """(destino, categoria) pelo nome do fornecedor / descrição, ou (None, None) se nada for reconhecido.
    Combustível -> Gasóleo / AdBlue; oficina e peças -> Oficina; portagens, seguros, comunicações, escritório e
    impostos -> Outros Gastos com a categoria respetiva."""
    t = _sem_acentos(texto)
    if not t.strip():
        return None, None
    if _RE_PORTAGENS.search(t):
        return "outros_gastos", db.CATEGORIA_PORTAGENS
    if eh_combustivel(t):
        return "gasoleo", None
    if _RE_OFICINA.search(t):
        return "oficina", None
    if _RE_SEGUROS.search(t):
        return "outros_gastos", "Seguro"
    if _RE_COMUNICACOES.search(t):
        return "outros_gastos", "Comunicações"
    if _RE_ESCRITORIO.search(t):
        return "outros_gastos", "Escritório"
    if _RE_IMPOSTOS.search(t):
        return "outros_gastos", "Impostos / Taxas"
    return None, None


def _separar_emitente(txt) -> tuple[str | None, str]:
    """'510285406 - Greatest Distance, Lda' -> ('510285406', 'Greatest Distance, Lda')."""
    m = re.match(r"^\s*(\d{9})\s*[-–]\s*(.+)$", str(txt or ""))
    return (m.group(1), m.group(2).strip()) if m else (None, str(txt or "").strip())


def _destino(tipo: str, destino: str | None) -> str:
    if tipo not in TIPOS:
        raise ValueError("Tipo de extrato inválido")
    d = TIPOS[tipo]["destino"] or destino or "outros_gastos"
    if d not in DESTINOS:
        raise ValueError("Destino inválido")
    return d


def campos_para(destino: str, tipo: str | None = None) -> list[dict]:
    """Campos mapeáveis. Como cada linha pode ter o seu destino, todas as colunas úteis são válidas em qualquer
    destino (só o preço do gasóleo e o tipo de documento do e-Fatura são específicos). Obrigatórios: a data e, nos
    extratos que identificam a viatura (Via Verde, cartão) ou com destino fixo Gasóleo/Oficina, a matrícula; no
    e-Fatura, no modo auto e em Outros Gastos a matrícula é atribuída na pré-visualização (GERAL por omissão)."""
    obrigatorios = {"data"}
    if tipo in ("via_verde", "cartao_frota") or (tipo in (None, "personalizado") and destino in ("gasoleo", "oficina")):
        obrigatorios.add("matricula")
    return [
        {"campo": c, "nome": nome, "obrigatorio": c in obrigatorios}
        for c, (nome, destinos, _) in CAMPOS.items()
        if destinos is None or destino in destinos or (destino == "auto" and "gasoleo" in destinos)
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
    """Campo -> coluna pelo cabeçalho (sem acentos nem maiúsculas). Os sinónimos têm prioridade pela ordem em
    CAMPOS (ex.: «Valor Final» ou «Liquid Value» ganham a «Valor»/«Value»); primeiro por igualdade, depois por
    prefixo."""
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


def _conteudo_global(con: sqlite3.Connection) -> Counter:
    """Data + total de TODOS os registos de despesa, sem matrícula nem categoria. Serve a e-Fatura, que
    não traz matrícula: uma fatura já lançada (extrato do cartão, Via Verde, à mão ou importação anterior)
    tem a mesma data e o mesmo total, seja qual for o destino em que ficou."""
    c: Counter = Counter()
    for t in DESTINOS_LINHA:
        for r in con.execute(f"SELECT substr(data, 1, 10) AS d, valor_final FROM {t}"):
            c[(r["d"], round(r["valor_final"] or 0, 2))] += 1
    return c


def _consumir_global(existentes: Counter, data: str, valor_final: float) -> bool:
    chave = ((data or "")[:10], round(valor_final, 2))
    if existentes[chave] > 0:
        existentes[chave] -= 1
        return True
    return False


# ---------------------------------------------------------------- valores, destino, matrícula
def calcular_valores(bruto: dict, tem_iva_col: bool, taxa_padrao: float, ov: dict | None = None) -> dict:
    """Deduz os valores em falta. Entradas: S/IVA, total e coluna IVA (taxa ou montante), conforme existam.
    - S/IVA + total -> IVA = total - S/IVA e taxa inferida (23/13/6/0);
    - total + taxa (ou montante de IVA) -> S/IVA e IVA; S/IVA + taxa (ou montante) -> IVA e total;
    - sem taxa nenhuma assume-se a padrão (23 %).
    `ov` = correções do utilizador (valor_sem_iva, valor_iva): o IVA em falta recalcula-se pela taxa da linha."""
    sem = _valor(bruto.get("valor_sem_iva"))
    fin = _valor(bruto.get("valor_final"))
    if sem is None and fin is None:
        raise ValueError("Valor em falta")
    iva_col = parse_numero(bruto.get("iva")) if tem_iva_col else None
    if sem and fin:  # o total e o S/IVA do ficheiro são os que valem
        taxa = _taxa(None, sem, fin)
        iva, final = arred(max(fin - sem, 0.0), 2), arred(fin, 2)
    else:
        if not sem:
            sem = None
        taxa = _taxa(iva_col, sem, fin) if (iva_col is not None or (sem and fin)) else taxa_padrao
        montante = iva_col is not None and abs(iva_col - taxa) > 0.5  # a coluna IVA traz o montante
        if sem is None and fin is not None and montante:
            sem = arred(fin - abs(iva_col), 2)
        if sem is not None and fin is None and montante:
            v = completar_valores({"valor_sem_iva": sem, "taxa_iva": taxa})
            v["valor_iva"] = arred(abs(iva_col), 2)
            v["valor_final"] = arred(sem + abs(iva_col), 2)
        else:
            v = completar_valores({"valor_sem_iva": sem, "valor_final": fin if sem is None else None,
                                   "taxa_iva": taxa})
        sem, iva, final = v["valor_sem_iva"], v["valor_iva"], v["valor_final"]
    out = {"valor_sem_iva": arred(sem, 2), "taxa_iva": taxa, "valor_iva": iva, "valor_final": final}
    ov = ov or {}
    if ov.get("valor_sem_iva") not in (None, "") or ov.get("valor_iva") not in (None, ""):
        novo_sem = _valor(ov.get("valor_sem_iva")) if ov.get("valor_sem_iva") not in (None, "") else out["valor_sem_iva"]
        if ov.get("valor_iva") not in (None, ""):
            novo_iva = _valor(ov.get("valor_iva"))
        else:
            novo_iva = arred(novo_sem * taxa / 100, 2)
        out.update(valor_sem_iva=arred(novo_sem, 2), valor_iva=arred(novo_iva, 2),
                   valor_final=arred(novo_sem + novo_iva, 2))
        out["taxa_iva"] = _taxa(None, out["valor_sem_iva"], out["valor_final"]) if out["valor_sem_iva"] else taxa
    return out


def _resolver_matricula(texto: str, destino: str, viaturas: dict) -> tuple[str | None, str]:
    """-> (matrícula, estado) com estado ok | desconhecida | pendente. GERAL só existe em Outros Gastos
    (por omissão quando não há matrícula); Gasóleo e Oficina exigem uma viatura da frota."""
    t = (texto or "").strip()
    if not t or t.upper() == db.MATRICULA_GERAL:
        return (db.MATRICULA_GERAL, "ok") if destino == "outros_gastos" else (None, "pendente")
    m = viaturas.get(_mat_chave(t))
    return (m, "ok") if m else (None, "desconhecida")


def _estado_efatura(destino: str, tipo: str, taxa: float, doc: str | None, categoria: str | None) -> str | None:
    """A BD só admite Confirmada e-Fatura | Pedir 2ª Via (oficina) e + Isento IVA (outros). Linhas do e-Fatura, do
    Via Verde e do cartão, ou com nº de documento, ficam confirmadas; sem fatura associada ficam «Pedir 2ª Via»
    (o IVA só é dedutível depois de confirmado no e-Fatura)."""
    if destino == "gasoleo":
        return None
    if destino == "outros_gastos" and not taxa:
        return "Isento IVA"
    if tipo in ("efatura", "via_verde", "cartao_frota") or doc or categoria == db.CATEGORIA_PORTAGENS:
        return "Confirmada e-Fatura"
    return "Pedir 2ª Via"


def _validar_atribuicoes(atribuicoes: dict | None) -> dict[str, dict]:
    atrib = {str(k): v for k, v in (atribuicoes or {}).items() if isinstance(v, dict)}
    for n, ov in atrib.items():
        if ov.get("destino") not in (None, "") and ov["destino"] not in DESTINOS_LINHA:
            raise ValueError(f"Destino inválido na linha {n}")
        if ov.get("categoria") not in (None, "") and ov["categoria"] not in db.CATEGORIAS_OUTROS:
            raise ValueError(f"Categoria inválida na linha {n}")
    return atrib


def _texto_ov(ov: dict, chave: str) -> str | None:
    v = ov.get(chave)
    return None if v is None else str(v).strip()


def _marcar_desconhecida(item: dict, res: dict, mat_txt: str) -> None:
    item.update(estado="matricula_desconhecida", mensagem=f"A matrícula {mat_txt.upper()} não existe na frota")
    res["linhas_desconhecidas"] += 1
    if mat_txt.upper() not in res["desconhecidas"]:
        res["desconhecidas"].append(mat_txt.upper())


def _partes_unicas(*partes) -> list[str]:
    vistas, out = set(), []
    for p in partes:
        p = (p or "").strip()
        if p and p.casefold() not in vistas:
            vistas.add(p.casefold())
            out.append(p)
    return out


def processar(con: sqlite3.Connection, conteudo: bytes, nome_ficheiro: str, tipo: str,
              mapeamento: dict | None = None, destino: str | None = None, categoria: str | None = None,
              gravar: bool = False, atribuicoes: dict | None = None) -> dict:
    """Analisa (gravar=False) ou importa (gravar=True) um extrato. `atribuicoes` = {nº da linha: correções}
    escolhidas na pré-visualização: destino, categoria, matricula, data, fornecedor, documento, valor_sem_iva,
    valor_iva e incluir (False exclui a linha). Valida o destino (gasoleo | oficina | outros_gastos) e a categoria
    de cada correção antes de gravar seja o que for."""
    destino = _destino(tipo, destino)
    efatura = tipo == "efatura"
    atrib = _validar_atribuicoes(atribuicoes)
    categoria = categoria or "Outros"
    if categoria not in db.CATEGORIAS_OUTROS:
        raise ValueError("Categoria inválida")

    linhas = ler_tabela(conteudo, nome_ficheiro)
    i_cab = _linha_cabecalho(linhas, destino)
    cabecalho = linhas[i_cab]
    validos = {c["campo"] for c in campos_para(destino, tipo)}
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
    obrigatorios = [c["campo"] for c in campos_para(destino, tipo) if c["obrigatorio"]]
    em_falta = [CAMPOS[c][0] for c in obrigatorios if c not in mapa]
    if efatura and "fornecedor" not in mapa:
        em_falta.append(CAMPOS["fornecedor"][0])
    if not ({"valor_final", "valor_sem_iva"} & set(mapa)):
        em_falta.append("Total ou Base tributável" if efatura else "Valor c/ IVA ou Valor S/IVA")

    viaturas = {_mat_chave(r["matricula"]): r["matricula"] for r in con.execute(
        "SELECT matricula FROM viaturas WHERE matricula != ?", (db.MATRICULA_GERAL,))}
    res = {"importados": 0, "importados_gasoleo": 0, "importados_oficina": 0, "importados_outros": 0,
           "duplicados": 0, "pendentes": 0, "sobrepostos": 0, "ignorados": 0, "desconhecidas": [],
           "linhas_desconhecidas": 0, "km_ignorados": 0, "erros": []}
    previsao, vistos, existentes = [], {}, {}
    filtro_km = odometro.FiltroImportacao(con)  # v6.8: km que não podem ser do conta-quilómetros ficam vazios
    agora = datetime.now().isoformat(timespec="seconds")
    taxa_padrao = TIPOS[tipo]["taxa"]
    origem = ORIGEM_PADRAO[tipo] + (f": {nome_ficheiro}" if tipo == "personalizado" and nome_ficheiro else "")

    for n, linha in enumerate(linhas[i_cab + 1:], start=i_cab + 2):
        if em_falta:
            break
        bruto = {c: (linha[i] if i < len(linha) else "") for c, i in mapa.items()}
        ov = atrib.get(str(n), {})
        nif, nome_col = _separar_emitente(bruto.get("fornecedor"))
        nome = _texto_ov(ov, "fornecedor")
        nome = nome_col if nome is None else nome
        desc_col = str(bruto.get("descricao") or "").strip()
        prod_col = str(bruto.get("produto") or "").strip()
        item = {"linha": n, "estado": "novo", "mensagem": None, "destino": None, "categoria": None,
                "matricula": "", "emitente": nome, "nif": nif, "fornecedor": "", "descricao": "", "data": None,
                "valor_sem_iva": None, "taxa_iva": None, "valor_iva": None, "valor_final": None,
                "referencia": None, "precisa_viatura": False}
        try:
            data0 = parse_data(bruto.get("data"))
            val0 = calcular_valores(bruto, "iva" in mapa, taxa_padrao)
            data = parse_data(ov["data"]) if ov.get("data") not in (None, "") else data0
            val = calcular_valores(bruto, "iva" in mapa, taxa_padrao, ov)
            ref_col = str(bruto.get("referencia") or "").strip()
            if efatura:
                ref_col = ref_col.split(" / ")[0].strip()
            referencia = ref_col or str(bruto.get("hora") or "").strip()
            doc = _texto_ov(ov, "documento")
            doc = ref_col if doc is None else doc

            # --- destino e categoria (correção do utilizador > tipo de extrato > deteção pelo texto)
            det_dest, det_cat = detetar(" ".join((nome, desc_col, prod_col)))
            if ov.get("destino"):
                dest = ov["destino"]
            elif tipo in ("via_verde", "cartao_frota"):
                dest = TIPOS[tipo]["destino"]
            elif efatura or destino == "auto":
                dest = det_dest or "outros_gastos"
            else:
                dest = destino
            if ov.get("categoria"):
                cat = ov["categoria"]
            elif tipo == "via_verde":
                cat = db.CATEGORIA_PORTAGENS
            elif efatura or destino == "auto":
                cat = det_cat if (dest == det_dest and det_cat) else categoria
            else:
                cat = categoria
            cat = cat if dest == "outros_gastos" else None

            # --- matrícula (GERAL só em Outros Gastos) e textos que nunca ficam vazios
            mat_txt = _texto_ov(ov, "matricula")
            mat_txt = str(bruto.get("matricula") or "").strip() if mat_txt is None else mat_txt
            mat, est_mat = _resolver_matricula(mat_txt, dest, viaturas)
            forn_final = (nome or desc_col or prod_col or origem)
            partes = _partes_unicas(nome, desc_col) if dest == "outros_gastos" else _partes_unicas(desc_col)
            if not partes:
                partes = [prod_col or nome or origem]
            if doc:
                partes.append(f"{'Doc.' if efatura else 'Ref.'} {doc}")
            descricao = " · ".join(partes)
            produto = "AdBlue" if re.search(r"adblue|ad blue", _sem_acentos(f"{prod_col} {nome} {desc_col}")) \
                else _produto(prod_col)

            chave = (tipo, _mat_chave(bruto.get("matricula")), data0, f"{val0['valor_final']:.2f}", referencia)
            vistos[chave] = vistos.get(chave, 0) + 1
            ref_hash = referencia + (f"#{vistos[chave]}" if vistos[chave] > 1 else "")
            h = gerar_hash(tipo, "" if efatura else str(bruto.get("matricula") or ""), data0,
                           val0["valor_final"], ref_hash)
            item.update(data=data, destino=dest, categoria=cat, matricula=mat or (mat_txt if est_mat == "desconhecida" else ""),
                        fornecedor=forn_final, descricao=descricao, referencia=doc or None,
                        precisa_viatura=est_mat == "pendente", **val)

            ja_existe = any(con.execute(f"SELECT 1 FROM {t} WHERE import_hash = ?", (h,)).fetchone()
                            for t in DESTINOS_LINHA)
            if not ja_existe and not efatura and mat:
                ex = existentes.setdefault((dest, cat), _conteudo_importado(con, dest, cat))
                ja_existe = _consumir(ex, mat, data0, val0["valor_final"])
            if efatura and "credito" not in _sem_acentos(bruto.get("tipo_doc")) and ov.get("incluir") is not False:
                # a e-Fatura não traz matrícula: compara data + total com tudo o que já existe. Consome
                # sempre uma unidade (mesmo quando o hash já bateu), para que N faturas iguais no ficheiro
                # só sejam consideradas repetidas até ao número que já está registado.
                glob = existentes.setdefault("*", _conteudo_global(con))
                presente = _consumir_global(glob, data0, val0["valor_final"])
                ja_existe = ja_existe or presente

            if efatura and "credito" in _sem_acentos(bruto.get("tipo_doc")):
                item.update(estado="ignorado", mensagem="Nota de crédito (não importada)")
                res["ignorados"] += 1
            elif ov.get("incluir") is False:
                item.update(estado="ignorado", mensagem="Excluída na pré-visualização")
                res["ignorados"] += 1
            elif est_mat == "desconhecida" and not efatura:
                _marcar_desconhecida(item, res, mat_txt)
            elif ja_existe:
                item["estado"] = "duplicado"
                res["duplicados"] += 1
            elif efatura and dest == "outros_gastos" and cat == db.CATEGORIA_PORTAGENS and not ov.get("incluir") \
                    and _RE_PORTAGENS.search(_sem_acentos(nome)):
                item.update(estado="sobreposto",
                            mensagem="Portagens: já vêm do extrato Via Verde (marque «Incluir» para importar)")
                res["sobrepostos"] += 1
            elif est_mat == "desconhecida":
                _marcar_desconhecida(item, res, mat_txt)
            elif est_mat == "pendente":
                item.update(estado="pendente_matricula",
                            mensagem="Escolher viatura (Gasóleo e Oficina não aceitam GERAL)")
                res["pendentes"] += 1
            else:
                reg = {"matricula": mat, "data": data, **{k: val[k] for k in
                       ("valor_sem_iva", "taxa_iva", "valor_iva", "valor_final")},
                       "import_hash": h, "nif_emitente": nif, "documento_ref": doc or None,
                       "criado_por": "admin", "criado_em": agora}
                km, aviso_km = (filtro_km.limpar(mat, parse_numero(bruto.get("km")), data)
                                if dest in odometro.TABELAS_KM else (None, None))
                if dest in odometro.TABELAS_KM and not km and not aviso_km:
                    # v6.9: sem coluna de km, aproveita «Km: 1.704.500» escrito na descrição (só se for maior)
                    km, _ = filtro_km.limpar(mat, odometro.km_do_texto(f"{desc_col} {prod_col} {nome}"), data,
                                             so_superior=True)
                    if km:
                        item["km_do_texto"] = True
                item["km"] = km
                if aviso_km:
                    item.update(aviso_km=aviso_km, mensagem=aviso_km)
                    res["km_ignorados"] += 1
                if dest == "gasoleo":
                    qtd = _valor(bruto.get("quantidade"))
                    reg.update(produto=produto, km=km,
                               quantidade=0.0 if (qtd is None and efatura) else qtd,
                               preco_base=parse_numero(bruto.get("preco_base")),
                               preco_acordado=parse_numero(bruto.get("preco_acordado")),
                               fornecedor=forn_final)
                elif dest == "oficina":
                    reg.update(fornecedor=forn_final, descricao=descricao, km=km,
                               estado_efatura=_estado_efatura(dest, tipo, val["taxa_iva"], doc, cat))
                else:
                    reg.update(categoria=cat, descricao=descricao,
                               estado_efatura=_estado_efatura(dest, tipo, val["taxa_iva"], doc, cat))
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
                res["importados_" + {"gasoleo": "gasoleo", "oficina": "oficina", "outros_gastos": "outros"}[dest]] += 1
        except ValueError as exc:
            item.update(estado="erro", mensagem=str(exc))
            res["erros"].append({"linha": n, "erro": str(exc)})
        if len(previsao) < MAX_PREVISAO:
            previsao.append(item)

    verbo = "importados com sucesso" if gravar else "prontos a importar"
    if efatura:
        partes_dest = f"{res['importados_gasoleo']} gasóleo, " + (
            f"{res['importados_oficina']} oficina, " if res["importados_oficina"] else "") + \
            f"{res['importados_outros']} outros gastos"
        mensagem = (f"{res['importados']} registos {verbo} ({partes_dest}), {res['pendentes']} pendentes de matrícula, "
                    f"{res['sobrepostos']} portagens sobrepostas ao Via Verde, {res['duplicados']} duplicados")
    else:
        mensagem = (f"{res['importados']} registos {verbo}, {res['duplicados']} duplicados ignorados, "
                    f"{len(res['desconhecidas'])} matrículas desconhecidas"
                    + (f", {res['pendentes']} a aguardar viatura" if res["pendentes"] else ""))
    if res["erros"]:
        mensagem += f", {len(res['erros'])} linhas com erro"
    if res["km_ignorados"]:
        mensagem += f", {res['km_ignorados']} leituras de km ignoradas (não parecem do conta-quilómetros)"
    return {
        **res, "tipo": tipo, "destino": destino, "categoria": categoria if destino == "outros_gastos" else None,
        "colunas": cabecalho, "linha_cabecalho": i_cab + 1, "mapeamento": mapa,
        "campos": campos_para(destino, tipo), "em_falta": em_falta, "previsao": previsao,
        "total_linhas": len(linhas) - i_cab - 1, "gravado": gravar, "matriculas": sorted(viaturas.values()),
        "mensagem": mensagem,
    }
