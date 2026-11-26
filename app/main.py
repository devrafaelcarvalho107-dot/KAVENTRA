"""API FastAPI do KAVENTRA (serve também o frontend PWA)."""
from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
import re
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import auditoria
from . import auth
from . import backup_zip
from . import contabilidade
from . import custos_fixos
from . import database as db
from . import demo
from . import empresa
from . import excel
from . import extratos
from . import fiscal
from . import isp
from . import importacao
from . import manutencao
from . import odometro
from . import periodos
from . import qr_at
from . import relatorios as rel
from . import rgpd
from . import saft
from . import tunel
from . import zerar
from .calculos import (
    TAXA_IVA_PADRAO,
    completar_valores,
    parse_data,
    parse_km,
    parse_numero,
)
from .rede import ip_local

STATIC_DIR = db.BASE_DIR / "static"
EXTENSOES_COMPROVATIVO = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".pdf"}
MAX_UPLOAD = 20 * 1024 * 1024  # 20 MB
MAX_SAFT = 50 * 1024 * 1024  # 50 MB
UUID_VALIDO = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
CAMPOS_NUMERICOS = ("valor_sem_iva", "valor_final", "taxa_iva", "quantidade", "preco_base", "preco_acordado")

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/heic", ".heic")


# ---------------------------------------------------------------- arranque
async def _ciclo_backups() -> None:
    """Verifica de hora a hora; cria no máximo um backup por dia."""
    while True:
        try:
            destino = await asyncio.to_thread(db.fazer_backup)
            if destino:
                print(f"[KAVENTRA] Backup criado: {destino.name}")
        except Exception as exc:  # noqa: BLE001 - nunca deixar o ciclo morrer
            print(f"[KAVENTRA] Erro ao criar backup: {exc}")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.inicializar()
    tarefa = asyncio.create_task(_ciclo_backups())
    try:
        yield
    finally:
        tarefa.cancel()


app = FastAPI(title="KAVENTRA", version="6.17.0", lifespan=lifespan)


@app.middleware("http")
async def _controlo_acesso(request: Request, call_next):
    """Toda a API exige sessão, exceto login/health. O motorista só tem acesso a uma lista curta."""
    caminho = request.url.path
    autenticado = caminho.startswith("/api/") and caminho not in auth.ROTAS_PUBLICAS
    if autenticado:
        # Em CADA pedido: o utilizador tem de continuar ativo e a token_version tem de coincidir (revogação instantânea)
        sessao_ = auth.sessao_completa_do_pedido(request)
        if sessao_ is None:
            return JSONResponse(status_code=401, content={"detail": "Sessão expirada. Entre de novo."})
        request.state.perfil = sessao_["perfil"]
        request.state.utilizador = sessao_["nome"]
        request.state.uid = sessao_["id"]
        request.state.viaturas = sessao_["viaturas"]
        if not auth.perfil_pode(sessao_["perfil"], request.method, caminho):
            if request.method != "GET":
                auditoria.registar(sessao_["nome"], sessao_["perfil"], "ACESSO_NEGADO",
                                   detalhes={"metodo": request.method, "rota": caminho}, ip=auth.origem_pedido(request))
            return JSONResponse(status_code=403, content={"detail": "Sem permissão para esta operação"})
    resposta = await call_next(request)
    if caminho.startswith("/api/") and "cache-control" not in resposta.headers:
        resposta.headers["Cache-Control"] = "no-store"
    if autenticado and request.method in ("POST", "PUT", "PATCH", "DELETE") and resposta.status_code < 400:
        _auditar_pedido(request, caminho)
    return resposta


def _auditar_pedido(request: Request, caminho: str) -> None:
    """Auditoria de todas as alterações bem-sucedidas; os handlers podem acrescentar `request.state.audit`."""
    if auditoria.SEM_REGISTO.match(caminho):
        return
    extra = getattr(request.state, "audit", None) or {}
    tabela, registo_id = auditoria.alvo_do_caminho(caminho)
    detalhes = {"metodo": request.method, "rota": caminho, **(extra.get("detalhes") or {})}
    auditoria.registar(
        _utilizador(request), _perfil(request), extra.get("acao") or auditoria.acao_do_pedido(request.method, caminho),
        extra.get("tabela") or tabela, extra.get("registo_id") or registo_id, detalhes, auth.origem_pedido(request),
    )


def _anotar(request: Request, **dados) -> None:
    """Acrescenta informação à linha de auditoria deste pedido (acao, tabela, registo_id, detalhes)."""
    atual = getattr(request.state, "audit", None) or {}
    if "detalhes" in dados:
        dados["detalhes"] = {**(atual.get("detalhes") or {}), **dados["detalhes"]}
    request.state.audit = {**atual, **dados}


def _perfil(request: Request) -> str:
    return getattr(request.state, "perfil", "admin")


def _utilizador(request: Request) -> str:
    """Nome de quem fez o pedido (Admin ou o utilizador autenticado), para o campo registado_por."""
    return getattr(request.state, "utilizador", None) or "Admin"


def _viaturas_do_pedido(request: Request) -> set[str] | None:
    """Matrículas que o utilizador pode usar (None = todas). Só o motorista é limitado."""
    if _perfil(request) != "motorista":
        return None
    return auth.viaturas_permitidas(getattr(request.state, "viaturas", auth.TODAS_VIATURAS))


@contextmanager
def conexao():
    con = db.ligar()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


