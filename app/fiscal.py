"""Módulo fiscal: calendário de IUC, apuramento de IVA e estimativa de IRC.

Os resultados operacionais continuam sempre S/IVA. Estes cálculos são estimativas
internas de gestão e não substituem o apuramento feito pelo contabilista.
"""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, datetime

from . import database as db
from . import periodos
from .calculos import arred, parse_data, parse_numero

LIMITE_IRC_PME = 50_000.0
DERRAMA_MAXIMA = 1.5
ESTADOS_SEM_FATURA = ("Pedir 2ª Via", "Sem Fatura")
TRIMESTRES = {1: (1, 3), 2: (4, 6), 3: (7, 9), 4: (10, 12)}
DIAS_AVISO_IUC = 30
LIGEIRO_PASSAGEIROS = "Ligeiro de Passageiros"
DIA_PRAZO_IVA = 20      # dia do 2.º mês seguinte ao período (entrega e pagamento)
DIAS_AVISO_IVA = 15     # a menos de 15 dias do prazo o aviso passa a "próximo"
REGIME_CHAVE = "regime_iva"
REGIMES_IVA = ("mensal", "trimestral")
REGIME_IVA_PADRAO = "trimestral"
CHAVE_TAXA_ISP = "taxa_reembolso_isp"  # v6.12: €/L do reembolso parcial de ISP (gasóleo profissional)
TAXA_ISP_PADRAO = 0.15
TAXA_ISP_MAXIMA = 1.0
# v6.15: opções sim/não (0/1) na tabela configuracoes
CHAVE_PRIMEIROS_ANOS = "primeiros_dois_anos_atividade"  # isenta do agravamento de 10 pp da TA em prejuízo
CHAVE_IVA_CAIXA = "regime_iva_caixa"  # IVA só do que foi efetivamente recebido/pago no período
OPCOES_FISCAIS = (CHAVE_PRIMEIROS_ANOS, CHAVE_IVA_CAIXA)
# v6.16: retenções na fonte de IRC sofridas no ano anterior (abatem à coleta nos pagamentos por conta)
CHAVE_RETENCOES = "retencoes_fonte_anterior"
RETENCOES_MAXIMO = 10_000_000.0
# v6.15: tributação autónoma por viatura ligeira de passageiros (art. 88.º CIRC), por custo de aquisição
MOTORIZACOES = db.MOTORIZACOES
TA_ESCALOES = {
    # v6.16 (OE 2025): escalões de 37.500 € e 45.000 € (o 2.º escalão inclui os 45.000 €)
    "combustao": ((37_500.0, 8.0), (45_000.0, 25.0), (None, 32.0)),
    "hibrido_plug_in": ((37_500.0, 2.5), (45_000.0, 7.5), (None, 15.0)),
}
TA_LIMITE_ELETRICO = 62_500.0  # elétricos: 0 % até este custo, 10 % acima
TA_TAXA_ELETRICO_ACIMA = 10.0
TA_AGRAVAMENTO = 10.0  # pontos percentuais quando há prejuízo fiscal (exceto nos 2 primeiros anos de atividade)
# v6.15: pagamentos por conta do IRC (art. 104.º-105.º CIRC)
PPC_LIMITE_VOLUME = 500_000.0
PPC_MINIMO_COLETA = 200.0
PPC_PRAZOS = ((7, 31, "julho"), (9, 30, "setembro"), (12, 15, "dezembro"))


# ---------------------------------------------------------------- configurações
def ler_configuracoes(con: sqlite3.Connection) -> dict[str, float]:
    valores = dict(db.CONFIG_PADRAO)
    valores.update({r["chave"]: r["valor"] for r in con.execute("SELECT chave, valor FROM configuracoes")})
    out = {}
    for chave, padrao in db.CONFIG_PADRAO.items():
        n = parse_numero(valores.get(chave))
        out[chave] = float(padrao) if n is None else float(n)
    return out


def ler_regime_iva(con: sqlite3.Connection) -> str:
    row = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (REGIME_CHAVE,)).fetchone()
    return row["valor"] if row and row["valor"] in REGIMES_IVA else REGIME_IVA_PADRAO


def config_fiscal(con: sqlite3.Connection) -> dict:
    """Taxas fiscais (números), regime de IVA (texto), taxa de reembolso do ISP (€/L) e opções 0/1 numa só resposta."""
    return {**ler_configuracoes(con), REGIME_CHAVE: ler_regime_iva(con), CHAVE_TAXA_ISP: ler_taxa_isp(con),
            **{c: int(ler_opcao(con, c)) for c in OPCOES_FISCAIS}, CHAVE_RETENCOES: ler_retencoes(con)}


def ler_retencoes(con: sqlite3.Connection) -> float:
    """v6.16: retenções na fonte de IRC do ano anterior (€); ausente ou inválido = 0."""
    row = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (CHAVE_RETENCOES,)).fetchone()
    n = parse_numero(row["valor"]) if row else None
    return 0.0 if n is None or n < 0 else arred(n)


def ler_opcao(con: sqlite3.Connection, chave: str) -> bool:
    """Opção sim/não guardada em configuracoes ('1'/'0'); ausente = não."""
    row = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
    return bool(row) and str(row["valor"]).strip().lower() in ("1", "true", "sim")


def _opcao(valor, nome: str) -> int:
    if isinstance(valor, bool):
        return int(valor)
    texto = str(valor if valor is not None else "").strip().lower()
    if texto in ("1", "true", "sim"):
        return 1
    if texto in ("0", "false", "não", "nao", ""):
        return 0
    raise ValueError(f"Valor inválido para {nome} (0 ou 1)")


