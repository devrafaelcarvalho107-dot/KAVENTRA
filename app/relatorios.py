"""Consultas de leitura: listagens com filtros, dashboard e faturas em falta."""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, timedelta

from . import database as db
from .calculos import arred, consumo_medio, custo_por_km, km_percorridos, resumo_matricula

# Campos editáveis de cada tabela de registos (comprovativo_path é gerido à parte)
TABELAS: dict[str, dict] = {
    "gasoleo": {
        "campos": ["matricula", "data", "produto", "km", "quantidade", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "preco_base", "preco_acordado", "nif_emitente", "documento_ref",
                   "fornecedor", "ambito_iva"],
        "texto": ["produto", "nif_emitente", "documento_ref", "fornecedor"],
        "comprovativo": True,
    },
    "oficina": {
        "campos": ["matricula", "data", "fornecedor", "descricao", "km", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "estado_efatura", "nif_emitente", "documento_ref",
                   "data_vencimento", "estado_pagamento", "data_pagamento", "ambito_iva"],
        "texto": ["fornecedor", "descricao", "estado_efatura", "nif_emitente", "documento_ref"],
        "comprovativo": True,
    },
    "faturacao": {
        "campos": ["matricula", "data", "cliente", "descricao", "num_fatura", "valor_sem_iva",
                   "taxa_iva", "valor_iva", "valor_final", "prazo_dias", "data_vencimento",
                   "estado_pagamento", "data_recebimento", "ambito_iva", "rota"],
        "texto": ["cliente", "descricao", "num_fatura", "rota"],
        "comprovativo": False,
    },
    "outros_gastos": {
        "campos": ["matricula", "data", "categoria", "descricao", "valor_sem_iva", "taxa_iva",
                   "valor_iva", "valor_final", "estado_efatura", "nif_emitente", "documento_ref",
                   "data_vencimento", "estado_pagamento", "data_pagamento", "ambito_iva"],
        "texto": ["categoria", "descricao", "estado_efatura", "nif_emitente", "documento_ref"],
        "comprovativo": True,
    },
}

ESTADOS_PENDENTES = ("Pedir 2ª Via", "Sem Fatura")
# v6.12: «Recebidas» = «Pagas» e «A Vencer» = por receber dentro do prazo (os nomes antigos continuam válidos)
FILTROS_COBRANCA = ("Pendentes", "Vencidas", "Pagas", "Recebidas", "A Vencer")
# vencimento efetivo de uma fatura (as linhas antigas/demonstração podem não ter data_vencimento)
SQL_VENCIMENTO = "COALESCE(data_vencimento, date(data, '+' || COALESCE(prazo_dias, 30) || ' days'))"
# v6.12: vencimento de uma despesa a fornecedor (sem data = vence no próprio dia do documento)
SQL_VENCIMENTO_DESPESA = "COALESCE(data_vencimento, substr(data, 1, 10))"
SQL_TOTAL_CIVA = "COALESCE(valor_final, valor_sem_iva + COALESCE(valor_iva, 0), 0)"


def vencimento(data: str, prazo_dias) -> str:
    return (date.fromisoformat(str(data)[:10]) + timedelta(days=int(prazo_dias or 0))).isoformat()


def _cobranca(item: dict, hoje: date) -> dict:
    """Acrescenta vencida / dias_atraso a uma fatura emitida."""
    venc = item.get("data_vencimento") or vencimento(item["data"], item.get("prazo_dias") or db.PRAZO_PAGAMENTO_PADRAO)
    atraso = (hoje - date.fromisoformat(venc[:10])).days
    paga = item.get("estado_pagamento", "Pendente") == "Paga"
    vencida = not paga and atraso > 0
    return {**item, "data_vencimento": venc, "vencida": vencida, "dias_atraso": atraso if vencida else 0,
            "estado_recebimento": "Recebida" if paga else ("Vencida" if vencida else "Pendente")}


