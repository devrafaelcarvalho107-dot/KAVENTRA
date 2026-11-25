"""Controlo do conta-quilómetros (v6.8).

Uma leitura é **válida** quando km > 0 e (km <= KM_MAXIMO ou foi confirmada à força: `km_confirmado = 1`).
`viaturas.km_atual` = maior leitura válida entre a leitura manual (`km_manual`, botão «Atualizar Km»), os
abastecimentos (`gasoleo.km`) e a oficina (`oficina.km`); `km_origem` e `km_atualizado_em` dizem de onde e de
quando vem esse valor. É recalculado depois de criar, editar ou apagar registos, das importações e no arranque.

Antes de gravar uma leitura nova é comparada com a **leitura anterior** (a maior leitura válida com data igual ou
anterior): não pode ser inferior, nem saltar mais de SALTO_MAXIMO km, nem passar KM_MAXIMO, salvo `forcar_km`.
Nas importações (sem ninguém para confirmar) uma leitura suspeita é descartada (km vazio) e assinalada.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

KM_MAXIMO = 3_500_000          # nenhum camião chega aqui: é quase sempre um zero a mais
SALTO_MAXIMO = 25_000          # entre duas leituras consecutivas, no registo manual (v6.9: 15.000 -> 25.000)
SALTO_MAXIMO_IMPORTACAO = 25_000  # face ao km atual, nas importações de extratos
TABELAS_KM = ("gasoleo", "oficina")
ORIGENS = {"gasoleo": "Gasóleo", "oficina": "Oficina", "manual": "Manual"}
VALIDA = f"km > 0 AND (km <= {KM_MAXIMO} OR COALESCE(km_confirmado, 0) = 1)"


class KmSuspeito(ValueError):
    """Quilometragem bloqueada pela validação; o utilizador pode confirmar com `forcar_km`."""

    def __init__(self, mensagem: str, anterior: dict | None, km: int):
        super().__init__(mensagem)
        self.anterior = anterior
        self.km = km


def formatar(km) -> str:
    return f"{int(km):,}".replace(",", ".")


# v6.9: km escritos na descrição de uma fatura («Km: 1.704.500», «Odómetro 1704500», «1704500 kms»)
KM_MINIMO_TEXTO = 1_000  # abaixo disto é quase sempre uma distância («portagem 12 km»), não o conta-quilómetros
_NUM = r"(\d{1,3}(?:[.  ]\d{3})+|\d+)(?![\d,])"
_RE_KM_ANTES = re.compile(r"(?:\bkms?\b|\bquil[oó]metros\b|\bod[oó]metro\b|\bconta-?quil[oó]metros\b)\s*[:=.]?\s*"
                          + _NUM, re.IGNORECASE)
_RE_KM_DEPOIS = re.compile(r"(?<![\d.,])" + _NUM + r"\s*kms?\b", re.IGNORECASE)


def km_do_texto(texto) -> int | None:
    """Leitura do conta-quilómetros escrita num texto livre; None se não houver nenhuma plausível."""
    if not texto:
        return None
    for regex in (_RE_KM_ANTES, _RE_KM_DEPOIS):
        for m in regex.finditer(str(texto)):
            km = int(re.sub(r"\D", "", m.group(1)))
            if KM_MINIMO_TEXTO <= km <= KM_MAXIMO:
                return km
    return None


def _leituras(con: sqlite3.Connection, matricula: str, excluir: tuple[str, int] | None = None) -> list[dict]:
    """Todas as leituras válidas da viatura: {km, data, origem, tabela, id}."""
    out = []
    for t in TABELAS_KM:
        sql = f"SELECT id, km, substr(data, 1, 10) AS data FROM {t} WHERE matricula = ? AND {VALIDA}"
        for r in con.execute(sql, (matricula,)):
            if excluir and excluir == (t, r["id"]):
                continue
            out.append({"km": int(r["km"]), "data": r["data"], "origem": ORIGENS[t], "tabela": t, "id": r["id"]})
    v = con.execute("SELECT km_manual, km_manual_em, km_manual_confirmado FROM viaturas WHERE matricula = ?",
                    (matricula,)).fetchone()
    if v and v["km_manual"] and v["km_manual"] > 0 and (v["km_manual"] <= KM_MAXIMO or v["km_manual_confirmado"]):
        out.append({"km": int(v["km_manual"]), "data": (v["km_manual_em"] or "")[:10] or None,
                    "origem": ORIGENS["manual"], "tabela": "viaturas", "id": None})
    return out


def _maior(leituras: list[dict]) -> dict | None:
    if not leituras:
        return None
    return max(leituras, key=lambda x: (x["km"], x["data"] or ""))


def maior_por_viatura(con: sqlite3.Connection) -> dict[str, int]:
    """Maior leitura válida de cada viatura (gasóleo, oficina e leitura manual) numa só consulta.
    Mesmo valor que `_maior(_leituras(con, m))["km"]`, sem uma consulta por viatura."""
    partes = [f"SELECT matricula, km FROM {t} WHERE {VALIDA}" for t in TABELAS_KM]
    partes.append(f"SELECT matricula, km_manual AS km FROM viaturas WHERE km_manual > 0 "
                  f"AND (km_manual <= {KM_MAXIMO} OR COALESCE(km_manual_confirmado, 0) = 1)")
    sql = f"SELECT matricula, MAX(km) AS km FROM ({' UNION ALL '.join(partes)}) GROUP BY matricula"
    return {r["matricula"]: int(r["km"]) for r in con.execute(sql)}


def anterior(con: sqlite3.Connection, matricula: str, data: str | None = None,
             excluir: tuple[str, int] | None = None) -> dict | None:
    """Leitura de referência para uma leitura nova: a maior leitura válida com data <= `data` (sem data: todas)."""
    lei = _leituras(con, matricula, excluir)
    if data:
        lei = [x for x in lei if (x["data"] or "") <= data[:10]]
    return _maior(lei)


def motivo_suspeito(km: int, ref: dict | None, salto_maximo: int = SALTO_MAXIMO) -> str | None:
    """Mensagem de erro se a leitura é suspeita face à referência; None se está bem."""
    if ref is not None:
        if km < ref["km"]:
            return f"Quilometragem ({formatar(km)} km) inferior ao último registo válido ({formatar(ref['km'])} km)."
        if km - ref["km"] > salto_maximo:
            return (f"Salto suspeito de quilometragem: de {formatar(ref['km'])} km para {formatar(km)} km "
                    f"(+{formatar(km - ref['km'])} km). Confirma se digitaste um zero a mais.")
    if km > KM_MAXIMO:
        return (f"Quilometragem irrealista: {formatar(km)} km ultrapassa o limite de {formatar(KM_MAXIMO)} km. "
                "Confirma se digitaste um zero a mais.")
    return None


def validar(con: sqlite3.Connection, matricula: str, km: int | None, data: str | None,
            excluir: tuple[str, int] | None = None, forcar: bool = False) -> None:
    """Lança KmSuspeito (400) quando a leitura é suspeita e não foi confirmada com `forcar_km`."""
    if not km or forcar:
        return
    ref = anterior(con, matricula, data, excluir)
    msg = motivo_suspeito(int(km), ref)
    if msg:
        raise KmSuspeito(msg, ref, int(km))


def recalcular(con: sqlite3.Connection, matricula: str) -> dict:
    """Atualiza viaturas.km_atual / km_atualizado_em / km_origem com a maior leitura válida."""
    top = _maior(_leituras(con, matricula))
    km, data, origem = (top["km"], top["data"], top["origem"]) if top else (0, None, None)
    con.execute("UPDATE viaturas SET km_atual = ?, km_atualizado_em = ?, km_origem = ? WHERE matricula = ?",
                (km, data, origem, matricula))
    return {"km_atual": km, "km_atualizado_em": data, "km_origem": origem}


def recalcular_todas(con: sqlite3.Connection) -> list[dict]:
    """Recalcula todas as viaturas; devolve as que subiram de km (para o resumo das importações)."""
    subidas = []
    for v in con.execute("SELECT matricula, COALESCE(km_atual, 0) AS km FROM viaturas").fetchall():
        novo = recalcular(con, v["matricula"])
        if novo["km_atual"] > v["km"]:
            subidas.append({"matricula": v["matricula"], "km_anterior": v["km"], "km_atual": novo["km_atual"],
                            "mensagem": f"{v['matricula']}: odómetro atualizado automaticamente para "
                                        f"{formatar(novo['km_atual'])} km"})
    return subidas


def resumo(con: sqlite3.Connection, matricula: str, data: str | None = None,
           excluir: tuple[str, int] | None = None) -> dict:
    """Para o formulário: km atual da viatura e a leitura anterior a uma data (a comparar com a nova)."""
    v = con.execute("SELECT km_atual, km_atualizado_em, km_origem FROM viaturas WHERE matricula = ?",
                    (matricula,)).fetchone()
    if not v:
        raise LookupError("Viatura não encontrada")
    return {"matricula": matricula, "km_atual": v["km_atual"] or 0, "km_atualizado_em": v["km_atualizado_em"],
            "km_origem": v["km_origem"], "anterior": anterior(con, matricula, data, excluir),
            "km_maximo": KM_MAXIMO, "salto_maximo": SALTO_MAXIMO}


def atualizar_manual(con: sqlite3.Connection, matricula: str, km: int, forcar: bool = False) -> dict:
    """Botão «Atualizar Km»: grava uma leitura manual (com data de hoje) e recalcula o km atual."""
    validar(con, matricula, km, datetime.now().date().isoformat(), forcar=forcar)
    agora = datetime.now().isoformat(timespec="seconds")
    con.execute("UPDATE viaturas SET km_manual = ?, km_manual_em = ?, km_manual_confirmado = ? WHERE matricula = ?",
                (km, agora, 1 if forcar else 0, matricula))
    return recalcular(con, matricula)


class FiltroImportacao:
    """Importações: descarta só leituras corruptas (> KM_MAXIMO, p. ex. NIF ou nº de cartão na coluna Km).

    v6.11: um salto grande face à referência (maior leitura válida até à data da linha, incluindo as linhas já
    aceites do mesmo ficheiro) já não apaga os km de faturas reais; a leitura entra e atualiza o km atual."""

    def __init__(self, con: sqlite3.Connection):
        self.con = con
        self.aceites: dict[str, list[dict]] = {}

    def limpar(self, matricula: str, km, data: str | None,
               so_superior: bool = False) -> tuple[int | None, str | None]:
        """`so_superior` (km tirados da descrição): só fica se for maior do que a referência, sem aviso."""
        if km is None:
            return None, None
        km = int(round(km))
        if km <= 0:
            return (None if km == 0 else km), None
        lei = _leituras(self.con, matricula) + self.aceites.get(matricula, [])
        if data:
            lei = [x for x in lei if (x["data"] or "") <= data[:10]]
        ref = _maior(lei)
        if so_superior and ref and km <= ref["km"]:
            return None, None
        if km > KM_MAXIMO:
            de = f" (último válido: {formatar(ref['km'])} km)" if ref else ""
            return None, f"Km ignorados: {formatar(km)} km parece não ser do conta-quilómetros{de}"
        self.aceites.setdefault(matricula, []).append({"km": km, "data": (data or "")[:10], "origem": "importação"})
        return km, None
