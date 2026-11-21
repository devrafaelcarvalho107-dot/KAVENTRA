import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import auth  # noqa: E402
from app import database as db  # noqa: E402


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
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def con(tmp_path):
    db.configurar(tmp_path / "dados")
    db.inicializar()
    ligacao = db.ligar()
    yield ligacao
    ligacao.close()