def _pagamento(item: dict, hoje: date) -> dict:
    """v6.12: estado de pagamento de uma despesa a fornecedor — Pago / Pendente / Vencido (+ dias em atraso)."""
    estado = item.get("estado_pagamento") or "Pago"
    venc = item.get("data_vencimento") or str(item.get("data") or "")[:10]
    atraso = (hoje - date.fromisoformat(venc[:10])).days if estado != "Pago" and venc else 0
    vencido = estado != "Pago" and atraso > 0
    item["estado_pagamento_atual"] = "Vencido" if vencido else estado
    item["dias_atraso"] = atraso if vencido else 0
    return item


def periodo(ano: int, mes: int | None) -> tuple[str, str]:
    if not 2000 <= int(ano) <= 2100:
        raise ValueError("Ano inválido (entre 2000 e 2100)")
    if mes:
        if not 1 <= int(mes) <= 12:
            raise ValueError("Mês inválido")
        ini = date(int(ano), int(mes), 1)
        fim = date(int(ano), int(mes), monthrange(int(ano), int(mes))[1])
    else:
        ini, fim = date(int(ano), 1, 1), date(int(ano), 12, 31)
    return ini.isoformat(), fim.isoformat()


def listar(
    con: sqlite3.Connection,
    tabela: str,
    matricula: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    q: str | None = None,
    estado: str | None = None,
    hoje: date | None = None,
) -> list[dict]:
    cfg = TABELAS[tabela]
    hoje = hoje or date.today()
    where, args = [], []
    if matricula:
        where.append("matricula = ?")
        args.append(db.normalizar_matricula(matricula))
    if data_inicio:
        where.append("data >= ?")
        args.append(data_inicio)
    if data_fim:
        where.append("data <= ?")
        args.append(data_fim)
    if estado and "estado_efatura" in cfg["campos"]:
        where.append("estado_efatura = ?")
        args.append(estado)
    if estado and tabela == "faturacao":
        if estado not in FILTROS_COBRANCA:
            raise ValueError("Filtro inválido (Recebidas, A Vencer, Vencidas ou Pendentes)")
        if estado in ("Pagas", "Recebidas"):
            where.append("estado_pagamento = 'Paga'")
        else:
            where.append("estado_pagamento != 'Paga'")
            if estado == "Vencidas":
                where.append(f"{SQL_VENCIMENTO} < ?")
                args.append(hoje.isoformat())
            elif estado == "A Vencer":
                where.append(f"{SQL_VENCIMENTO} >= ?")
                args.append(hoje.isoformat())
    if q:
        campos = ["matricula", *cfg["texto"]]
        where.append("(" + " OR ".join(f"COALESCE({c},'') LIKE ?" for c in campos) + ")")
        args.extend([f"%{q.strip()}%"] * len(campos))
    sql = f"SELECT * FROM {tabela}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY data DESC, id DESC"
    itens = [dict(r) for r in con.execute(sql, args)]
    if tabela == "faturacao":
        itens = [_cobranca(i, hoje) for i in itens]
    elif tabela in ("oficina", "outros_gastos"):
        itens = [_pagamento(i, hoje) for i in itens]
    elif tabela == "gasoleo":
        _auditoria_isp(con, itens)
    return itens


TIPO_PESADO = "Pesado de Mercadorias"


def motivos_isp(registo: dict, tipo_viatura: str | None) -> list[str]:
    """Auditoria ISP (gasóleo profissional): só para pesados de mercadorias. Devolve os dados em falta."""
    if tipo_viatura != TIPO_PESADO or registo.get("ambito_iva") == "ue_estrangeiro":  # v6.17: UE sem ISP PT
        return []
    motivos = []
    if not registo.get("km"):
        motivos.append("Km")
    if not (registo.get("comprovativo_path") or registo.get("documento_ref")):
        motivos.append("Fatura")
    return motivos


def _auditoria_isp(con: sqlite3.Connection, itens: list[dict]) -> None:
    tipos = {r["matricula"]: r["tipo_viatura"] for r in con.execute("SELECT matricula, tipo_viatura FROM viaturas")}
    for i in itens:
        m = motivos_isp(i, tipos.get(i["matricula"]))
        i["isp_em_falta"] = m
        i["isp_incompleto"] = bool(m)


