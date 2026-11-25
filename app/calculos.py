"""Regras de negócio: IVA bidirecional, resultados (sempre S/IVA) e consumos."""
from __future__ import annotations

import re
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


TAXAS_CONHECIDAS = (0.0, 6.0, 13.0, 23.0)


def produto_combustivel(valor: str | None) -> str:
    """'AdBlue', 'Ad Blue 10 L' -> 'AdBlue'; tudo o resto -> 'Gasóleo'."""
    return "AdBlue" if (valor or "").strip().lower().startswith("ad") else "Gasóleo"


def taxa_deduzida(iva: float | None, sem_iva: float | None, final: float | None) -> float:
    """Taxa de IVA de uma linha importada. A coluna 'Iva' pode trazer a taxa (23) ou o montante (11,50);
    o mais fiável é a relação entre S/IVA e final. Sem dados suficientes: 23 %."""
    def ajustar(c: float) -> float | None:
        for t in TAXAS_CONHECIDAS:
            if abs(c - t) <= 0.5:
                return t
        return arred(c, 2) if 0 <= c <= 100 else None

    if sem_iva and final:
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
    return TAXA_IVA_PADRAO


def margem(faturacao: float, resultado: float) -> float | None:
    """Margem operacional % = resultado / faturação * 100 (None se não há faturação)."""
    if not faturacao:
        return None
    return arred(resultado / faturacao * 100, 1)


# Entre duas leituras seguidas do conta-quilómetros, um camião não faz mais do que isto
# (igual ao filtro das importações, odometro.SALTO_MAXIMO_IMPORTACAO).
SALTO_MAXIMO_LEITURAS = 25_000


def sequencia_km(abastecimentos: Iterable[Mapping], so_gasoleo: bool = False) -> list[tuple]:
    """Sequência coerente de leituras do conta-quilómetros: [(km, litros, data, id), ...].

    Por ordem cronológica, escolhe a maior cadeia de leituras que nunca anda para trás nem salta mais de
    SALTO_MAXIMO_LEITURAS km de uma para a seguinte. Assim um zero a mais (7.014.061), um km de outro camião
    (matrícula trocada) ou uma leitura que recua não estragam os km percorridos nem o L/100 km.
    """
    pontos = sorted(
        ((int(a["km"]), float(a.get("quantidade") or 0), str(a.get("data") or "")[:10], a.get("id") or 0)
         for a in abastecimentos
         if a.get("km") not in (None, "") and int(a["km"]) > 0
         and (not so_gasoleo or (a.get("produto") or "Gasóleo") == "Gasóleo")),
        key=lambda p: (p[2], p[0], p[3]),
    )
    if not pontos:
        return []
    # programação dinâmica: maior cadeia válida que termina em cada leitura (n pequeno: abastecimentos do período)
    comp = [1] * len(pontos)
    ant = [-1] * len(pontos)
    for i, (km_i, *_r) in enumerate(pontos):
        for j in range(i):
            if 0 <= km_i - pontos[j][0] <= SALTO_MAXIMO_LEITURAS and comp[j] + 1 >= comp[i]:
                comp[i], ant[i] = comp[j] + 1, j
    i = max(range(len(pontos)), key=lambda k: (comp[k], k))
    cadeia = []
    while i >= 0:
        cadeia.append(pontos[i])
        i = ant[i]
    return cadeia[::-1]


def consumo_medio(abastecimentos: Iterable[Mapping]) -> float | None:
    """L/100km de gasóleo de uma viatura.

    Usa apenas abastecimentos de Gasóleo com km registado e na sequência coerente (sequencia_km).
    Precisa de pelo menos 2. Método "atesto a atesto": litros de todos os abastecimentos depois do
    primeiro a dividir pelos km percorridos entre o primeiro e o último.
    """
    pontos = sequencia_km(abastecimentos, so_gasoleo=True)
    if len(pontos) < 2:
        return None
    km_total = pontos[-1][0] - pontos[0][0]
    if km_total <= 0:
        return None
    litros = sum(p[1] for p in pontos[1:])
    if litros <= 0:
        return None
    return arred(litros / km_total * 100, 2)


def km_percorridos(abastecimentos: Iterable[Mapping]) -> int | None:
    """Km feitos no período: última menos primeira leitura da sequência coerente (sequencia_km)."""
    leituras = sequencia_km(abastecimentos)
    if len(leituras) < 2:
        return None
    km = leituras[-1][0] - leituras[0][0]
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


_KM_UNIDADE = re.compile(r"(quil[oó]metros?|kms?)\.?$", re.IGNORECASE)
_KM_MILHARES = re.compile(r"^\d{1,3}([.,]\d{3})+$")


def parse_km(valor) -> int | None:
    """Leitura do conta-quilómetros como inteiro: 1712450, '1.712.450', '1 712 450 km', '1,712,450', '150.000 kms'.

    Grupos de 3 algarismos separados por ponto, vírgula ou espaço são sempre milhares (um odómetro não tem 3 casas
    decimais: '150.000' = 150000 km, nunca 150). Vazio -> None; texto inválido -> ValueError (PT).
    """
    if valor is None:
        return None
    if isinstance(valor, (int, float)):  # bool -> ValueError em parse_numero
        return int(round(parse_numero(valor)))
    s = re.sub(r"[\s   ]+", "", str(valor))
    s = _KM_UNIDADE.sub("", s)
    if s == "":
        return None
    if _KM_MILHARES.match(s):
        s = s.replace(".", "").replace(",", "")
    try:
        km = parse_numero(s)
    except ValueError:
        raise ValueError(f"Quilometragem inválida: {valor}") from None
    return int(round(km)) if km is not None else None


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
