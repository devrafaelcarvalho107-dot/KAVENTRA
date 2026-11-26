"""v6.12: mapa trimestral do reembolso parcial de ISP (gasóleo profissional).

Só contam os abastecimentos de **Gasóleo** (o AdBlue não tem ISP) de viaturas «Pesado de Mercadorias» (≥ 3,5 t).
Um abastecimento é **elegível** quando tem litros, quilómetros, documento (fatura anexada ou nº de documento), NIF
do emitente válido (se indicado) e está confirmado no e-Fatura (conferido pela contabilidade ou importado de
extrato/e-Fatura). Os restantes ficam **bloqueados** com o motivo exato, para serem corrigidos antes do pedido.

Valor a recuperar = litros elegíveis × `taxa_reembolso_isp` (€/L, 0,15 por omissão, editável em Impostos).

v6.15: só pesados com peso bruto ≥ 35 t (`viaturas.peso_bruto_kg`, 40 000 kg por omissão) e teto anual de
35 000 L reembolsáveis por viatura (os litros elegíveis acumulam desde 1 de janeiro; o abastecimento que passa
o teto é repartido e o excedente fica bloqueado). Viaturas sem cartão frota (`cartao_frota_ativo = 0`) têm aviso.
v6.17: abastecimentos feitos noutro Estado-membro (`ambito_iva = ue_estrangeiro`) ficam bloqueados: não
pagaram ISP português, logo não há nada a reembolsar em Portugal.
É uma estimativa de gestão: o pedido oficial continua a ser feito pela empresa/contabilista no portal da AT.
"""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import date

from . import database as db
from .calculos import arred, parse_numero
from .fiscal import TRIMESTRES, ler_taxa_isp, periodo_fiscal

TIPO_ELEGIVEL = "Pesado de Mercadorias"

MOTIVO_LITROS = "Sem litros"
MOTIVO_KM = "Sem quilómetros"
MOTIVO_DOCUMENTO = "Sem fatura (anexo ou nº de documento)"
MOTIVO_NIF = "NIF do emitente inválido"
MOTIVO_EFATURA = "e-Fatura por confirmar"
MOTIVO_PESO = "Peso bruto inferior a 35 t"
MOTIVO_TETO = "Excedente teto anual 35.000 L"
MOTIVO_UE = "Abastecimento fora de Portugal (UE)"
PESO_MINIMO_KG = 35_000
PESO_PADRAO_KG = 40_000
TETO_ANUAL_LITROS = 35_000.0
AVISO_CARTAO_FROTA = "Viatura sem cartão frota ativo: o reembolso do ISP é pago através do cartão frota."


def nif_valido(nif) -> bool:
    """NIF português: 9 algarismos, primeiro 1-3/5/6/8/9 (ou 45/70-79/90-99) e dígito de controlo módulo 11."""
    n = "".join(c for c in str(nif or "") if c.isdigit())
    if len(n) != 9 or n[0] not in "12356789":
        return False
    soma = sum(int(d) * (9 - i) for i, d in enumerate(n[:8]))
    controlo = 11 - soma % 11
    return (0 if controlo >= 10 else controlo) == int(n[8])


def trimestre_atual(hoje: date | None = None) -> int:
    return ((hoje or date.today()).month - 1) // 3 + 1


def motivos_bloqueio(reg: dict) -> list[str]:
    """Motivos (por ordem) que impedem o abastecimento de entrar no pedido de reembolso. [] = elegível."""
    motivos = []
    if reg.get("ambito_iva") == "ue_estrangeiro":  # v6.17: sem ISP português pago
        motivos.append(MOTIVO_UE)
    if not (parse_numero(reg.get("quantidade")) or 0) > 0:
        motivos.append(MOTIVO_LITROS)
    if not reg.get("km"):
        motivos.append(MOTIVO_KM)
    if not (reg.get("comprovativo_path") or (reg.get("documento_ref") or "").strip()):
        motivos.append(MOTIVO_DOCUMENTO)
    if (reg.get("nif_emitente") or "").strip() and not nif_valido(reg["nif_emitente"]):
        motivos.append(MOTIVO_NIF)
    if not (reg.get("confirmado_por") or reg.get("import_hash")):
        motivos.append(MOTIVO_EFATURA)
    return motivos


