"""Autenticação com dois níveis: administrador (acesso total) e motorista (só lançar despesas).

- As credenciais vêm do `.env` (KAVENTRA_ADMIN_PASSWORD e KAVENTRA_DRIVER_PIN). Vários motoristas, cada um
  com PIN e nome próprios: KAVENTRA_DRIVER_PINS=1234:Rafael,5678:João (ou na tabela `motoristas`, gerida em
  Definições). O nome de quem está autenticado é gravado em `registado_por` de cada lançamento.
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
import sqlite3
import threading
import time

from . import config
from . import database as db

COOKIE = "kaventra_sessao"
DURACAO_SESSAO = 180 * 24 * 3600  # 180 dias
PERFIS = ("admin", "motorista")
NOME_ADMIN = "Admin"
NOME_MOTORISTA_PADRAO = "Motorista"  # KAVENTRA_DRIVER_PIN (um só PIN, sem nome)
PREFIXO_HASH = "pbkdf2$"

# Proteção contra tentativas repetidas (o PIN é curto e o servidor está na Internet)
MAX_FALHAS = 8
JANELA_FALHAS = 15 * 60
BLOQUEIO = 15 * 60

_override: dict | None = None
_falhas: dict[str, list[float]] = {}
_bloqueados: dict[str, float] = {}
_trinco = threading.Lock()

ROTAS_PUBLICAS = {"/api/health", "/api/login", "/api/logout", "/api/sessao"}
TABELAS_MOTORISTA = {"gasoleo", "oficina", "outros_gastos"}
GET_MOTORISTA = {"/api/config", "/api/viaturas", "/api/meus-registos", "/api/calcular-iva"}


# ---------------------------------------------------------------- credenciais
def definir(admin: str | None = None, motorista: str | None = None, motoristas: dict[str, str] | None = None) -> None:
    """Substitui as credenciais do .env (usado nos testes). definir() desliga a autenticação.

    `motoristas` = {nome: PIN} acrescenta motoristas com nome (além do PIN único `motorista`)."""
    global _override
    _override = {"admin": admin or "", "motorista": motorista or "", "motoristas": dict(motoristas or {})}
    limpar_falhas()


def usar_env() -> None:
    global _override
    _override = None


def credenciais() -> dict[str, str]:
    if _override is not None:
        return {"admin": _override["admin"], "motorista": _override["motorista"]}
    return {
        "admin": config.obter("KAVENTRA_ADMIN_PASSWORD"),
        "motorista": config.obter("KAVENTRA_DRIVER_PIN"),
    }


# ---------------------------------------------------------------- motoristas (vários PINs)
def hash_pin(pin: str) -> str:
    """Hash de PIN para guardar na base de dados (PBKDF2 com sal aleatório)."""
    sal = secrets.token_bytes(8)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), sal, 60_000).hex()
    return f"{PREFIXO_HASH}{sal.hex()}${h}"


def _pin_confere(pin: str, guardado: str) -> bool:
    if guardado.startswith(PREFIXO_HASH):
        try:
            _, sal, h = guardado.split("$")
            calc = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), 60_000).hex()
        except ValueError:
            return False
        return hmac.compare_digest(calc, h)
    return hmac.compare_digest(pin.encode(), guardado.encode())


def _motoristas_bd() -> dict[str, str]:
    caminho = db.db_path()
    if not caminho.exists():
        return {}
    try:
        con = sqlite3.connect(f"file:{caminho.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            return {r[0]: r[1] for r in con.execute("SELECT nome, pin_hash FROM motoristas WHERE ativo = 1")}
        finally:
            con.close()
    except sqlite3.Error:
        return {}


def _motoristas_env() -> dict[str, str]:
    """{nome: PIN em claro} vindos do .env (ou dos testes)."""
    if _override is not None:
        unico, varios = _override["motorista"], dict(_override["motoristas"])
        saida = {NOME_MOTORISTA_PADRAO: unico} if unico else {}
        saida.update({n: p for n, p in varios.items() if p})
        return saida
    saida = {}
    if config.obter("KAVENTRA_DRIVER_PIN"):
        saida[NOME_MOTORISTA_PADRAO] = config.obter("KAVENTRA_DRIVER_PIN")
    for par in (config.obter("KAVENTRA_DRIVER_PINS") or "").split(","):
        pin, _, nome = par.partition(":")
        pin, nome = pin.strip(), nome.strip()
        if pin and nome and nome not in saida:
            saida[nome] = pin
    return saida


def motoristas() -> dict[str, str]:
    """Motoristas ativos {nome: PIN em claro ou hash}. O .env tem prioridade sobre a base de dados."""
    reg = _motoristas_bd()
    reg.update(_motoristas_env())
    return reg


def nomes_motoristas_env() -> list[str]:
    return list(_motoristas_env())


def pin_em_uso(pin: str, ignorar_nome: str | None = None) -> bool:
    """O PIN já pertence a outro motorista ou é a password do administrador?"""
    admin = credenciais()["admin"]
    if admin and hmac.compare_digest(pin.encode(), admin.encode()):
        return True
    return any(_pin_confere(pin, g) for n, g in motoristas().items() if n != ignorar_nome)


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
def _campo_perfil(perfil: str, nome: str | None) -> str:
    """Campo 'perfil' do token: 'admin', 'motorista' (nome por omissão) ou 'motorista:<nome em base64>'."""
    if perfil == "motorista" and nome and nome != NOME_MOTORISTA_PADRAO:
        return "motorista:" + _b64(nome.encode("utf-8"))
    return perfil


def _separar_campo(campo: str) -> tuple[str, str] | None:
    """(perfil, nome) a partir do campo do token, ou None se for inválido."""
    base, _, resto = campo.partition(":")
    if base == "admin" and not resto:
        return "admin", NOME_ADMIN
    if base == "motorista":
        if not resto:
            return "motorista", NOME_MOTORISTA_PADRAO
        try:
            return "motorista", base64.urlsafe_b64decode(resto + "=" * (-len(resto) % 4)).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
    return None


def _credencial_de(perfil: str, nome: str) -> str:
    if perfil == "admin":
        return credenciais()["admin"]
    return motoristas().get(nome, "")


def emitir_token(perfil: str, nome: str | None = None) -> str:
    if perfil == "admin":
        nome = NOME_ADMIN
    else:
        nome = nome or NOME_MOTORISTA_PADRAO
    cred = _credencial_de(perfil, nome)
    campo = _campo_perfil(perfil, nome)
    corpo = f"{campo}.{int(time.time())}.{secrets.token_urlsafe(8)}"
    assinatura = _b64(hmac.new(_chave(campo, cred), corpo.encode(), hashlib.sha256).digest())
    return f"{corpo}.{assinatura}"


def validar_sessao(token: str | None) -> tuple[str, str] | None:
    """(perfil, nome) do token, ou None se for inválido, expirado ou de credencial antiga/removida."""
    if not token or token.count(".") != 3:
        return None
    campo, emitido, _aleatorio, assinatura = token.split(".")
    quem = _separar_campo(campo)
    if quem is None:
        return None
    perfil, nome = quem
    cred = _credencial_de(perfil, nome)
    if not cred:
        return None
    try:
        idade = time.time() - int(emitido)
    except ValueError:
        return None
    if idade < -300 or idade > DURACAO_SESSAO:
        return None
    corpo = token.rsplit(".", 1)[0]
    esperado = _b64(hmac.new(_chave(campo, cred), corpo.encode(), hashlib.sha256).digest())
    return quem if hmac.compare_digest(esperado, assinatura) else None


def validar_token(token: str | None) -> str | None:
    """Devolve o perfil do token (ver `validar_sessao` para o nome)."""
    quem = validar_sessao(token)
    return quem[0] if quem else None


# ---------------------------------------------------------------- login e tentativas
def limpar_falhas() -> None:
    with _trinco:
        _falhas.clear()
        _bloqueados.clear()


def segundos_bloqueado(origem: str) -> int:
    with _trinco:
        ate = _bloqueados.get(origem, 0)
        return max(0, int(ate - time.time()))


def identificar_credencial(origem: str, segredo: str) -> tuple[str, str] | None:
    """(perfil, nome) para a password/PIN indicada (tempo constante). Regista as falhas por origem."""
    tentativa = (segredo or "").strip()
    quem = None
    admin = credenciais()["admin"]
    if admin and hmac.compare_digest(tentativa.encode(), admin.encode()):
        quem = ("admin", NOME_ADMIN)  # o administrador tem prioridade
    for nome, guardado in motoristas().items():
        if _pin_confere(tentativa, guardado) and quem is None:
            quem = ("motorista", nome)
    agora = time.time()
    with _trinco:
        if quem:
            _falhas.pop(origem, None)
            return quem
        recentes = [t for t in _falhas.get(origem, []) if agora - t < JANELA_FALHAS]
        recentes.append(agora)
        _falhas[origem] = recentes
        if len(recentes) >= MAX_FALHAS:
            _bloqueados[origem] = agora + BLOQUEIO
            _falhas.pop(origem, None)
    return None


def verificar_credencial(origem: str, segredo: str) -> str | None:
    quem = identificar_credencial(origem, segredo)
    return quem[0] if quem else None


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


def sessao_do_pedido(request) -> tuple[str, str] | None:
    """(perfil, nome) autenticado; com a autenticação desligada todos são o administrador."""
    if not ativa():
        return "admin", NOME_ADMIN
    return validar_sessao(token_do_pedido(request))


def perfil_do_pedido(request) -> str | None:
    quem = sessao_do_pedido(request)
    return quem[0] if quem else None
