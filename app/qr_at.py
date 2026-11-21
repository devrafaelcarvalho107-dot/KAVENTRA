"""Leitura do QR Code das faturas portuguesas (Portaria n.º 195/2020, AT).

Formato: campos "CHAVE:valor" separados por "*", p. ex.
A:500000000*B:999999990*C:PT*D:FT*E:N*F:20240115*G:FT A/123*H:CSDF7T5H-123*I1:PT*I7:100.00*I8:23.00*N:23.00*O:123.00*Q:aB1c*R:1234

A  NIF do emitente          F  data AAAAMMDD           G  n.º do documento     H  ATCUD
I2 base isenta              I3 base taxa reduzida      I5 base taxa intermédia I7 base taxa normal
(J* Açores, K* Madeira com o mesmo significado; L base não sujeita)
N  total de impostos        O  total com impostos      M  imposto do selo
"""
from __future__ import annotations

from datetime import date

from .calculos import arred

TAXAS_PT = (0.0, 6.0, 13.0, 23.0)
CAMPOS_BASE = ("I2", "I3", "I5", "I7", "J2", "J3", "J5", "J7", "K2", "K3", "K5", "K7", "L")
TIPOS_DOC = {
    "FT": "Fatura", "FS": "Fatura simplificada", "FR": "Fatura-recibo", "NC": "Nota de crédito",
    "ND": "Nota de débito", "RG": "Recibo",
}
ESTADO_CONFIRMADO = "Confirmada e-Fatura"


def _campos(texto: str) -> dict[str, str]:
    campos: dict[str, str] = {}
    for parte in str(texto or "").strip().split("*"):
        if ":" not in parte:
            continue
        chave, valor = parte.split(":", 1)
        campos[chave.strip().upper()] = valor.strip()
    return campos


def _num(campos: dict, chave: str) -> float:
    v = campos.get(chave)
    if v in (None, ""):
        return 0.0
    try:
        return float(v.replace(",", "."))
    except ValueError:
        raise ValueError(f"Valor inválido no campo {chave} do QR Code") from None


def taxa_efetiva(base: float, iva: float) -> tuple[float, bool]:
    """Devolve (taxa, mista). Ajusta às taxas legais (0/6/13/23 %); caso contrário é uma fatura com
    várias taxas e devolve a taxa média ponderada com 2 casas."""
    if base <= 0:
        return 0.0, False
    efetiva = iva / base * 100
    for t in TAXAS_PT:
        if abs(efetiva - t) <= 0.15:
            return t, False
    return arred(efetiva, 2), True


def interpretar(texto: str) -> dict:
    campos = _campos(texto)
    if not {"A", "F", "O"}.issubset(campos):
        raise ValueError("Este QR Code não é de uma fatura portuguesa (faltam os campos A, F ou O)")
    f = campos["F"]
    try:
        data = date(int(f[0:4]), int(f[4:6]), int(f[6:8])).isoformat()
    except (ValueError, IndexError):
        raise ValueError("Data inválida no QR Code (campo F)") from None

    base = arred(sum(_num(campos, c) for c in CAMPOS_BASE))
    total = arred(_num(campos, "O"))
    iva = arred(_num(campos, "N") - _num(campos, "M"))  # N inclui o imposto do selo, que não é IVA
    if base <= 0 and total > 0:
        base = arred(total - iva)
    taxa, mista = taxa_efetiva(base, iva)

    tipo = campos.get("D", "")
    documento = campos.get("G", "")
    atcud = campos.get("H", "")
    partes = [p for p in (documento or tipo, f"ATCUD {atcud}" if atcud and atcud != "0" else "") if p]
    return {
        "data": data,
        "nif_emitente": campos["A"],
        "nif_adquirente": campos.get("B") or None,
        "tipo_documento": tipo or None,
        "tipo_documento_nome": TIPOS_DOC.get(tipo, tipo or None),
        "documento": documento or None,
        "atcud": atcud or None,
        "valor_sem_iva": base,
        "valor_iva": iva,
        "valor_final": total,
        "taxa_iva": taxa,
        "taxa_mista": mista,
        "estado_efatura": ESTADO_CONFIRMADO,
        "referencia": " · ".join(partes) or None,
    }
