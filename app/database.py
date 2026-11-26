"""Base de dados SQLite do KAVENTRA: esquema, ligação e backups."""
from __future__ import annotations

import logging
import os
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Pasta de dados (pode ser alterada por variável de ambiente, útil para testes)
DATA_DIR: Path = Path(os.environ.get("KAVENTRA_DATA_DIR", BASE_DIR / "dados"))

MATRICULA_GERAL = "GERAL"
BACKUPS_A_MANTER = 30

PRODUTOS = ("Gasóleo", "AdBlue")
ESTADOS_OFICINA = ("Confirmada e-Fatura", "Pedir 2ª Via", "Sem Fatura")
CATEGORIAS_FIXOS = (
    "Salários / Ordenados",
    "Segurança Social (TSU)",
    "Leasing / ALD Viatura",
    "Crédito / Financiamento Viatura",
    "Seguro Frota",
    "Instalações / Escritório",
    "Outros Fixos",
)
# Categorias que já não se escolhem, mas que os registos antigos podem ter (continuam válidas na BD)
CATEGORIAS_FIXOS_ANTIGAS = ("Leasing / Crédito Viatura",)
CATEGORIAS_FIXOS_BD = (*CATEGORIAS_FIXOS, *CATEGORIAS_FIXOS_ANTIGAS)
CATEGORIAS_OUTROS = (
    "Portagens / Via Verde",
    "Seguro",
    "IUC / Inspeção",
    "Lavagem / Consumíveis",
    "Escritório",       # v6.7: papelaria, software, eletricidade, contabilidade (importação de extratos)
    "Comunicações",     # v6.7: telecomunicações (MEO, NOS, Vodafone)
    "Impostos / Taxas",  # v6.7
    "Outros",
    *CATEGORIAS_FIXOS,  # os custos fixos mensais são lançados em Outros Gastos
)
CATEGORIAS_OUTROS_BD = (*CATEGORIAS_OUTROS, *CATEGORIAS_FIXOS_ANTIGAS)
CATEGORIA_PORTAGENS = "Portagens / Via Verde"
ESTADOS_PAGAMENTO = ("Pendente", "Paga")
# v6.12: pagamento das despesas a fornecedores (oficina / outros gastos). «Vencido» é derivado (Pendente + vencimento passado)
ESTADOS_PAGAMENTO_DESPESA = ("Pago", "Pendente")
PRAZO_PAGAMENTO_DESPESA = 30
PRAZO_PAGAMENTO_PADRAO = 30
ESTADOS_OUTROS = ("Confirmada e-Fatura", "Pedir 2ª Via", "Isento IVA")
log = logging.getLogger("kaventra")

TABELAS_REGISTOS = ("gasoleo", "oficina", "faturacao", "outros_gastos")
TABELAS_COM_MATRICULA = TABELAS_REGISTOS + ("iuc_registos", "custos_fixos", "manutencao_planos")
PRAZOS_VIATURA = {
    "validade_seguro": "Seguro",
    "validade_ipo": "Inspeção (IPO)",
    "validade_iuc": "IUC",
    "validade_tacografo": "Tacógrafo",
    "validade_licenca": "Licença / Alvará",  # v6.12: licença comunitária / alvará de transporte
}

# Tipo de viatura -> % do IVA do gasóleo que é dedutível (CIVA art. 21.º)
TIPOS_VIATURA = {
    "Pesado de Mercadorias": 100.0,
    "Ligeiro de Mercadorias": 100.0,
    "Ligeiro de Passageiros": 50.0,
    "Reboque / Semirreboque": 100.0,
}
TIPO_VIATURA_PADRAO = "Pesado de Mercadorias"
PRESTACOES_IUC = ("Única", "1ª Prestação", "2ª Prestação")
ESTADOS_IUC = ("Agendado", "Pago", "Em Atraso")
CATEGORIA_IUC = "IUC / Inspeção"

# Parâmetros fiscais editáveis (tabela configuracoes)
CONFIG_PADRAO = {
    "taxa_irc_pme": "15.0",     # IRC PME até 50 000 €
    "taxa_irc_normal": "19.0",  # IRC acima de 50 000 €
    "derrama": "0.0",           # Derrama municipal (máx. 1,5 %)
    "taxa_tributacao_autonoma": "10.0",  # Tributação autónoma: ligeiros de passageiros (taxa de gestão)
}
# v6.13: identificação oficial da empresa (tabela configuracoes; editável pelo admin em Definições)
EMPRESA_PADRAO = {
    "empresa_nome": "Rafael Transportes",
    "empresa_nif": "",
    "empresa_morada": "",
    "empresa_alvara": "",
}