@app.exception_handler(ValueError)
async def _erro_valor(_request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(odometro.KmSuspeito)
async def _erro_km(_request: Request, exc: odometro.KmSuspeito):
    """Quilometragem suspeita: 400 com a leitura anterior, para o formulário pedir confirmação (forcar_km)."""
    return JSONResponse(status_code=400, content={"detail": str(exc), "km_suspeito": True, "km": exc.km,
                                                  "anterior": exc.anterior})


@app.exception_handler(periodos.PeriodoFechado)
async def _erro_periodo_fechado(_request: Request, exc: periodos.PeriodoFechado):
    """v6.12: escrita num mês fechado para contabilidade."""
    return JSONResponse(status_code=403, content={"detail": str(exc), "periodo": exc.periodo,
                                                  "periodo_fechado": True})


@app.exception_handler(RequestValidationError)
async def _erro_validacao(_request: Request, exc: RequestValidationError):
    campos = []
    for e in exc.errors():
        loc = [str(p) for p in e.get("loc", ()) if p not in ("query", "body", "path")]
        if loc and loc[0] not in campos:
            campos.append(loc[0])
    detalhe = "Pedido inválido: verifique " + (", ".join(campos) if campos else "os dados enviados")
    return JSONResponse(status_code=422, content={"detail": detalhe})


@app.exception_handler(Exception)
async def _erro_inesperado(request: Request, exc: Exception):
    """Nunca devolver um traceback: regista no log do servidor e responde com uma mensagem clara."""
    # o logger "kaventra" escreve em dados/servidor.log (vigilante); logging nunca lança, mesmo sem consola (pythonw)
    logging.getLogger("kaventra").error("Erro não tratado em %s %s: %r", request.method, request.url.path, exc,
                                        exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Erro interno do servidor. Tente de novo; se persistir, contacte o administrador."})


@app.exception_handler(LookupError)
async def _erro_nao_encontrado(_request: Request, exc: LookupError):
    return JSONResponse(status_code=404, content={"detail": str(exc) or "Não encontrado"})


@app.exception_handler(sqlite3.IntegrityError)
async def _erro_integridade(_request: Request, exc: sqlite3.IntegrityError):
    msg = str(exc)
    if "FOREIGN KEY" in msg:
        msg = "Operação inválida: matrícula inexistente ou com registos associados"
    elif "CHECK" in msg:
        msg = "Um dos valores indicados não é permitido"
    elif "UNIQUE" in msg:
        msg = "Já existe um registo com esse identificador"
    return JSONResponse(status_code=400, content={"detail": msg})


def _tabela(tabela: str) -> dict:
    if tabela not in rel.TABELAS:
        raise HTTPException(404, "Tipo de registo desconhecido")
    return rel.TABELAS[tabela]


def _inteiro(valor, nome: str) -> int | None:
    """Inteiro vindo do corpo JSON (vazio = None); mensagem em português se não for um número inteiro."""
    n = parse_numero(valor) if valor not in (None, "") else None
    if n is None:
        return None
    if n != int(n):
        raise ValueError(f"O campo {nome} tem de ser um número inteiro")
    return int(n)


def _texto(valor) -> str | None:
    if valor is None:
        return None
    s = str(valor).strip()
    return s or None


# ---------------------------------------------------------------- sessão
@app.get("/api/health")
def health():
    return {"ok": True, "app": "KAVENTRA"}


def _chave_modo_env(quem: dict) -> str:
    """Utilizadores do .env (sem linha em `utilizadores`): a preferência fica em `configuracoes`."""
    return f"modo_interface_env:{quem['perfil']}:{quem['nome']}"


def _modo_interface(con: sqlite3.Connection, quem: dict) -> str:
    """Interface preferida (v6.14): 'simples' (Modo Dia a Dia, por omissão) ou 'avancado'."""
    if quem.get("id"):
        row = con.execute("SELECT modo_interface FROM utilizadores WHERE id = ?", (quem["id"],)).fetchone()
        valor = row["modo_interface"] if row else None
    else:
        row = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (_chave_modo_env(quem),)).fetchone()
        valor = row["valor"] if row else None
    return valor if valor in db.MODOS_INTERFACE else "simples"


def _matricula_habitual(con: sqlite3.Connection, quem: dict | None) -> str:
    """v6.16: camião pré-selecionado no registo guiado (definido pelo admin); vazio para os utilizadores do .env."""
    if not quem or not quem.get("id"):
        return ""
    row = con.execute("SELECT matricula_habitual FROM utilizadores WHERE id = ?", (quem["id"],)).fetchone()
    return (row["matricula_habitual"] or "") if row else ""


@app.get("/api/sessao")
def sessao(request: Request):
    quem = auth.sessao_completa_do_pedido(request)
    resposta = {"auth_ativa": auth.ativa(), "perfil": quem["perfil"] if quem else None}
    if quem:
        resposta["nome"] = quem["nome"]
        with conexao() as con:
            resposta["modo_interface"] = _modo_interface(con, quem)
            resposta["matricula_habitual"] = _matricula_habitual(con, quem)
        if quem["perfil"] == "motorista":
            resposta["viaturas_permitidas"] = quem["viaturas"]
    return resposta


@app.get("/api/auth/perfis")
def perfis_login():
    """Público (ecrã de login): só id, nome e perfil dos utilizadores ativos, e a denominação/NIF da empresa.
    Nunca credenciais."""
    with conexao() as con:
        dados_empresa = empresa.publico(con)
    return {"auth_ativa": auth.ativa(), "perfis": auth.perfis_publicos(), "empresa": dados_empresa}


def _bloqueado(espera: int) -> JSONResponse:
    texto = f"Demasiadas tentativas. Tente de novo dentro de {espera} s." if espera < 120 \
        else f"Demasiadas tentativas. Tente de novo dentro de {espera // 60 + 1} min."
    return JSONResponse({"detail": texto, "segundos": espera}, status_code=429, headers={"Retry-After": str(espera)})


@app.post("/api/login")
def login(request: Request, dados: dict = Body(...)):
    """Corpo: {password, utilizador_id?}. Com `utilizador_id` valida só esse utilizador (escolhido no ecrã de login);
    sem ele aceita qualquer credencial (recurso, ex. administrador do .env)."""
    if not auth.ativa():
        with conexao() as con:
            modo = _modo_interface(con, auth.sessao_completa_do_pedido(request))
        return {"perfil": "admin", "nome": auth.NOME_ADMIN, "auth_ativa": False, "modo_interface": modo,
                "matricula_habitual": ""}
    origem = auth.origem_pedido(request)
    espera = auth.segundos_bloqueado(origem)
    if espera:
        return _bloqueado(espera)
    uid = _inteiro(dados.get("utilizador_id"), "utilizador")
    quem = auth.identificar_utilizador(origem, str(dados.get("password") or ""), uid)
    if not quem:
        auditoria.registar("?", None, "LOGIN_FALHADO", ip=origem)
        espera = auth.segundos_bloqueado(origem)  # esta falha pode ter ativado o bloqueio
        if espera:
            return _bloqueado(espera)
        raise HTTPException(401, "Credencial incorreta. Verifique e tente de novo.")
    with conexao() as con:
        modo = _modo_interface(con, quem)
        habitual = _matricula_habitual(con, quem)
    resposta = JSONResponse({"perfil": quem["perfil"], "nome": quem["nome"], "auth_ativa": True,
                             "modo_interface": modo, "matricula_habitual": habitual})
    resposta.set_cookie(
        auth.COOKIE, auth.token_para(quem), max_age=auth.DURACAO_SESSAO, httponly=True,
        samesite="lax", secure=auth.pedido_https(request), path="/",
    )
    auditoria.registar(quem["nome"], quem["perfil"], "LOGIN", ip=origem)
    return resposta


@app.post("/api/logout")
def logout():
    resposta = JSONResponse({"ok": True})
    resposta.delete_cookie(auth.COOKIE, path="/")
    return resposta


@app.get("/api/acesso")
def acesso():
    """Endereços para ligar telemóveis (rede local e Internet) com o código QR."""
    estado = tunel.estado()
    url_rede = f"http://{ip_local()}:8000"
    url = estado.get("url") or url_rede
    return {**estado, "url_rede": url_rede, "url_qr": url, "qr_svg": tunel.qr_svg(url)}


# ---------------------------------------------------------------- configuração
# v6.16: rótulos do seletor do âmbito do IVA (o valor gravado continua a ser o código)
ROTULOS_AMBITO = {"nacional": "Nacional (PT)", "ue_estrangeiro": "Internacional / UE",
                  "isento_intracomunitario": "Internacional / UE (isento intracomunitário)"}


@app.get("/api/config")
def config():
    with conexao() as con:
        dados_empresa = empresa.ler(con)
    return {
        "empresa": dados_empresa,
        "produtos": list(db.PRODUTOS),
        "estados_oficina": list(db.ESTADOS_OFICINA),
        "categorias_outros": list(db.CATEGORIAS_OUTROS),
        "categorias_fixos": list(db.CATEGORIAS_FIXOS),
        "categorias_fixos_antigas": list(db.CATEGORIAS_FIXOS_ANTIGAS),
        "regras_custos_fixos": custos_fixos.REGRAS,
        "estados_pagamento": list(db.ESTADOS_PAGAMENTO),
        "estados_pagamento_despesa": list(db.ESTADOS_PAGAMENTO_DESPESA),
        "prazo_pagamento_padrao": db.PRAZO_PAGAMENTO_PADRAO,
        "servicos_manutencao": list(manutencao.SERVICOS_SUGERIDOS),
        "tipos_extrato": {k: v["nome"] for k, v in extratos.TIPOS.items()},
        "estados_outros": list(db.ESTADOS_OUTROS),
        "tipos_viatura": list(db.TIPOS_VIATURA),
        "prestacoes_iuc": list(db.PRESTACOES_IUC),
        "estados_iuc": list(db.ESTADOS_IUC),
        "taxa_iva_padrao": TAXA_IVA_PADRAO,
        "ambitos_despesa": list(db.AMBITOS_DESPESA),
        "ambitos_faturacao": list(db.AMBITOS_FATURACAO),
        "rotulos_opcoes": dict(ROTULOS_AMBITO),
        "matricula_geral": db.MATRICULA_GERAL,
        "url_rede": f"http://{ip_local()}:8000",
    }


# ---------------------------------------------------------------- dados da empresa (v6.13)
@app.get("/api/empresa")
def ler_empresa():
    with conexao() as con:
        return empresa.ler(con)


@app.put("/api/empresa")
def guardar_empresa(request: Request, dados: dict = Body(...)):
    """Só admin (a contabilidade e o motorista não escrevem nesta rota). Valida tudo antes de gravar."""
    with conexao() as con:
        antes = empresa.ler(con)
        depois = empresa.guardar(con, dados)
        mudancas = {c: {"antes": antes[c], "depois": v} for c, v in depois.items() if antes[c] != v}
        _anotar(request, acao="EDITAR_EMPRESA", tabela="configuracoes", detalhes={"alteracoes": mudancas})
        return depois


# ---------------------------------------------------------------- viaturas
CAMPOS_FISCAIS_VIATURA = ("tipo_viatura", "mes_matricula", "valor_iuc_anual",
                          "peso_bruto_kg", "cartao_frota_ativo", "custo_aquisicao", "tipo_motorizacao")


@app.get("/api/viaturas")
def listar_viaturas(request: Request):
    contagens = " + ".join(
        f"(SELECT COUNT(*) FROM {t} x WHERE x.matricula = v.matricula)" for t in rel.TABELAS
    )
    with conexao() as con:
        rows = con.execute(
            f"SELECT v.matricula, v.descricao, v.ativa, v.demo, {', '.join('v.' + c for c in db.PRAZOS_VIATURA)}, "
            f"{', '.join('v.' + c for c in CAMPOS_FISCAIS_VIATURA)}, "
            "v.km_atual, v.km_atualizado_em, v.km_origem, "
            f"{contagens} AS n_registos "
            "FROM viaturas v ORDER BY v.matricula = ?, v.ativa DESC, v.matricula",
            (db.MATRICULA_GERAL,),
        ).fetchall()
        admin = _perfil(request) in ("admin", "contabilidade")  # vêem a frota completa
        permitidas = _viaturas_do_pedido(request)
        if _perfil(request) == "motorista":
            # o motorista só vê as suas matrículas ('*' = todas as ativas, sem GERAL)
            rows = [r for r in rows if r["ativa"] and r["matricula"] != db.MATRICULA_GERAL
                    and (permitidas is None or r["matricula"] in permitidas)]
    out = []
    for r in rows:
        d = {**dict(r), "ativa": bool(r["ativa"]), "demo": bool(r["demo"]), "geral": r["matricula"] == db.MATRICULA_GERAL}
        # v6.8: km guardado na viatura (maior leitura válida). O motorista não o recebe na lista: o formulário
        # pede só a leitura anterior da viatura escolhida (GET /api/viaturas/{matricula}/km)
        if not admin:
            for c in ("km_atual", "km_atualizado_em", "km_origem"):
                d.pop(c, None)
        elif d["geral"]:
            d.update(km_atual=None, km_atualizado_em=None, km_origem=None)
        else:
            d["km_atual"] = d["km_atual"] or None
        d["tipo_viatura"] = d["tipo_viatura"] or db.TIPO_VIATURA_PADRAO
        # v6.12: estado de cada documento (Em dia / Expira em X dias / Caducado há X dias)
        d["validades"] = {} if d["geral"] else {
            c: rel.estado_validade(d[c]) for c in db.PRAZOS_VIATURA if d.get(c)}
        d["cartao_frota_ativo"] = bool(d["cartao_frota_ativo"]) if d["cartao_frota_ativo"] is not None else True
        d["tipo_motorizacao"] = d["tipo_motorizacao"] or "combustao"
        if not admin:  # o motorista não precisa de valores de impostos
            d.pop("valor_iuc_anual", None)
            d.pop("custo_aquisicao", None)
        out.append(d)
    return out


def _campos_fiscais(dados: dict, atual=None) -> dict:
    """Tipo de viatura (dedução do IVA do gasóleo), mês da matrícula e valor anual do IUC."""
    def atual_ou(campo, padrao=None):
        return atual[campo] if atual is not None and atual[campo] is not None else padrao

    out = {}
    if "tipo_viatura" in dados:
        tipo = _texto(dados["tipo_viatura"]) or db.TIPO_VIATURA_PADRAO
        if tipo not in db.TIPOS_VIATURA:
            raise ValueError("Tipo de viatura inválido")
        out["tipo_viatura"] = tipo
    else:
        out["tipo_viatura"] = atual_ou("tipo_viatura", db.TIPO_VIATURA_PADRAO)
    if "mes_matricula" in dados:
        mes = parse_numero(dados["mes_matricula"])
        if mes is not None and (mes != int(mes) or not 1 <= mes <= 12):
            raise ValueError("Mês da matrícula inválido (1 a 12)")
        out["mes_matricula"] = int(mes) if mes is not None else None
    else:
        out["mes_matricula"] = atual_ou("mes_matricula")
    if "valor_iuc_anual" in dados:
        valor = parse_numero(dados["valor_iuc_anual"])
        if valor is not None and valor < 0:
            raise ValueError("O valor do IUC não pode ser negativo")
        out["valor_iuc_anual"] = round(valor, 2) if valor is not None else None
    else:
        out["valor_iuc_anual"] = atual_ou("valor_iuc_anual")
    # v6.15: peso bruto (ISP só ≥ 35 t), cartão frota, custo de aquisição e motorização (tributação autónoma)
    if "peso_bruto_kg" in dados:
        peso = parse_numero(dados["peso_bruto_kg"])
        if peso is None or peso < 0 or peso > 100_000:
            raise ValueError("Peso bruto inválido (0 a 100 000 kg)")
        out["peso_bruto_kg"] = int(round(peso))
    else:
        out["peso_bruto_kg"] = atual_ou("peso_bruto_kg", 40000)
    if "cartao_frota_ativo" in dados:
        v = dados["cartao_frota_ativo"]
        texto = str(v).strip().lower()
        if isinstance(v, bool):
            out["cartao_frota_ativo"] = int(v)
        elif texto in ("1", "true", "sim"):
            out["cartao_frota_ativo"] = 1
        elif texto in ("0", "false", "não", "nao", "", "none"):
            out["cartao_frota_ativo"] = 0
        else:
            raise ValueError("Cartão frota inválido (sim ou não)")
    else:
        out["cartao_frota_ativo"] = atual_ou("cartao_frota_ativo", 1)
    if "custo_aquisicao" in dados:
        custo = parse_numero(dados["custo_aquisicao"]) if dados["custo_aquisicao"] not in (None, "") else 0.0
        if custo is None or custo < 0:
            raise ValueError("O custo de aquisição não pode ser negativo")
        out["custo_aquisicao"] = round(custo, 2)
    else:
        out["custo_aquisicao"] = atual_ou("custo_aquisicao", 0.0)
    if "tipo_motorizacao" in dados:
        mot = _texto(dados["tipo_motorizacao"]) or "combustao"
        if mot not in db.MOTORIZACOES:
            raise ValueError("Motorização inválida (combustao, hibrido_plug_in ou eletrico)")
        out["tipo_motorizacao"] = mot
    else:
        out["tipo_motorizacao"] = atual_ou("tipo_motorizacao", "combustao")
    return out


def _prazos(dados: dict, atual=None) -> dict:
    """Datas de validade (vazio apaga a data; campo ausente mantém o valor atual)."""
    out = {}
    for campo in db.PRAZOS_VIATURA:
        if campo in dados:
            valor = dados[campo]
            out[campo] = parse_data(valor) if valor not in (None, "") else None
        else:
            out[campo] = atual[campo] if atual is not None else None
    return out


@app.post("/api/viaturas", status_code=201)
def criar_viatura(dados: dict = Body(...)):
    m = db.normalizar_matricula(dados.get("matricula"))
    if not m:
        raise ValueError("Indique a matrícula")
    with conexao() as con:
        if con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
            raise ValueError(f"A matrícula {m} já existe")
        prazos = {**_prazos(dados), **_campos_fiscais(dados)}
        con.execute(
            f"INSERT INTO viaturas (matricula, descricao, ativa, {', '.join(prazos)}) "
            f"VALUES (?, ?, ?{', ?' * len(prazos)})",
            (m, _texto(dados.get("descricao")), 1 if dados.get("ativa", True) else 0, *prazos.values()),
        )
    return {"matricula": m}


@app.put("/api/viaturas/{matricula}")
def editar_viatura(matricula: str, dados: dict = Body(...)):
    atual_m = db.normalizar_matricula(matricula)
    with conexao() as con:
        atual = con.execute("SELECT * FROM viaturas WHERE matricula = ?", (atual_m,)).fetchone()
        if not atual:
            raise HTTPException(404, "Viatura não encontrada")
        nova_m = db.normalizar_matricula(dados.get("matricula")) or atual_m
        if atual_m == db.MATRICULA_GERAL and nova_m != atual_m:
            raise ValueError("A matrícula GERAL não pode ser alterada")
        if nova_m != atual_m and con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (nova_m,)).fetchone():
            raise ValueError(f"A matrícula {nova_m} já existe")
        descricao = _texto(dados["descricao"]) if "descricao" in dados else atual["descricao"]
        ativa = (1 if dados["ativa"] else 0) if "ativa" in dados else atual["ativa"]
        # ON UPDATE CASCADE propaga a mudança de matrícula para todos os registos
        prazos = {**_prazos(dados, atual), **_campos_fiscais(dados, atual)}
        con.execute(
            "UPDATE viaturas SET matricula = ?, descricao = ?, ativa = ?, "
            + ", ".join(f"{c} = ?" for c in prazos) + " WHERE matricula = ?",
            (nova_m, descricao, ativa, *prazos.values(), atual_m),
        )
        if nova_m != atual_m:  # as viaturas permitidas dos utilizadores acompanham a nova matrícula
            for u in con.execute("SELECT id, viaturas_permitidas FROM utilizadores WHERE viaturas_permitidas != ?",
                                 (auth.TODAS_VIATURAS,)).fetchall():
                lista = [nova_m if db.normalizar_matricula(m) == atual_m else m
                         for m in u["viaturas_permitidas"].split(",")]
                con.execute("UPDATE utilizadores SET viaturas_permitidas = ? WHERE id = ?", (",".join(lista), u["id"]))
            con.execute("UPDATE utilizadores SET matricula_habitual = ? WHERE matricula_habitual = ?", (nova_m, atual_m))
    return {"matricula": nova_m}