def ler_taxa_isp(con: sqlite3.Connection) -> float:
    row = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (CHAVE_TAXA_ISP,)).fetchone()
    n = parse_numero(row["valor"]) if row else None
    return TAXA_ISP_PADRAO if n is None or n < 0 else float(n)


def guardar_config_fiscal(con: sqlite3.Connection, dados: dict) -> dict:
    """Guarda taxas e/ou regime de IVA. Valida tudo antes de gravar qualquer coisa."""
    regime = None
    if REGIME_CHAVE in dados:
        regime = str(dados[REGIME_CHAVE] or "").strip().lower()
        if regime not in REGIMES_IVA:
            raise ValueError("Regime de IVA inválido (mensal ou trimestral)")
    taxa_isp = None
    if CHAVE_TAXA_ISP in dados:
        taxa_isp = parse_numero(dados[CHAVE_TAXA_ISP])
        if taxa_isp is None or not 0 <= taxa_isp <= TAXA_ISP_MAXIMA:
            raise ValueError("A taxa de reembolso do ISP tem de estar entre 0 e 1 €/L")
    opcoes = {c: _opcao(dados[c], c) for c in OPCOES_FISCAIS if c in dados}
    retencoes = None
    if CHAVE_RETENCOES in dados:
        bruto = dados[CHAVE_RETENCOES]
        retencoes = 0.0 if bruto in (None, "") else parse_numero(bruto)
        if retencoes is None or not 0 <= retencoes <= RETENCOES_MAXIMO:
            raise ValueError("As retenções na fonte têm de ser um valor positivo em euros")
    taxas = {k: v for k, v in dados.items() if k in db.CONFIG_PADRAO}
    if taxas:
        guardar_configuracoes(con, taxas)
    if regime:
        con.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (REGIME_CHAVE, regime),
        )
    if taxa_isp is not None:
        con.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (CHAVE_TAXA_ISP, str(taxa_isp)),
        )
    if retencoes is not None:
        con.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (CHAVE_RETENCOES, str(arred(retencoes))),
        )
    for chave, valor in opcoes.items():
        con.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, str(valor)),
        )
    return config_fiscal(con)


def guardar_configuracoes(con: sqlite3.Connection, dados: dict) -> dict[str, float]:
    novos = {}
    for chave in db.CONFIG_PADRAO:
        if chave not in dados:
            continue
        n = parse_numero(dados[chave])
        if n is None or n < 0 or n > 100:
            raise ValueError("As taxas têm de estar entre 0 e 100 %")
        if chave == "derrama" and n > DERRAMA_MAXIMA:
            raise ValueError(f"A derrama municipal não pode exceder {DERRAMA_MAXIMA:g} %".replace(".", ","))
        novos[chave] = str(n)
    con.executemany(
        "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        novos.items(),
    )
    return ler_configuracoes(con)


# ---------------------------------------------------------------- períodos
def periodo_fiscal(ano: int, mes: int | None = None, trimestre: int | None = None) -> tuple[str, str]:
    ano = int(ano)
    if not 2000 <= ano <= 2100:
        raise ValueError("Ano inválido (entre 2000 e 2100)")
    if mes:
        if not 1 <= int(mes) <= 12:
            raise ValueError("Mês inválido")
        m_ini = m_fim = int(mes)
    elif trimestre:
        if int(trimestre) not in TRIMESTRES:
            raise ValueError("Trimestre inválido (1 a 4)")
        m_ini, m_fim = TRIMESTRES[int(trimestre)]
    else:
        m_ini, m_fim = 1, 12
    return date(ano, m_ini, 1).isoformat(), date(ano, m_fim, monthrange(ano, m_fim)[1]).isoformat()


# ---------------------------------------------------------------- IVA
def percentagem_deducao(tipo_viatura: str | None) -> float:
    return db.TIPOS_VIATURA.get(tipo_viatura or db.TIPO_VIATURA_PADRAO, 100.0)


def _linha(categoria: str, base: float, iva: float, dedutivel: float, retido: float) -> dict:
    return {
        "categoria": categoria,
        "base": arred(base),
        "iva_total": arred(iva),
        "iva_dedutivel": arred(dedutivel),
        "iva_nao_dedutivel": arred(retido),
    }


def _num(valor) -> float:
    """Número seguro: NULL, texto inválido, NaN e infinitos contam como 0."""
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return n if n == n and n not in (float("inf"), float("-inf")) else 0.0


def prazo_iva(ano: int, mes: int | None = None, trimestre: int | None = None,
              hoje: date | None = None) -> dict | None:
    """Prazo de entrega/pagamento do IVA: dia 20 do 2.º mês seguinte ao fim do período.

    Só existe para um mês ou um trimestre; o ano completo não tem prazo único (devolve None)."""
    if not mes and not trimestre:
        return None
    _, fim = periodo_fiscal(ano, mes, trimestre)
    ano_fim, mes_fim = int(fim[:4]), int(fim[5:7])
    mes_prazo = mes_fim + 2
    ano_prazo = ano_fim + (mes_prazo - 1) // 12
    mes_prazo = (mes_prazo - 1) % 12 + 1
    limite = date(ano_prazo, mes_prazo, DIA_PRAZO_IVA)
    dias = (limite - (hoje or date.today())).days
    return {
        "data_limite": limite.isoformat(),
        "dias": dias,
        "estado": "em_atraso" if dias < 0 else ("proximo" if dias <= DIAS_AVISO_IVA else "no_prazo"),
    }


