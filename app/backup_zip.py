"""Backup manual completo: ZIP com a base de dados e as fotografias dos comprovativos.

O destino é configurável (KAVENTRA_BACKUP_DIR no .env), por exemplo uma pasta
sincronizada do OneDrive ou do Google Drive. Por omissão fica em dados/backups/.
"""
from __future__ import annotations

import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import config
from . import database as db

ZIPS_A_MANTER = 20


def pasta_destino() -> Path:
    escolhida = config.obter("KAVENTRA_BACKUP_DIR")
    return Path(escolhida).expanduser() if escolhida else db.backups_dir()


def criar_zip(destino: str | Path | None = None) -> Path:
    destino = Path(destino) if destino else pasta_destino()
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"KAVENTRA_backup_{datetime.now():%Y-%m-%d_%H%M%S}.zip"
    parcial = final.with_suffix(".zip.part")

    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "transportes.db"
        if db.db_path().exists():
            # Cópia consistente mesmo com o servidor a escrever (API de backup do SQLite)
            origem = db.ligar()
            dest = sqlite3.connect(copia)
            try:
                origem.backup(dest)
            finally:
                dest.close()
                origem.close()
        with zipfile.ZipFile(parcial, "w", compression=zipfile.ZIP_DEFLATED) as z:
            if copia.exists():
                z.write(copia, "dados/transportes.db")
            pasta = db.comprovativos_dir()
            if pasta.is_dir():
                for f in sorted(pasta.iterdir()):
                    if f.is_file():
                        # Fotografias já vêm comprimidas: guardar sem recomprimir
                        z.write(f, f"dados/comprovativos/{f.name}", compress_type=zipfile.ZIP_STORED)
    parcial.replace(final)
    _limpar_antigos(destino)
    return final


def _limpar_antigos(destino: Path) -> None:
    for antigo in sorted(destino.glob("KAVENTRA_backup_*.zip"))[:-ZIPS_A_MANTER]:
        try:
            antigo.unlink()
        except OSError:
            pass