@app.delete("/api/viaturas/{matricula}")
def apagar_viatura(matricula: str):
    m = db.normalizar_matricula(matricula)
    if m == db.MATRICULA_GERAL:
        raise ValueError("A matrícula GERAL não pode ser apagada")
    with conexao() as con:
        if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
            raise HTTPException(404, "Viatura não encontrada")
        n = sum(con.execute(f"SELECT COUNT(*) FROM {t} WHERE matricula = ?", (m,)).fetchone()[0] for t in rel.TABELAS)
        if n:
            raise HTTPException(
                409, f"A viatura {m} tem {n} registo(s). Apague-os primeiro ou marque-a como inativa."
            )
        con.execute("DELETE FROM viaturas WHERE matricula = ?", (m,))
    return {"ok": True}


def _viatura_km(request: Request, con: sqlite3.Connection, matricula: str) -> str:
    """Matrícula de uma viatura com conta-quilómetros (não GERAL) a que o utilizador tem acesso."""
    m = db.normalizar_matricula(matricula)
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise HTTPException(404, "Viatura não encontrada")
    if m == db.MATRICULA_GERAL:
        raise ValueError("A matrícula GERAL não tem quilometragem")
    if _perfil(request) == "motorista":
        _confirmar_matricula_motorista(m, _viaturas_do_pedido(request))
    return m


@app.get("/api/viaturas/{matricula}/km")
def km_da_viatura(matricula: str, request: Request, data: str | None = None, tabela: str | None = None,
                  id: int | None = None):
    """km atual e a leitura anterior a `data` (o registo em edição, `tabela`+`id`, não conta)."""
    excluir = (tabela, id) if tabela in odometro.TABELAS_KM and id else None
    with conexao() as con:
        m = _viatura_km(request, con, matricula)
        return odometro.resumo(con, m, parse_data(data) if data else None, excluir)


@app.patch("/api/viaturas/{matricula}/km")
def atualizar_km(matricula: str, request: Request, dados: dict = Body(...)):
    """Botão «Atualizar Km» da Frota: leitura manual do conta-quilómetros (mesma validação anti-erro)."""
    km = parse_km(dados.get("km"))
    if km is None or km <= 0:
        raise ValueError("Indique os km do conta-quilómetros (número inteiro positivo)")
    forcar = _forcar_km(dados)
    with conexao() as con:
        m = _viatura_km(request, con, matricula)
        antes = dict(con.execute("SELECT km_atual, km_manual FROM viaturas WHERE matricula = ?", (m,)).fetchone())
        novo = odometro.atualizar_manual(con, m, int(km), forcar)
        _anotar(request, acao="EDITAR", tabela="viaturas", registo_id=m,
                detalhes={"km_manual": {"antes": antes["km_manual"], "depois": int(km)},
                          "km_atual": {"antes": antes["km_atual"], "depois": novo["km_atual"]}, "forcar_km": forcar})
        return {"matricula": m, **novo}


# ---------------------------------------------------------------- registos
def preparar_registo(con: sqlite3.Connection, tabela: str, dados: dict, atual: dict | None = None) -> dict:
    """Valida e normaliza um registo; calcula IVA. Em edição, junta com o registo atual."""
    cfg = rel.TABELAS[tabela]
    base = dict(atual or {})
    entrada = {k: v for k, v in dados.items() if k in cfg["campos"]}
    if atual is not None and "valor_final" in entrada and "valor_sem_iva" not in entrada:
        base["valor_sem_iva"] = None  # o utilizador alterou o valor final -> cálculo inverso
    base.update(entrada)
    reg = {k: base.get(k) for k in cfg["campos"]}

    qr = None
    if dados.get("qr_at") and tabela in ("gasoleo", "oficina", "outros_gastos"):
        # Fatura lida pelo QR Code da AT: os valores do documento prevalecem sobre o formulário
        qr = qr_at.interpretar(str(dados["qr_at"]))
        reg.update(data=qr["data"], valor_sem_iva=qr["valor_sem_iva"], valor_final=None,
                   taxa_iva=qr["taxa_iva"], nif_emitente=qr["nif_emitente"],
                   documento_ref=qr["referencia"])
        if "estado_efatura" in reg:
            reg["estado_efatura"] = qr["estado_efatura"]
        if tabela == "oficina" and not _texto(reg.get("fornecedor")):
            reg["fornecedor"] = f"NIF {qr['nif_emitente']}"
        if "descricao" in reg and qr["referencia"] and qr["referencia"] not in (reg.get("descricao") or ""):
            reg["descricao"] = " · ".join(p for p in (_texto(reg.get("descricao")), qr["referencia"]) if p)

    m = db.resolver_matricula(con, reg.get("matricula"))  # v6.11: '12rz06' = '12-RZ-06'
    if not m:
        raise ValueError("Indique a matrícula")
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe. Crie-a primeiro em Viaturas.")
    if m == db.MATRICULA_GERAL and tabela not in ("outros_gastos", "faturacao"):
        raise ValueError("A matrícula GERAL só pode ser usada em Outros Gastos e Faturação")
    reg["matricula"] = m
    reg["data"] = parse_data(reg.get("data"))

    for c in CAMPOS_NUMERICOS:
        if c in reg:
            reg[c] = parse_numero(reg[c])
    reg["valor_iva"] = None  # é sempre recalculado
    if "km" in reg:
        km = parse_km(reg["km"])  # v6.11: aceita '1.712.450' e '1 712 450 km'
        if km is not None and km < 0:
            raise ValueError("Os km não podem ser negativos")
        reg["km"] = km
    if reg.get("quantidade") is not None and reg["quantidade"] < 0:
        raise ValueError("A quantidade não pode ser negativa")
    for c, nome in (("valor_sem_iva", "O valor S/IVA"), ("valor_final", "O valor final"),
                    ("preco_base", "O preço base"), ("preco_acordado", "O preço acordado")):
        if reg.get(c) is not None and reg[c] < 0:
            raise ValueError(f"{nome} não pode ser negativo")
    if reg.get("taxa_iva") is not None and not 0 <= reg["taxa_iva"] <= 100:
        raise ValueError("A taxa de IVA tem de estar entre 0 e 100 %")
    for c in cfg["texto"]:
        reg[c] = _texto(reg.get(c))
    if "ambito_iva" in reg:  # v6.16: IVA nacional, despesa noutro Estado-membro ou fatura intracomunitária
        validos = db.AMBITOS_FATURACAO if tabela == "faturacao" else db.AMBITOS_DESPESA
        reg["ambito_iva"] = _texto(reg.get("ambito_iva")) or "nacional"
        if reg["ambito_iva"] not in validos:
            raise ValueError("Âmbito do IVA inválido (" + " ou ".join(validos) + ")")
        if reg["ambito_iva"] == "isento_intracomunitario":
            reg["taxa_iva"] = 0.0  # art. 6.º CIVA: sem IVA português liquidado (autoliquidação pelo cliente)

    if tabela == "gasoleo":
        reg["produto"] = reg.get("produto") or "Gasóleo"
        if reg["produto"] not in db.PRODUTOS:
            raise ValueError("Produto inválido (Gasóleo ou AdBlue)")
    elif tabela == "oficina":
        reg["estado_efatura"] = reg.get("estado_efatura") or db.ESTADOS_OFICINA[0]
        if reg["estado_efatura"] not in db.ESTADOS_OFICINA:
            raise ValueError("Estado e-Fatura inválido")
    elif tabela == "outros_gastos":
        reg["categoria"] = reg.get("categoria") or "Outros"
        if reg["categoria"] not in db.CATEGORIAS_OUTROS_BD:
            raise ValueError("Categoria inválida")
        reg["estado_efatura"] = reg.get("estado_efatura") or db.ESTADOS_OUTROS[0]
        if reg["estado_efatura"] not in db.ESTADOS_OUTROS:
            raise ValueError("Estado e-Fatura inválido")
        if reg["estado_efatura"] == "Isento IVA" and reg.get("taxa_iva") is None:
            reg["taxa_iva"] = 0.0
    elif tabela == "faturacao":
        _preparar_cobranca(reg, atual)
    if tabela in ("oficina", "outros_gastos"):
        _preparar_pagamento_despesa(reg)

    reg = completar_valores(reg)
    if qr:  # manter os cêntimos exatos do documento (faturas com várias taxas)
        reg["valor_iva"], reg["valor_final"] = qr["valor_iva"], qr["valor_final"]
    return {k: reg[k] for k in cfg["campos"]}


def _preparar_cobranca(reg: dict, atual: dict | None) -> None:
    """Prazo de pagamento, vencimento automático e estado (Pendente / Paga)."""
    prazo = parse_numero(reg.get("prazo_dias"))
    prazo = db.PRAZO_PAGAMENTO_PADRAO if prazo is None else int(prazo)
    if not 0 <= prazo <= 365:
        raise ValueError("O prazo de pagamento tem de estar entre 0 e 365 dias")
    reg["prazo_dias"] = prazo
    venc = reg.get("data_vencimento")
    mudou = atual is not None and (atual.get("data") != reg["data"] or atual.get("prazo_dias") != prazo)
    if venc in (None, "") or (mudou and venc == atual.get("data_vencimento")):
        reg["data_vencimento"] = rel.vencimento(reg["data"], prazo)
    else:
        reg["data_vencimento"] = parse_data(venc)
    estado = reg.get("estado_pagamento") or "Pendente"
    if estado not in db.ESTADOS_PAGAMENTO:
        raise ValueError("Estado de pagamento inválido (Pendente ou Paga)")
    reg["estado_pagamento"] = estado
    if estado == "Paga":
        rec = reg.get("data_recebimento")
        reg["data_recebimento"] = parse_data(rec) if rec else date.today().isoformat()
    else:
        reg["data_recebimento"] = None