def _documentos_iva(con: sqlite3.Connection, ini: str, fim: str, caixa: bool = False) -> list[dict]:
    """Todos os documentos que entram no apuramento do período, com o IVA já repartido.

    É a única fonte do apuramento e da lista de faturas incluídas, por isso os totais e a lista batem sempre.
    A data compara-se pelos 10 primeiros carateres (AAAA-MM-DD), de modo que o 1.º e o último dia contam.

    v6.15: com `caixa` (regime de IVA de caixa) só entram as faturas recebidas no período (data de recebimento) e
    as despesas pagas no período (data de pagamento; o gasóleo é pago no ato). Oficina e Outros Gastos de ligeiros
    de passageiros não têm IVA dedutível (art. 21.º CIVA); só o gasóleo deduz 50 %."""
    docs: list[dict] = []
    filtro_fat = ("estado_pagamento = 'Paga' AND substr(COALESCE(data_recebimento, data), 1, 10) BETWEEN ? AND ?"
                  if caixa else "substr(data, 1, 10) BETWEEN ? AND ?")
    for r in con.execute(
        "SELECT id, data, matricula, cliente, descricao, num_fatura, valor_sem_iva, valor_iva, ambito_iva "
        f"FROM faturacao WHERE {filtro_fat} ORDER BY data, id", (ini, fim),
    ):
        intra = r["ambito_iva"] == "isento_intracomunitario"  # v6.16: art. 6.º CIVA, sem IVA PT liquidado
        docs.append({
            "origem": "faturacao", "id": r["id"], "data": r["data"], "matricula": r["matricula"],
            "entidade": r["cliente"], "descricao": r["descricao"], "documento": r["num_fatura"],
            "base": arred(_num(r["valor_sem_iva"])), "iva": 0.0 if intra else arred(_num(r["valor_iva"])),
            "iva_dedutivel": 0.0, "iva_retido": 0.0, "iva_nao_dedutivel": 0.0,
            "estado": None, "pct_deducao": None, "ambito_iva": r["ambito_iva"] or "nacional",
            "intracomunitario": intra, "ue": False, "iva_ue": 0.0,
        })
    for r in con.execute(
        "SELECT g.id, g.data, g.matricula, g.produto, g.valor_sem_iva, g.valor_iva, g.ambito_iva, v.tipo_viatura "
        "FROM gasoleo g "
        "LEFT JOIN viaturas v ON v.matricula = g.matricula "
        "WHERE substr(g.data, 1, 10) BETWEEN ? AND ? ORDER BY g.data, g.id", (ini, fim),
    ):
        iva = arred(_num(r["valor_iva"]))
        ue = r["ambito_iva"] == "ue_estrangeiro"  # v6.16: IVA de outro Estado-membro, fora da dedução PT
        pct = 0.0 if ue else percentagem_deducao(r["tipo_viatura"])
        ded = arred(iva * pct / 100)
        docs.append({
            "origem": "gasoleo", "id": r["id"], "data": r["data"], "matricula": r["matricula"],
            "entidade": None, "descricao": r["produto"], "documento": None,
            "base": arred(_num(r["valor_sem_iva"])), "iva": iva,
            "iva_dedutivel": ded, "iva_retido": 0.0, "iva_nao_dedutivel": 0.0 if ue else arred(iva - ded),
            "estado": None, "pct_deducao": pct, "ambito_iva": r["ambito_iva"] or "nacional",
            "ue": ue, "iva_ue": iva if ue else 0.0,
        })
    filtro_desp = ("COALESCE(x.estado_pagamento, 'Pago') = 'Pago' "
                   "AND substr(COALESCE(x.data_pagamento, x.data), 1, 10) BETWEEN ? AND ?"
                   if caixa else "substr(x.data, 1, 10) BETWEEN ? AND ?")
    for tabela, colunas in (("oficina", "x.fornecedor AS entidade, x.descricao"),
                            ("outros_gastos", "x.categoria AS entidade, x.descricao")):
        for r in con.execute(
            f"SELECT x.id, x.data, x.matricula, {colunas}, x.valor_sem_iva, x.valor_iva, x.estado_efatura, "
            f"x.ambito_iva, "
            f"v.tipo_viatura FROM {tabela} x LEFT JOIN viaturas v ON v.matricula = x.matricula "
            f"WHERE {filtro_desp} ORDER BY x.data, x.id", (ini, fim),
        ):
            iva = arred(_num(r["valor_iva"]))
            ue = r["ambito_iva"] == "ue_estrangeiro"  # v6.16: recupera-se pelo reembolso UE, não em PT
            passageiros = not ue and r["tipo_viatura"] == LIGEIRO_PASSAGEIROS
            sem_fatura = not ue and not passageiros and r["estado_efatura"] in ESTADOS_SEM_FATURA
            dedutivel = 0.0 if ue or passageiros or sem_fatura else iva
            docs.append({
                "origem": tabela, "id": r["id"], "data": r["data"], "matricula": r["matricula"],
                "entidade": r["entidade"], "descricao": r["descricao"], "documento": None,
                "base": arred(_num(r["valor_sem_iva"])), "iva": iva,
                "iva_dedutivel": dedutivel, "iva_retido": iva if sem_fatura else 0.0,
                "iva_nao_dedutivel": 0.0 if ue else arred(iva - dedutivel),
                "estado": r["estado_efatura"], "pct_deducao": 0.0 if passageiros or ue else 100.0,
                "passageiros": passageiros, "ambito_iva": r["ambito_iva"] or "nacional",
                "ue": ue, "iva_ue": iva if ue else 0.0,
            })
    return docs


def _soma(docs: list[dict], campo: str) -> float:
    return arred(sum(d[campo] for d in docs))


def _origem(id_: str, nome: str, docs: list[dict]) -> dict:
    return {
        "id": id_, "categoria": nome, "documentos": len(docs),
        "base": _soma(docs, "base"), "iva_total": _soma(docs, "iva"),
        "iva_dedutivel": _soma(docs, "iva_dedutivel"), "iva_retido": _soma(docs, "iva_retido"),
        "iva_nao_dedutivel": arred(_soma(docs, "iva_nao_dedutivel") - _soma(docs, "iva_retido")),
    }