def tesouraria(con: sqlite3.Connection, ini: str, fim: str, hoje: date | None = None,
               matricula: str | None = None) -> dict:
    """Recebido no período (pela data de recebimento) e o que está por receber hoje (todas as datas).
    Valores sem IVA, como o resto do Dashboard. `matricula` (v6.9) limita a uma viatura (filtro da Faturação)."""
    hoje_s = (hoje or date.today()).isoformat()
    filtro = " AND matricula = :m" if matricula else ""
    rec = con.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(valor_sem_iva), 0) AS s, COALESCE(SUM(valor_final), 0) AS f "
        "FROM faturacao WHERE estado_pagamento = 'Paga' "
        "AND substr(COALESCE(data_recebimento, data), 1, 10) BETWEEN :ini AND :fim" + filtro,
        {"ini": ini, "fim": fim, "m": matricula}).fetchone()
    pend = con.execute(
        f"SELECT {SQL_VENCIMENTO} < :h AS vencida, COUNT(*) AS n, COALESCE(SUM(valor_sem_iva), 0) AS s, "
        "COALESCE(SUM(valor_final), 0) AS f FROM faturacao WHERE estado_pagamento != 'Paga'" + filtro + " GROUP BY 1",
        {"h": hoje_s, "m": matricula}).fetchall()
    grupos = {bool(r["vencida"]): r for r in pend}

    def g(chave, campo):
        r = grupos.get(chave)
        return (r[campo] or 0) if r else 0

    return {
        "recebido": arred(rec["s"]), "recebido_final": arred(rec["f"]), "n_recebidas": rec["n"],
        "por_receber": arred(g(False, "s")), "por_receber_final": arred(g(False, "f")), "n_por_receber": g(False, "n"),
        "vencidas": arred(g(True, "s")), "vencidas_final": arred(g(True, "f")), "n_vencidas": g(True, "n"),
        "alerta": g(True, "n") > 0,
    }


