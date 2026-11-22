"""Módulo fiscal: calendário de IUC, apuramento de IVA e estimativa de IRC.

Os resultados operacionais continuam sempre S/IVA. Estes cálculos são estimativas
internas de gestão e não substituem o apuramento feito pelo contabilista.
"""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, datetime

from . import database as db
from .calculos import arred, parse_data, parse_numero

LIMITE_IRC_PME = 50_000.0
DERRAMA_MAXIMA = 1.5
ESTADOS_SEM_FATURA = ("Pedir 2ª Via", "Sem Fatura")
TRIMESTRES = {1: (1, 3), 2: (4, 6), 3: (7, 9), 4: (10, 12)}
DIAS_AVISO_IUC = 30
LIGEIRO_PASSAGEIROS = "Ligeiro de Passageiros"


# ---------------------------------------------------------------- configurações
def ler_configuracoes(con: sqlite3.Connection) -> dict[str, float]:
    valores = dict(db.CONFIG_PADRAO)
    valores.update({r["chave"]: r["valor"] for r in con.execute("SELECT chave, valor FROM configuracoes")})
    out = {}
    for chave, padrao in db.CONFIG_PADRAO.items():
        n = parse_numero(valores.get(chave))
        out[chave] = float(padrao) if n is None else float(n)
    return out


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