def apuramento_iva(con: sqlite3.Connection, ano: int, mes: int | None = None,
                   trimestre: int | None = None, hoje: date | None = None) -> dict:
    """IVA liquidado (faturação) menos IVA dedutível confirmado (gasóleo, oficina, outros gastos).

    - Gasóleo/AdBlue: dedução conforme o tipo de viatura (50 % nos ligeiros de passageiros).
      Não tem estado e-Fatura, por isso é considerado confirmado.
    - Oficina e Outros Gastos marcados 'Pedir 2ª Via' ou 'Sem Fatura' não são dedutíveis:
      esse IVA fica "retido por falta de fatura" até a fatura aparecer no e-Fatura.
    """
    ini, fim = periodo_fiscal(ano, mes, trimestre)
    caixa = ler_opcao(con, CHAVE_IVA_CAIXA)
    docs = _documentos_iva(con, ini, fim, caixa)
    docs_ue = [d for d in docs if d.get("ue")]  # v6.16: IVA estrangeiro (UE) fica fora do apuramento PT
    nacionais = [d for d in docs if not d.get("ue")]
    intra = [d for d in docs if d.get("intracomunitario")]
    por = {o: [d for d in nacionais if d["origem"] == o]
           for o in ("faturacao", "gasoleo", "oficina", "outros_gastos")}

    detalhe = [_linha("Faturação", _soma(por["faturacao"], "base"), _soma(por["faturacao"], "iva"), 0, 0)]
    for o, nome in (("gasoleo", "Gasóleo / AdBlue"), ("oficina", "Oficina"), ("outros_gastos", "Outros Gastos")):
        grupo = por[o]
        detalhe.append(_linha(nome, _soma(grupo, "base"), _soma(grupo, "iva"), _soma(grupo, "iva_dedutivel"),
                              _soma(grupo, "iva_nao_dedutivel")))

    gasoleo_pleno = [d for d in por["gasoleo"] if (d["pct_deducao"] or 0) >= 100]
    gasoleo_parcial = [d for d in por["gasoleo"] if (d["pct_deducao"] or 0) < 100]
    origens = [
        _origem("gasoleo_100", "Gasóleo (100 % Mercadorias)", gasoleo_pleno),
        _origem("gasoleo_50", "Gasóleo (50 % Passageiros)", gasoleo_parcial),
        _origem("oficina", "Oficina", por["oficina"]),
        _origem("outros", "Portagens & Outros", por["outros_gastos"]),
    ]
    origens[1]["aplicavel"] = bool(gasoleo_parcial)

    liquidado = _soma(por["faturacao"], "iva")
    dedutivel = arred(sum(d["iva_dedutivel"] for d in docs))
    retido = arred(sum(d["iva_retido"] for d in docs))
    saldo = arred(liquidado - dedutivel)
    return {
        "ano": int(ano),
        "mes": int(mes) if mes else None,
        "trimestre": int(trimestre) if trimestre and not mes else None,
        "data_inicio": ini,
        "data_fim": fim,
        "iva_liquidado": liquidado,
        "iva_dedutivel": dedutivel,
        "iva_retido_falta_fatura": retido,
        "iva_nao_dedutivel_gasoleo": _soma(por["gasoleo"], "iva_nao_dedutivel"),
        # v6.15: oficina/portagens/outros de ligeiros de passageiros (art. 21.º CIVA: 0 % dedutível)
        "iva_nao_dedutivel_passageiros": arred(sum(d["iva"] for d in docs if d.get("passageiros"))),
        "regime_caixa": caixa,
        # v6.16: IVA pago noutros Estados-membros (pedido de reembolso UE, Diretiva 2008/9/CE) e vendas
        # intracomunitárias isentas (art. 6.º CIVA) — nenhum entra no saldo português
        "iva_estrangeiro_ue": _soma(docs_ue, "iva_ue"),
        "ue": {"documentos": len(docs_ue), "base": _soma(docs_ue, "base"), "iva": _soma(docs_ue, "iva_ue"),
               "por_origem": {o: _soma([d for d in docs_ue if d["origem"] == o], "iva_ue")
                              for o in ("gasoleo", "oficina", "outros_gastos")}},
        "intracomunitario": {"documentos": len(intra), "base": _soma(intra, "base")},
        "saldo": saldo,
        "situacao": "a_entregar" if saldo > 0 else ("credito" if saldo < 0 else "neutro"),
        "detalhe": detalhe,
        "origens": origens,
        "prazo": prazo_iva(ano, mes, trimestre, hoje),
        "documentos": {k: len(v) for k, v in por.items()},
    }


def documentos_iva(con: sqlite3.Connection, ano: int, mes: int | None = None,
                   trimestre: int | None = None) -> dict:
    """Lista das faturas e despesas incluídas no apuramento do período (para conferência)."""
    ini, fim = periodo_fiscal(ano, mes, trimestre)
    caixa = ler_opcao(con, CHAVE_IVA_CAIXA)
    docs = _documentos_iva(con, ini, fim, caixa)
    return {
        "regime_caixa": caixa,
        "ano": int(ano), "mes": int(mes) if mes else None,
        "trimestre": int(trimestre) if trimestre and not mes else None,
        "data_inicio": ini, "data_fim": fim,
        "vendas": [d for d in docs if d["origem"] == "faturacao"],
        "despesas": [d for d in docs if d["origem"] != "faturacao"],
    }