def fluxo_caixa(con: sqlite3.Connection, ini: str, fim: str, hoje: date | None = None,
                resultado_economico: float | None = None) -> dict:
    """v6.12: Tesouraria real (fluxo de caixa, valores C/IVA — é dinheiro que entra e sai).

    - Recebido / Pago: movimentos dentro do período pela data do recebimento/pagamento (o gasóleo conta como pago na
      data do abastecimento; despesas antigas sem estado contam como pagas na data do documento).
    - Por receber / Por pagar: o que está em aberto hoje (todas as datas), separado em A Vencer e Vencido.
    - `resultado_economico` (S/IVA, do Dashboard) fica lado a lado para comparar lucro com dinheiro real."""
    hoje_s = (hoje or date.today()).isoformat()
    p = {"ini": ini, "fim": fim, "h": hoje_s}
    recebido = con.execute(
        f"SELECT COUNT(*) AS n, COALESCE(SUM({SQL_TOTAL_CIVA}), 0) AS v FROM faturacao WHERE estado_pagamento = 'Paga' "
        "AND substr(COALESCE(data_recebimento, data), 1, 10) BETWEEN :ini AND :fim", p).fetchone()
    receber = {bool(r["vencido"]): r for r in con.execute(
        f"SELECT {SQL_VENCIMENTO} < :h AS vencido, COUNT(*) AS n, COALESCE(SUM({SQL_TOTAL_CIVA}), 0) AS v "
        "FROM faturacao WHERE estado_pagamento != 'Paga' GROUP BY 1", p)}
    pago = con.execute(
        f"SELECT COUNT(*) AS n, COALESCE(SUM({SQL_TOTAL_CIVA}), 0) AS v FROM gasoleo "
        "WHERE substr(data, 1, 10) BETWEEN :ini AND :fim", p).fetchone()
    pago_n, pago_v = pago["n"], pago["v"]
    pagar: dict[bool, list[float]] = {False: [0, 0.0], True: [0, 0.0]}
    for t in ("oficina", "outros_gastos"):
        r = con.execute(
            f"SELECT COUNT(*) AS n, COALESCE(SUM({SQL_TOTAL_CIVA}), 0) AS v FROM {t} "
            "WHERE COALESCE(estado_pagamento, 'Pago') = 'Pago' "
            "AND substr(COALESCE(data_pagamento, data), 1, 10) BETWEEN :ini AND :fim", p).fetchone()
        pago_n, pago_v = pago_n + r["n"], pago_v + r["v"]
        for r in con.execute(
                f"SELECT {SQL_VENCIMENTO_DESPESA} < :h AS vencido, COUNT(*) AS n, "
                f"COALESCE(SUM({SQL_TOTAL_CIVA}), 0) AS v FROM {t} "
                "WHERE COALESCE(estado_pagamento, 'Pago') != 'Pago' GROUP BY 1", p):
            pagar[bool(r["vencido"])][0] += r["n"]
            pagar[bool(r["vencido"])][1] += r["v"]

    def g(d, chave, campo):
        r = d.get(chave)
        return (r[campo] or 0) if r else 0

    rec_av, rec_venc = arred(g(receber, False, "v")), arred(g(receber, True, "v"))
    pag_av, pag_venc = arred(pagar[False][1]), arred(pagar[True][1])
    return {
        "resultado_economico": arred(resultado_economico) if resultado_economico is not None else None,
        "recebido": arred(recebido["v"]), "n_recebido": recebido["n"],
        "por_receber_a_vencer": rec_av, "n_por_receber_a_vencer": g(receber, False, "n"),
        "por_receber_vencido": rec_venc, "n_por_receber_vencido": g(receber, True, "n"),
        "por_receber": arred(rec_av + rec_venc),
        "pago": arred(pago_v), "n_pago": pago_n,
        "por_pagar_a_vencer": pag_av, "n_por_pagar_a_vencer": pagar[False][0],
        "por_pagar_vencido": pag_venc, "n_por_pagar_vencido": pagar[True][0],
        "por_pagar": arred(pag_av + pag_venc),
        "saldo_periodo": arred(recebido["v"] - pago_v),
        "saldo_previsto": arred(recebido["v"] - pago_v + rec_av + rec_venc - pag_av - pag_venc),
    }


def _somas(con: sqlite3.Connection, tabela: str, ini: str, fim: str) -> dict[str, float]:
    rows = con.execute(
        f"SELECT matricula, SUM(valor_sem_iva) AS total FROM {tabela} "
        "WHERE substr(data, 1, 10) BETWEEN ? AND ? GROUP BY matricula",
        (ini, fim),
    )
    return {r["matricula"]: r["total"] or 0.0 for r in rows}


def _abastecimentos_por_viatura(con: sqlite3.Connection, ini: str, fim: str) -> dict[str, list[dict]]:
    """Abastecimentos do período agrupados por matrícula, numa só consulta (sem uma consulta por viatura)."""
    por_mat: dict[str, list[dict]] = {}
    for r in con.execute(
        "SELECT matricula, id, km, quantidade, data, produto FROM gasoleo "
        "WHERE substr(data, 1, 10) BETWEEN ? AND ?",
        (ini, fim),
    ):
        por_mat.setdefault(r["matricula"], []).append(dict(r))
    return por_mat


DIAS_AVISO_VALIDADE = 30


def estado_validade(valor, hoje: date | None = None, dias_aviso: int = DIAS_AVISO_VALIDADE) -> dict | None:
    """v6.12: estado de um documento da viatura. «Em dia» (verde), «Expira em X dias» (âmbar, ≤ 30 dias) ou
    «Caducado há X dias» (vermelho). None se não houver data (ou se a data for inválida)."""
    if not valor:
        return None
    try:
        validade = date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None
    dias = (validade - (hoje or date.today())).days
    if dias < 0:
        return {"estado": "caducado", "dias": dias, "texto": f"Caducado há {-dias} dia(s)"}
    if dias <= dias_aviso:
        texto = "Expira hoje" if dias == 0 else f"Expira em {dias} dia(s)"
        return {"estado": "a_expirar", "dias": dias, "texto": texto}
    return {"estado": "em_dia", "dias": dias, "texto": "Em dia"}