def mapa_trimestral(con: sqlite3.Connection, ano: int, trimestre: int | None = None,
                    hoje: date | None = None) -> dict:
    trimestre = int(trimestre or trimestre_atual(hoje))
    if trimestre not in TRIMESTRES:
        raise ValueError("Trimestre inválido (1 a 4)")
    ini, fim = periodo_fiscal(ano, trimestre=trimestre)
    inicio_ano = f"{int(ano):04d}-01-01"
    taxa = ler_taxa_isp(con)
    viaturas: dict[str, dict] = {}
    for r in con.execute(
        "SELECT matricula, descricao, peso_bruto_kg, cartao_frota_ativo FROM viaturas "
        "WHERE tipo_viatura = ? AND matricula != ? ORDER BY matricula", (TIPO_ELEGIVEL, db.MATRICULA_GERAL)
    ):
        peso = int(r["peso_bruto_kg"]) if r["peso_bruto_kg"] is not None else PESO_PADRAO_KG
        cartao = r["cartao_frota_ativo"] is None or bool(r["cartao_frota_ativo"])
        viaturas[r["matricula"]] = {
            "matricula": r["matricula"], "descricao": r["descricao"], "peso_bruto_kg": peso,
            "peso_elegivel": peso >= PESO_MINIMO_KG, "cartao_frota_ativo": cartao,
            "aviso_cartao_frota": None if cartao else AVISO_CARTAO_FROTA,
            "abastecimentos": 0, "litros_total": 0.0, "litros_elegiveis": 0.0, "litros_bloqueados": 0.0,
            "litros_excedente_teto": 0.0, "litros_anteriores": 0.0, "teto_anual": TETO_ANUAL_LITROS,
            "valor_recuperar": 0.0, "valor_bloqueado": 0.0, "bloqueados": []}
    if viaturas:
        marcas = ", ".join("?" * len(viaturas))
        # desde 1 de janeiro: os litros elegíveis dos trimestres anteriores contam para o teto anual
        for r in con.execute(
            "SELECT id, matricula, data, quantidade, km, comprovativo_path, documento_ref, nif_emitente, "
            "fornecedor, confirmado_por, import_hash, ambito_iva FROM gasoleo "
            f"WHERE produto = 'Gasóleo' AND substr(data, 1, 10) BETWEEN ? AND ? AND matricula IN ({marcas}) "
            "ORDER BY data, id", (inicio_ano, fim, *viaturas)):
            reg = dict(r)
            v = viaturas[reg["matricula"]]
            litros = float(parse_numero(reg["quantidade"]) or 0)
            motivos = motivos_bloqueio(reg)
            if not v["peso_elegivel"]:
                motivos.insert(0, MOTIVO_PESO)
            acumulado = v["litros_anteriores"] + v["litros_elegiveis"]
            elegiveis = 0.0 if motivos else max(0.0, min(litros, TETO_ANUAL_LITROS - acumulado))
            if str(reg["data"])[:10] < ini:  # trimestre anterior: só acumula
                v["litros_anteriores"] += elegiveis
                continue
            v["abastecimentos"] += 1
            v["litros_total"] += litros
            excedente = 0.0 if motivos else litros - elegiveis
            if excedente > 0:
                motivos = [MOTIVO_TETO]
                v["litros_excedente_teto"] += excedente
            v["litros_elegiveis"] += elegiveis
            bloqueados = litros - elegiveis
            if motivos:
                v["litros_bloqueados"] += bloqueados
                v["bloqueados"].append({"id": reg["id"], "data": str(reg["data"])[:10], "litros": arred(bloqueados),
                                        "litros_elegiveis": arred(elegiveis), "km": reg["km"],
                                        "fornecedor": reg["fornecedor"], "documento": reg["documento_ref"],
                                        "motivos": motivos, "motivo": "; ".join(motivos)})
    lista = []
    for v in viaturas.values():
        for campo in ("litros_total", "litros_elegiveis", "litros_bloqueados", "litros_excedente_teto",
                      "litros_anteriores"):
            v[campo] = arred(v[campo])
        v["teto_restante"] = arred(max(0.0, TETO_ANUAL_LITROS - v["litros_anteriores"] - v["litros_elegiveis"]))
        v["valor_recuperar"] = arred(v["litros_elegiveis"] * taxa)
        v["valor_bloqueado"] = arred(v["litros_bloqueados"] * taxa)
        lista.append(v)
    totais = {c: arred(sum(v[c] for v in lista)) for c in
              ("litros_total", "litros_elegiveis", "litros_bloqueados", "litros_excedente_teto", "valor_recuperar",
               "valor_bloqueado")}
    totais["abastecimentos"] = sum(v["abastecimentos"] for v in lista)
    totais["bloqueados"] = sum(len(v["bloqueados"]) for v in lista)
    avisos = [f"{v['matricula']}: {v['aviso_cartao_frota']}" for v in lista if v["aviso_cartao_frota"]]
    return {"ano": int(ano), "trimestre": trimestre, "ini": ini, "fim": fim, "taxa": taxa,
            "teto_anual": TETO_ANUAL_LITROS, "peso_minimo_kg": PESO_MINIMO_KG,
            "viaturas": lista, "totais": totais, "avisos": avisos}