# ---------------------------------------------------------------- IRC
def estimativa_irc(lucro: float, taxa_pme: float = 15.0, taxa_normal: float = 19.0,
                   derrama: float = 0.0) -> dict:
    """IRC progressivo: taxa PME até 50 000 € e taxa normal no excedente, mais derrama sobre o lucro."""
    lucro = arred(lucro or 0.0)
    if lucro <= 0:
        irc_pme = irc_normal = valor_derrama = 0.0
    else:
        irc_pme = arred(min(lucro, LIMITE_IRC_PME) * taxa_pme / 100)
        irc_normal = arred(max(lucro - LIMITE_IRC_PME, 0.0) * taxa_normal / 100)
        valor_derrama = arred(lucro * min(max(derrama, 0.0), DERRAMA_MAXIMA) / 100)
    reserva = arred(irc_pme + irc_normal + valor_derrama)
    return {
        "lucro": lucro,
        "irc_escalao_pme": irc_pme,
        "irc_escalao_normal": irc_normal,
        "derrama": valor_derrama,
        "reserva_irc": reserva,
        "lucro_liquido": arred(lucro - reserva),
        "taxa_efetiva": arred(reserva / lucro * 100, 2) if lucro > 0 else 0.0,
    }


def meses_decorridos(ano: int, hoje: date | None = None) -> int:
    """Meses do ano já decorridos: 12 num ano passado, o mês atual no ano corrente, 0 num ano futuro."""
    hoje = hoje or date.today()
    if int(ano) < hoje.year:
        return 12
    return hoje.month if int(ano) == hoje.year else 0


def _somas_ano(con: sqlite3.Connection, ini: str, fim: str) -> dict[str, float]:
    return {t: con.execute(
        f"SELECT COALESCE(SUM(valor_sem_iva), 0) FROM {t} WHERE substr(data, 1, 10) BETWEEN ? AND ?", (ini, fim)
    ).fetchone()[0] for t in db.TABELAS_REGISTOS}


def pagamentos_por_conta(con: sqlite3.Connection, ano: int, cfg: dict | None = None) -> dict:
    """Pagamentos por conta do IRC do ano (31/07, 30/09 e 15/12), estimados com a coleta do ano anterior.

    Coleta = IRC (escalões PME/normal) do lucro do ano anterior, sem derrama nem tributação autónoma.
    Volume de negócios ≤ 500 000 €: 80 % da coleta; acima: 95 %; repartidos em 3 prestações iguais.
    Coleta inferior a 200 € (ou sem lucro) dispensa os pagamentos por conta. Estimativa de gestão."""
    cfg = cfg or ler_configuracoes(con)
    base = int(ano) - 1
    if base < 2000:
        return {"ano": int(ano), "ano_base": base, "aplicavel": False, "coleta_ano_anterior": 0.0,
                "volume_negocios": 0.0, "percentagem": 80.0, "total": 0.0, "prestacoes": [],
                "motivo": "Sem dados do ano anterior."}
    ini, fim = periodo_fiscal(base)
    somas = _somas_ano(con, ini, fim)
    lucro = somas["faturacao"] - (somas["gasoleo"] + somas["oficina"] + somas["outros_gastos"])
    est = estimativa_irc(lucro, cfg["taxa_irc_pme"], cfg["taxa_irc_normal"], 0.0)
    coleta = arred(est["irc_escalao_pme"] + est["irc_escalao_normal"])
    # v6.16: o imposto que serve de base é a coleta deduzida das retenções na fonte (art. 105.º, n.º 1 CIRC)
    retencoes = ler_retencoes(con)
    coleta_liquida = arred(max(coleta - retencoes, 0.0))
    volume = arred(somas["faturacao"])
    pct = 80.0 if volume <= PPC_LIMITE_VOLUME else 95.0
    aplicavel = coleta_liquida >= PPC_MINIMO_COLETA
    total = arred(coleta_liquida * pct / 100) if aplicavel else 0.0
    prestacao = arred(total / 3) if aplicavel else 0.0
    prestacoes = [{"n": i + 1, "mes": nome, "data_limite": f"{int(ano):04d}-{mes:02d}-{dia:02d}",
                   "valor": arred(total - 2 * prestacao) if i == 2 else prestacao}
                  for i, (mes, dia, nome) in enumerate(PPC_PRAZOS)]
    if coleta <= 0:
        motivo = f"Sem coleta de IRC em {base}: não há pagamentos por conta."
    elif not aplicavel and retencoes > 0:
        motivo = f"Coleta de {base} deduzida das retenções na fonte inferior a 200 €: dispensa de pagamentos por conta."
    elif not aplicavel:
        motivo = f"Coleta de {base} inferior a 200 €: dispensa de pagamentos por conta."
    else:
        motivo = None
    return {"ano": int(ano), "ano_base": base, "aplicavel": aplicavel, "coleta_ano_anterior": coleta,
            "retencoes_fonte_anterior": retencoes, "coleta_liquida": coleta_liquida,
            "volume_negocios": volume, "percentagem": pct, "total": total,
            "prestacoes": prestacoes if aplicavel else [], "motivo": motivo}