def apuramento_iva(con: sqlite3.Connection, ano: int, mes: int | None = None,
                   trimestre: int | None = None) -> dict:
    """IVA liquidado (faturação) menos IVA dedutível confirmado (gasóleo, oficina, outros gastos).

    - Gasóleo/AdBlue: dedução conforme o tipo de viatura (50 % nos ligeiros de passageiros).
      Não tem estado e-Fatura, por isso é considerado confirmado.
    - Oficina e Outros Gastos marcados 'Pedir 2ª Via' ou 'Sem Fatura' não são dedutíveis:
      esse IVA fica "retido por falta de fatura" até a fatura aparecer no e-Fatura.
    """
    ini, fim = periodo_fiscal(ano, mes, trimestre)

    fat = con.execute(
        "SELECT COALESCE(SUM(valor_sem_iva), 0) AS base, COALESCE(SUM(valor_iva), 0) AS iva "
        "FROM faturacao WHERE data BETWEEN ? AND ?", (ini, fim),
    ).fetchone()

    base_g = iva_g = ded_g = 0.0
    for r in con.execute(
        "SELECT g.valor_sem_iva, g.valor_iva, v.tipo_viatura FROM gasoleo g "
        "LEFT JOIN viaturas v ON v.matricula = g.matricula WHERE g.data BETWEEN ? AND ?", (ini, fim),
    ):
        iva = r["valor_iva"] or 0.0
        base_g += r["valor_sem_iva"] or 0.0
        iva_g += iva
        ded_g += arred(iva * percentagem_deducao(r["tipo_viatura"]) / 100)

    detalhe = [
        _linha("Faturação", fat["base"], fat["iva"], 0, 0),
        _linha("Gasóleo / AdBlue", base_g, iva_g, ded_g, iva_g - ded_g),
    ]
    retido_fatura = 0.0
    marcas = ",".join("?" for _ in ESTADOS_SEM_FATURA)
    for tabela, nome in (("oficina", "Oficina"), ("outros_gastos", "Outros Gastos")):
        r = con.execute(
            "SELECT COALESCE(SUM(valor_sem_iva), 0) AS base, COALESCE(SUM(valor_iva), 0) AS iva, "
            f"COALESCE(SUM(CASE WHEN estado_efatura IN ({marcas}) THEN valor_iva ELSE 0 END), 0) AS retido "
            f"FROM {tabela} WHERE data BETWEEN ? AND ?",
            (*ESTADOS_SEM_FATURA, ini, fim),
        ).fetchone()
        retido_fatura += r["retido"]
        detalhe.append(_linha(nome, r["base"], r["iva"], r["iva"] - r["retido"], r["retido"]))

    liquidado = arred(fat["iva"])
    dedutivel = arred(sum(d["iva_dedutivel"] for d in detalhe[1:]))
    saldo = arred(liquidado - dedutivel)
    return {
        "ano": int(ano),
        "mes": int(mes) if mes else None,
        "trimestre": int(trimestre) if trimestre and not mes else None,
        "data_inicio": ini,
        "data_fim": fim,
        "iva_liquidado": liquidado,
        "iva_dedutivel": dedutivel,
        "iva_retido_falta_fatura": arred(retido_fatura),
        "iva_nao_dedutivel_gasoleo": arred(iva_g - ded_g),
        "saldo": saldo,
        "situacao": "a_entregar" if saldo > 0 else ("credito" if saldo < 0 else "neutro"),
        "detalhe": detalhe,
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


def irc_anual(con: sqlite3.Connection, ano: int) -> dict:
    """Estimativa de IRC com o lucro acumulado do ano (Faturação S/IVA − todos os gastos S/IVA)."""
    ini, fim = periodo_fiscal(ano)
    somas = {}
    for t in db.TABELAS_REGISTOS:
        somas[t] = con.execute(
            f"SELECT COALESCE(SUM(valor_sem_iva), 0) FROM {t} WHERE data BETWEEN ? AND ?", (ini, fim)
        ).fetchone()[0]
    gastos = arred(somas["gasoleo"] + somas["oficina"] + somas["outros_gastos"])
    iuc_pago = con.execute(
        "SELECT COALESCE(SUM(o.valor_sem_iva), 0) FROM iuc_registos i "
        "JOIN outros_gastos o ON o.id = i.outro_gasto_id WHERE o.data BETWEEN ? AND ?", (ini, fim),
    ).fetchone()[0]
    cfg = ler_configuracoes(con)
    est = estimativa_irc(somas["faturacao"] - gastos, cfg["taxa_irc_pme"], cfg["taxa_irc_normal"], cfg["derrama"])
    ta = tributacao_autonoma(con, ini, fim, cfg["taxa_tributacao_autonoma"])
    est["reserva_irc_base"] = est["reserva_irc"]
    if ta["aplicavel"]:
        # A tributação autónoma é devida mesmo com lucro nulo ou negativo
        est["reserva_irc"] = arred(est["reserva_irc"] + ta["valor"])
        est["lucro_liquido"] = arred(est["lucro"] - est["reserva_irc"])
        est["taxa_efetiva"] = arred(est["reserva_irc"] / est["lucro"] * 100, 2) if est["lucro"] > 0 else 0.0
    return {
        "ano": int(ano),
        "faturacao": arred(somas["faturacao"]),
        "gastos": gastos,
        "iuc_pago": arred(iuc_pago),
        "configuracoes": cfg,
        "tributacao_autonoma": ta,
        **est,
    }


def tributacao_autonoma(con: sqlite3.Connection, ini: str, fim: str, taxa: float) -> dict:
    """Estimativa de tributação autónoma sobre as despesas S/IVA das viaturas ligeiras de passageiros ativas.

    Só é aplicável se existir pelo menos uma viatura ativa deste tipo com despesas no período; caso contrário
    devolve `aplicavel: False` e a interface não mostra nada."""
    por_viatura = []
    for v in con.execute(
            "SELECT matricula FROM viaturas WHERE ativa = 1 AND tipo_viatura = ? ORDER BY matricula",
            (LIGEIRO_PASSAGEIROS,)).fetchall():
        total = 0.0
        for t in db.TABELAS_REGISTOS:
            if t == "faturacao":
                continue
            total += con.execute(
                f"SELECT COALESCE(SUM(valor_sem_iva), 0) FROM {t} WHERE matricula = ? AND data BETWEEN ? AND ?",
                (v["matricula"], ini, fim)).fetchone()[0]
        if total > 0:
            por_viatura.append({"matricula": v["matricula"], "despesas": arred(total)})
    base = arred(sum(i["despesas"] for i in por_viatura))
    return {
        "aplicavel": bool(por_viatura),
        "taxa": taxa,
        "base": base,
        "valor": arred(base * taxa / 100) if por_viatura else 0.0,
        "viaturas": por_viatura,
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

    if reg["estado"] != "Pago":
        if ligado:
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
        con.execute(
            "UPDATE outros_gastos SET " + ", ".join(f"{c} = ?" for c in valores) + ", demo = 0 WHERE id = ?",
            (*valores.values(), ligado),
        )
    else:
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
