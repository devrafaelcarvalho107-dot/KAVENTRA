"""Base de dados SQLite do KAVENTRA: esquema, ligação e backups."""
from __future__ import annotations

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
CATEGORIAS_OUTROS = (
    "Portagens / Via Verde",
    "Seguro",
    "IUC / Inspeção",
    "Lavagem / Consumíveis",
    "Outros",
)
ESTADOS_OUTROS = ("Confirmada e-Fatura", "Pedir 2ª Via", "Isento IVA")
TABELAS_REGISTOS = ("gasoleo", "oficina", "faturacao", "outros_gastos")
PRAZOS_VIATURA = {
    "validade_seguro": "Seguro",
    "validade_ipo": "Inspeção (IPO)",
    "validade_iuc": "IUC",
    "validade_tacografo": "Tacógrafo",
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
    categoria         TEXT NOT NULL DEFAULT 'Outros' CHECK (categoria IN ({_lista_sql(CATEGORIAS_OUTROS)})),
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

CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);

CREATE INDEX IF NOT EXISTS ix_iuc_ano ON iuc_registos(ano, data_limite);
CREATE INDEX IF NOT EXISTS ix_gasoleo_mat_data   ON gasoleo(matricula, data);
CREATE INDEX IF NOT EXISTS ix_oficina_mat_data   ON oficina(matricula, data);
CREATE INDEX IF NOT EXISTS ix_faturacao_mat_data ON faturacao(matricula, data);
CREATE INDEX IF NOT EXISTS ix_outros_mat_data    ON outros_gastos(matricula, data);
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
        con.commit()
    finally:
        con.close()


def migrar(con: sqlite3.Connection) -> None:
    """Acrescenta as colunas novas e os índices de idempotência (client_uuid)."""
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


def normalizar_matricula(valor: str | None) -> str:
    """'  00-aa-00 ' -> '00-AA-00'. Espaços internos múltiplos são reduzidos a um."""
    if valor is None:
        return ""
    return re.sub(r"\s+", " ", str(valor)).strip().upper()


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