def irc_anual(con: sqlite3.Connection, ano: int, hoje: date | None = None) -> dict:
    """Estimativa de IRC com o lucro acumulado do ano (Faturação S/IVA − todos os gastos S/IVA)."""
    ini, fim = periodo_fiscal(ano)
    somas = _somas_ano(con, ini, fim)
    gastos = arred(somas["gasoleo"] + somas["oficina"] + somas["outros_gastos"])
    iuc_pago = con.execute(
        "SELECT COALESCE(SUM(o.valor_sem_iva), 0) FROM iuc_registos i "
        "JOIN outros_gastos o ON o.id = i.outro_gasto_id WHERE substr(o.data, 1, 10) BETWEEN ? AND ?", (ini, fim),
    ).fetchone()[0]
    cfg = ler_configuracoes(con)
    est = estimativa_irc(somas["faturacao"] - gastos, cfg["taxa_irc_pme"], cfg["taxa_irc_normal"], cfg["derrama"])
    ta = tributacao_autonoma(con, ini, fim, cfg["taxa_tributacao_autonoma"], prejuizo=est["lucro"] < 0,
                             primeiros_anos=ler_opcao(con, CHAVE_PRIMEIROS_ANOS))
    est["reserva_irc_base"] = est["reserva_irc"]
    if ta["aplicavel"]:
        # A tributação autónoma é devida mesmo com lucro nulo ou negativo
        est["reserva_irc"] = arred(est["reserva_irc"] + ta["valor"])
        est["lucro_liquido"] = arred(est["lucro"] - est["reserva_irc"])
        est["taxa_efetiva"] = arred(est["reserva_irc"] / est["lucro"] * 100, 2) if est["lucro"] > 0 else 0.0
    meses = meses_decorridos(ano, hoje)
    return {
        "ano": int(ano),
        "periodo": "acumulado_anual",
        "faturacao": arred(somas["faturacao"]),
        "gastos": gastos,
        "iuc_pago": arred(iuc_pago),
        "configuracoes": cfg,
        "tributacao_autonoma": ta,
        "pagamentos_por_conta": pagamentos_por_conta(con, ano, cfg),
        "meses_decorridos": meses,
        "reserva_mensal_media": arred(est["reserva_irc"] / meses) if meses else 0.0,
        **est,
    }


def taxa_ta_viatura(custo: float | None, motorizacao: str | None, taxa_manual: float) -> tuple[float, str]:
    """Taxa de tributação autónoma de um ligeiro de passageiros e o escalão aplicado.

    Sem custo de aquisição (0/vazio) usa a taxa manual de Impostos (ajuste manual mantido)."""
    custo = _num(custo)
    motorizacao = motorizacao if motorizacao in MOTORIZACOES else "combustao"
    if custo <= 0:
        return float(taxa_manual), "Taxa manual (sem custo de aquisição)"
    if motorizacao == "eletrico":
        if custo <= TA_LIMITE_ELETRICO:
            return 0.0, "Elétrico até 62.500 €"
        return TA_TAXA_ELETRICO_ACIMA, "Elétrico acima de 62.500 €"
    (lim1, t1), (lim2, t2), (_, t3) = TA_ESCALOES[motorizacao]
    nome = "Híbrido plug-in" if motorizacao == "hibrido_plug_in" else "Combustão"
    l1, l2 = (f"{v:,.0f}".replace(",", ".") for v in (lim1, lim2))
    if custo < lim1:
        return t1, f"{nome} < {l1} €"
    if custo <= lim2:
        return t2, f"{nome} {l1} € a {l2} €"
    return t3, f"{nome} > {l2} €"


def tributacao_autonoma(con: sqlite3.Connection, ini: str, fim: str, taxa: float, prejuizo: bool = False,
                        primeiros_anos: bool = False) -> dict:
    """Estimativa de tributação autónoma sobre as despesas S/IVA das viaturas ligeiras de passageiros ativas.

    v6.15: taxa por viatura conforme o custo de aquisição e a motorização (`taxa_ta_viatura`); com prejuízo no ano
    e fora dos dois primeiros anos de atividade, as taxas positivas sobem 10 pontos percentuais (agravamento).
    Só é aplicável se existir pelo menos uma viatura ativa deste tipo com despesas no período; caso contrário
    devolve `aplicavel: False` e a interface não mostra nada."""
    # uma só consulta para todas as viaturas (antes: 3 consultas por viatura)
    despesas = " UNION ALL ".join(
        f"SELECT matricula, valor_sem_iva FROM {t} WHERE substr(data, 1, 10) BETWEEN :ini AND :fim"
        for t in db.TABELAS_REGISTOS if t != "faturacao")
    agravar = bool(prejuizo) and not primeiros_anos
    por_viatura = []
    for r in con.execute(
        f"SELECT v.matricula, v.custo_aquisicao, v.tipo_motorizacao, SUM(COALESCE(d.valor_sem_iva, 0)) AS total "
        f"FROM viaturas v JOIN ({despesas}) d ON d.matricula = v.matricula "
        "WHERE v.ativa = 1 AND v.tipo_viatura = :tipo GROUP BY v.matricula HAVING total > 0 ORDER BY v.matricula",
        {"ini": ini, "fim": fim, "tipo": LIGEIRO_PASSAGEIROS},
    ):
        taxa_base, escalao = taxa_ta_viatura(r["custo_aquisicao"], r["tipo_motorizacao"], taxa)
        agravamento = TA_AGRAVAMENTO if agravar and taxa_base > 0 else 0.0
        despesa = arred(r["total"])
        por_viatura.append({
            "matricula": r["matricula"], "despesas": despesa, "custo_aquisicao": arred(_num(r["custo_aquisicao"])),
            "tipo_motorizacao": r["tipo_motorizacao"] or "combustao", "escalao": escalao, "taxa_base": taxa_base,
            "agravamento": agravamento, "taxa": arred(taxa_base + agravamento, 2),
            "valor": arred(despesa * (taxa_base + agravamento) / 100),
        })
    base = arred(sum(i["despesas"] for i in por_viatura))
    aplicado = any(i["agravamento"] for i in por_viatura)
    if aplicado:
        motivo = ("Prejuízo no ano: as taxas de tributação autónoma sobem 10 pontos percentuais "
                  "(art. 88.º, n.º 14 do CIRC).")
    elif prejuizo and primeiros_anos:
        motivo = "Prejuízo no ano, mas sem agravamento: empresa nos dois primeiros anos de atividade."
    else:
        motivo = None
    return {
        "aplicavel": bool(por_viatura),
        "taxa": taxa,
        "base": base,
        "valor": arred(sum(i["valor"] for i in por_viatura)),
        "viaturas": por_viatura,
        "agravamento": {"aplicado": aplicado, "pontos": TA_AGRAVAMENTO if aplicado else 0.0, "prejuizo": bool(prejuizo),
                        "primeiros_dois_anos": bool(primeiros_anos), "motivo": motivo},
    }


