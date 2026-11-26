"""Configuração local do KAVENTRA, lida do ficheiro `.env` na raiz do projeto.

O `.env` nunca vai para o GitHub (.gitignore). As variáveis de ambiente do sistema
têm prioridade sobre o ficheiro.
"""
from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

MODELO_ENV = """# KAVENTRA - configuração local (NUNCA enviar para o GitHub)

# Password do administrador: acesso total (resultados, faturação, edição, Excel)
KAVENTRA_ADMIN_PASSWORD={admin}

# PIN dos motoristas: só lançar Gasóleo, Oficina e Outros Gastos e ver os últimos lançamentos
KAVENTRA_DRIVER_PIN={pin}

# Acesso pela Internet: auto | tailscale | cloudflare | temporario | nenhum
KAVENTRA_TUNEL=auto

# Cloudflare Named Tunnel (URL fixo). Token do túnel e endereço público configurado na Cloudflare
CLOUDFLARE_TUNNEL_TOKEN=
KAVENTRA_PUBLIC_URL=

# Pasta extra para os backups: o "Backup Manual Agora" grava aqui e o backup automático diário (auto_AAAA-MM-DD.zip) deixa aqui uma cópia (ex.: OneDrive ou Google Drive). A cópia local em dados/backups/ mantém-se sempre
KAVENTRA_BACKUP_DIR=

# v6.16: chave das cópias externas cifradas (.zip.enc / .db.enc). Criada automaticamente na primeira cópia externa.
# Guarde-a também fora deste PC (gestor de passwords): sem ela não é possível restaurar as cópias externas
KAVENTRA_BACKUP_KEY=

# Password de limpeza total ("Apagar Todos os Dados" em Definições). Vazia = função desativada
KAVENTRA_RESET_PASSWORD=
"""


_cache: dict[Path, tuple[float, dict[str, str]]] = {}


def _ler_ficheiro(caminho: Path) -> dict[str, str]:
    """Lê o .env (com cache enquanto o ficheiro não for alterado)."""
    try:
        mtime = caminho.stat().st_mtime
    except OSError:
        return {}
    em_cache = _cache.get(caminho)
    if em_cache and em_cache[0] == mtime:
        return em_cache[1]
    valores: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[chave.strip()] = valor
    _cache[caminho] = (mtime, valores)
    return valores


def obter(chave: str, padrao: str = "") -> str:
    """Valor da variável (ambiente do sistema > .env > padrão), sem espaços nas pontas."""
    if chave in os.environ:
        return os.environ[chave].strip()
    return _ler_ficheiro(ENV_PATH).get(chave, padrao).strip()


def gravar(chave: str, valor: str, caminho: Path | None = None) -> None:
    """Altera (ou acrescenta) uma linha CHAVE=valor no .env, preservando o resto."""
    caminho = caminho or ENV_PATH
    if "\n" in valor or "\r" in valor:
        raise ValueError("Valor inválido")
    linhas = caminho.read_text(encoding="utf-8-sig").splitlines() if caminho.is_file() else []
    padrao = re.compile(rf"^\s*{re.escape(chave)}\s*=")
    nova = f"{chave}={valor}"
    for i, linha in enumerate(linhas):
        if padrao.match(linha):
            linhas[i] = nova
            break
    else:
        linhas.append(nova)
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def criar_env_se_faltar(caminho: Path | None = None) -> dict[str, str] | None:
    """Na primeira execução cria o .env com uma password e um PIN aleatórios.

    Devolve as credenciais criadas (para as mostrar ao utilizador) ou None se já existia.
    """
    caminho = caminho or ENV_PATH
    if caminho.exists():
        return None
    cred = {"admin": secrets.token_urlsafe(9), "pin": f"{secrets.randbelow(10**6):06d}"}
    caminho.write_text(MODELO_ENV.format(**cred), encoding="utf-8")
    return cred