def _preparar_pagamento_despesa(reg: dict) -> None:
    """v6.12: pagamento ao fornecedor. «Pago» (omissão) grava a data de pagamento (hoje se vazia); «Pendente» sem
    vencimento vence 30 dias após o documento. «Vencido» é só uma vista: grava-se como Pendente."""
    estado = _texto(reg.get("estado_pagamento")) or "Pago"
    if estado == "Vencido":
        estado = "Pendente"
    if estado not in db.ESTADOS_PAGAMENTO_DESPESA:
        raise ValueError("Estado de pagamento inválido (Pago ou Pendente)")
    reg["estado_pagamento"] = estado
    venc = reg.get("data_vencimento")
    reg["data_vencimento"] = parse_data(venc) if venc not in (None, "") else None
    if estado == "Pago":
        pag = reg.get("data_pagamento")
        reg["data_pagamento"] = parse_data(pag) if pag not in (None, "") else date.today().isoformat()
    else:
        reg["data_pagamento"] = None
        if not reg["data_vencimento"]:
            reg["data_vencimento"] = rel.vencimento(reg["data"], db.PRAZO_PAGAMENTO_DESPESA)


def _obter(con: sqlite3.Connection, tabela: str, id_: int) -> dict:
    row = con.execute(f"SELECT * FROM {tabela} WHERE id = ?", (id_,)).fetchone()
    if not row:
        raise HTTPException(404, "Registo não encontrado")
    return dict(row)


def _apagar_ficheiro(nome: str | None) -> None:
    if not nome:
        return
    caminho = db.comprovativos_dir() / Path(nome).name
    try:
        caminho.unlink(missing_ok=True)
    except OSError:
        pass


@app.get("/api/registos/{tabela}")
def listar_registos(
    tabela: str,
    matricula: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    ano: int | None = None,
    mes: int | None = None,
    q: str | None = None,
    estado: str | None = None,
):
    _tabela(tabela)
    if ano and not (data_inicio or data_fim):
        data_inicio, data_fim = rel.periodo(ano, mes or None)
    data_inicio = parse_data(data_inicio) if data_inicio else None
    data_fim = parse_data(data_fim) if data_fim else None
    with conexao() as con:
        itens = rel.listar(con, tabela, matricula, data_inicio, data_fim, q, estado)
    return {
        "itens": itens,
        "total": len(itens),
        "soma_sem_iva": round(sum(i["valor_sem_iva"] or 0 for i in itens), 2),
        "soma_final": round(sum(i["valor_final"] or 0 for i in itens), 2),
    }


JANELA_CORRECAO_H = 24  # o motorista pode corrigir/apagar os seus registos durante 24 horas


def _prazo_correcao(registo: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(registo["criado_em"]) + timedelta(hours=JANELA_CORRECAO_H)
    except (KeyError, TypeError, ValueError):
        return None


def _motivo_bloqueio_motorista(registo: dict, nome: str) -> str | None:
    """None se o motorista pode corrigir/apagar o registo; senão o motivo (mostrado ao utilizador)."""
    if registo.get("registado_por") != nome:
        return "Só pode corrigir os registos que lançou"
    limite = _prazo_correcao(registo)
    if limite is None or datetime.now() >= limite:
        return f"Já passaram {JANELA_CORRECAO_H} horas: o registo ficou bloqueado. Fale com o administrador."
    if registo.get("confirmado_por"):
        return "A contabilidade já confirmou este registo. Fale com o administrador."
    return None


def _confirmar_matricula_motorista(matricula, permitidas: set[str] | None) -> None:
    m = db.normalizar_matricula(matricula)
    if m == db.MATRICULA_GERAL or (permitidas is not None and m not in permitidas):
        raise HTTPException(403, "Não tem permissão para lançar nesta matrícula")


def _forcar_km(dados: dict) -> bool:
    return str(dados.get("forcar_km")).strip().lower() in ("true", "1", "sim", "on")


def _validar_km(con: sqlite3.Connection, tabela: str, reg: dict, dados: dict, atual: dict | None = None,
                id_: int | None = None) -> None:
    """Gasóleo/Oficina: leitura nova (ou alterada) comparada com a anterior; marca `km_confirmado` se forçada."""
    if tabela not in odometro.TABELAS_KM:
        return
    excluir = (tabela, id_) if id_ is not None else None
    if not reg.get("km") and not (atual or {}).get("km"):
        # v6.9: sem km no formulário, aproveita uma leitura escrita na descrição, nº do documento ou fornecedor
        # («Km: 1.704.500»), só se for maior do que a anterior. v6.11: um salto grande já não a descarta (só
        # > KM_MAXIMO, que km_do_texto já exclui) e nunca bloqueia o registo
        texto = " ".join(str(reg.get(c) or "") for c in ("descricao", "documento_ref", "fornecedor"))
        km_txt = odometro.km_do_texto(texto)
        ref = odometro.anterior(con, reg["matricula"], reg["data"], excluir) if km_txt else None
        if km_txt and (ref is None or km_txt > ref["km"]):
            reg["km"] = km_txt
            reg["km_confirmado"] = 0
            return
    mudou = atual is None or any(reg.get(c) != atual.get(c) for c in ("km", "data", "matricula"))
    if not mudou:
        return
    forcar = _forcar_km(dados)
    odometro.validar(con, reg["matricula"], reg.get("km"), reg["data"], excluir, forcar)
    reg["km_confirmado"] = 1 if forcar and reg.get("km") else 0


def _recalcular_km(con: sqlite3.Connection, tabela: str, *matriculas) -> None:
    if tabela in odometro.TABELAS_KM:
        for m in {x for x in matriculas if x}:
            odometro.recalcular(con, m)


def _alteracoes(antes: dict, depois: dict) -> dict:
    """Só os campos que mudaram, com o valor antigo e o novo (para a auditoria)."""
    campos = [c for c in depois if c in antes and antes[c] != depois[c]]
    return {"antes": {c: antes[c] for c in campos}, "depois": {c: depois[c] for c in campos}}


@app.get("/api/registos/{tabela}/{id_}")
def obter_registo(tabela: str, id_: int, request: Request):
    _tabela(tabela)
    with conexao() as con:
        registo = _obter(con, tabela, id_)
    if _perfil(request) == "motorista":
        if registo.get("registado_por") != _utilizador(request):
            raise HTTPException(403, "Só pode ver os registos que lançou")
        registo.pop("client_uuid", None)
    return registo


def _por_uuid(con: sqlite3.Connection, tabela: str, uid: str) -> dict | None:
    row = con.execute(f"SELECT * FROM {tabela} WHERE client_uuid = ?", (uid,)).fetchone()
    return dict(row) if row else None


def _ja_existe(existente: dict, perfil: str) -> JSONResponse:
    """Reenvio do mesmo registo (ex.: a rede falhou a meio): devolve o original, sem duplicar."""
    if perfil == "motorista" and existente.get("criado_por") != "motorista":
        raise HTTPException(409, "Identificador de registo já utilizado")
    return JSONResponse(status_code=200, content={**existente, "duplicado": True})


@app.post("/api/registos/{tabela}", status_code=201)
def criar_registo(tabela: str, request: Request, dados: dict = Body(...)):
    _tabela(tabela)
    perfil = _perfil(request)
    uid = _texto(dados.get("client_uuid"))
    if uid is not None and not UUID_VALIDO.match(uid):
        raise ValueError("client_uuid inválido")
    with conexao() as con:
        if uid and (existente := _por_uuid(con, tabela, uid)):
            return _ja_existe(existente, perfil)
        reg = preparar_registo(con, tabela, dados)
        periodos.verificar(con, reg.get("data"))  # v6.12: mês fechado -> 403 (também na sincronização offline)
        if perfil == "motorista":
            _confirmar_matricula_motorista(reg["matricula"], _viaturas_do_pedido(request))
        _validar_km(con, tabela, reg, dados)
        reg.update(client_uuid=uid, criado_por=perfil, criado_em=datetime.now().isoformat(timespec="seconds"),
                   registado_por=_utilizador(request))  # quem fez o lançamento (também na sincronização offline)
        cols = list(reg)
        try:
            cur = con.execute(
                f"INSERT INTO {tabela} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                [reg[c] for c in cols],
            )
        except sqlite3.IntegrityError:
            # Dois envios simultâneos com o mesmo client_uuid: o índice UNIQUE trava o segundo
            if uid and (existente := _por_uuid(con, tabela, uid)):
                return _ja_existe(existente, perfil)
            raise
        planos = _atualizar_planos(con, tabela, dados, reg, perfil)
        _recalcular_km(con, tabela, reg["matricula"])
        _anotar(request, tabela=tabela, registo_id=cur.lastrowid,
                detalhes={"criado": {k: v for k, v in reg.items() if v not in (None, "") and k != "client_uuid"}})
        return {**_obter(con, tabela, cur.lastrowid), "duplicado": False, "planos_atualizados": planos}


def _atualizar_planos(con: sqlite3.Connection, tabela: str, dados: dict, reg: dict, perfil: str) -> list[int]:
    """Oficina: o administrador pode marcar planos de manutenção como feitos nestes km."""
    ids = dados.get("atualizar_planos")
    if tabela != "oficina" or not ids or perfil != "admin":
        return []
    if not isinstance(ids, list):
        raise ValueError("atualizar_planos tem de ser uma lista")
    return manutencao.registar_revisao(con, ids, reg["matricula"], reg.get("km"), reg["data"])


@app.put("/api/registos/{tabela}/{id_}")
def editar_registo(tabela: str, id_: int, request: Request, dados: dict = Body(...)):
    _tabela(tabela)
    perfil, quem = _perfil(request), _utilizador(request)
    if perfil == "contabilidade":
        return _confirmar_efatura(request, tabela, id_, dados)
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        if perfil == "motorista":  # correção própria: dono, 24 h e ainda não confirmado pela contabilidade
            motivo = _motivo_bloqueio_motorista(atual, quem)
            if motivo:
                raise HTTPException(403, motivo)
            dados = {k: v for k, v in dados.items() if k != "estado_efatura"}  # o estado e-Fatura não é do motorista
        reg = preparar_registo(con, tabela, dados, atual)
        periodos.verificar(con, atual.get("data"), reg.get("data"))  # nem sair nem entrar num mês fechado
        if perfil == "motorista":
            _confirmar_matricula_motorista(reg["matricula"], _viaturas_do_pedido(request))
        _validar_km(con, tabela, reg, dados, atual, id_)
        con.execute(
            f"UPDATE {tabela} SET {', '.join(f'{c} = ?' for c in reg)}, demo = 0 WHERE id = ?",
            [*reg.values(), id_],
        )
        _marcar_confirmacao(con, tabela, id_, atual, reg.get("estado_efatura"), quem)
        planos = _atualizar_planos(con, tabela, dados, reg, perfil)
        _recalcular_km(con, tabela, reg["matricula"], atual.get("matricula"))
        _anotar(request, detalhes=_alteracoes(atual, reg))
        return {**_obter(con, tabela, id_), "planos_atualizados": planos}


def _marcar_confirmacao(con: sqlite3.Connection, tabela: str, id_: int, atual: dict, novo_estado, quem: str,
                        explicita: bool = False) -> None:
    """Registo passa a 'Confirmada e-Fatura' por decisão do administrador/contabilidade: o motorista deixa de o poder alterar.

    O estado por omissão já é 'Confirmada e-Fatura'; por isso a contabilidade (`explicita`) confirma mesmo sem mudar o valor."""
    if "confirmado_por" in atual and novo_estado == "Confirmada e-Fatura" and (
            explicita or atual.get("estado_efatura") != novo_estado):
        con.execute(f"UPDATE {tabela} SET confirmado_por = ? WHERE id = ?", (quem, id_))


def _confirmar_efatura(request: Request, tabela: str, id_: int, dados: dict) -> dict:
    """Contabilidade: só pode mudar o Estado e-Fatura de uma despesa. Os valores S/IVA ficam intactos."""
    if tabela not in ("oficina", "outros_gastos"):
        raise HTTPException(403, "A contabilidade só pode alterar o estado e-Fatura das despesas")
    if set(dados) - auth.CAMPOS_EDITAVEIS_CONTABILIDADE:
        raise HTTPException(403, "A contabilidade só pode alterar o estado e-Fatura; os valores já lançados não se alteram")
    estado = _texto(dados.get("estado_efatura"))
    validos = db.ESTADOS_OFICINA if tabela == "oficina" else db.ESTADOS_OUTROS
    if estado not in validos or estado == "Isento IVA":
        raise ValueError("Estado e-Fatura inválido")
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        if atual["estado_efatura"] == "Isento IVA":
            raise HTTPException(403, "Esta despesa é isenta de IVA: só o administrador a pode alterar")
        con.execute(f"UPDATE {tabela} SET estado_efatura = ? WHERE id = ?", (estado, id_))
        _marcar_confirmacao(con, tabela, id_, atual, estado, _utilizador(request), explicita=True)
        _anotar(request, detalhes={**_alteracoes(atual, {"estado_efatura": estado}), "confirmou": estado})
        return {**_obter(con, tabela, id_), "planos_atualizados": []}


@app.post("/api/registos/{tabela}/{id_}/confirmar")
def confirmar_registo(tabela: str, id_: int, request: Request):
    """Administrador/contabilidade conferem o registo (combustível, oficina, outros): o motorista deixa de o poder
    corrigir ou apagar, mesmo dentro das 24 h. O registo fica com `confirmado_por`."""
    if tabela not in auth.TABELAS_MOTORISTA:
        raise HTTPException(404, "Tipo de registo desconhecido")
    quem = _utilizador(request)
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        con.execute(f"UPDATE {tabela} SET confirmado_por = ? WHERE id = ?", (quem, id_))
        _anotar(request, acao="EDITAR", tabela=tabela, registo_id=id_,
                detalhes={"confirmou": True, "antes": atual.get("confirmado_por"), "depois": quem})
        return _obter(con, tabela, id_)


@app.delete("/api/registos/{tabela}/{id_}/confirmar")
def desconfirmar_registo(tabela: str, id_: int, request: Request):
    """Só o administrador: retira a confirmação (o motorista volta a poder corrigir dentro das 24 h)."""
    if tabela not in auth.TABELAS_MOTORISTA:
        raise HTTPException(404, "Tipo de registo desconhecido")
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        con.execute(f"UPDATE {tabela} SET confirmado_por = NULL WHERE id = ?", (id_,))
        _anotar(request, acao="EDITAR", tabela=tabela, registo_id=id_,
                detalhes={"confirmou": False, "antes": atual.get("confirmado_por"), "depois": None})
        return _obter(con, tabela, id_)


@app.post("/api/faturacao/{id_}/pagar")
def marcar_paga(id_: int, dados: dict | None = Body(None)):
    """Marcar como Paga (data de recebimento = hoje, salvo indicação)."""
    rec = (dados or {}).get("data_recebimento")
    with conexao() as con:
        _obter(con, "faturacao", id_)
        data_rec = parse_data(rec) if rec else date.today().isoformat()
        con.execute("UPDATE faturacao SET estado_pagamento = 'Paga', data_recebimento = ?, demo = 0 WHERE id = ?",
                    (data_rec, id_))
        return rel._cobranca(_obter(con, "faturacao", id_), date.today())


@app.post("/api/registos/{tabela}/{id_}/pagar")
def marcar_despesa_paga(tabela: str, id_: int, request: Request, dados: dict | None = Body(None)):
    """v6.12: «Marcar Paga» numa despesa a fornecedor pendente (data de pagamento = hoje, salvo indicação)."""
    if tabela not in ("oficina", "outros_gastos"):
        raise HTTPException(404, "Só as despesas de Oficina e Outros Gastos têm pagamento a fornecedor")
    pag = (dados or {}).get("data_pagamento")
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        data_pag = parse_data(pag) if pag else date.today().isoformat()
        con.execute(f"UPDATE {tabela} SET estado_pagamento = 'Pago', data_pagamento = ? WHERE id = ?", (data_pag, id_))
        _anotar(request, acao="EDITAR", tabela=tabela, registo_id=id_,
                detalhes={"pagamento": {"antes": atual.get("estado_pagamento"), "depois": "Pago",
                                        "data_pagamento": data_pag}})
        return rel._pagamento(_obter(con, tabela, id_), date.today())


@app.post("/api/faturacao/pagar-todas")
def marcar_todas_pagas(request: Request, dados: dict = Body(...)):
    """Confirmar Todos os Pagamentos: marca como Paga toda a fatura Pendente/Vencida do período (por data de
    emissão; mês vazio = ano inteiro; matrícula opcional). Fica registado em `auditoria_log`."""
    ano = _inteiro(dados.get("ano"), "ano") or date.today().year
    mes = _inteiro(dados.get("mes"), "mês")
    ini, fim = rel.periodo(ano, mes)
    matricula = db.normalizar_matricula(dados.get("matricula")) if dados.get("matricula") else None
    hoje = date.today().isoformat()
    sql = "FROM faturacao WHERE estado_pagamento != 'Paga' AND substr(data, 1, 10) BETWEEN ? AND ?"
    args: list = [ini, fim]
    if matricula:
        sql += " AND matricula = ?"
        args.append(matricula)
    with conexao() as con:
        alvo = con.execute(f"SELECT id, valor_final {sql}", args).fetchall()
        con.execute(f"UPDATE faturacao SET estado_pagamento = 'Paga', data_recebimento = ?, demo = 0 "
                    f"WHERE id IN (SELECT id {sql})", [hoje, *args])
        total = round(sum(r["valor_final"] or 0 for r in alvo), 2)
        _anotar(request, acao="EDITAR", tabela="faturacao",
                detalhes={"pagar_todas": len(alvo), "valor_total": total, "ano": ano, "mes": mes,
                          "matricula": matricula, "ids": [r["id"] for r in alvo][:200]})
        return {"marcadas": len(alvo), "valor_total": total, "ano": ano, "mes": mes}


@app.post("/api/qr-at/interpretar")
def interpretar_qr(dados: dict = Body(...)):
    return qr_at.interpretar(str(dados.get("texto") or ""))


@app.delete("/api/registos/{tabela}/{id_}")
def apagar_registo(tabela: str, id_: int, request: Request, desfazer: bool = False):
    cfg = _tabela(tabela)
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        if _perfil(request) == "motorista":
            motivo = _motivo_bloqueio_motorista(atual, _utilizador(request))
            if motivo:
                raise HTTPException(403, motivo)
        periodos.verificar(con, atual.get("data"))
        con.execute(f"DELETE FROM {tabela} WHERE id = ?", (id_,))
        _recalcular_km(con, tabela, atual.get("matricula"))
        # v6.15: «Desfazer» do aviso verde fica registado como DESFAZER (mesmas regras: mês fechado, 24 h do motorista)
        _anotar(request, **({"acao": "DESFAZER"} if desfazer else {}),
                detalhes={"apagado": {k: v for k, v in atual.items() if v not in (None, "")}})
    if cfg["comprovativo"]:
        _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"ok": True}