# ---------------------------------------------------------------- IUC
def _fim_do_mes(ano: int, mes: int) -> str:
    return date(ano, mes, monthrange(ano, mes)[1]).isoformat()


def _estado_automatico(estado: str, data_limite: str, hoje: date) -> str:
    if estado == "Pago":
        return estado
    return "Em Atraso" if data_limite < hoje.isoformat() else "Agendado"


def atualizar_atrasos(con: sqlite3.Connection, hoje: date | None = None) -> int:
    """Marca como 'Em Atraso' os IUC não pagos com prazo ultrapassado (e reverte se o prazo mudou)."""
    hoje_s = (hoje or date.today()).isoformat()
    n = con.execute(
        "UPDATE iuc_registos SET estado = 'Em Atraso' WHERE estado = 'Agendado' AND data_limite < ?", (hoje_s,)
    ).rowcount
    n += con.execute(
        "UPDATE iuc_registos SET estado = 'Agendado' WHERE estado = 'Em Atraso' AND data_limite >= ?", (hoje_s,)
    ).rowcount
    return n


def _alerta(reg: dict, hoje: date) -> str:
    if reg["estado"] == "Pago":
        return "pago"
    if reg["estado"] == "Em Atraso":
        return "atraso"
    faltam = (date.fromisoformat(reg["data_limite"]) - hoje).days
    return "a_vencer" if faltam <= DIAS_AVISO_IUC else "agendado"