# Colunas acrescentadas depois da 1.ª versão (bases de dados antigas são migradas no arranque)
COLUNAS_NOVAS = {
    "viaturas": {
        **{c: "DATE" for c in PRAZOS_VIATURA},
        "tipo_viatura": f"TEXT DEFAULT '{TIPO_VIATURA_PADRAO}'",
        "mes_matricula": "INTEGER",
        "valor_iuc_anual": "REAL",
    },
    **{t: {"client_uuid": "TEXT", "criado_por": "TEXT", "criado_em": "TEXT"} for t in TABELAS_REGISTOS},
}
# v4: cobranças, custos fixos, QR Code AT, importação de extratos e km na oficina
COLUNAS_V4 = {
    "faturacao": {
        "prazo_dias": f"INTEGER DEFAULT {PRAZO_PAGAMENTO_PADRAO}",
        "data_vencimento": "DATE",
        "estado_pagamento": "TEXT NOT NULL DEFAULT 'Pendente' CHECK (estado_pagamento IN ('Pendente', 'Paga'))",
        "data_recebimento": "DATE",
    },
    "outros_gastos": {"custo_fixo_id": "INTEGER", "periodo_ref": "TEXT", "import_hash": "TEXT",
                      "nif_emitente": "TEXT", "documento_ref": "TEXT"},
    "gasoleo": {"import_hash": "TEXT", "nif_emitente": "TEXT", "documento_ref": "TEXT"},
    "oficina": {"km": "INTEGER CHECK (km IS NULL OR km >= 0)", "import_hash": "TEXT",
                "nif_emitente": "TEXT", "documento_ref": "TEXT"},
}
# v5: rastreabilidade (quem registou) e importação SAF-T (idempotência por import_hash na faturação)
COLUNAS_V5 = {
    "gasoleo": {"registado_por": "TEXT DEFAULT 'Admin'"},
    "oficina": {"registado_por": "TEXT DEFAULT 'Admin'"},
    "outros_gastos": {"registado_por": "TEXT DEFAULT 'Admin'"},
    "faturacao": {"registado_por": "TEXT DEFAULT 'Admin'", "import_hash": "TEXT", "nif_cliente": "TEXT"},
}
# v6: quem (administrador/contabilidade) confirmou o e-Fatura; a partir daí o motorista deixa de poder corrigir
COLUNAS_V6 = {
    "gasoleo": {"confirmado_por": "TEXT"},  # v6.2: a contabilidade confere o combustível e o motorista deixa de o poder alterar
    "oficina": {"confirmado_por": "TEXT"},
    "outros_gastos": {"confirmado_por": "TEXT"},
}
# v6.3: vigência dos custos fixos (data_fim vazia = contínuo)
COLUNAS_V63 = {"custos_fixos": {"data_inicio": "TEXT", "data_fim": "TEXT"}}
# v6.7: o posto/emitente do extrato de combustível deixa de se perder na importação
COLUNAS_V67 = {"gasoleo": {"fornecedor": "TEXT"}}
# v6.8: conta-quilómetros guardado na viatura (maior leitura válida) e leituras confirmadas à força (forcar_km)
COLUNAS_V68 = {
    "viaturas": {"km_atual": "INTEGER DEFAULT 0", "km_atualizado_em": "TEXT", "km_origem": "TEXT",
                 "km_manual": "INTEGER", "km_manual_em": "TEXT", "km_manual_confirmado": "INTEGER DEFAULT 0"},
    "gasoleo": {"km_confirmado": "INTEGER DEFAULT 0"},
    "oficina": {"km_confirmado": "INTEGER DEFAULT 0"},
}
# v6.12: tesouraria real — vencimento e pagamento das despesas a fornecedores (registos antigos ficam «Pago»)
COLUNAS_V612 = {
    t: {"data_vencimento": "DATE", "estado_pagamento": "TEXT DEFAULT 'Pago'", "data_pagamento": "DATE"}
    for t in ("oficina", "outros_gastos")
}
# v6.13: RGPD — data da anonimização de um utilizador (o nome passa a «Utilizador Anonimizado #ID»)
COLUNAS_V613 = {"utilizadores": {"anonimizado_em": "TEXT"}}
# v6.14: interface preferida de cada utilizador — 'simples' (Modo Dia a Dia) ou 'avancado' (Vista Avançada)
COLUNAS_V614 = {"utilizadores": {"modo_interface": "TEXT DEFAULT 'simples'"}}
MODOS_INTERFACE = ("simples", "avancado")
# v6.15: ISP (peso bruto ≥ 35 t, cartão frota) e tributação autónoma por viatura (custo de aquisição, motorização)
COLUNAS_V615 = {"viaturas": {
    "peso_bruto_kg": "INTEGER DEFAULT 40000",
    "cartao_frota_ativo": "INTEGER DEFAULT 1",
    "custo_aquisicao": "REAL DEFAULT 0",
    "tipo_motorizacao": "TEXT DEFAULT 'combustao'",
}}
MOTORIZACOES = ("combustao", "hibrido_plug_in", "eletrico")
# v6.16: âmbito do IVA de cada documento, rota da fatura (rentabilidade) e viatura habitual de cada utilizador
COLUNAS_V616 = {
    "gasoleo": {"ambito_iva": "TEXT DEFAULT 'nacional'"},
    "oficina": {"ambito_iva": "TEXT DEFAULT 'nacional'"},
    "outros_gastos": {"ambito_iva": "TEXT DEFAULT 'nacional'"},
    "faturacao": {"ambito_iva": "TEXT DEFAULT 'nacional'", "rota": "TEXT DEFAULT ''"},
    "utilizadores": {"matricula_habitual": "TEXT DEFAULT ''"},
}
# nacional = IVA português; ue_estrangeiro = despesa com IVA de outro Estado-membro (não dedutível em PT,
# recupera-se pelo reembolso UE); isento_intracomunitario = fatura a cliente da UE (art. 6.º CIVA, autoliquidação)
AMBITOS_IVA = ("nacional", "ue_estrangeiro", "isento_intracomunitario")
AMBITOS_DESPESA = ("nacional", "ue_estrangeiro")
AMBITOS_FATURACAO = ("nacional", "isento_intracomunitario")
for _d in (COLUNAS_V4, COLUNAS_V5, COLUNAS_V6, COLUNAS_V63, COLUNAS_V67, COLUNAS_V68, COLUNAS_V612, COLUNAS_V613,
           COLUNAS_V614, COLUNAS_V615, COLUNAS_V616):
    for _t, _cols in _d.items():
        COLUNAS_NOVAS.setdefault(_t, {}).update(_cols)


