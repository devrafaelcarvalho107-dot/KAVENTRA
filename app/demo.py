"""Dados de exemplo (marcados com demo=1) para experimentar a aplicação."""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, timedelta
from random import Random

from . import database as db
from .calculos import arred, completar_valores
from .relatorios import TABELAS

VIATURAS_DEMO = [
    ("00-DM-01", "Volvo FH 500 (exemplo)", 182_000, 31.5),
    ("00-DM-02", "Scania R450 (exemplo)", 245_000, 29.8),
    ("00-DM-03", "Mercedes Actros (exemplo)", 98_000, 32.4),
]
CLIENTES = ["Logística Norte, Lda", "Frio Ibérico, SA", "Cargas do Centro, Lda", "Porto Expresso, Unip."]
OFICINAS = [
    ("Auto Pesados Silva", "Revisão periódica"),
    ("Pneus Rodovia", "Substituição de pneus"),
    ("Mecânica Avenida", "Travões e pastilhas"),
    ("Truck Service", "Diagnóstico eletrónico"),
]


def contar(con: sqlite3.Connection) -> int:
    return sum(con.execute(f"SELECT COUNT(*) FROM {t} WHERE demo = 1").fetchone()[0] for t in TABELAS)


def _inserir(con: sqlite3.Connection, tabela: str, dados: dict) -> None:
    reg = completar_valores(dados)
    campos = [c for c in TABELAS[tabela]["campos"] if c in reg]
    con.execute(
        f"INSERT INTO {tabela} ({', '.join(campos)}, demo) VALUES ({', '.join('?' for _ in campos)}, 1)",
        [reg[c] for c in campos],
    )


def carregar(con: sqlite3.Connection) -> dict:
    limpar(con)
    rnd = Random(2026)
    hoje = date.today()
    ano = hoje.year
    for m, desc, _, _ in VIATURAS_DEMO:
        con.execute(
            "INSERT OR IGNORE INTO viaturas (matricula, descricao, ativa, demo) VALUES (?, ?, 1, 1)", (m, desc)
        )

    n_fatura = 1
    for mes in range(1, hoje.month + 1):
        ultimo = hoje.day if mes == hoje.month else monthrange(ano, mes)[1]

        def dia() -> str:
            return date(ano, mes, rnd.randint(1, ultimo)).isoformat()

        for idx, (m, _, km_ini, consumo) in enumerate(VIATURAS_DEMO):
            # gasóleo: ~4 abastecimentos espaçados ao longo do mês
            km = km_ini + (mes - 1) * 9_000
            dias = sorted(rnd.sample(range(1, ultimo + 1), min(4, ultimo)))
            for d in dias:
                percorridos = rnd.randint(1_600, 2_600)
                km += percorridos
                litros = arred(percorridos * consumo / 100 * rnd.uniform(0.92, 1.08), 2)
                preco_base = arred(rnd.uniform(1.30, 1.45), 4)  # €/L S/IVA
                preco_acordado = arred(preco_base - 0.10, 4)
                _inserir(con, "gasoleo", {
                    "matricula": m, "data": date(ano, mes, d).isoformat(), "produto": "Gasóleo",
                    "km": km, "quantidade": litros, "valor_sem_iva": arred(litros * preco_acordado),
                    "taxa_iva": 23, "preco_base": preco_base, "preco_acordado": preco_acordado,
                })
            litros_ad = arred(rnd.uniform(30, 60), 2)
            _inserir(con, "gasoleo", {
                "matricula": m, "data": dia(), "produto": "AdBlue", "km": None,
                "quantidade": litros_ad, "valor_sem_iva": arred(litros_ad * 0.65), "taxa_iva": 23,
            })

            # faturação: 3 a 5 faturas
            for _ in range(rnd.randint(3, 5)):
                emissao = dia()
                venc = date.fromisoformat(emissao) + timedelta(days=db.PRAZO_PAGAMENTO_PADRAO)
                # 3 em cada 4 faturas já vencidas foram pagas (no dia do vencimento); as outras ficam em atraso
                paga = venc < hoje and n_fatura % 4 != 0
                _inserir(con, "faturacao", {
                    "matricula": m, "data": emissao, "cliente": rnd.choice(CLIENTES),
                    "descricao": "Serviço de transporte", "num_fatura": f"FT {ano}/{n_fatura:04d}",
                    "valor_sem_iva": arred(rnd.uniform(1_100, 2_300)), "taxa_iva": 23,
                    "prazo_dias": db.PRAZO_PAGAMENTO_PADRAO, "data_vencimento": venc.isoformat(),
                    "estado_pagamento": "Paga" if paga else "Pendente",
                    "data_recebimento": venc.isoformat() if paga else None,
                })
                n_fatura += 1

            # oficina em cerca de metade dos meses
            if rnd.random() < 0.5:
                fornecedor, descricao = rnd.choice(OFICINAS)
                _inserir(con, "oficina", {
                    "matricula": m, "data": dia(), "fornecedor": fornecedor, "descricao": descricao,
                    "valor_sem_iva": arred(rnd.uniform(180, 1_400)), "taxa_iva": 23,
                    "estado_efatura": rnd.choices(db.ESTADOS_OFICINA, weights=[8, 2, 1])[0],
                })

            # portagens todos os meses
            _inserir(con, "outros_gastos", {
                "matricula": m, "data": date(ano, mes, ultimo).isoformat(), "categoria": "Portagens / Via Verde",
                "descricao": "Via Verde (extrato mensal)", "valor_sem_iva": arred(rnd.uniform(220, 480)),
                "taxa_iva": 23, "estado_efatura": "Confirmada e-Fatura",
            })
            if mes == 1:
                _inserir(con, "outros_gastos", {
                    "matricula": m, "data": date(ano, 1, 10).isoformat(), "categoria": "Seguro",
                    "descricao": "Seguro anual", "valor_sem_iva": arred(rnd.uniform(2_400, 3_200)),
                    "taxa_iva": 0, "estado_efatura": "Isento IVA",
                })
            if mes == min(3 + idx * 2, hoje.month):
                _inserir(con, "outros_gastos", {
                    "matricula": m, "data": dia(), "categoria": "IUC / Inspeção",
                    "descricao": "IUC anual", "valor_sem_iva": arred(rnd.uniform(300, 650)),
                    "taxa_iva": 0, "estado_efatura": "Isento IVA",
                })

        _inserir(con, "outros_gastos", {
            "matricula": db.MATRICULA_GERAL, "data": date(ano, mes, min(5, ultimo)).isoformat(),
            "categoria": "Outros", "descricao": "Contabilidade (avença mensal)",
            "valor_sem_iva": 250.0, "taxa_iva": 23,
            "estado_efatura": "Pedir 2ª Via" if mes == hoje.month - 1 else "Confirmada e-Fatura",
        })

    return {"registos": contar(con), "viaturas": [v[0] for v in VIATURAS_DEMO]}


def limpar(con: sqlite3.Connection) -> dict:
    apagados = 0
    for t in TABELAS:
        apagados += con.execute(f"DELETE FROM {t} WHERE demo = 1").rowcount
    # só remove viaturas de exemplo que não ficaram com registos reais
    livres = " AND ".join(f"NOT EXISTS (SELECT 1 FROM {t} x WHERE x.matricula = viaturas.matricula)" for t in TABELAS)
    con.execute(f"DELETE FROM viaturas WHERE demo = 1 AND {livres}")
    return {"apagados": apagados}