def alertas_prazos(con: sqlite3.Connection, hoje: date | None = None, dias: int = 30) -> list[dict]:
    """Prazos legais (seguro, IPO, IUC, tacógrafo, licença) expirados ou a vencer nos próximos `dias`."""
    hoje = hoje or date.today()
    alertas = []
    rows = con.execute(
        "SELECT * FROM viaturas WHERE ativa = 1 AND matricula != ? ORDER BY matricula",
        (db.MATRICULA_GERAL,),
    )
    for v in rows:
        for campo, nome in db.PRAZOS_VIATURA.items():
            valor = v[campo]
            if not valor:
                continue
            try:
                validade = date.fromisoformat(str(valor)[:10])
            except ValueError:
                continue
            faltam = (validade - hoje).days
            if faltam <= dias:
                alertas.append({
                    "matricula": v["matricula"],
                    "campo": campo,
                    "tipo": nome,
                    "validade": validade.isoformat(),
                    "dias": faltam,
                    "estado": "expirado" if faltam < 0 else "a_vencer",
                    "texto": estado_validade(validade, hoje, dias)["texto"],
                })
    alertas.sort(key=lambda a: (a["dias"], a["matricula"]))
    return alertas


def alertas_contratos(con: sqlite3.Connection, hoje: date | None = None,
                      dias_antes: int = 30, dias_depois: int = 15) -> list[dict]:
    """Custos fixos ativos com `data_fim` a terminar nos próximos `dias_antes` dias ou terminados há
    no máximo `dias_depois` dias (contratos, rendas, leasings, seguros a renovar)."""
    hoje = hoje or date.today()
    alertas = []
    rows = con.execute(
        "SELECT id, matricula, categoria, descricao, data_fim FROM custos_fixos "
        "WHERE ativo = 1 AND data_fim IS NOT NULL AND data_fim != '' ORDER BY data_fim, id")
    for r in rows:
        try:
            fim = date.fromisoformat(str(r["data_fim"])[:10])
        except ValueError:
            continue
        faltam = (fim - hoje).days
        if -dias_depois <= faltam <= dias_antes:
            alertas.append({
                "id": r["id"], "matricula": r["matricula"], "categoria": r["categoria"],
                "descricao": r["descricao"], "data_fim": fim.isoformat(), "dias": faltam,
                "estado": "terminado" if faltam < 0 else "a_terminar",
            })
    return alertas


def evolucao_mensal(con: sqlite3.Connection, ano: int) -> dict:
    """Os 12 meses de `ano` (S/IVA): faturação, total de despesas (gasóleo + oficina + outros) e resultado."""
    ano = int(ano)
    ini, fim = periodo(ano, None)

    def por_mes(tabela: str) -> dict[int, float]:
        rows = con.execute(
            f"SELECT CAST(substr(data, 6, 2) AS INTEGER) AS m, COALESCE(SUM(valor_sem_iva), 0) AS s "
            f"FROM {tabela} WHERE substr(data, 1, 10) BETWEEN ? AND ? GROUP BY 1", (ini, fim))
        return {r["m"]: r["s"] or 0.0 for r in rows}

    fat = por_mes("faturacao")
    desp = {m: 0.0 for m in range(1, 13)}
    for tabela in ("gasoleo", "oficina", "outros_gastos"):
        for m, v in por_mes(tabela).items():
            if m in desp:
                desp[m] += v
    meses = []
    for m in range(1, 13):
        f, d = arred(fat.get(m, 0.0)), arred(desp[m])
        meses.append({"mes": m, "faturacao": f, "despesas": d, "resultado": arred(f - d)})
    return {
        "ano": ano, "meses": meses,
        "total_faturacao": arred(sum(x["faturacao"] for x in meses)),
        "total_despesas": arred(sum(x["despesas"] for x in meses)),
        "total_resultado": arred(sum(x["resultado"] for x in meses)),
    }