def _lista_sql(valores: tuple[str, ...]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in valores)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS viaturas (
    matricula TEXT PRIMARY KEY,
    descricao TEXT,
    ativa     BOOLEAN NOT NULL DEFAULT 1,
    demo      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS gasoleo (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula         TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
    data              DATE NOT NULL,
    produto           TEXT NOT NULL DEFAULT 'Gasóleo' CHECK (produto IN ({_lista_sql(PRODUTOS)})),
    km                INTEGER CHECK (km IS NULL OR km >= 0),
    quantidade        REAL CHECK (quantidade IS NULL OR quantidade >= 0),
    valor_sem_iva     REAL NOT NULL,
    taxa_iva          REAL NOT NULL DEFAULT 23.0,
    valor_iva         REAL,
    valor_final       REAL,
    preco_base        REAL,
    preco_acordado    REAL,
    comprovativo_path TEXT,
    demo              INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS oficina (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula         TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
    data              DATE NOT NULL,
    fornecedor        TEXT,
    descricao         TEXT,
    valor_sem_iva     REAL NOT NULL,
    taxa_iva          REAL NOT NULL DEFAULT 23.0,
    valor_iva         REAL,
    valor_final       REAL,
    estado_efatura    TEXT NOT NULL DEFAULT 'Confirmada e-Fatura' CHECK (estado_efatura IN ({_lista_sql(ESTADOS_OFICINA)})),
    comprovativo_path TEXT,
    demo              INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS faturacao (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula     TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
    data          DATE NOT NULL,
    cliente       TEXT,
    descricao     TEXT,
    num_fatura    TEXT,
    valor_sem_iva REAL NOT NULL,
    taxa_iva      REAL NOT NULL DEFAULT 23.0,
    valor_iva     REAL,
    valor_final   REAL,
    demo          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS outros_gastos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula         TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
    data              DATE NOT NULL,
    categoria         TEXT NOT NULL DEFAULT 'Outros' CHECK (categoria IN ({_lista_sql(CATEGORIAS_OUTROS_BD)})),
    descricao         TEXT,
    valor_sem_iva     REAL NOT NULL,
    taxa_iva          REAL NOT NULL DEFAULT 23.0,
    valor_iva         REAL,
    valor_final       REAL,
    estado_efatura    TEXT NOT NULL DEFAULT 'Confirmada e-Fatura' CHECK (estado_efatura IN ({_lista_sql(ESTADOS_OUTROS)})),
    comprovativo_path TEXT,
    demo              INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS iuc_registos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula         TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE CASCADE,
    ano               INTEGER NOT NULL,
    prestacao         TEXT NOT NULL DEFAULT 'Única' CHECK (prestacao IN ({_lista_sql(PRESTACOES_IUC)})),
    mes_vencimento    INTEGER NOT NULL CHECK (mes_vencimento BETWEEN 1 AND 12),
    data_limite       DATE NOT NULL,
    valor             REAL NOT NULL CHECK (valor >= 0),
    estado            TEXT NOT NULL DEFAULT 'Agendado' CHECK (estado IN ({_lista_sql(ESTADOS_IUC)})),
    data_pagamento    DATE,
    comprovativo_path TEXT,
    outro_gasto_id    INTEGER REFERENCES outros_gastos(id) ON DELETE SET NULL,
    UNIQUE (matricula, ano, prestacao)
);

CREATE TABLE IF NOT EXISTS motoristas (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    nome      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pin_hash  TEXT NOT NULL,
    ativo     INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT
);

CREATE TABLE IF NOT EXISTS utilizadores (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    nome                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    perfil              TEXT NOT NULL CHECK (perfil IN ('admin', 'contabilidade', 'motorista')),
    credencial_hash     TEXT NOT NULL,
    viaturas_permitidas TEXT NOT NULL DEFAULT '*',
    ativo               BOOLEAN NOT NULL DEFAULT 1,
    token_version       INTEGER NOT NULL DEFAULT 1,
    criado_em           DATETIME
);

CREATE TABLE IF NOT EXISTS auditoria_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora  DATETIME NOT NULL,
    utilizador TEXT NOT NULL,
    perfil     TEXT,
    acao       TEXT NOT NULL,
    tabela     TEXT,
    registo_id TEXT,
    detalhes   TEXT,
    origem_ip  TEXT
);

CREATE TABLE IF NOT EXISTS custos_fixos (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula      TEXT NOT NULL DEFAULT 'GERAL' REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE RESTRICT,
    categoria      TEXT NOT NULL CHECK (categoria IN ({_lista_sql(CATEGORIAS_FIXOS_BD)})),
    descricao      TEXT,
    valor_sem_iva  REAL NOT NULL CHECK (valor_sem_iva >= 0),
    taxa_iva       REAL NOT NULL DEFAULT 0.0,
    valor_iva      REAL,
    valor_final    REAL,
    dia_vencimento INTEGER NOT NULL DEFAULT 1 CHECK (dia_vencimento BETWEEN 1 AND 28),
    ativo          INTEGER NOT NULL DEFAULT 1,
    inicio         TEXT,
    criado_em      TEXT
);

CREATE TABLE IF NOT EXISTS manutencao_planos (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula           TEXT NOT NULL REFERENCES viaturas(matricula) ON UPDATE CASCADE ON DELETE CASCADE,
    tipo_servico        TEXT NOT NULL,
    km_ultima_revisao   INTEGER NOT NULL CHECK (km_ultima_revisao >= 0),
    data_ultima_revisao DATE,
    intervalo_km        INTEGER NOT NULL CHECK (intervalo_km > 0),
    notas               TEXT
);

CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);

CREATE INDEX IF NOT EXISTS ix_auditoria_data ON auditoria_log(data_hora);
CREATE INDEX IF NOT EXISTS ix_auditoria_util ON auditoria_log(utilizador, acao);
CREATE INDEX IF NOT EXISTS ix_iuc_ano ON iuc_registos(ano, data_limite);
CREATE INDEX IF NOT EXISTS ix_manutencao_mat ON manutencao_planos(matricula);
CREATE INDEX IF NOT EXISTS ix_gasoleo_mat_data   ON gasoleo(matricula, data);
CREATE INDEX IF NOT EXISTS ix_oficina_mat_data   ON oficina(matricula, data);
CREATE INDEX IF NOT EXISTS ix_faturacao_mat_data ON faturacao(matricula, data);
CREATE INDEX IF NOT EXISTS ix_outros_mat_data    ON outros_gastos(matricula, data);

-- v6.12: meses fechados para contabilidade (AAAA-MM); bloqueiam criar/editar/apagar/importar nesse mês
CREATE TABLE IF NOT EXISTS periodos_fechados (
    periodo     TEXT PRIMARY KEY,
    fechado_em  TEXT,
    fechado_por TEXT,
    nota        TEXT
);
"""


def db_path() -> Path:
    return DATA_DIR / "transportes.db"


def backups_dir() -> Path:
    return DATA_DIR / "backups"


def comprovativos_dir() -> Path:
    return DATA_DIR / "comprovativos"


def configurar(data_dir: str | Path | None = None) -> None:
    """Define a pasta de dados (usado em testes) e garante a estrutura."""
    global DATA_DIR
    if data_dir is not None:
        DATA_DIR = Path(data_dir)
    garantir_pastas()


def garantir_pastas() -> None:
    for pasta in (DATA_DIR, backups_dir(), comprovativos_dir()):
        pasta.mkdir(parents=True, exist_ok=True)


def ligar() -> sqlite3.Connection:
    con = sqlite3.connect(db_path(), detect_types=0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def inicializar() -> None:
    garantir_pastas()
    con = ligar()
    try:
        con.executescript(SCHEMA)
        migrar(con)
        con.execute(
            "INSERT OR IGNORE INTO viaturas (matricula, descricao, ativa) VALUES (?, ?, 1)",
            (MATRICULA_GERAL, "Despesas gerais da empresa"),
        )
        con.executemany(
            "INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, ?)", CONFIG_PADRAO.items()
        )
        con.executemany(
            "INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, ?)", EMPRESA_PADRAO.items()
        )
        con.commit()
    finally:
        con.close()


# Lista de valores entre plicas dentro de "categoria IN (...)"; as categorias podem ter parênteses, ex. "(TSU)"
_RE_CHECK_CATEGORIA = re.compile(r"categoria\s+IN\s*\(\s*'(?:[^']|'')*'(?:\s*,\s*'(?:[^']|'')*')*\s*\)")


def _alargar_categorias(con: sqlite3.Connection, tabela: str, categorias: tuple[str, ...]) -> None:
    """Bases de dados antigas: a restrição CHECK de <tabela>.categoria não conhece todas as categorias
    atuais. O SQLite não altera restrições, por isso a tabela é reconstruída (procedimento oficial de
    12 passos) numa transação, com verificação do número de linhas antes de confirmar."""
    row = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (tabela,)).fetchone()
    if not row or all("'" + c.replace("'", "''") + "'" in row[0] for c in categorias):
        return
    novo_sql, n = _RE_CHECK_CATEGORIA.subn(f"categoria IN ({_lista_sql(categorias)})", row[0])
    if n != 1:
        raise RuntimeError(f"Não foi possível migrar a tabela {tabela} (esquema inesperado)")
    temp = f"{tabela}_migracao"
    novo_sql = re.sub(rf"^CREATE TABLE( IF NOT EXISTS)?\s+[\"']?{tabela}[\"']?", f"CREATE TABLE {temp}",
                      novo_sql, count=1)
    indices = [r[0] for r in con.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL", (tabela,))]
    colunas = ", ".join(r[1] for r in con.execute(f"PRAGMA table_info({tabela})"))
    con.commit()
    con.execute("PRAGMA foreign_keys = OFF")  # só tem efeito fora de transações
    try:
        con.execute("BEGIN IMMEDIATE")
        antes = con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
        con.execute(novo_sql)
        con.execute(f"INSERT INTO {temp} ({colunas}) SELECT {colunas} FROM {tabela}")
        con.execute(f"DROP TABLE {tabela}")
        con.execute(f"ALTER TABLE {temp} RENAME TO {tabela}")
        for sql in indices:
            con.execute(sql)
        depois = con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
        if antes != depois or con.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(f"Migração de {tabela} abortada: verificação de integridade falhou")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.execute("PRAGMA foreign_keys = ON")


# v6.10: índices das consultas frequentes (filtros por período, estado, autor). Só acelera; não muda dados.
# Os períodos filtram com substr(data, 1, 10) (datas com hora): o índice de expressão serve essas consultas.
INDICES_CONSULTA = tuple(
    [f"CREATE INDEX IF NOT EXISTS ix_{t}_data ON {t}(data)" for t in TABELAS_REGISTOS]
    + [f"CREATE INDEX IF NOT EXISTS ix_{t}_dia ON {t}(substr(data, 1, 10))" for t in TABELAS_REGISTOS]
    + [f"CREATE INDEX IF NOT EXISTS ix_{t}_registado_por ON {t}(registado_por)" for t in TABELAS_REGISTOS]
    + [f"CREATE INDEX IF NOT EXISTS ix_{t}_estado_efatura ON {t}(estado_efatura)" for t in ("oficina", "outros_gastos")]
    + ["CREATE INDEX IF NOT EXISTS ix_faturacao_estado_pagamento ON faturacao(estado_pagamento)",
       "CREATE INDEX IF NOT EXISTS ix_outros_periodo_ref ON outros_gastos(periodo_ref)"]
)


def migrar(con: sqlite3.Connection) -> None:
    """Acrescenta as colunas novas e os índices de idempotência (client_uuid, custos fixos, importações)."""
    for tabela, colunas in COLUNAS_NOVAS.items():
        existentes = {r[1] for r in con.execute(f"PRAGMA table_info({tabela})")}
        for coluna, tipo in colunas.items():
            if coluna not in existentes:
                con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
    for tabela in TABELAS_REGISTOS:
        con.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{tabela}_client_uuid "
            f"ON {tabela}(client_uuid) WHERE client_uuid IS NOT NULL"
        )
    _alargar_categorias(con, "outros_gastos", CATEGORIAS_OUTROS_BD)
    _alargar_categorias(con, "custos_fixos", CATEGORIAS_FIXOS_BD)
    for tabela in ("gasoleo", "oficina", "outros_gastos", "faturacao"):
        con.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{tabela}_import_hash "
            f"ON {tabela}(import_hash) WHERE import_hash IS NOT NULL"
        )
    con.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_outros_custo_fixo_periodo "
        "ON outros_gastos(custo_fixo_id, periodo_ref) WHERE custo_fixo_id IS NOT NULL"
    )
    for sql in INDICES_CONSULTA:
        con.execute(sql)
    # v6.3: custos fixos antigos sem data de início: `inicio` (AAAA-MM, por omissão o mês de criação) -> dia 1
    con.execute(
        "UPDATE custos_fixos SET data_inicio = COALESCE(NULLIF(substr(inicio, 1, 7), '') || '-01', "
        "NULLIF(substr(criado_em, 1, 7), '') || '-01', strftime('%Y-%m-01', 'now', 'localtime')) "
        "WHERE data_inicio IS NULL OR data_inicio = ''"
    )
    # v6: os motoristas da tabela antiga passam para `utilizadores` (a tabela antiga fica intacta, só deixa de ser usada)
    if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'motoristas'").fetchone():
        con.execute(
            "INSERT OR IGNORE INTO utilizadores (nome, perfil, credencial_hash, ativo, criado_em) "
            "SELECT nome, 'motorista', pin_hash, ativo, COALESCE(criado_em, datetime('now', 'localtime')) "
            "FROM motoristas"
        )
    # Faturas antigas sem vencimento: data da fatura + prazo (30 dias por omissão)
    con.execute(
        "UPDATE faturacao SET prazo_dias = COALESCE(prazo_dias, ?), "
        "data_vencimento = date(data, '+' || COALESCE(prazo_dias, ?) || ' days') WHERE data_vencimento IS NULL",
        (PRAZO_PAGAMENTO_PADRAO, PRAZO_PAGAMENTO_PADRAO),
    )
    # v6.11: matrículas sem hífenes passam ao formato canónico antes de recalcular os km
    _corrigir_matriculas(con)
    # v6.8: km atual de cada viatura = maior leitura válida (gasóleo, oficina, leitura manual)
    from . import odometro
    odometro.recalcular_todas(con)


# v6.11: matrícula portuguesa = 3 pares, cada um só de algarismos ou só de letras (00-AA-00, AA-00-00, 00-00-AA,
# AA-00-AA), com ou sem hífenes, espaços ou pontos entre os pares
_MATRICULA_PT = re.compile(r"^([A-Z0-9]{2})[\s.\-]*([A-Z0-9]{2})[\s.\-]*([A-Z0-9]{2})$")


def normalizar_matricula(valor: str | None) -> str:
    """Formato canónico: '12rz06', '12 RZ 06', '12.rz.06' e ' 12-rz-06 ' -> '12-RZ-06'.

    Só as matrículas portuguesas (3 pares homogéneos com letras e algarismos) ganham hífenes; GERAL, reboques e
    matrículas estrangeiras ficam como estão (maiúsculas, espaços internos reduzidos a um).
    """
    if valor is None:
        return ""
    texto = re.sub(r"\s+", " ", str(valor)).strip().upper()
    pt = _MATRICULA_PT.match(texto)
    if pt:
        pares = pt.groups()
        if (all(p.isdigit() or p.isalpha() for p in pares) and any(p.isdigit() for p in pares)
                and any(p.isalpha() for p in pares)):
            return "-".join(pares)
    return texto


def resolver_matricula(con: sqlite3.Connection, valor: str | None) -> str:
    """Matrícula canónica e, se não existir tal e qual, a viatura da frota com a mesma chave ('12RZ06' = '12-RZ-06')."""
    m = normalizar_matricula(valor)
    if not m or con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        return m
    chave = chave_matricula(m)
    for r in con.execute("SELECT matricula FROM viaturas"):
        if chave_matricula(r[0]) == chave:
            return r[0]
    return m


def _corrigir_matriculas(con: sqlite3.Connection) -> None:
    """v6.11: viaturas gravadas sem hífenes ('12RZ06') passam a '12-RZ-06'. Os registos seguem pela chave estrangeira
    (ON UPDATE CASCADE). Se a forma canónica já existir, os registos passam para ela e a variante fica inativa (nunca
    se apaga). Um conflito de unicidade deixa essa viatura como estava e fica no log."""
    for (m,) in con.execute("SELECT matricula FROM viaturas").fetchall():
        canon = normalizar_matricula(m)
        if canon == m:
            continue
        con.execute("SAVEPOINT corrigir_matricula")
        try:
            if con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (canon,)).fetchone():
                for t in TABELAS_COM_MATRICULA:
                    con.execute(f"UPDATE {t} SET matricula = ? WHERE matricula = ?", (canon, m))
                con.execute("UPDATE viaturas SET ativa = 0 WHERE matricula = ?", (m,))
            else:
                con.execute("UPDATE viaturas SET matricula = ? WHERE matricula = ?", (canon, m))
            con.execute("RELEASE corrigir_matricula")
            log.info("Matrícula %s corrigida para %s", m, canon)
        except sqlite3.IntegrityError as exc:
            con.execute("ROLLBACK TO corrigir_matricula")
            con.execute("RELEASE corrigir_matricula")
            log.warning("Matrícula %s não foi corrigida para %s: %s", m, canon, exc)


def chave_matricula(valor: str | None) -> str:
    """Chave de comparação de matrículas: só letras e algarismos, em maiúsculas ('12-ab-34' -> '12AB34')."""
    return re.sub(r"[^A-Z0-9]", "", str(valor or "").upper())


# ---------------------------------------------------------------- backups
def fazer_backup(forcar: bool = False) -> Path | None:
    """Cria o backup do dia (transportes_AAAA-MM-DD.db). Devolve o caminho ou None."""
    garantir_pastas()
    if not db_path().exists():
        return None
    destino = backups_dir() / f"transportes_{date.today().isoformat()}.db"
    if destino.exists() and not forcar:
        return None
    if forcar and destino.exists():
        destino = backups_dir() / f"transportes_{datetime.now():%Y-%m-%d_%H%M%S}.db"
    origem = ligar()
    dest = sqlite3.connect(destino)
    try:
        origem.backup(dest)
    finally:
        dest.close()
        origem.close()
    _limpar_backups_antigos()
    return destino


def _limpar_backups_antigos() -> None:
    ficheiros = sorted(backups_dir().glob("transportes_*.db"))
    for antigo in ficheiros[:-BACKUPS_A_MANTER]:
        try:
            antigo.unlink()
        except OSError:
            pass
