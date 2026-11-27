"""Autenticação com três perfis: admin (acesso total), contabilidade e motorista.

- Utilizadores na tabela `utilizadores` (gerida em Definições): perfil, credencial (password ou PIN, sempre
  em hash PBKDF2), viaturas permitidas, estado ativo e `token_version`.
- O `.env` continua a funcionar como arranque/recurso: KAVENTRA_ADMIN_PASSWORD (administrador "Admin"),
  KAVENTRA_DRIVER_PIN e KAVENTRA_DRIVER_PINS (motoristas). Estes utilizadores "virtuais" não têm linha na
  base de dados: para os revogar muda-se o `.env`.
- Sem password de administrador (nem administrador na base de dados) a autenticação fica desligada
  (uso só em rede local).
- A sessão é um token assinado (HMAC) num cookie HttpOnly de longa duração. Para utilizadores da base de dados
  o token leva o `id` e a `token_version`; **em cada pedido** confirma-se que o utilizador continua ativo e
  que a versão coincide, por isso mudar o PIN, desativar ou "Terminar Sessões" expulsa os telemóveis logo
  no pedido seguinte.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
import sqlite3
import threading
import time

from . import config
from . import database as db

COOKIE = "kaventra_sessao"
DURACAO_SESSAO = 180 * 24 * 3600  # 180 dias
PERFIS = ("admin", "contabilidade", "motorista")
NOME_ADMIN = "Admin"
NOME_MOTORISTA_PADRAO = "Motorista"  # KAVENTRA_DRIVER_PIN (um só PIN, sem nome)
PREFIXO_HASH = "pbkdf2$"
TODAS_VIATURAS = "*"

# Proteção contra tentativas repetidas (o PIN é curto e o servidor está na Internet)
MAX_FALHAS = 8
JANELA_FALHAS = 15 * 60
BLOQUEIO = 15 * 60

_override: dict | None = None
_falhas: dict[str, list[float]] = {}
_bloqueados: dict[str, float] = {}
_trinco = threading.Lock()

ROTAS_PUBLICAS = {"/api/health", "/api/login", "/api/logout", "/api/sessao", "/api/auth/perfis"}
TABELAS_MOTORISTA = {"gasoleo", "oficina", "outros_gastos"}
GET_MOTORISTA = {"/api/config", "/api/viaturas", "/api/meus-registos", "/api/periodos-fechados",
                 "/api/motorista/painel"}

# v6.14: preferências do próprio utilizador, permitidas a todos os perfis autenticados
ROTAS_PROPRIAS = {("PATCH", "/api/utilizadores/me/interface")}

# Contabilidade: lê tudo menos estas áreas (administração) e só escreve nestas operações
GET_BLOQUEADO_CONTABILIDADE = ("/api/utilizadores", "/api/auditoria", "/api/backups",
                               "/api/backup", "/api/demo", "/api/acesso")
ESCRITA_CONTABILIDADE = (
    ("POST", re.compile(r"^/api/importar/extrato/(analisar|confirmar)$")),
    ("POST", re.compile(r"^/api/faturacao/saft/(analisar|importar)$")),
    ("POST", re.compile(r"^/api/faturacao/\d+/pagar$")),
    ("POST", re.compile(r"^/api/faturacao/pagar-todas$")),
    ("POST", re.compile(r"^/api/registos/(oficina|outros_gastos)/\d+/pagar$")),  # v6.12: pagamento a fornecedor
    ("POST", re.compile(r"^/api/registos/(oficina|outros_gastos)/\d+/comprovativo$")),
    ("POST", re.compile(r"^/api/registos/(gasoleo|oficina|outros_gastos)/\d+/confirmar$")),  # conferir o registo
    ("PUT", re.compile(r"^/api/registos/(oficina|outros_gastos)/\d+$")),  # só o estado e-Fatura (ver main.py)
)
# Campos que a contabilidade pode alterar numa despesa já lançada (nunca os valores S/IVA)
CAMPOS_EDITAVEIS_CONTABILIDADE = {"estado_efatura"}


# ---------------------------------------------------------------- credenciais do .env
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


def hash_pin(pin: str) -> str:
    """Hash de PIN/password para guardar na base de dados (PBKDF2 com sal aleatório)."""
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


def nomes_motoristas_env() -> list[str]:
    return list(_motoristas_env())


def nomes_reservados() -> set[str]:
    """Nomes que um utilizador da base de dados não pode usar (já existem no .env)."""
    return {NOME_ADMIN.lower()} | {n.lower() for n in _motoristas_env()}


# ---------------------------------------------------------------- utilizadores na base de dados
def _consultar(sql: str, params: tuple = ()) -> list[dict]:
    """Leitura rápida e independente (cada pedido autenticado confirma o utilizador na base de dados)."""
    caminho = db.db_path()
    if not caminho.exists():
        return []
    try:
        con = sqlite3.connect(caminho, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, params)]
        finally:
            con.close()
    except sqlite3.Error:
        return []


_COLUNAS = "id, nome, perfil, credencial_hash, viaturas_permitidas, ativo, token_version"


def utilizadores_ativos() -> list[dict]:
    return _consultar(f"SELECT {_COLUNAS} FROM utilizadores WHERE ativo = 1 ORDER BY id")


def utilizador_por_id(uid: int) -> dict | None:
    linhas = _consultar(f"SELECT {_COLUNAS} FROM utilizadores WHERE id = ?", (uid,))
    return linhas[0] if linhas else None


def utilizador_por_nome(nome: str) -> dict | None:
    linhas = _consultar(f"SELECT {_COLUNAS} FROM utilizadores WHERE nome = ? COLLATE NOCASE", (nome,))
    return linhas[0] if linhas else None


def pin_em_uso(pin: str, ignorar_id: int | None = None) -> bool:
    """A credencial já pertence a outro utilizador, a um motorista do .env ou ao administrador do .env?"""
    admin = credenciais()["admin"]
    if admin and hmac.compare_digest(pin.encode(), admin.encode()):
        return True
    if any(hmac.compare_digest(pin.encode(), g.encode()) for g in _motoristas_env().values()):
        return True
    return any(_pin_confere(pin, u["credencial_hash"]) for u in utilizadores_ativos() if u["id"] != ignorar_id)


def ativa() -> bool:
    """Autenticação ligada? Exige password de administrador no .env ou um administrador ativo na base de dados."""
    if credenciais()["admin"]:
        return True
    return bool(_consultar("SELECT 1 FROM utilizadores WHERE ativo = 1 AND perfil = 'admin' LIMIT 1"))


def viaturas_permitidas(valor: str | None) -> set[str] | None:
    """None = todas as viaturas; senão o conjunto de matrículas permitidas."""
    texto = (valor or TODAS_VIATURAS).strip()
    if texto in ("", TODAS_VIATURAS):
        return None
    return {db.normalizar_matricula(m) for m in texto.split(",") if m.strip()}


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


def _chave(campo: str, credencial: str) -> bytes:
    return hmac.new(_segredo(), f"{campo}:{credencial}".encode(), hashlib.sha256).digest()


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


# ---------------------------------------------------------------- tokens
def _sessao(perfil: str, nome: str, uid: int | None = None, viaturas: str = TODAS_VIATURAS) -> dict:
    return {"perfil": perfil, "nome": nome, "id": uid, "viaturas": viaturas}


def _campo_env(perfil: str, nome: str) -> str:
    """Campo do token dos utilizadores do .env: 'admin', 'motorista' ou 'motorista:<nome em base64>'."""
    if perfil == "motorista" and nome != NOME_MOTORISTA_PADRAO:
        return "motorista:" + _b64(nome.encode("utf-8"))
    return perfil


def _campo_bd(u: dict) -> str:
    return f"u:{u['id']}:{u['token_version']}"


def emitir_token_de(u: dict) -> str:
    """Token para um utilizador da base de dados (dict de `utilizador_por_*`)."""
    campo = _campo_bd(u)
    corpo = f"{campo}.{int(time.time())}.{secrets.token_urlsafe(8)}"
    assinatura = _b64(hmac.new(_chave(campo, u["credencial_hash"]), corpo.encode(), hashlib.sha256).digest())
    return f"{corpo}.{assinatura}"


def emitir_token(perfil: str, nome: str | None = None) -> str:
    """Token para o administrador/motorista do .env ou, se o nome existir na base de dados, para esse utilizador."""
    if perfil == "admin" and credenciais()["admin"] and nome in (None, NOME_ADMIN):
        nome, cred = NOME_ADMIN, credenciais()["admin"]
    elif perfil == "motorista" and (nome or NOME_MOTORISTA_PADRAO) in _motoristas_env():
        nome = nome or NOME_MOTORISTA_PADRAO
        cred = _motoristas_env()[nome]
    else:
        u = utilizador_por_nome(nome or "")
        if u is None or u["perfil"] != perfil:
            raise LookupError("Utilizador desconhecido")
        return emitir_token_de(u)
    campo = _campo_env(perfil, nome)
    corpo = f"{campo}.{int(time.time())}.{secrets.token_urlsafe(8)}"
    assinatura = _b64(hmac.new(_chave(campo, cred), corpo.encode(), hashlib.sha256).digest())
    return f"{corpo}.{assinatura}"


def _validar_env(campo: str, corpo: str, assinatura: str) -> dict | None:
    base, _, resto = campo.partition(":")
    if base == "admin" and not resto:
        perfil, nome, cred = "admin", NOME_ADMIN, credenciais()["admin"]
    elif base == "motorista":
        if not resto:
            nome = NOME_MOTORISTA_PADRAO
        else:
            try:
                nome = base64.urlsafe_b64decode(resto + "=" * (-len(resto) % 4)).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return None
        perfil, cred = "motorista", _motoristas_env().get(nome, "")
    else:
        return None
    if not cred:
        return None
    esperado = _b64(hmac.new(_chave(campo, cred), corpo.encode(), hashlib.sha256).digest())
    return _sessao(perfil, nome) if hmac.compare_digest(esperado, assinatura) else None


def _validar_bd(campo: str, corpo: str, assinatura: str) -> dict | None:
    partes = campo.split(":")
    if len(partes) != 3 or not (partes[1].isdigit() and partes[2].isdigit()):
        return None
    u = utilizador_por_id(int(partes[1]))
    # revogação instantânea: utilizador desativado/apagado ou token_version diferente
    if u is None or not u["ativo"] or u["token_version"] != int(partes[2]):
        return None
    esperado = _b64(hmac.new(_chave(campo, u["credencial_hash"]), corpo.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(esperado, assinatura):
        return None
    return _sessao(u["perfil"], u["nome"], u["id"], u["viaturas_permitidas"] or TODAS_VIATURAS)


def validar_sessao_completa(token: str | None) -> dict | None:
    """{perfil, nome, id, viaturas} do token, ou None se for inválido, expirado, revogado ou desativado."""
    if not token or token.count(".") != 3:
        return None
    campo, emitido, _aleatorio, assinatura = token.split(".")
    try:
        idade = time.time() - int(emitido)
    except ValueError:
        return None
    if idade < -300 or idade > DURACAO_SESSAO:
        return None
    corpo = token.rsplit(".", 1)[0]
    if campo.startswith("u:"):
        return _validar_bd(campo, corpo, assinatura)
    return _validar_env(campo, corpo, assinatura)


def validar_sessao(token: str | None) -> tuple[str, str] | None:
    """(perfil, nome) do token, ou None."""
    s = validar_sessao_completa(token)
    return (s["perfil"], s["nome"]) if s else None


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


def perfis_publicos() -> list[dict]:
    """Lista pública para o ecrã de login: só `id`, `nome` e `perfil` dos utilizadores ativos da base de dados.

    Nunca devolve credenciais, hashes, viaturas nem dados do `.env` (as credenciais do `.env` são só arranque/recurso
    e entram pela opção «outro acesso», sem aparecerem aqui)."""
    return [{"id": u["id"], "nome": u["nome"], "perfil": u["perfil"]} for u in utilizadores_ativos()]


def identificar_utilizador(origem: str, segredo: str, utilizador_id: int | None = None) -> dict | None:
    """Utilizador (dict `_sessao` + 'bd' com a linha da base de dados, se existir) para a password/PIN.

    Com `utilizador_id` a credencial só é comparada com esse utilizador (ativo) da base de dados; sem ele, procura
    entre todos (recurso/.env). Percorre sempre todos os candidatos, para o tempo de resposta não revelar qual
    falhou. Regista as falhas por origem."""
    tentativa = (segredo or "").strip()
    quem = None
    if utilizador_id is not None:
        alvo = next((u for u in utilizadores_ativos() if u["id"] == utilizador_id), None)
        confere = _pin_confere(tentativa, alvo["credencial_hash"] if alvo else PREFIXO_HASH + "00$00")
        if alvo and confere:
            quem = {**_sessao(alvo["perfil"], alvo["nome"], alvo["id"], alvo["viaturas_permitidas"] or TODAS_VIATURAS), "bd": alvo}
        return _registar_tentativa(origem, quem)
    admin = credenciais()["admin"]
    if admin and hmac.compare_digest(tentativa.encode(), admin.encode()):
        quem = _sessao("admin", NOME_ADMIN)  # o administrador do .env tem prioridade
    for u in utilizadores_ativos():
        if _pin_confere(tentativa, u["credencial_hash"]) and quem is None:
            quem = {**_sessao(u["perfil"], u["nome"], u["id"], u["viaturas_permitidas"] or TODAS_VIATURAS), "bd": u}
    for nome, pin in _motoristas_env().items():
        if hmac.compare_digest(tentativa.encode(), pin.encode()) and quem is None:
            quem = _sessao("motorista", nome)
    return _registar_tentativa(origem, quem)


def _registar_tentativa(origem: str, quem: dict | None) -> dict | None:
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


def identificar_credencial(origem: str, segredo: str) -> tuple[str, str] | None:
    """(perfil, nome) para a password/PIN indicada."""
    u = identificar_utilizador(origem, segredo)
    return (u["perfil"], u["nome"]) if u else None


def token_para(u: dict) -> str:
    """Token de sessão para o resultado de `identificar_utilizador`."""
    return emitir_token_de(u["bd"]) if u.get("bd") else emitir_token(u["perfil"], u["nome"])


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


# v6.17: cabeçalhos que só aparecem em pedidos vindos do túnel (Cloudflare/Tailscale Funnel)
CABECALHOS_TUNEL = ("cf-connecting-ip", "cf-ray", "cf-visitor", "tailscale-funnel-request", "tailscale-user-login")
CABECALHOS_ENCAMINHAMENTO = ("x-forwarded-for", "x-real-ip")


def ip_rede_local(ip: str | None) -> bool:
    """127.0.0.1/::1 (o próprio PC) ou rede local 192.168.* / 10.*."""
    try:
        endereco = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    if getattr(endereco, "ipv4_mapped", None):
        endereco = endereco.ipv4_mapped
    if endereco.is_loopback:
        return True
    return endereco.version == 4 and (endereco in ipaddress.ip_network("192.168.0.0/16")
                                      or endereco in ipaddress.ip_network("10.0.0.0/8"))


def _do_proprio_pc(request, cliente: str | None) -> bool:
    """Ligação do PC servidor a si próprio por um endereço seu (p. ex. o IP Tailscale 100.x deste PC):
    a origem é igual ao endereço local da ligação, o que nenhum outro aparelho da tailnet consegue ter."""
    servidor = getattr(request, "scope", {}).get("server")
    return bool(cliente) and bool(servidor) and cliente == servidor[0]


def pedido_rede_local(request) -> bool:
    """True só se o pedido vem do PC servidor ou da rede local, nunca através do túnel externo.
    Os túneis ligam-se ao servidor a partir de 127.0.0.1, por isso os cabeçalhos do túnel decidem."""
    if any(request.headers.get(cab) for cab in CABECALHOS_TUNEL):
        return False
    cliente = request.client.host if request.client else None
    if not (ip_rede_local(cliente) or _do_proprio_pc(request, cliente)):
        return False
    for cab in CABECALHOS_ENCAMINHAMENTO:
        valor = request.headers.get(cab)
        if valor and not all(ip_rede_local(parte) for parte in valor.split(",")):
            return False
    return True


def pedido_https(request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


def token_do_pedido(request) -> str | None:
    cab = request.headers.get("authorization", "")
    if cab.lower().startswith("bearer "):
        return cab[7:].strip()
    return request.cookies.get(COOKIE)


# ---------------------------------------------------------------- permissões
def motorista_pode(metodo: str, caminho: str) -> bool:
    """Nível de rota do motorista; o dono, as 24 h e a matrícula confirmam-se no endpoint."""
    if metodo == "GET" and caminho in GET_MOTORISTA:
        return True
    partes = caminho.strip("/").split("/")
    # v6.8: conta-quilómetros das viaturas permitidas (ler a última leitura e «Atualizar Km»; o endpoint confirma a matrícula)
    if partes[:2] == ["api", "viaturas"] and len(partes) == 4 and partes[3] == "km" and metodo in ("GET", "PATCH"):
        return True
    if partes[:2] == ["api", "registos"] and len(partes) >= 3 and partes[2] in TABELAS_MOTORISTA:
        if metodo == "POST":
            if len(partes) == 3:
                return True
            # Fotografia de um registo acabado de criar (o endpoint confirma que é do motorista)
            return len(partes) == 5 and partes[3].isdigit() and partes[4] == "comprovativo"
        # Correção própria: ler/editar/apagar um registo (o endpoint exige dono, 24 h e e-Fatura não confirmada)
        if metodo in ("GET", "PUT", "DELETE") and len(partes) == 4 and partes[3].isdigit():
            return True
    return False


def contabilidade_pode(metodo: str, caminho: str) -> bool:
    """Contabilidade: lê tudo menos administração; escreve só nas operações da lista."""
    if metodo == "GET":
        return not any(caminho == p or caminho.startswith(p + "/") for p in GET_BLOQUEADO_CONTABILIDADE)
    return any(m == metodo and r.match(caminho) for m, r in ESCRITA_CONTABILIDADE)


def perfil_pode(perfil: str, metodo: str, caminho: str) -> bool:
    if perfil == "admin":
        return True
    if (metodo, caminho) in ROTAS_PROPRIAS and perfil in ("contabilidade", "motorista"):
        return True
    if perfil == "contabilidade":
        return contabilidade_pode(metodo, caminho)
    if perfil == "motorista":
        return motorista_pode(metodo, caminho)
    return False


def sessao_completa_do_pedido(request) -> dict | None:
    """Sessão autenticada; com a autenticação desligada todos são o administrador."""
    if not ativa():
        return _sessao("admin", NOME_ADMIN)
    return validar_sessao_completa(token_do_pedido(request))


def sessao_do_pedido(request) -> tuple[str, str] | None:
    """(perfil, nome) autenticado; com a autenticação desligada todos são o administrador "Admin"."""
    s = sessao_completa_do_pedido(request)
    return (s["perfil"], s["nome"]) if s else None


def perfil_do_pedido(request) -> str | None:
    quem = sessao_do_pedido(request)
    return quem[0] if quem else None
