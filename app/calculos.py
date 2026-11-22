"""Regras de negócio: IVA bidirecional, resultados (sempre S/IVA) e consumos."""
from __future__ import annotations

from typing import Iterable, Mapping

TAXA_IVA_PADRAO = 23.0


def arred(valor: float | None, casas: int = 2) -> float | None:
    if valor is None:
        return None
    # Evita erros de vírgula flutuante como 2.675 -> 2.67
    return round(float(valor) + (1e-9 if valor >= 0 else -1e-9), casas)


def iva_a_partir_sem_iva(valor_sem_iva: float, taxa_iva: float = TAXA_IVA_PADRAO) -> dict:
    """Dado o valor S/IVA calcula IVA e valor final."""
    if valor_sem_iva is None:
        raise ValueError("valor_sem_iva é obrigatório")
    taxa = float(taxa_iva if taxa_iva is not None else TAXA_IVA_PADRAO)
    if taxa < 0:
        raise ValueError("A taxa de IVA não pode ser negativa")
    base = float(valor_sem_iva)
    iva = arred(base * taxa / 100)
    return {
        "valor_sem_iva": arred(base),
        "taxa_iva": taxa,
        "valor_iva": iva,
        "valor_final": arred(base + iva),
    }


def iva_a_partir_final(valor_final: float, taxa_iva: float = TAXA_IVA_PADRAO) -> dict:
    """Cálculo inverso: S/IVA = Final / (1 + taxa/100)."""
    if valor_final is None:
        raise ValueError("valor_final é obrigatório")
    taxa = float(taxa_iva if taxa_iva is not None else TAXA_IVA_PADRAO)
    if taxa < 0:
        raise ValueError("A taxa de IVA não pode ser negativa")
    final = float(valor_final)
    base = arred(final / (1 + taxa / 100))
    return {
        "valor_sem_iva": base,
        "taxa_iva": taxa,
        "valor_iva": arred(final - base),
        "valor_final": arred(final),
    }


def completar_valores(dados: dict) -> dict:
    """Preenche valor_iva/valor_final a partir de valor_sem_iva (que manda sempre).

    Se só vier valor_final, calcula o S/IVA pelo método inverso.
    """
    taxa = parse_numero(dados.get("taxa_iva"))
    taxa = TAXA_IVA_PADRAO if taxa is None else taxa
    sem_iva = parse_numero(dados.get("valor_sem_iva"))
    final = parse_numero(dados.get("valor_final"))
    if sem_iva is not None:
        calc = iva_a_partir_sem_iva(sem_iva, taxa)
    elif final is not None:
        calc = iva_a_partir_final(final, taxa)
    else:
        raise ValueError("Indique o valor S/IVA (ou o valor final)")
    out = dict(dados)
    out.update(calc)
    return out


def margem(faturacao: float, resultado: float) -> float | None:
    """Margem operacional % = resultado / faturação * 100 (None se não há faturação)."""
    if not faturacao:
        return None
    return arred(resultado / faturacao * 100, 1)


def consumo_medio(abastecimentos: Iterable[Mapping]) -> float | None:
    """L/100km de gasóleo de uma viatura.

    Usa apenas abastecimentos de Gasóleo com km registado. Precisa de pelo menos 2.
    Método "atesto a atesto": litros de todos os abastecimentos depois do primeiro
    a dividir pelos km percorridos entre o primeiro e o último.
    """
    pontos = [
        (int(a["km"]), float(a.get("quantidade") or 0), str(a.get("data") or ""), a.get("id") or 0)
        for a in abastecimentos
        if a.get("km") not in (None, "")
        and (a.get("produto") or "Gasóleo") == "Gasóleo"
    ]
    if len(pontos) < 2:
        return None
    pontos.sort(key=lambda p: (p[0], p[2], p[3]))
    km_total = pontos[-1][0] - pontos[0][0]
    if km_total <= 0:
        return None
    litros = sum(p[1] for p in pontos[1:])
    if litros <= 0:
        return None
    return arred(litros / km_total * 100, 2)


def km_percorridos(abastecimentos: Iterable[Mapping]) -> int | None:
    """Km feitos no período: maior leitura do conta-quilómetros menos a menor."""
    leituras = [int(a["km"]) for a in abastecimentos if a.get("km") not in (None, "")]
    if len(leituras) < 2:
        return None
    km = max(leituras) - min(leituras)
    return km if km > 0 else None


def custo_por_km(total_gastos_sem_iva: float | None, km: float | None) -> float | None:
    """Custo operacional €/km = Total Gastos S/IVA ÷ km percorridos (3 casas decimais)."""
    if not km or km <= 0 or total_gastos_sem_iva is None:
        return None
    return arred(total_gastos_sem_iva / km, 3)


def parse_numero(valor) -> float | None:
    """Aceita 12.5, '12,5', '1.234,56', '1 234,56 €'. Vazio -> None."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError("Número inválido")
    if isinstance(valor, (int, float)):
        return _finito(float(valor), valor)
    s = str(valor).strip().replace("€", "").replace("%", "").replace(" ", "").replace(" ", "")
    if s == "":
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return _finito(float(s), valor)
    except ValueError:
        raise ValueError(f"Número inválido: {valor}") from None


def _finito(numero: float, original) -> float:
    """Recusa NaN e infinito (float('nan') e 'inf' passariam como números válidos)."""
    if numero != numero or numero in (float("inf"), float("-inf")):
        raise ValueError(f"Número inválido: {original}")
    return numero


ANO_MINIMO, ANO_MAXIMO = 2000, 2100


def _ano_razoavel(data, original):
    if not ANO_MINIMO <= data.year <= ANO_MAXIMO:
        raise ValueError(f"Data inválida: {original} (o ano tem de estar entre {ANO_MINIMO} e {ANO_MAXIMO})")
    return data.isoformat()


def parse_data(valor) -> str:
    """Devolve a data em ISO (AAAA-MM-DD). Aceita ISO, DD/MM/AAAA, DD-MM-AAAA, DD.MM.AAAA e DD/MM/AA."""
    from datetime import date, datetime

    if valor is None or str(valor).strip() == "":
        raise ValueError("Indique a data")
    if isinstance(valor, datetime):
        return _ano_razoavel(valor.date(), valor)
    if isinstance(valor, date):
        return _ano_razoavel(valor, valor)
    s = str(valor).strip()[:19]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d"):
        try:
            data = datetime.strptime(s if "T" in fmt else s[:10], fmt).date()
        except ValueError:
            continue
        return _ano_razoavel(data, valor)
    raise ValueError(f"Data inválida: {valor}")


def resumo_matricula(
    faturacao: float, gasoleo: float, oficina: float, outros: float
) -> dict:
    """Linha da tabela do dashboard (todos os valores S/IVA)."""
    total_gastos = arred((gasoleo or 0) + (oficina or 0) + (outros or 0))
    fat = arred(faturacao or 0)
    resultado = arred(fat - total_gastos)
    return {
        "faturacao": fat,
        "gasoleo": arred(gasoleo or 0),
        "oficina": arred(oficina or 0),
        "outros": arred(outros or 0),
        "total_gastos": total_gastos,
        "resultado": resultado,
        "margem": margem(fat, resultado),
    }
