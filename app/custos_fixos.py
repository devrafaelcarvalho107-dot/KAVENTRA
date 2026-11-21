"""Custos fixos mensais (salários, TSU, leasing, seguros, instalações...).

Cada custo fixo ativo é lançado ("materializado") em Outros Gastos uma vez por mês, com
custo_fixo_id + periodo_ref (AAAA-MM). Um índice UNIQUE impede duplicados, por isso gerar o
mesmo mês várias vezes é seguro. Depois de lançado, o valor desse mês pode ser editado à parte.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime

from . import database as db
from .calculos import arred, completar_valores, parse_numero

# Por categoria: IVA por omissão, matrícula sugerida ("GERAL" ou "viatura") e exemplo da descrição.
# Salários, TSU, prestações de crédito e seguros não têm IVA; leasing/ALD, rendas e serviços têm 23 %.
REGRAS: dict[str, dict] = {
    "Salários / Ordenados": {"taxa_iva": 0, "matricula": "GERAL",
                             "exemplo": "ex: Salário Motorista João + Subsídio Alimentação"},
    "Segurança Social (TSU)": {"taxa_iva": 0, "matricula": "GERAL",
                               "exemplo": "ex: TSU Empresa - Motoristas e Gerência"},
    "Leasing / ALD Viatura": {"taxa_iva": 23, "matricula": "viatura",
                              "exemplo": "ex: Prestação Leasing / ALD Camião (Locadora)"},
    "Crédito / Financiamento Viatura": {"taxa_iva": 0, "matricula": "viatura",
                                        "exemplo": "ex: Prestação Crédito Bancário Camião"},
    "Seguro Frota": {"taxa_iva": 0, "matricula": "viatura",
                     "exemplo": "ex: Seguro Responsabilidade Civil / Frota (Apólice)"},
    "Instalações / Escritório": {"taxa_iva": 23, "matricula": "GERAL",
                                 "exemplo": "ex: Avença Contabilidade / Renda Escritório"},
    "Outros Fixos": {"taxa_iva": 23, "matricula": None, "exemplo": "ex: Comunicações / Software de Gestão"},
    # antiga (só aparece em registos de versões anteriores)
    "Leasing / Crédito Viatura": {"taxa_iva": 23, "matricula": "viatura",
                                  "exemplo": "Categoria antiga: escolha Leasing / ALD ou Crédito / Financiamento"},
}


def taxa_padrao(categoria: str) -> float:
    return float(REGRAS.get(categoria, {}).get("taxa_iva", 0))


CAMPOS = ("matricula", "categoria", "descricao", "valor_sem_iva", "taxa_iva", "valor_iva", "valor_final",
          "dia_vencimento", "ativo", "inicio")


def _periodo_ref(ano: int, mes: int) -> str:
    return f"{int(ano):04d}-{int(mes):02d}"


def _valida_periodo(valor, padrao: str) -> str:
    s = str(valor or "").strip()[:7]
    if not s:
        return padrao
    try:
        a, m = s.split("-")
        if not (2000 <= int(a) <= 2100 and 1 <= int(m) <= 12):
            raise ValueError
    except ValueError:
        raise ValueError("Início inválido (use AAAA-MM)") from None
    return _periodo_ref(int(a), int(m))


def obter(con: sqlite3.Connection, id_: int) -> dict:
    row = con.execute("SELECT * FROM custos_fixos WHERE id = ?", (id_,)).fetchone()
    if not row:
        raise LookupError("Custo fixo não encontrado")
    return dict(row)


def listar(con: sqlite3.Connection) -> dict:
    itens = [dict(r) for r in con.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM outros_gastos o WHERE o.custo_fixo_id = c.id) AS meses_lancados "
        "FROM custos_fixos c ORDER BY c.ativo DESC, c.categoria, c.matricula, c.id")]
    ativos = [i for i in itens if i["ativo"]]
    return {
        "itens": itens,
        "total_mensal_sem_iva": arred(sum(i["valor_sem_iva"] for i in ativos)),
        "total_mensal_final": arred(sum(i["valor_final"] or 0 for i in ativos)),
    }


def preparar(con: sqlite3.Connection, dados: dict, atual: dict | None = None) -> dict:
    base = dict(atual or {})
    entrada = {k: v for k, v in dados.items() if k in CAMPOS}
    if atual is not None and "valor_final" in entrada and "valor_sem_iva" not in entrada:
        base["valor_sem_iva"] = None
    base.update(entrada)

    m = db.normalizar_matricula(base.get("matricula")) or db.MATRICULA_GERAL
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe")
    categoria = base.get("categoria")
    antiga_mantida = (atual is not None and categoria == atual.get("categoria")
                      and categoria in db.CATEGORIAS_FIXOS_ANTIGAS)
    if categoria not in db.CATEGORIAS_FIXOS and not antiga_mantida:
        raise ValueError("Categoria de custo fixo inválida")
    # IVA: o indicado; num custo novo sem IVA indicado, o regime habitual da categoria
    taxa = parse_numero(base.get("taxa_iva"))
    if taxa is None and atual is None:
        taxa = taxa_padrao(categoria)
    if taxa is not None and not 0 <= taxa <= 100:
        raise ValueError("Taxa de IVA inválida")
    valores = completar_valores({
        "valor_sem_iva": base.get("valor_sem_iva"),
        "valor_final": base.get("valor_final"),
        "taxa_iva": 0.0 if taxa is None else taxa,
    })
    if valores["valor_sem_iva"] < 0:
        raise ValueError("O valor não pode ser negativo")
    dia = parse_numero(base.get("dia_vencimento"))
    dia = 1 if dia is None else int(dia)
    if not 1 <= dia <= 28:
        raise ValueError("O dia de vencimento tem de estar entre 1 e 28")
    ativo = base.get("ativo")
    ativo = 1 if ativo is None or ativo in (True, 1, "1", "true", "sim") else 0
    hoje = date.today()
    descricao = (str(base.get("descricao") or "").strip()) or None
    return {
        "matricula": m, "categoria": categoria, "descricao": descricao,
        "valor_sem_iva": valores["valor_sem_iva"], "taxa_iva": valores["taxa_iva"],
        "valor_iva": valores["valor_iva"], "valor_final": valores["valor_final"],
        "dia_vencimento": dia, "ativo": ativo,
        "inicio": _valida_periodo(base.get("inicio"), _periodo_ref(hoje.year, hoje.month)),
    }


def criar(con: sqlite3.Connection, dados: dict) -> dict:
    reg = preparar(con, dados)
    reg["criado_em"] = datetime.now().isoformat(timespec="seconds")
    cur = con.execute(f"INSERT INTO custos_fixos ({', '.join(reg)}) VALUES ({', '.join('?' for _ in reg)})",
                      list(reg.values()))
    return obter(con, cur.lastrowid)


def editar(con: sqlite3.Connection, id_: int, dados: dict) -> dict:
    """Altera o modelo; os meses já lançados mantêm o valor (edite-os em Outros Gastos)."""
    reg = preparar(con, dados, obter(con, id_))
    con.execute(f"UPDATE custos_fixos SET {', '.join(f'{c} = ?' for c in reg)} WHERE id = ?", (*reg.values(), id_))
    return obter(con, id_)


def apagar(con: sqlite3.Connection, id_: int) -> dict:
    """Apaga o modelo. Os lançamentos já feitos ficam em Outros Gastos (são histórico contabilístico)."""
    atual = obter(con, id_)
    con.execute("UPDATE outros_gastos SET custo_fixo_id = NULL WHERE custo_fixo_id = ?", (id_,))
    con.execute("DELETE FROM custos_fixos WHERE id = ?", (id_,))
    return atual


def gerar_mes(con: sqlite3.Connection, ano: int, mes: int) -> dict:
    """Lança em Outros Gastos os custos fixos ativos do mês ainda não lançados (idempotente)."""
    if not 1 <= int(mes) <= 12:
        raise ValueError("Mês inválido")
    ref = _periodo_ref(ano, mes)
    criados = existentes = 0
    agora = datetime.now().isoformat(timespec="seconds")
    custos = con.execute(
        "SELECT * FROM custos_fixos WHERE ativo = 1 AND COALESCE(inicio, '0000-00') <= ?", (ref,)).fetchall()
    for c in custos:
        if con.execute("SELECT 1 FROM outros_gastos WHERE custo_fixo_id = ? AND periodo_ref = ?",
                       (c["id"], ref)).fetchone():
            existentes += 1
            continue
        valores = {
            "matricula": c["matricula"],
            "data": f"{ref}-{int(c['dia_vencimento']):02d}",
            "categoria": c["categoria"],
            "descricao": f"{c['descricao'] or c['categoria']} · {int(mes):02d}/{int(ano)}",
            "valor_sem_iva": c["valor_sem_iva"],
            "taxa_iva": c["taxa_iva"],
            "valor_iva": c["valor_iva"],
            "valor_final": c["valor_final"],
            "estado_efatura": "Isento IVA" if not c["taxa_iva"] else "Confirmada e-Fatura",
            "custo_fixo_id": c["id"],
            "periodo_ref": ref,
            "criado_por": "admin",
            "criado_em": agora,
        }
        cur = con.execute(
            f"INSERT OR IGNORE INTO outros_gastos ({', '.join(valores)}) VALUES ({', '.join('?' for _ in valores)})",
            list(valores.values()),
        )
        if cur.rowcount:
            criados += 1
        else:  # outro pedido em simultâneo lançou-o primeiro
            existentes += 1
    return {"periodo": ref, "criados": criados, "existentes": existentes}


def gerar_periodo(con: sqlite3.Connection, ano: int, mes: int | None, hoje: date | None = None) -> dict:
    """Usado ao abrir o Dashboard: lança os meses do período até ao mês corrente (nunca meses futuros)."""
    hoje = hoje or date.today()
    meses = [int(mes)] if mes else list(range(1, 13))
    criados = 0
    for m in meses:
        if (int(ano), m) > (hoje.year, hoje.month):
            continue
        criados += gerar_mes(con, ano, m)["criados"]
    return {"criados": criados}