# ---------------------------------------------------------------- comprovativos
@app.post("/api/registos/{tabela}/{id_}/comprovativo")
async def enviar_comprovativo(tabela: str, id_: int, request: Request, ficheiro: UploadFile = File(...)):
    cfg = _tabela(tabela)
    if not cfg["comprovativo"]:
        raise HTTPException(400, "Este tipo de registo não tem comprovativo")
    ext, conteudo = await _ler_comprovativo(ficheiro)
    nome = f"{tabela}_{id_}_{uuid.uuid4().hex[:12]}{ext}"
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        if _perfil(request) == "motorista" and not _motorista_pode_anexar(atual, _utilizador(request)):
            raise HTTPException(403, "Só pode anexar fotografias aos seus registos recentes")
        (db.comprovativos_dir() / nome).write_bytes(conteudo)
        con.execute(f"UPDATE {tabela} SET comprovativo_path = ? WHERE id = ?", (nome, id_))
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"comprovativo_path": nome}


async def _ler_comprovativo(ficheiro: UploadFile) -> tuple[str, bytes]:
    ext = Path(ficheiro.filename or "").suffix.lower()
    if ext not in EXTENSOES_COMPROVATIVO:
        ext = mimetypes.guess_extension(ficheiro.content_type or "") or ""
        ext = ".jpg" if ext in (".jpe", ".jfif") else ext
    if ext not in EXTENSOES_COMPROVATIVO:
        raise HTTPException(400, "Formato não suportado. Use uma fotografia (JPG/PNG/HEIC) ou PDF.")
    conteudo = await ficheiro.read(MAX_UPLOAD + 1)
    if len(conteudo) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede 20 MB")
    if not conteudo:
        raise HTTPException(400, "Ficheiro vazio")
    db.garantir_pastas()
    return ext, conteudo


def _motorista_pode_anexar(registo: dict, nome: str) -> bool:
    if registo.get("criado_por") != "motorista" or registo.get("registado_por") != nome or not registo.get("criado_em"):
        return False
    try:
        idade = datetime.now() - datetime.fromisoformat(registo["criado_em"])
    except ValueError:
        return False
    return idade.total_seconds() < 7 * 24 * 3600


@app.delete("/api/registos/{tabela}/{id_}/comprovativo")
def apagar_comprovativo(tabela: str, id_: int):
    cfg = _tabela(tabela)
    if not cfg["comprovativo"]:
        raise HTTPException(400, "Este tipo de registo não tem comprovativo")
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        con.execute(f"UPDATE {tabela} SET comprovativo_path = NULL WHERE id = ?", (id_,))
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"ok": True}


@app.get("/api/comprovativos/{nome}")
def ver_comprovativo(nome: str):
    pasta = db.comprovativos_dir().resolve()
    caminho = (pasta / nome).resolve()
    if caminho.parent != pasta or not caminho.is_file():
        raise HTTPException(404, "Comprovativo não encontrado")
    # v6.15: só por esta rota autenticada (dados/ não é servido como estático; o service worker não guarda /api/)
    return FileResponse(caminho, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


# ---------------------------------------------------------------- IUC (só administrador)
@app.get("/api/iuc")
def listar_iuc(ano: int = Query(...)):
    with conexao() as con:
        return fiscal.listar_iuc(con, ano)


@app.post("/api/iuc", status_code=201)
def criar_iuc(dados: dict = Body(...)):
    with conexao() as con:
        return fiscal.criar_iuc(con, dados)


@app.post("/api/iuc/gerar")
def gerar_calendario_iuc(dados: dict = Body(...)):
    ano = parse_numero(dados.get("ano"))
    if ano is None or not 2000 <= ano <= 2100:
        raise ValueError("Ano inválido")
    with conexao() as con:
        return fiscal.gerar_calendario(con, int(ano))


@app.put("/api/iuc/{id_}")
def editar_iuc(id_: int, dados: dict = Body(...)):
    with conexao() as con:
        return fiscal.editar_iuc(con, id_, dados)


@app.delete("/api/iuc/{id_}")
def apagar_iuc(id_: int):
    with conexao() as con:
        atual = fiscal.apagar_iuc(con, id_)
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"ok": True}


