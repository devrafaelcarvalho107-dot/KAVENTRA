import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import auth  # noqa: E402
from app import database as db  # noqa: E402


@pytest.fixture(autouse=True)
def _env_isolado(tmp_path, monkeypatch):
    """Nenhum teste lê o .env real nem escreve na pasta externa de backups configurada nele."""
    from app import config

    monkeypatch.delenv("KAVENTRA_BACKUP_DIR", raising=False)
    monkeypatch.delenv("KAVENTRA_BACKUP_KEY", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "env_teste")


@pytest.fixture(autouse=True)
def _sem_autenticacao():
    """Por omissão os testes correm sem autenticação (ignora o .env real do PC)."""
    auth.definir()
    yield
    auth.definir()


@pytest.fixture()
def cliente(tmp_path):
    """Cliente da API com uma base de dados temporária (nunca toca em dados/)."""
    from fastapi.testclient import TestClient

    from app.main import app

    db.configurar(tmp_path / "dados")
    with TestClient(app, client=("127.0.0.1", 50000)) as c:  # v6.17: como o browser no próprio PC servidor
        yield c


@pytest.fixture()
def con(tmp_path):
    db.configurar(tmp_path / "dados")
    db.inicializar()
    ligacao = db.ligar()
    yield ligacao
    ligacao.close()