def dashboard(con: sqlite3.Connection, ano: int, mes: int | None) -> dict:
    ini, fim = periodo(ano, mes)
    fat = _somas(con, "faturacao", ini, fim)
    gas = _somas(con, "gasoleo", ini, fim)
    ofi = _somas(con, "oficina", ini, fim)
    out = _somas(con, "outros_gastos", ini, fim)

    viaturas = con.execute(
        "SELECT matricula, descricao, ativa FROM viaturas "
        "ORDER BY matricula = ?, matricula",
        (db.MATRICULA_GERAL,),
    ).fetchall()
    abastecimentos = _abastecimentos_por_viatura(con, ini, fim)
    linhas = []
    for v in viaturas:
        m = v["matricula"]
        tem_mov = any(m in d for d in (fat, gas, ofi, out))
        if not tem_mov and (not v["ativa"] or m == db.MATRICULA_GERAL):
            continue
        linha = resumo_matricula(fat.get(m, 0), gas.get(m, 0), ofi.get(m, 0), out.get(m, 0))
        abast = [] if m == db.MATRICULA_GERAL else abastecimentos.get(m, [])
        linha["consumo_medio"] = consumo_medio(abast) if abast else None
        linha["km_percorridos"] = km_percorridos(abast) if abast else None
        linha["custo_km"] = custo_por_km(linha["total_gastos"], linha["km_percorridos"])
        linha.update(matricula=m, descricao=v["descricao"], ativa=bool(v["ativa"]))
        linhas.append(linha)

    tot = resumo_matricula(sum(fat.values()), sum(gas.values()), sum(ofi.values()), sum(out.values()))
    com_km = [ln for ln in linhas if ln["km_percorridos"]]
    km_total = sum(ln["km_percorridos"] for ln in com_km)
    gastos_com_km = arred(sum(ln["total_gastos"] for ln in com_km))
    from . import manutencao  # import local: manutencao depende de database apenas
    return {
        "ano": int(ano),
        "mes": int(mes) if mes else None,
        "data_inicio": ini,
        "data_fim": fim,
        "kpis": {
            "faturacao_total": tot["faturacao"],
            "gastos_total": tot["total_gastos"],
            "resultado": tot["resultado"],
            "margem": tot["margem"],
            "gasoleo": tot["gasoleo"],
            "oficina": tot["oficina"],
            "outros": tot["outros"],
            "km_total": km_total or None,
            "custo_km": custo_por_km(gastos_com_km, km_total),
            # inclui custos de estrutura (GERAL, salários, seguros...) repartidos pelos km da frota
            "custo_km_global": custo_por_km(tot["total_gastos"], km_total),
        },
        "linhas": linhas,
        "alertas": alertas_prazos(con),
        "tesouraria": tesouraria(con, ini, fim),
        "fluxo_caixa": fluxo_caixa(con, ini, fim, resultado_economico=tot["resultado"]),
        "alertas_manutencao": manutencao.alertas(con),
        "alertas_contratos": alertas_contratos(con),
        "evolucao": evolucao_mensal(con, ano),
        "rentabilidade": rentabilidade(con, ini, fim),
    }


RENTABILIDADE_LIMITE = 20


def rentabilidade(con: sqlite3.Connection, ini: str, fim: str, limite: int = RENTABILIDADE_LIMITE) -> dict:
    """v6.16: faturação S/IVA do período agregada em SQL por cliente e por rota (`faturacao.rota`): nº de faturas,
    total, ticket médio e % do volume. Nomes comparados sem maiúsculas/espaços nas pontas; vazios num grupo próprio."""
    total, faturas = con.execute(
        "SELECT COALESCE(SUM(valor_sem_iva), 0), COUNT(*) FROM faturacao WHERE substr(data, 1, 10) BETWEEN ? AND ?",
        (ini, fim)).fetchone()

    def agrupar(coluna: str, vazio: str) -> list[dict]:
        chave = f"COALESCE(NULLIF(TRIM({coluna}), ''), ?)"
        rows = con.execute(
            f"SELECT MIN({chave}) AS nome, COUNT(*) AS faturas, SUM(valor_sem_iva) AS faturado FROM faturacao "
            f"WHERE substr(data, 1, 10) BETWEEN ? AND ? GROUP BY {chave} COLLATE NOCASE "
            "ORDER BY faturado DESC, nome LIMIT ?", (vazio, ini, fim, vazio, limite)).fetchall()
        return [{"nome": r["nome"], "faturas": r["faturas"], "faturado": arred(r["faturado"] or 0),
                 "ticket_medio": arred((r["faturado"] or 0) / r["faturas"]) if r["faturas"] else 0,
                 "percentagem": round((r["faturado"] or 0) / total * 100, 1) if total else 0}
                for r in rows]

    return {"total_sem_iva": arred(total), "faturas": faturas,
            "ticket_medio": arred(total / faturas) if faturas else 0,
            "clientes": agrupar("cliente", "(sem cliente)"), "rotas": agrupar("rota", "(sem rota)")}


