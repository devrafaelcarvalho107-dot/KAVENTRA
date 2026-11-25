"""Importação de faturas emitidas a partir do ficheiro SAF-T (PT) em XML.

Fluxo em duas fases (como a importação de extratos):
  1. `analisar(...)` lê o XML e devolve uma previsão (nada é gravado);
  2. `gravar(...)` grava as linhas confirmadas pelo utilizador (matrícula editável na previsão).

Estrutura lida: AuditFile > MasterFiles > Customer (CustomerID -> nome e NIF) e
AuditFile > SourceDocuments > SalesInvoices > Invoice. São ignoradas as faturas anuladas
(InvoiceStatus = 'A') e as notas de crédito (InvoiceType = 'NC'). Os valores vêm do documento
(NetTotal, TaxPayable, GrossTotal), por isso os cêntimos ficam exatos mesmo com várias taxas de IVA.

Idempotência: import_hash = sha256(InvoiceNo + data + valor final); reimportar o mesmo ficheiro não duplica.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import xml.etree.ElementTree as ET
from datetime import datetime

from . import database as db
from . import periodos
from . import relatorios as rel
from .calculos import arred, parse_data, parse_numero

MAX_PREVISAO = 500
# Duas letras ou dois algarismos, três vezes (formatos 00-AA-00, AA-00-AA, 00-00-AA, AA-AA-00), com ou sem hífens
# Separadores obrigatórios: sem eles "MATRÍCULA 46" dava o falso positivo "CULA 46". As matrículas da frota
# são reconhecidas à parte, também sem hífens.
RE_MATRICULA = re.compile(r"(?<![A-Z0-9])(?:[A-Z]{2}|\d{2})[-.](?:[A-Z]{2}|\d{2})[-.](?:[A-Z]{2}|\d{2})(?![A-Z0-9])")


def _sem_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _filho(el: ET.Element | None, nome: str) -> ET.Element | None:
    if el is None:
        return None
    for f in el:
        if _sem_ns(f.tag) == nome:
            return f
    return None


def _texto(el: ET.Element | None, *caminho: str) -> str:
    for nome in caminho:
        el = _filho(el, nome)
        if el is None:
            return ""
    return (el.text or "").strip()


def _filhos(el: ET.Element | None, nome: str) -> list[ET.Element]:
    return [f for f in (el if el is not None else []) if _sem_ns(f.tag) == nome]


def gerar_hash(invoice_no: str, data: str, valor_final: float) -> str:
    base = f"saft|{(invoice_no or '').strip()}|{data}|{arred(valor_final, 2):.2f}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:40]


def detetar_matricula(texto: str, conhecidas: dict[str, str]) -> str | None:
    """Procura uma matrícula no texto. Dá prioridade às matrículas da frota; senão, ao padrão genérico."""
    maiusc = (texto or "").upper()
    compacto = db.chave_matricula(maiusc)
    for chave, mat in conhecidas.items():
        if chave and chave in compacto:
            return mat
    for m in RE_MATRICULA.finditer(maiusc):
        cand = m.group(0)
        if re.search(r"\d", cand) and re.search(r"[A-Z]", cand):
            return db.normalizar_matricula(cand)
    return None


def _ler_xml(conteudo: bytes) -> ET.Element:
    if not conteudo or not conteudo.strip():
        raise ValueError("O ficheiro está vazio")
    cabeca = conteudo[:4096].upper()
    if b"<!DOCTYPE" in cabeca or b"<!ENTITY" in conteudo.upper():
        raise ValueError("XML recusado: não são permitidas declarações DOCTYPE/ENTITY")
    try:
        raiz = ET.fromstring(conteudo)
    except ET.ParseError as e:
        raise ValueError(f"XML inválido: {e}") from e
    if _sem_ns(raiz.tag) != "AuditFile":
        raise ValueError("O ficheiro não é um SAF-T (PT): falta o elemento AuditFile")
    return raiz


def _taxa(fatura: ET.Element, sem_iva: float, iva: float) -> float:
    """Taxa de IVA dominante nas linhas; se não existir, deduz-se dos totais."""
    taxas: dict[float, float] = {}
    for linha in _filhos(fatura, "Line"):
        t = parse_numero(_texto(linha, "Tax", "TaxPercentage"))
        v = parse_numero(_texto(linha, "CreditAmount")) or 0.0
        if t is not None:
            taxas[t] = taxas.get(t, 0.0) + abs(v)
    if taxas:
        return max(taxas, key=lambda k: taxas[k])
    return round(iva / sem_iva * 100, 2) if sem_iva else 0.0


def analisar(con: sqlite3.Connection, conteudo: bytes) -> dict:
    raiz = _ler_xml(conteudo)
    clientes: dict[str, tuple[str, str]] = {}
    for c in _filhos(_filho(raiz, "MasterFiles"), "Customer"):
        clientes[_texto(c, "CustomerID")] = (_texto(c, "CompanyName"), _texto(c, "CustomerTaxID"))

    faturas_xml = _filhos(_filho(_filho(raiz, "SourceDocuments"), "SalesInvoices"), "Invoice")
    conhecidas = {db.chave_matricula(r["matricula"]): r["matricula"] for r in con.execute(
        "SELECT matricula FROM viaturas WHERE matricula != ?", (db.MATRICULA_GERAL,))}

    resumo = {"total_xml": len(faturas_xml), "anuladas": 0, "notas_credito": 0,
              "novas": 0, "duplicadas": 0, "sem_matricula": 0, "erros": 0}
    itens, vistos = [], set()
    for n, f in enumerate(faturas_xml, start=1):
        numero = _texto(f, "InvoiceNo")
        if _texto(f, "InvoiceStatus").upper() == "A" or _texto(f, "DocumentStatus", "InvoiceStatus").upper() == "A":
            resumo["anuladas"] += 1
            continue
        if _texto(f, "InvoiceType").upper() == "NC":
            resumo["notas_credito"] += 1
            continue
        item = {"n": n, "invoice_no": numero, "estado": "nova", "mensagem": None}
        try:
            if not numero:
                raise ValueError("Fatura sem InvoiceNo")
            data = parse_data(_texto(f, "InvoiceDate"))
            sem = parse_numero(_texto(f, "DocumentTotals", "NetTotal"))
            iva = parse_numero(_texto(f, "DocumentTotals", "TaxPayable"))
            fin = parse_numero(_texto(f, "DocumentTotals", "GrossTotal"))
            if sem is None or fin is None:
                raise ValueError("Totais em falta (NetTotal/GrossTotal)")
            iva = arred(fin - sem, 2) if iva is None else iva
            nome, nif = clientes.get(_texto(f, "CustomerID"), ("", ""))
            descricoes = [d for d in (_texto(l, "Description") for l in _filhos(f, "Line")) if d]
            texto = " | ".join(descricoes)
            h = gerar_hash(numero, data, fin)
            item.update(
                data=data, cliente=nome or _texto(f, "CustomerID") or None, nif_cliente=nif or None,
                valor_sem_iva=arred(sem, 2), valor_iva=arred(iva, 2), valor_final=arred(fin, 2),
                taxa_iva=_taxa(f, sem, iva), descricao=texto[:300] or None,
                matricula=detetar_matricula(texto, conhecidas), import_hash=h,
            )
            if h in vistos or con.execute("SELECT 1 FROM faturacao WHERE import_hash = ?", (h,)).fetchone():
                item["estado"] = "duplicada"
                resumo["duplicadas"] += 1
            else:
                vistos.add(h)
                resumo["novas"] += 1
                if not item["matricula"]:
                    resumo["sem_matricula"] += 1
        except ValueError as exc:
            item.update(estado="erro", mensagem=str(exc))
            resumo["erros"] += 1
        itens.append(item)

    return {"resumo": resumo, "faturas": itens[:MAX_PREVISAO], "truncado": len(itens) > MAX_PREVISAO,
            "viaturas": sorted(conhecidas.values())}


def gravar(con: sqlite3.Connection, faturas: list[dict], utilizador: str = "Admin",
           marcar_pagas: bool = False) -> dict:
    """Grava as faturas confirmadas. Sem matrícula válida da frota, a fatura fica em GERAL (sem viatura
    específica: serviço a vários camiões ou a todo o cliente). Duplicados são ignorados. Com `marcar_pagas`
    entram como Paga (data de recebimento = data da fatura, para ficarem no mês a que pertencem)."""
    importadas = duplicadas = sem_viatura = 0
    erros = []
    agora = datetime.now().isoformat(timespec="seconds")
    for f in faturas:
        numero = str(f.get("invoice_no") or "").strip()
        try:
            matricula = db.normalizar_matricula(f.get("matricula"))
            if not matricula or not con.execute(
                    "SELECT 1 FROM viaturas WHERE matricula = ?", (matricula,)).fetchone():
                matricula = db.MATRICULA_GERAL
            data = parse_data(f.get("data"))
            sem, iva, fin = (parse_numero(f.get(k)) for k in ("valor_sem_iva", "valor_iva", "valor_final"))
            if not numero or sem is None or fin is None:
                raise ValueError("Dados incompletos")
            iva = arred(fin - sem, 2) if iva is None else iva
            taxa = parse_numero(f.get("taxa_iva"))
            taxa = round(iva / sem * 100, 2) if taxa is None and sem else (taxa or 0.0)
            h = gerar_hash(numero, data, fin)  # recalculado no servidor, nunca vem do cliente
            reg = {
                "matricula": matricula, "data": data, "cliente": (str(f.get("cliente") or "").strip() or None),
                "descricao": (str(f.get("descricao") or "").strip()[:300] or None), "num_fatura": numero,
                "valor_sem_iva": arred(sem, 2), "taxa_iva": taxa, "valor_iva": arred(iva, 2),
                "valor_final": arred(fin, 2), "prazo_dias": db.PRAZO_PAGAMENTO_PADRAO,
                "data_vencimento": rel.vencimento(data, db.PRAZO_PAGAMENTO_PADRAO),
                "estado_pagamento": "Paga" if marcar_pagas else "Pendente",
                "data_recebimento": data if marcar_pagas else None,
                "import_hash": h, "nif_cliente": (str(f.get("nif_cliente") or "").strip() or None),
                "criado_por": "admin", "criado_em": agora, "registado_por": utilizador,
            }
            periodos.verificar(con, data)  # v6.12: mês fechado -> 403 e rollback
            cur = con.execute(
                f"INSERT OR IGNORE INTO faturacao ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})",
                list(reg.values()),
            )
            if cur.rowcount:
                importadas += 1
                if matricula == db.MATRICULA_GERAL:
                    sem_viatura += 1
            else:
                duplicadas += 1
        except ValueError as exc:
            erros.append({"invoice_no": numero, "erro": str(exc)})
    return {"importadas": importadas, "duplicadas": duplicadas, "sem_viatura": sem_viatura, "erros": erros}