def listar_iuc(con: sqlite3.Connection, ano: int, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    atualizar_atrasos(con, hoje)
    rows = con.execute(
        "SELECT i.*, v.descricao AS viatura_descricao FROM iuc_registos i "
        "JOIN viaturas v ON v.matricula = i.matricula WHERE i.ano = ? "
        "ORDER BY i.data_limite, i.matricula, i.prestacao",
        (int(ano),),
    ).fetchall()
    itens = []
    for r in rows:
        d = dict(r)
        d["alerta"] = _alerta(d, hoje)
        d["dias"] = (date.fromisoformat(d["data_limite"]) - hoje).days
        itens.append(d)
    previsto = arred(sum(i["valor"] for i in itens))
    pago = arred(sum(i["valor"] for i in itens if i["estado"] == "Pago"))
    return {
        "ano": int(ano),
        "itens": itens,
        "resumo": {
            "previsto": previsto,
            "pago": pago,
            "pendente": arred(previsto - pago),
            "em_atraso": arred(sum(i["valor"] for i in itens if i["estado"] == "Em Atraso")),
            "a_vencer_30d": arred(sum(i["valor"] for i in itens if i["alerta"] == "a_vencer")),
        },
    }


def obter_iuc(con: sqlite3.Connection, id_: int) -> dict | None:
    row = con.execute("SELECT * FROM iuc_registos WHERE id = ?", (id_,)).fetchone()
    return dict(row) if row else None


def preparar_iuc(con: sqlite3.Connection, dados: dict, atual: dict | None = None,
                 hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    base = dict(atual or {})
    base.update({k: v for k, v in dados.items() if k in (
        "matricula", "ano", "prestacao", "mes_vencimento", "data_limite", "valor", "estado", "data_pagamento")})

    m = db.normalizar_matricula(base.get("matricula"))
    if not m or m == db.MATRICULA_GERAL:
        raise ValueError("Indique a matrícula da viatura")
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe")

    ano = parse_numero(base.get("ano"))
    if ano is None or not 2000 <= ano <= 2100:
        raise ValueError("Ano inválido")
    ano = int(ano)

    prestacao = base.get("prestacao") or db.PRESTACOES_IUC[0]
    if prestacao not in db.PRESTACOES_IUC:
        raise ValueError("Prestação inválida")

    # Data limite: a indicada; senão, o último dia do mês de vencimento
    mes = parse_numero(base.get("mes_vencimento"))
    limite_indicado = dados.get("data_limite") not in (None, "")
    if limite_indicado:
        data_limite = parse_data(dados["data_limite"])
        if dados.get("mes_vencimento") in (None, ""):
            mes = int(data_limite[5:7])
    if mes is None or not 1 <= mes <= 12:
        raise ValueError("Mês de vencimento inválido (1 a 12)")
    mes = int(mes)
    if not limite_indicado:
        recalcular = not base.get("data_limite") or "mes_vencimento" in dados or "ano" in dados
        data_limite = _fim_do_mes(ano, mes) if recalcular else parse_data(base["data_limite"])

    valor = parse_numero(base.get("valor"))
    if valor is None or valor < 0:
        raise ValueError("Indique o valor do IUC")

    estado = base.get("estado") or "Agendado"
    if estado not in db.ESTADOS_IUC:
        raise ValueError("Estado inválido")
    data_pagamento = base.get("data_pagamento")
    if estado == "Pago":
        data_pagamento = parse_data(data_pagamento) if data_pagamento else hoje.isoformat()
    else:
        data_pagamento = None
        estado = _estado_automatico(estado, data_limite, hoje)

    return {
        "matricula": m, "ano": ano, "prestacao": prestacao, "mes_vencimento": mes,
        "data_limite": data_limite, "valor": arred(valor), "estado": estado, "data_pagamento": data_pagamento,
    }


def sincronizar_outro_gasto(con: sqlite3.Connection, id_: int) -> dict:
    """IUC pago -> lançamento em Outros Gastos (categoria IUC, isento de IVA). Não pago -> remove-o."""
    reg = obter_iuc(con, id_)
    if reg is None:
        raise ValueError("IUC não encontrado")
    ligado = reg["outro_gasto_id"]
    if ligado and not con.execute("SELECT 1 FROM outros_gastos WHERE id = ?", (ligado,)).fetchone():
        ligado = None

    atual = con.execute("SELECT * FROM outros_gastos WHERE id = ?", (ligado,)).fetchone() if ligado else None
    if reg["estado"] != "Pago":
        if ligado:
            periodos.verificar(con, atual["data"])  # v6.12: a despesa está num mês fechado
            con.execute("UPDATE iuc_registos SET outro_gasto_id = NULL WHERE id = ?", (id_,))
            con.execute("DELETE FROM outros_gastos WHERE id = ?", (ligado,))
        return obter_iuc(con, id_)

    valores = {
        "matricula": reg["matricula"],
        "data": reg["data_pagamento"] or date.today().isoformat(),
        "categoria": db.CATEGORIA_IUC,
        "descricao": f"IUC {reg['ano']}" + ("" if reg["prestacao"] == "Única" else f" · {reg['prestacao']}"),
        "valor_sem_iva": reg["valor"],
        "taxa_iva": 0.0,
        "valor_iva": 0.0,
        "valor_final": reg["valor"],
        "estado_efatura": "Isento IVA",
    }
    if ligado:
        if any(atual[c] != v for c, v in valores.items()):  # só uma alteração real esbarra num mês fechado
            periodos.verificar(con, atual["data"], valores["data"])
        con.execute(
            "UPDATE outros_gastos SET " + ", ".join(f"{c} = ?" for c in valores) + ", demo = 0 WHERE id = ?",
            (*valores.values(), ligado),
        )
    else:
        periodos.verificar(con, valores["data"])
        valores.update(criado_por="admin", criado_em=datetime.now().isoformat(timespec="seconds"))
        cur = con.execute(
            f"INSERT INTO outros_gastos ({', '.join(valores)}) VALUES ({', '.join('?' for _ in valores)})",
            list(valores.values()),
        )
        con.execute("UPDATE iuc_registos SET outro_gasto_id = ? WHERE id = ?", (cur.lastrowid, id_))
    return obter_iuc(con, id_)


def criar_iuc(con: sqlite3.Connection, dados: dict) -> dict:
    reg = preparar_iuc(con, dados)
    if con.execute(
        "SELECT 1 FROM iuc_registos WHERE matricula = ? AND ano = ? AND prestacao = ?",
        (reg["matricula"], reg["ano"], reg["prestacao"]),
    ).fetchone():
        raise ValueError(f"Já existe o IUC {reg['ano']} ({reg['prestacao']}) da viatura {reg['matricula']}")
    cur = con.execute(
        f"INSERT INTO iuc_registos ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})", list(reg.values())
    )
    return sincronizar_outro_gasto(con, cur.lastrowid)


def editar_iuc(con: sqlite3.Connection, id_: int, dados: dict) -> dict:
    atual = obter_iuc(con, id_)
    if atual is None:
        raise LookupError("IUC não encontrado")
    reg = preparar_iuc(con, dados, atual)
    duplicado = con.execute(
        "SELECT 1 FROM iuc_registos WHERE matricula = ? AND ano = ? AND prestacao = ? AND id != ?",
        (reg["matricula"], reg["ano"], reg["prestacao"], id_),
    ).fetchone()
    if duplicado:
        raise ValueError(f"Já existe o IUC {reg['ano']} ({reg['prestacao']}) da viatura {reg['matricula']}")
    con.execute(
        "UPDATE iuc_registos SET " + ", ".join(f"{c} = ?" for c in reg) + " WHERE id = ?", (*reg.values(), id_)
    )
    return sincronizar_outro_gasto(con, id_)


def apagar_iuc(con: sqlite3.Connection, id_: int) -> dict:
    atual = obter_iuc(con, id_)
    if atual is None:
        raise LookupError("IUC não encontrado")
    con.execute("DELETE FROM iuc_registos WHERE id = ?", (id_,))
    if atual["outro_gasto_id"]:
        con.execute("DELETE FROM outros_gastos WHERE id = ?", (atual["outro_gasto_id"],))
    return atual


def gerar_calendario(con: sqlite3.Connection, ano: int, hoje: date | None = None) -> dict:
    """Cria o IUC 'Agendado' do ano para cada viatura ativa com mês da matrícula e valor anual."""
    hoje = hoje or date.today()
    ano = int(ano)
    criados, existentes, sem_dados = [], [], []
    rows = con.execute(
        "SELECT matricula, mes_matricula, valor_iuc_anual FROM viaturas "
        "WHERE ativa = 1 AND matricula != ? ORDER BY matricula", (db.MATRICULA_GERAL,),
    ).fetchall()
    for v in rows:
        m = v["matricula"]
        if not v["mes_matricula"] or v["valor_iuc_anual"] is None:
            sem_dados.append(m)
            continue
        if con.execute("SELECT 1 FROM iuc_registos WHERE matricula = ? AND ano = ?", (m, ano)).fetchone():
            existentes.append(m)
            continue
        mes = int(v["mes_matricula"])
        limite = _fim_do_mes(ano, mes)
        con.execute(
            "INSERT INTO iuc_registos (matricula, ano, prestacao, mes_vencimento, data_limite, valor, estado) "
            "VALUES (?, ?, 'Única', ?, ?, ?, ?)",
            (m, ano, mes, limite, arred(v["valor_iuc_anual"]), _estado_automatico("Agendado", limite, hoje)),
        )
        criados.append(m)
    return {"ano": ano, "criados": criados, "existentes": existentes, "sem_dados": sem_dados}