@app.post("/api/iuc/{id_}/comprovativo")
async def comprovativo_iuc(id_: int, ficheiro: UploadFile = File(...)):
    ext, conteudo = await _ler_comprovativo(ficheiro)
    nome = f"iuc_{id_}_{uuid.uuid4().hex[:12]}{ext}"
    with conexao() as con:
        atual = fiscal.obter_iuc(con, id_)
        if atual is None:
            raise HTTPException(404, "IUC não encontrado")
        (db.comprovativos_dir() / nome).write_bytes(conteudo)
        con.execute("UPDATE iuc_registos SET comprovativo_path = ? WHERE id = ?", (nome, id_))
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"comprovativo_path": nome}


@app.delete("/api/iuc/{id_}/comprovativo")
def apagar_comprovativo_iuc(id_: int):
    with conexao() as con:
        atual = fiscal.obter_iuc(con, id_)
        if atual is None:
            raise HTTPException(404, "IUC não encontrado")
        con.execute("UPDATE iuc_registos SET comprovativo_path = NULL WHERE id = ?", (id_,))
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"ok": True}


# ---------------------------------------------------------------- impostos (só administrador)
@app.get("/api/impostos/iva")
def impostos_iva(ano: int = Query(...), mes: int | None = None, trimestre: int | None = None):
    with conexao() as con:
        return fiscal.apuramento_iva(con, ano, mes or None, trimestre or None)


@app.get("/api/impostos/irc")
def impostos_irc(ano: int = Query(...)):
    with conexao() as con:
        return fiscal.irc_anual(con, ano)


@app.get("/api/impostos/iva/documentos")
def impostos_iva_documentos(ano: int = Query(...), mes: int | None = None, trimestre: int | None = None):
    """Faturas e despesas que compõem o apuramento do IVA do período (para conferência)."""
    with conexao() as con:
        return fiscal.documentos_iva(con, ano, mes or None, trimestre or None)


# ---------------------------------------------------------------- v6.12: meses fechados
@app.get("/api/periodos-fechados")
def listar_periodos_fechados():
    with conexao() as con:
        return periodos.listar(con)


@app.post("/api/periodos-fechados")
def fechar_periodo(request: Request, dados: dict = Body(...)):
    """Fecha um mês (AAAA-MM) para contabilidade. Só admin (middleware)."""
    with conexao() as con:
        reg = periodos.fechar(con, dados.get("periodo"), _utilizador(request), dados.get("nota"))
    _anotar(request, acao="FECHAR_MES", tabela="periodos_fechados", detalhes={"periodo": reg["periodo"]})
    return reg


@app.delete("/api/periodos-fechados/{periodo}")
def reabrir_periodo(request: Request, periodo: str):
    with conexao() as con:
        antes = periodos.reabrir(con, periodo)
    _anotar(request, acao="REABRIR_MES", tabela="periodos_fechados",
            detalhes={"periodo": antes["periodo"], "fechado_em": antes["fechado_em"],
                      "fechado_por": antes["fechado_por"]})
    return {"ok": True, "periodo": antes["periodo"]}


@app.get("/api/impostos/config")
def obter_config_fiscal():
    with conexao() as con:
        return fiscal.config_fiscal(con)


@app.put("/api/impostos/config")
def guardar_config_fiscal(dados: dict = Body(...)):
    """Regime de IVA (mensal/trimestral), derrama e taxas, de uma só vez (só administrador)."""
    with conexao() as con:
        return fiscal.guardar_config_fiscal(con, dados)


@app.get("/api/configuracoes")
def obter_configuracoes():
    with conexao() as con:
        return fiscal.ler_configuracoes(con)


@app.put("/api/configuracoes")
def guardar_configuracoes(dados: dict = Body(...)):
    with conexao() as con:
        return fiscal.guardar_configuracoes(con, dados)


# ---------------------------------------------------------------- relatórios
@app.get("/api/dashboard")
def dashboard(ano: int = Query(...), mes: int | None = None):
    with conexao() as con:
        gerados = custos_fixos.gerar_periodo(con, ano, mes or None)
        return {**rel.dashboard(con, ano, mes or None), "custos_fixos_gerados": gerados["criados"]}


@app.get("/api/faturacao/resumo")
def resumo_faturacao(ano: int = Query(...), mes: int | None = None, matricula: str | None = None):
    """v6.9: cartões da Faturação (a receber, vencidas, recebido) com o mesmo filtro de matrícula da lista."""
    ini, fim = rel.periodo(ano, mes or None)
    with conexao() as con:
        return rel.tesouraria(con, ini, fim, matricula=db.normalizar_matricula(matricula) if matricula else None)


@app.get("/api/alertas")
def alertas(dias: int = 30):
    with conexao() as con:
        return rel.alertas_prazos(con, dias=dias)


@app.get("/api/meus-registos")
def meus_registos(request: Request, limite: int = 30):
    limite = max(1, min(int(limite), 100))
    with conexao() as con:
        motorista = _perfil(request) == "motorista"
        itens = rel.ultimos_lancamentos(con, limite, so_motorista=motorista,
                                        registado_por=_utilizador(request) if motorista else None)
    if motorista:  # o ecrã mostra "Corrigir/Apagar" só enquanto o registo ainda é editável
        agora = datetime.now()
        for i in itens:
            limite_corr = _prazo_correcao(i)
            confirmado = i.pop("confirmado_por", None)
            i["editavel"] = bool(limite_corr and agora < limite_corr and not confirmado)
            i["editavel_ate"] = limite_corr.isoformat(timespec="seconds") if i["editavel"] else None
    return itens


# ---------------------------------------------------------------- v6.12: Modo Motorista
NIVEL_ESTADO = {"ok": 0, "aviso": 1, "alerta": 2}


@app.get("/api/motorista/painel")
def painel_motorista(request: Request):
    """Viaturas do utilizador (motorista: só as permitidas, ativas, sem GERAL) com km atual, estado de cada
    documento (Seguro, IPO, IUC, Tacógrafo, Licença) e dos planos de manutenção por km."""
    permitidas = _viaturas_do_pedido(request)
    with conexao() as con:
        rows = con.execute(
            f"SELECT matricula, descricao, {', '.join(db.PRAZOS_VIATURA)} FROM viaturas "
            "WHERE ativa = 1 AND matricula != ? ORDER BY matricula", (db.MATRICULA_GERAL,)).fetchall()
        rows = [r for r in rows if permitidas is None or r["matricula"] in permitidas]
        leituras = odometro.maior_por_viatura(con)
        planos = manutencao.listar(con) if rows else []
    viaturas = []
    for r in rows:
        m = r["matricula"]
        documentos = []
        nivel = 0
        for campo, tipo in db.PRAZOS_VIATURA.items():
            est = rel.estado_validade(r[campo])
            documentos.append({"campo": campo, "tipo": tipo, "validade": r[campo],
                               **(est or {"estado": "sem_data", "dias": None, "texto": "Sem data"})})
            if est and est["estado"] == "caducado":
                nivel = max(nivel, 2)
            elif est and est["estado"] == "a_expirar":
                nivel = max(nivel, 1)
        manut = []
        for p in planos:
            if p["matricula"] != m:
                continue
            manut.append({k: p.get(k) for k in ("tipo_servico", "km_proxima", "km_restantes", "alerta")})
            nivel = max(nivel, {"urgente": 2, "aviso": 1}.get(p["alerta"], 0))
        viaturas.append({"matricula": m, "descricao": r["descricao"], "km_atual": leituras.get(m),
                         "documentos": documentos, "manutencao": manut,
                         "estado": next(k for k, v in NIVEL_ESTADO.items() if v == nivel)})
    return {"viaturas": viaturas}


@app.get("/api/anos")
def anos():
    with conexao() as con:
        return rel.anos_disponiveis(con)


@app.get("/api/efatura/pendentes")
def efatura_pendentes(matricula: str | None = None):
    with conexao() as con:
        return rel.faturas_pendentes(con, matricula)


