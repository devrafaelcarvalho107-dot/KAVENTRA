"""Autenticação com dois níveis: administrador (acesso total) e motorista (só lançar despesas).

- As credenciais vêm do `.env` (KAVENTRA_ADMIN_PASSWORD e KAVENTRA_DRIVER_PIN).
- Sem password de administrador definida, a autenticação fica desligada (uso só em rede local).
- A sessão é um token assinado (HMAC) guardado num cookie HttpOnly de longa duração.
  A chave de assinatura depende da credencial: mudar a password ou o PIN termina
  todas as sessões desse perfil.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time

from . import config
from . import database as db

COOKIE = "kaventra_sessao"
DURACAO_SESSAO = 180 * 24 * 3600  # 180 dias
PERFIS = ("admin", "motorista")

# Proteção contra tentativas repetidas (o PIN é curto e o servidor está na Internet)
MAX_FALHAS = 8
JANELA_FALHAS = 15 * 60
BLOQUEIO = 15 * 60

_override: dict[str, str] | None = None
_falhas: dict[str, list[float]] = {}
_bloqueados: dict[str, float] = {}
_trinco = threading.Lock()

ROTAS_PUBLICAS = {"/api/health", "/api/login", "/api/logout", "/api/sessao"}
TABELAS_MOTORISTA = {"gasoleo", "oficina", "outros_gastos"}
GET_MOTORISTA = {"/api/config", "/api/viaturas", "/api/meus-registos", "/api/calcular-iva"}


# ---------------------------------------------------------------- credenciais
def definir(admin: str | None = None, motorista: str | None = None) -> None:
    """Substitui as credenciais do .env (usado nos testes). definir() desliga a autenticação."""
    global _override
    _override = {"admin": admin or "", "motorista": motorista or ""}
    limpar_falhas()


def usar_env() -> None:
    global _override
    _override = None


def credenciais() -> dict[str, str]:
    if _override is not None:
        return dict(_override)
    return {
        "admin": config.obter("KAVENTRA_ADMIN_PASSWORD"),
        "motorista": config.obter("KAVENTRA_DRIVER_PIN"),
    }


def ativa() -> bool:
    return bool(credenciais()["admin"])


def _segredo() -> bytes:
    """Chave aleatória guardada em dados/ (fica só no PC servidor)."""
    caminho = db.DATA_DIR / "segredo.key"
    try:
        valor = caminho.read_bytes()
        if len(valor) >= 32:
            return valor
    except OSError:
        pass
    db.garantir_pastas()
    valor = secrets.token_bytes(32)
    caminho.write_bytes(valor)
    return valor


def _chave(perfil: str, credencial: str) -> bytes:
    return hmac.new(_segredo(), f"{perfil}:{credencial}".encode(), hashlib.sha256).digest()


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


# ---------------------------------------------------------------- tokens
def emitir_token(perfil: str) -> str:
    cred = credenciais()[perfil]
    corpo = f"{perfil}.{int(time.time())}.{secrets.token_urlsafe(8)}"
    assinatura = _b64(hmac.new(_chave(perfil, cred), corpo.encode(), hashlib.sha256).digest())
    return f"{corpo}.{assinatura}"


def validar_token(token: str | None) -> str | None:
    """Devolve o perfil do token, ou None se for inválido, expirado ou de credencial antiga."""
    if not token or token.count(".") != 3:
        return None
    perfil, emitido, _aleatorio, assinatura = token.split(".")
    if perfil not in PERFIS:
        return None
    cred = credenciais()[perfil]
    if not cred:
        return None
    try:
        idade = time.time() - int(emitido)
    except ValueError:
        return None
    if idade < -300 or idade > DURACAO_SESSAO:
        return None
    corpo = token.rsplit(".", 1)[0]
    esperado = _b64(hmac.new(_chave(perfil, cred), corpo.encode(), hashlib.sha256).digest())
    return perfil if hmac.compare_digest(esperado, assinatura) else None


# ---------------------------------------------------------------- login e tentativas
def limpar_falhas() -> None:
    with _trinco:
        _falhas.clear()
        _bloqueados.clear()


def segundos_bloqueado(origem: str) -> int:
    with _trinco:
        ate = _bloqueados.get(origem, 0)
        return max(0, int(ate - time.time()))


def verificar_credencial(origem: str, segredo: str) -> str | None:
    """Compara com a password de admin e com o PIN (tempo constante). Regista as falhas."""
    cred = credenciais()
    tentativa = (segredo or "").strip().encode()
    perfil = None
    for p in PERFIS:
        valor = cred[p].encode()
        if valor and hmac.compare_digest(tentativa, valor) and perfil is None:
            perfil = p  # o administrador tem prioridade
    agora = time.time()
    with _trinco:
        if perfil:
            _falhas.pop(origem, None)
            return perfil
        recentes = [t for t in _falhas.get(origem, []) if agora - t < JANELA_FALHAS]
        recentes.append(agora)
        _falhas[origem] = recentes
        if len(recentes) >= MAX_FALHAS:
            _bloqueados[origem] = agora + BLOQUEIO
            _falhas.pop(origem, None)
    return None


def origem_pedido(request) -> str:
    """IP real do telemóvel (atrás do túnel Cloudflare/Tailscale vem num cabeçalho)."""
    for cab in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
        valor = request.headers.get(cab)
        if valor:
            return valor.split(",")[0].strip()
    return request.client.host if request.client else "desconhecido"


def pedido_https(request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


def token_do_pedido(request) -> str | None:
    cab = request.headers.get("authorization", "")
    if cab.lower().startswith("bearer "):
        return cab[7:].strip()
    return request.cookies.get(COOKIE)


# ---------------------------------------------------------------- permissões
def motorista_pode(metodo: str, caminho: str) -> bool:
    if metodo == "GET" and caminho in GET_MOTORISTA:
        return True
    partes = caminho.strip("/").split("/")
    if metodo == "POST" and partes[:2] == ["api", "registos"] and len(partes) >= 3:
        if partes[2] not in TABELAS_MOTORISTA:
            return False
        if len(partes) == 3:
            return True
        # Fotografia de um registo acabado de criar (o endpoint confirma que é do motorista)
        return len(partes) == 5 and partes[3].isdigit() and partes[4] == "comprovativo"
    return False


def perfil_do_pedido(request) -> str | None:
    """Perfil autenticado; com a autenticação desligada todos são administradores."""
    if not ativa():
        return "admin"
    return validar_token(token_do_pedido(request))