def anos_disponiveis(con: sqlite3.Connection) -> list[int]:
    anos = {date.today().year}
    for t in TABELAS:
        for r in con.execute(f"SELECT DISTINCT substr(data, 1, 4) AS a FROM {t}"):
            if r["a"] and r["a"].isdigit():
                anos.add(int(r["a"]))
    return sorted(anos, reverse=True)


def faturas_pendentes(con: sqlite3.Connection, matricula: str | None = None) -> dict:
    marcas = ",".join("?" for _ in ESTADOS_PENDENTES)
    filtro = " AND matricula = ?" if matricula else ""
    extra = [db.normalizar_matricula(matricula)] if matricula else []
    itens = []
    for tabela, fornecedor in (("oficina", "fornecedor"), ("outros_gastos", "categoria")):
        rows = con.execute(
            f"SELECT id, matricula, data, {fornecedor} AS entidade, descricao, valor_sem_iva, "
            f"valor_final, estado_efatura, comprovativo_path FROM {tabela} "
            f"WHERE estado_efatura IN ({marcas}){filtro} ORDER BY data",
            (*ESTADOS_PENDENTES, *extra),
        )
        for r in rows:
            d = dict(r)
            d["tabela"] = tabela
            itens.append(d)
    itens.sort(key=lambda d: (d["data"], d["matricula"]))
    return {
        "itens": itens,
        "total": len(itens),
        "valor_sem_iva": arred(sum(i["valor_sem_iva"] or 0 for i in itens)),
    }


def ultimos_lancamentos(con: sqlite3.Connection, limite: int = 30, so_motorista: bool = True,
                        registado_por: str | None = None) -> list[dict]:
    """Últimas despesas lançadas (para o ecrã do motorista). Nunca inclui faturação.

    `registado_por`: só os lançamentos desse utilizador (cada motorista vê apenas os seus)."""
    resumo = {
        "gasoleo": ("produto || COALESCE(' · ' || quantidade || ' L', '')", "confirmado_por"),
        "oficina": ("COALESCE(fornecedor, '') || COALESCE(' · ' || descricao, '')", "confirmado_por"),
        "outros_gastos": ("categoria || COALESCE(' · ' || descricao, '')", "confirmado_por"),
    }
    cond, params = [], []
    if so_motorista:
        cond.append("criado_por = 'motorista'")
    if registado_por is not None:
        cond.append("registado_por = ?")
        params.append(registado_por)
    filtro = " WHERE " + " AND ".join(cond) if cond else ""
    itens = []
    for tabela, (expr, confirmado) in resumo.items():
        rows = con.execute(
            f"SELECT id, matricula, data, {expr} AS resumo, valor_sem_iva, valor_final, "
            f"comprovativo_path IS NOT NULL AS tem_comprovativo, criado_em, registado_por, "
            f"{confirmado} AS confirmado_por FROM {tabela}{filtro} "
            "ORDER BY COALESCE(criado_em, data) DESC, id DESC LIMIT ?",
            (*params, limite),
        )
        itens += [{**dict(r), "tabela": tabela, "tem_comprovativo": bool(r["tem_comprovativo"])} for r in rows]
    itens.sort(key=lambda i: (i["criado_em"] or i["data"], i["id"]), reverse=True)
    return itens[:limite]