@app.get("/api/exportar/excel")
def exportar_excel(ano: int = Query(...), mes: int | None = None):
    mes = mes or None
    with conexao() as con:
        custos_fixos.gerar_periodo(con, ano, mes)
        conteudo = excel.gerar_excel(con, ano, mes)
    nome = f"KAVENTRA_{ano}-{mes:02d}.xlsx" if mes else f"KAVENTRA_{ano}.xlsx"
    return Response(
        content=conteudo,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


@app.get("/api/relatorios/isp-trimestral")
def relatorio_isp(ano: int = Query(...), trimestre: int | None = None, formato: str = "json"):
    """v6.12: mapa trimestral do reembolso de ISP por pesado de mercadorias (json, csv ou xlsx)."""
    formato = (formato or "json").lower()
    if formato not in ("json", "csv", "xlsx"):
        raise HTTPException(400, "Formato inválido (json, csv ou xlsx)")
    with conexao() as con:
        mapa = isp.mapa_trimestral(con, ano, trimestre or None)
        if formato == "json":
            return mapa
        if formato == "csv":
            conteudo, tipo = isp.exportar_csv(con, mapa), "text/csv; charset=utf-8"
        else:
            conteudo = isp.exportar_xlsx(con, mapa)
            tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content=conteudo, media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{isp.nome_ficheiro(mapa, formato)}"'})


@app.get("/api/exportar/contabilidade")
def exportar_contabilidade(ano: int = Query(...), mes: int | None = None):
    """ZIP para o contabilista: Excel do período + comprovativos renomeados por categoria."""
    with conexao() as con:
        conteudo, nome = contabilidade.gerar_zip(con, ano, mes or None)
    return Response(content=conteudo, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


async def _ler_extrato(ficheiro: UploadFile) -> bytes:
    conteudo = await ficheiro.read(MAX_UPLOAD + 1)
    if len(conteudo) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede 20 MB")
    return conteudo


def _mapa_json(mapeamento: str | None) -> dict | None:
    if not mapeamento:
        return None
    try:
        mapa = json.loads(mapeamento)
    except json.JSONDecodeError:
        raise ValueError("Mapeamento de colunas inválido") from None
    if not isinstance(mapa, dict):
        raise ValueError("Mapeamento de colunas inválido")
    return mapa


@app.post("/api/importar/extrato/analisar")
async def analisar_extrato(ficheiro: UploadFile = File(...), tipo: str = Form(...),
                           destino: str | None = Form(None), categoria: str | None = Form(None),
                           mapeamento: str | None = Form(None), atribuicoes: str | None = Form(None)):
    conteudo = await _ler_extrato(ficheiro)
    with conexao() as con:
        return extratos.processar(con, conteudo, ficheiro.filename or "", tipo, _mapa_json(mapeamento),
                                  destino, categoria, gravar=False, atribuicoes=_mapa_json(atribuicoes))


@app.post("/api/importar/extrato/confirmar")
async def confirmar_extrato(ficheiro: UploadFile = File(...), tipo: str = Form(...),
                            mapeamento: str = Form(...), destino: str | None = Form(None),
                            categoria: str | None = Form(None), atribuicoes: str | None = Form(None)):
    conteudo = await _ler_extrato(ficheiro)
    with conexao() as con:
        r = extratos.processar(con, conteudo, ficheiro.filename or "", tipo, _mapa_json(mapeamento),
                               destino, categoria, gravar=True, atribuicoes=_mapa_json(atribuicoes))
        if r["em_falta"]:
            raise ValueError("Faltam colunas obrigatórias: " + ", ".join(r["em_falta"]))
        return _com_odometros(con, r)


# ---------------------------------------------------------------- custos fixos (só administrador)
@app.get("/api/custos-fixos")
def listar_custos_fixos():
    with conexao() as con:
        return custos_fixos.listar(con)


@app.post("/api/custos-fixos", status_code=201)
def criar_custo_fixo(dados: dict = Body(...)):
    with conexao() as con:
        return custos_fixos.criar(con, dados)


@app.post("/api/custos-fixos/gerar")
def gerar_custos_fixos(dados: dict = Body(...)):
    ano, mes = parse_numero(dados.get("ano")), parse_numero(dados.get("mes"))
    if ano is None or not 2000 <= ano <= 2100 or mes is None:
        raise ValueError("Indique o ano e o mês")
    with conexao() as con:
        return custos_fixos.gerar_mes(con, int(ano), int(mes))


@app.post("/api/custos-fixos/{id_}/gerar-em-falta")
def gerar_custo_fixo_em_falta(id_: int):
    """Lança os meses em falta deste custo fixo (de data_inicio ao menor entre o mês atual e data_fim)."""
    with conexao() as con:
        return custos_fixos.gerar_meses_em_falta(con, id_)


@app.put("/api/custos-fixos/{id_}")
def editar_custo_fixo(id_: int, dados: dict = Body(...)):
    with conexao() as con:
        return custos_fixos.editar(con, id_, dados)


@app.delete("/api/custos-fixos/{id_}")
def apagar_custo_fixo(id_: int):
    with conexao() as con:
        custos_fixos.apagar(con, id_)
    return {"ok": True}


# ---------------------------------------------------------------- manutenção (só administrador)
@app.get("/api/manutencao")
def listar_manutencao(matricula: str | None = None):
    with conexao() as con:
        return {"itens": manutencao.listar(con, matricula), "limiar_aviso_km": manutencao.LIMIAR_AVISO_KM}


@app.post("/api/manutencao", status_code=201)
def criar_manutencao(dados: dict = Body(...)):
    with conexao() as con:
        return manutencao.criar(con, dados)


@app.put("/api/manutencao/{id_}")
def editar_manutencao(id_: int, dados: dict = Body(...)):
    with conexao() as con:
        return manutencao.editar(con, id_, dados)


@app.delete("/api/manutencao/{id_}")
def apagar_manutencao(id_: int):
    with conexao() as con:
        manutencao.apagar(con, id_)
    return {"ok": True}


def _com_odometros(con: sqlite3.Connection, r: dict) -> dict:
    """v6.9: recalcula o km atual de todas as viaturas e junta ao resumo as que subiram com a importação."""
    r["odometros_atualizados"] = odometro.recalcular_todas(con)
    if r["odometros_atualizados"] and r.get("mensagem"):
        r["mensagem"] += f", {len(r['odometros_atualizados'])} odómetro(s) atualizado(s)"
    return r


@app.post("/api/importar/gasoleo-csv")
async def importar_gasoleo(ficheiro: UploadFile = File(...)):
    conteudo = await ficheiro.read(MAX_UPLOAD + 1)
    if len(conteudo) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede 20 MB")
    with conexao() as con:
        r = importacao.importar_gasoleo_csv(con, conteudo, ficheiro.filename or "")
        return _com_odometros(con, r)


# ---------------------------------------------------------------- utilizadores e auditoria (só administrador)
def _nome_utilizador(valor) -> str:
    nome = re.sub(r"\s+", " ", str(valor or "")).strip()
    if not 1 <= len(nome) <= 40 or re.search(r"[\x00-\x1f,:|]", nome):
        raise ValueError("O nome tem de ter 1 a 40 caracteres (sem vírgulas, dois pontos ou barras)")
    return nome


def _credencial_valida(valor, perfil: str) -> str:
    texto = str(valor or "").strip()
    minimo, maximo = (8, 64) if perfil in ("admin", "contabilidade") else (4, 12)
    if not minimo <= len(texto) <= maximo:
        quem = "A password" if perfil in ("admin", "contabilidade") else "O PIN"
        raise ValueError(f"{quem} tem de ter entre {minimo} e {maximo} caracteres")
    return texto


def _viaturas_validas(con: sqlite3.Connection, valor, perfil: str) -> str:
    """'*' (todas) ou lista de matrículas existentes separadas por vírgula. Só o motorista é limitado."""
    if perfil != "motorista":
        return auth.TODAS_VIATURAS
    itens = valor if isinstance(valor, list) else str(valor if valor is not None else auth.TODAS_VIATURAS).split(",")
    itens = [str(i).strip() for i in itens if str(i).strip()]
    if not itens or itens == [auth.TODAS_VIATURAS]:
        return auth.TODAS_VIATURAS
    matriculas = []
    for item in itens:
        m = db.normalizar_matricula(item)
        if m == db.MATRICULA_GERAL:
            raise ValueError("A matrícula GERAL não pode ser atribuída a um motorista")
        if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
            raise ValueError(f"A matrícula {m} não existe")
        if m not in matriculas:
            matriculas.append(m)
    return ",".join(matriculas)


def _habitual_valida(con: sqlite3.Connection, valor, viaturas: str) -> str:
    """v6.16: '' (nenhuma) ou matrícula da frota (não GERAL) e, num motorista limitado, dentro das permitidas."""
    texto = str(valor or "").strip()
    if not texto:
        return ""
    m = db.resolver_matricula(con, texto)
    if m == db.MATRICULA_GERAL:
        raise ValueError("A matrícula GERAL não pode ser a viatura habitual")
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe")
    if viaturas != auth.TODAS_VIATURAS and m not in viaturas.split(","):
        raise ValueError(f"A viatura habitual {m} tem de estar nas viaturas permitidas")
    return m


def _utilizadores_listados(con: sqlite3.Connection) -> list[dict]:
    """Utilizadores da base de dados e os do .env (estes só se podem mudar no .env). Nunca devolve credenciais."""
    lista = []
    if auth.credenciais()["admin"]:
        lista.append({"id": None, "nome": auth.NOME_ADMIN, "perfil": "admin", "viaturas_permitidas": auth.TODAS_VIATURAS,
                      "ativo": True, "origem": "env", "token_version": None, "criado_em": None,
                      "matricula_habitual": ""})
    lista += [{"id": None, "nome": n, "perfil": "motorista", "viaturas_permitidas": auth.TODAS_VIATURAS,
               "ativo": True, "origem": "env", "token_version": None, "criado_em": None, "matricula_habitual": ""}
              for n in auth.nomes_motoristas_env()]
    for r in con.execute("SELECT id, nome, perfil, viaturas_permitidas, ativo, token_version, criado_em, anonimizado_em, "
                         "COALESCE(matricula_habitual, '') AS matricula_habitual FROM utilizadores ORDER BY ativo DESC, perfil, nome COLLATE NOCASE"):
        lista.append({**dict(r), "ativo": bool(r["ativo"]), "origem": "bd"})
    return lista


def _utilizador_bd(con: sqlite3.Connection, id_: int) -> dict:
    row = con.execute("SELECT * FROM utilizadores WHERE id = ?", (id_,)).fetchone()
    if not row:
        raise HTTPException(404, "Utilizador não encontrado")
    return dict(row)


def _garantir_admin_restante(con: sqlite3.Connection, ignorar_id: int) -> None:
    """Nunca deixar o sistema sem nenhum administrador capaz de entrar."""
    if auth.credenciais()["admin"]:
        return
    if not con.execute("SELECT 1 FROM utilizadores WHERE perfil = 'admin' AND ativo = 1 AND id != ?",
                       (ignorar_id,)).fetchone():
        raise ValueError("Tem de existir pelo menos um administrador ativo")


@app.patch("/api/utilizadores/me/interface")
def mudar_modo_interface(request: Request, dados: dict = Body(...)):
    """v6.14: o próprio utilizador (qualquer perfil) escolhe Modo Dia a Dia ('simples') ou Vista Avançada ('avancado')."""
    modo = str(dados.get("modo_interface") or dados.get("modo") or "").strip().lower()
    if modo not in db.MODOS_INTERFACE:
        raise ValueError("Modo de interface inválido: escolha «simples» (Dia a Dia) ou «avancado» (Avançado)")
    quem = auth.sessao_completa_do_pedido(request)
    if not quem:
        raise HTTPException(401, "Sessão expirada. Entre de novo.")
    with conexao() as con:
        antes = _modo_interface(con, quem)
        if quem.get("id"):
            con.execute("UPDATE utilizadores SET modo_interface = ? WHERE id = ?", (modo, quem["id"]))
        else:
            con.execute("INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (_chave_modo_env(quem), modo))
    _anotar(request, acao="MODO_INTERFACE", tabela="utilizadores", registo_id=quem.get("id"),
            detalhes={"antes": antes, "depois": modo})
    return {"modo_interface": modo}


@app.get("/api/utilizadores")
def listar_utilizadores():
    with conexao() as con:
        return _utilizadores_listados(con)


@app.post("/api/utilizadores", status_code=201)
def criar_utilizador(request: Request, dados: dict = Body(...)):
    nome = _nome_utilizador(dados.get("nome"))
    perfil = str(dados.get("perfil") or "motorista")
    if perfil not in auth.PERFIS:
        raise ValueError("Perfil inválido (admin, contabilidade ou motorista)")
    credencial = _credencial_valida(dados.get("credencial", dados.get("pin")), perfil)
    with conexao() as con:
        if nome.lower().startswith(rgpd.PREFIXO_ANONIMO.lower()):
            raise ValueError("Esse nome está reservado para utilizadores anonimizados")
        if nome.lower() in auth.nomes_reservados() or con.execute(
                "SELECT 1 FROM utilizadores WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone():
            raise ValueError("Já existe um utilizador com esse nome")
        if auth.pin_em_uso(credencial):
            raise ValueError("Essa password/PIN já está a ser usada. Escolha outra.")
        viaturas = _viaturas_validas(con, dados.get("viaturas_permitidas"), perfil)
        habitual = _habitual_valida(con, dados.get("matricula_habitual"), viaturas)
        cur = con.execute(
            "INSERT INTO utilizadores (nome, perfil, credencial_hash, viaturas_permitidas, criado_em, matricula_habitual) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (nome, perfil, auth.hash_pin(credencial), viaturas, datetime.now().isoformat(timespec="seconds"), habitual),
        )
        _anotar(request, tabela="utilizadores", registo_id=cur.lastrowid,
                detalhes={"nome": nome, "perfil": perfil, "viaturas_permitidas": viaturas,
                          "matricula_habitual": habitual})
        return _utilizadores_listados(con)


@app.put("/api/utilizadores/{id_}")
def editar_utilizador(id_: int, request: Request, dados: dict = Body(...)):
    """Credencial, viaturas permitidas, viatura habitual (v6.16) e estado. O nome e o perfil não mudam (os registos
    guardam o nome)."""
    with conexao() as con:
        atual = _utilizador_bd(con, id_)
        if atual.get("anonimizado_em") and (dados.get("ativo") or dados.get("credencial") or dados.get("pin")):
            raise ValueError("Utilizador anonimizado (RGPD): não pode ser reativado nem receber nova credencial")
        mudancas, acoes = {}, []
        if dados.get("credencial") not in (None, "") or dados.get("pin") not in (None, ""):
            credencial = _credencial_valida(dados.get("credencial", dados.get("pin")), atual["perfil"])
            if auth.pin_em_uso(credencial, ignorar_id=id_):
                raise ValueError("Essa password/PIN já está a ser usada. Escolha outra.")
            con.execute("UPDATE utilizadores SET credencial_hash = ?, token_version = token_version + 1 WHERE id = ?",
                        (auth.hash_pin(credencial), id_))
            acoes.append("ALTERAR_CREDENCIAL")  # sessões antigas deixam de valer no pedido seguinte
        if "viaturas_permitidas" in dados:
            viaturas = _viaturas_validas(con, dados["viaturas_permitidas"], atual["perfil"])
            if viaturas != atual["viaturas_permitidas"]:
                con.execute("UPDATE utilizadores SET viaturas_permitidas = ? WHERE id = ?", (viaturas, id_))
                mudancas["viaturas_permitidas"] = {"antes": atual["viaturas_permitidas"], "depois": viaturas}
                acoes.append("ALTERAR_VIATURAS")
        else:
            viaturas = atual["viaturas_permitidas"]
        habitual_antes = atual.get("matricula_habitual") or ""
        if "matricula_habitual" in dados or (habitual_antes and "viaturas_permitidas" in dados):
            habitual = _habitual_valida(con, dados.get("matricula_habitual", habitual_antes), viaturas)
            if habitual != habitual_antes:
                con.execute("UPDATE utilizadores SET matricula_habitual = ? WHERE id = ?", (habitual, id_))
                mudancas["matricula_habitual"] = {"antes": habitual_antes, "depois": habitual}
                acoes.append("ALTERAR_VIATURA_HABITUAL")
        if "ativo" in dados and bool(dados["ativo"]) != bool(atual["ativo"]):
            if not dados["ativo"]:
                _garantir_admin_restante(con, id_) if atual["perfil"] == "admin" else None
                con.execute("UPDATE utilizadores SET ativo = 0, token_version = token_version + 1 WHERE id = ?", (id_,))
                acoes.append("DESATIVAR")
            else:
                con.execute("UPDATE utilizadores SET ativo = 1 WHERE id = ?", (id_,))
                acoes.append("ATIVAR")
        _anotar(request, acao=acoes[0] if len(acoes) == 1 else "EDITAR", tabela="utilizadores", registo_id=id_,
                detalhes={"nome": atual["nome"], "acoes": acoes, **mudancas})
        return _utilizadores_listados(con)


@app.delete("/api/utilizadores/{id_}")
def desativar_utilizador(id_: int, request: Request):
    """Desativa (termina as sessões); nunca apaga: os lançamentos e a auditoria mantêm o nome."""
    with conexao() as con:
        atual = _utilizador_bd(con, id_)
        if atual["perfil"] == "admin":
            _garantir_admin_restante(con, id_)
        con.execute("UPDATE utilizadores SET ativo = 0, token_version = token_version + 1 WHERE id = ?", (id_,))
        _anotar(request, acao="DESATIVAR", tabela="utilizadores", registo_id=id_, detalhes={"nome": atual["nome"]})
        return _utilizadores_listados(con)


@app.post("/api/utilizadores/{id_}/terminar-sessoes")
def terminar_sessoes(id_: int, request: Request):
    """Termina todas as sessões do utilizador (todos os telemóveis): o próximo pedido pede login."""
    with conexao() as con:
        atual = _utilizador_bd(con, id_)
        con.execute("UPDATE utilizadores SET token_version = token_version + 1 WHERE id = ?", (id_,))
        _anotar(request, acao="TERMINAR_SESSOES", tabela="utilizadores", registo_id=id_,
                detalhes={"nome": atual["nome"]})
        return _utilizadores_listados(con)


@app.get("/api/utilizadores/{id_}/exportar-rgpd")
def exportar_rgpd(id_: int, request: Request, formato: str = "json"):
    """v6.13 (só admin): dados do perfil, registos lançados/confirmados e histórico de auditoria. Sem credenciais."""
    formato = (formato or "json").lower()
    if formato not in ("json", "csv"):
        raise HTTPException(400, "Formato inválido (json ou csv)")
    with conexao() as con:
        dados = rgpd.exportar(con, _utilizador_bd(con, id_))
    auditoria.registar(_utilizador(request), _perfil(request), "EXPORTAR_RGPD", "utilizadores", id_,
                       {"formato": formato, "registos": len(dados["registos"])}, auth.origem_pedido(request))
    if formato == "json":
        return JSONResponse(dados, headers={"Content-Disposition": f'attachment; filename="RGPD_utilizador_{id_}.json"'})
    return Response(content=rgpd.exportar_csv(dados), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="RGPD_utilizador_{id_}.csv"'})


@app.post("/api/utilizadores/{id_}/anonimizar")
def anonimizar_utilizador(id_: int, request: Request):
    """v6.13 (só admin): só utilizadores desativados. Troca nome e credencial e revoga o acesso; os registos
    históricos e a auditoria ficam intactos (conservação fiscal obrigatória)."""
    with conexao() as con:
        novo = rgpd.anonimizar(con, _utilizador_bd(con, id_))
        _anotar(request, acao="ANONIMIZAR", tabela="utilizadores", registo_id=id_, detalhes={"novo_nome": novo})
        return _utilizadores_listados(con)


@app.get("/api/auditoria")
def ver_auditoria(limite: int = 200, utilizador: str | None = None, acao: str | None = None,
                  tabela: str | None = None, desde: str | None = None, ate: str | None = None):
    with conexao() as con:
        return {"acoes": list(auditoria.ACOES),
                "itens": auditoria.listar(con, limite, utilizador, acao, tabela, desde, ate)}


# ---------------------------------------------------------------- importação SAF-T (PT)
@app.post("/api/faturacao/saft/analisar")
async def analisar_saft(ficheiro: UploadFile = File(...)):
    """Lê o XML SAF-T e devolve a previsão (nada é gravado)."""
    conteudo = await ficheiro.read(MAX_SAFT + 1)
    if len(conteudo) > MAX_SAFT:
        raise HTTPException(413, "O ficheiro SAF-T excede 50 MB")
    with conexao() as con:
        return saft.analisar(con, conteudo)


@app.post("/api/faturacao/saft/importar")
def importar_saft(request: Request, dados: dict = Body(...)):
    """Grava as faturas confirmadas na previsão (com a matrícula escolhida)."""
    faturas = dados.get("faturas")
    if not isinstance(faturas, list):
        raise ValueError("Falta a lista de faturas")
    with conexao() as con:
        return saft.gravar(con, faturas, _utilizador(request), marcar_pagas=bool(dados.get("marcar_pagas")))


# ---------------------------------------------------------------- dados de exemplo e backups
@app.get("/api/demo")
def estado_demo():
    with conexao() as con:
        n = demo.contar(con)
    return {"carregado": n > 0, "registos": n}


@app.post("/api/demo")
def carregar_demo():
    with conexao() as con:
        r = demo.carregar(con)
        odometro.recalcular_todas(con)
        return r


@app.delete("/api/demo")
def limpar_demo():
    with conexao() as con:
        r = demo.limpar(con)
        odometro.recalcular_todas(con)
        return r


@app.post("/api/backup")
def backup_agora():
    destino = db.fazer_backup(forcar=True)
    if not destino:
        raise ValueError("Ainda não existe base de dados para copiar")
    externa = backup_zip.copiar_bd_externa(manual=True)
    return {"ficheiro": destino.name, "externa": externa}


@app.get("/api/backups")
def listar_backups():
    """Backups .zip (pasta local e pasta externa configurada), com data e tamanho."""
    from . import config as cfg
    return {"pasta_externa": str(backup_zip.pasta_destino()),
            "pasta_configurada": cfg.obter("KAVENTRA_BACKUP_DIR"),
            "backup_externo_dir": cfg.obter("KAVENTRA_BACKUP_DIR"),
            "pasta_local": str(db.backups_dir()),
            "retencao_auto_dias": backup_zip.DIAS_RETENCAO_AUTO,
            "pasta_mensal": str(backup_zip.pasta_mensal()),
            "ultima_copia_externa": backup_zip.estado_copia_externa(),
            "backups": backup_zip.listar_zips()}


@app.put("/api/backups/destino")
def definir_destino_backup(dados: dict = Body(...)):
    """Define (ou limpa, com texto vazio) a pasta externa extra para os backups (KAVENTRA_BACKUP_DIR)."""
    pasta = backup_zip.definir_pasta_externa(str(dados.get("pasta", dados.get("backup_externo_dir")) or ""))
    return {"pasta_configurada": pasta, "pasta_externa": str(backup_zip.pasta_destino())}


@app.post("/api/backups/automatico")
def correr_backup_automatico():
    """Corre já a verificação do backup automático do dia (idempotente)."""
    return backup_zip.backup_automatico_se_necessario()


@app.post("/api/backups/zip")
def criar_backup_zip():
    """Backup completo manual (BD via Connection.backup() + comprovativos + chave)."""
    destino = backup_zip.criar_zip()
    externa = backup_zip.copiar_bd_externa(manual=True)
    return {"ficheiro": destino.name, "pasta": str(destino.parent), "externa": externa}


@app.post("/api/backups/restaurar")
def restaurar_backup(dados: dict = Body(...)):
    caminho = backup_zip.caminho_zip(str(dados.get("origem") or ""), str(dados.get("nome") or ""))
    return backup_zip.restaurar_zip(caminho)


@app.post("/api/backups/restaurar-ficheiro")
async def restaurar_backup_ficheiro(ficheiro: UploadFile = File(...)):
    """Restauro a partir de um .zip carregado pelo utilizador (ex.: copiado do OneDrive)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "upload.zip"
        total = 0
        with open(destino, "wb") as f:
            while bloco := await ficheiro.read(1024 * 1024):
                total += len(bloco)
                if total > backup_zip.MAX_ZIP_RESTAURO:
                    raise HTTPException(413, "O ficheiro é demasiado grande")
                f.write(bloco)
        return await asyncio.to_thread(backup_zip.restaurar_zip, destino)


@app.post("/api/sistema/zerar")
def zerar_sistema(request: Request, dados: dict = Body(...)):
    """Apaga todos os dados operacionais (só administrador). Exige a password de limpeza (.env) e a palavra
    ZERAR; faz antes um backup `pre_zerar_*.db`. Mantém utilizadores, configurações e auditoria.
    v6.17: só a partir do PC servidor ou da rede local; pelo túnel externo → 403, mesmo para o admin."""
    if not auth.pedido_rede_local(request):
        auditoria.registar(_utilizador(request), getattr(request.state, "perfil", None), "ACESSO_NEGADO",
                           detalhes={"zerar_sistema": "pedido fora da rede local"},
                           ip=auth.origem_pedido(request))
        raise HTTPException(403, "A limpeza total só pode ser feita no PC do escritório ou na rede local da empresa, "
                                 "nunca através do acesso externo.")
    if not zerar.password_valida(str(dados.get("password") or "")):
        auditoria.registar(_utilizador(request), getattr(request.state, "perfil", None), "ACESSO_NEGADO",
                           detalhes={"zerar_sistema": "password de limpeza inválida ou não configurada"},
                           ip=request.client.host if request.client else None)
        raise HTTPException(403, "Password de limpeza inválida ou não configurada")
    if str(dados.get("confirmacao") or "").strip() != zerar.CONFIRMACAO:
        raise ValueError(f"Escreva {zerar.CONFIRMACAO} para confirmar")
    backup = zerar.backup_antes_de_zerar()
    with conexao() as con:
        apagados = zerar.zerar(con)
    ficheiros = zerar.apagar_comprovativos()
    _anotar(request, acao="ZERAR_SISTEMA", detalhes={"backup": backup.name, "registos_apagados": apagados,
                                                      "comprovativos_apagados": ficheiros})
    return {"backup": backup.name, "apagados": apagados, "comprovativos": ficheiros}


# ---------------------------------------------------------------- frontend (tem de ficar no fim)
if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static_prefixo")  # /static/vendor/... (bibliotecas locais)
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