# ---------------------------------------------------------------- exportação
CABECALHO = ["Matrícula", "Data", "Litros", "Km", "Fornecedor", "Documento", "Elegível", "Valor a recuperar (€)",
             "Motivo do bloqueio"]


def _linhas_detalhe(con: sqlite3.Connection, mapa: dict) -> list[list]:
    """Uma linha por abastecimento (elegíveis e bloqueados), para o anexo do pedido."""
    bloqueados = {b["id"]: b for v in mapa["viaturas"] for b in v["bloqueados"]}
    matriculas = [v["matricula"] for v in mapa["viaturas"]]
    if not matriculas:
        return []
    marcas = ", ".join("?" * len(matriculas))
    linhas = []
    for r in con.execute(
        "SELECT id, matricula, data, quantidade, km, fornecedor, documento_ref FROM gasoleo "
        f"WHERE produto = 'Gasóleo' AND substr(data, 1, 10) BETWEEN ? AND ? AND matricula IN ({marcas}) "
        "ORDER BY matricula, data, id", (mapa["ini"], mapa["fim"], *matriculas)):
        litros = arred(float(parse_numero(r["quantidade"]) or 0))
        b = bloqueados.get(r["id"])
        elegiveis = b["litros_elegiveis"] if b else litros
        estado = "Sim" if not b else ("Parcial" if elegiveis > 0 else "Não")
        linhas.append([r["matricula"], str(r["data"])[:10], litros, r["km"] or "", r["fornecedor"] or "",
                       r["documento_ref"] or "", estado, arred(elegiveis * mapa["taxa"]), b["motivo"] if b else ""])
    return linhas


def _resumo(mapa: dict) -> list[list]:
    linhas = [[v["matricula"], v["abastecimentos"], v["litros_total"], v["litros_elegiveis"], v["litros_bloqueados"],
               v["valor_recuperar"]] for v in mapa["viaturas"]]
    t = mapa["totais"]
    linhas.append(["TOTAL", t["abastecimentos"], t["litros_total"], t["litros_elegiveis"], t["litros_bloqueados"],
                   t["valor_recuperar"]])
    return linhas


RESUMO = ["Matrícula", "Abastecimentos", "Litros totais", "Litros elegíveis", "Litros bloqueados",
          "Valor a recuperar (€)"]


def nome_ficheiro(mapa: dict, extensao: str) -> str:
    return f"KAVENTRA_ISP_{mapa['ano']}-T{mapa['trimestre']}.{extensao}"


def exportar_csv(con: sqlite3.Connection, mapa: dict) -> bytes:
    """CSV para Excel PT: separador `;`, vírgula decimal e UTF-8 com BOM."""
    def fmt(v):
        return f"{v:.2f}".replace(".", ",") if isinstance(v, float) else v

    from . import empresa  # importação tardia: empresa usa nif_valido deste módulo

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerows(empresa.linhas_cabecalho(empresa.ler(con)))
    w.writerow([])
    w.writerow([f"Mapa ISP {mapa['ano']} T{mapa['trimestre']} ({mapa['ini']} a {mapa['fim']})",
                f"Taxa {fmt(float(mapa['taxa']))} €/L"])
    w.writerow(RESUMO)
    w.writerows([[fmt(c) for c in ln] for ln in _resumo(mapa)])
    w.writerow([])
    w.writerow(CABECALHO)
    w.writerows([[fmt(c) for c in ln] for ln in _linhas_detalhe(con, mapa)])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def exportar_xlsx(con: sqlite3.Connection, mapa: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    from . import empresa

    wb = Workbook()
    negrito, fundo = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1E3A8A")
    ws = wb.active
    ws.title = "Resumo"
    ws.append([f"Mapa trimestral ISP — {mapa['ano']} T{mapa['trimestre']} ({mapa['ini']} a {mapa['fim']})"])
    ws.append([f"Taxa de reembolso: {mapa['taxa']:.4f} €/L".replace(".", ",")])
    ws.append([empresa.linha_identificacao(empresa.ler(con))])
    ws.append([])
    ws.append(RESUMO)
    for c in ws[5]:
        c.font, c.fill = negrito, fundo
    for ln in _resumo(mapa):
        ws.append(ln)
    ws[ws.max_row][0].font = Font(bold=True)
    det = wb.create_sheet("Abastecimentos")
    det.append(CABECALHO)
    for c in det[1]:
        c.font, c.fill = negrito, fundo
    for ln in _linhas_detalhe(con, mapa):
        det.append(ln)
    for folha in (ws, det):
        for col in folha.columns:
            largura = max(len(str(c.value or "")) for c in col[4 if folha is ws else 0:]) if col else 10
            folha.column_dimensions[col[0].column_letter].width = min(max(largura + 2, 10), 50)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
