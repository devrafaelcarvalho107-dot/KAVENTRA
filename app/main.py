"""API FastAPI do KAVENTRA (serve também o frontend PWA)."""
from __future__ import annotations

import asyncio
import json
import mimetypes
import re
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import auth
from . import backup_zip
from . import contabilidade
from . import custos_fixos
from . import database as db
from . import demo
from . import excel
from . import extratos
from . import fiscal
from . import importacao
from . import manutencao
from . import qr_at
from . import relatorios as rel
from . import saft
from . import tunel
from .calculos import (
    TAXA_IVA_PADRAO,
    completar_valores,
    iva_a_partir_final,
    iva_a_partir_sem_iva,
    parse_data,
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


app = FastAPI(title="KAVENTRA", version="4.0.0", lifespan=lifespan)


@app.middleware("http")
async def _controlo_acesso(request: Request, call_next):
    """Toda a API exige sessão, exceto login/health. O motorista só tem acesso a uma lista curta."""
    caminho = request.url.path
    if caminho.startswith("/api/") and caminho not in auth.ROTAS_PUBLICAS:
        quem = auth.sessao_do_pedido(request)
        if quem is None:
            return JSONResponse(status_code=401, content={"detail": "Sessão expirada. Entre de novo."})
        perfil, utilizador = quem
        if perfil == "motorista" and not auth.motorista_pode(request.method, caminho):
            return JSONResponse(status_code=403, content={"detail": "Sem permissão para esta operação"})
        request.state.perfil = perfil
        request.state.utilizador = utilizador
    resposta = await call_next(request)
    if caminho.startswith("/api/") and "cache-control" not in resposta.headers:
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


def _perfil(request: Request) -> str:
    return getattr(request.state, "perfil", "admin")


def _utilizador(request: Request) -> str:
    """Nome de quem fez o pedido (Admin ou o motorista autenticado), para o campo registado_por."""
    return getattr(request.state, "utilizador", None) or "Admin"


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


def _texto(valor) -> str | None:
    if valor is None:
        return None
    s = str(valor).strip()
    return s or None


# ---------------------------------------------------------------- sessão
@app.get("/api/health")
def health():
    return {"ok": True, "app": "KAVENTRA"}


@app.get("/api/sessao")
def sessao(request: Request):
    quem = auth.sessao_do_pedido(request)
    resposta = {"auth_ativa": auth.ativa(), "perfil": quem[0] if quem else None}
    if quem:
        resposta["nome"] = quem[1]
    return resposta


@app.post("/api/login")
def login(request: Request, dados: dict = Body(...)):
    if not auth.ativa():
        return {"perfil": "admin", "nome": auth.NOME_ADMIN, "auth_ativa": False}
    origem = auth.origem_pedido(request)
    espera = auth.segundos_bloqueado(origem)
    if espera:
        raise HTTPException(429, f"Demasiadas tentativas. Tente de novo dentro de {espera // 60 + 1} min.")
    quem = auth.identificar_credencial(origem, str(dados.get("password") or ""))
    if not quem:
        raise HTTPException(401, "Password ou PIN incorretos")
    perfil, nome = quem
    resposta = JSONResponse({"perfil": perfil, "nome": nome, "auth_ativa": True})
    resposta.set_cookie(
        auth.COOKIE, auth.emitir_token(perfil, nome), max_age=auth.DURACAO_SESSAO, httponly=True,
        samesite="lax", secure=auth.pedido_https(request), path="/",
    )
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
@app.get("/api/config")
def config():
    return {
        "produtos": list(db.PRODUTOS),
        "estados_oficina": list(db.ESTADOS_OFICINA),
        "categorias_outros": list(db.CATEGORIAS_OUTROS),
        "categorias_fixos": list(db.CATEGORIAS_FIXOS),
        "categorias_fixos_antigas": list(db.CATEGORIAS_FIXOS_ANTIGAS),
        "regras_custos_fixos": custos_fixos.REGRAS,
        "estados_pagamento": list(db.ESTADOS_PAGAMENTO),
        "prazo_pagamento_padrao": db.PRAZO_PAGAMENTO_PADRAO,
        "servicos_manutencao": list(manutencao.SERVICOS_SUGERIDOS),
        "tipos_extrato": {k: v["nome"] for k, v in extratos.TIPOS.items()},
        "estados_outros": list(db.ESTADOS_OUTROS),
        "tipos_viatura": list(db.TIPOS_VIATURA),
        "prestacoes_iuc": list(db.PRESTACOES_IUC),
        "estados_iuc": list(db.ESTADOS_IUC),
        "taxa_iva_padrao": TAXA_IVA_PADRAO,
        "matricula_geral": db.MATRICULA_GERAL,
        "url_rede": f"http://{ip_local()}:8000",
    }


# ---------------------------------------------------------------- viaturas
CAMPOS_FISCAIS_VIATURA = ("tipo_viatura", "mes_matricula", "valor_iuc_anual")


@app.get("/api/viaturas")
def listar_viaturas(request: Request):
    contagens = " + ".join(
        f"(SELECT COUNT(*) FROM {t} x WHERE x.matricula = v.matricula)" for t in rel.TABELAS
    )
    with conexao() as con:
        rows = con.execute(
            f"SELECT v.matricula, v.descricao, v.ativa, v.demo, {', '.join('v.' + c for c in db.PRAZOS_VIATURA)}, "
            f"{', '.join('v.' + c for c in CAMPOS_FISCAIS_VIATURA)}, "
            f"{contagens} AS n_registos "
            "FROM viaturas v ORDER BY v.matricula = ?, v.ativa DESC, v.matricula",
            (db.MATRICULA_GERAL,),
        ).fetchall()
        admin = _perfil(request) == "admin"
        kms = {r["matricula"]: manutencao.km_atual(con, r["matricula"]) for r in rows
               if admin and r["matricula"] != db.MATRICULA_GERAL}
    out = []
    for r in rows:
        d = {**dict(r), "ativa": bool(r["ativa"]), "demo": bool(r["demo"]), "geral": r["matricula"] == db.MATRICULA_GERAL}
        if admin:
            d["km_atual"] = kms.get(r["matricula"])
        d["tipo_viatura"] = d["tipo_viatura"] or db.TIPO_VIATURA_PADRAO
        if not admin:  # o motorista não precisa de valores de impostos
            d.pop("valor_iuc_anual", None)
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

    m = db.normalizar_matricula(reg.get("matricula"))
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
        km = parse_numero(reg["km"])
        if km is not None:
            if km < 0:
                raise ValueError("Os km não podem ser negativos")
            km = int(round(km))
        reg["km"] = km
    if reg.get("quantidade") is not None and reg["quantidade"] < 0:
        raise ValueError("A quantidade não pode ser negativa")
    for c in cfg["texto"]:
        reg[c] = _texto(reg.get(c))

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


@app.get("/api/registos/{tabela}/{id_}")
def obter_registo(tabela: str, id_: int):
    _tabela(tabela)
    with conexao() as con:
        return _obter(con, tabela, id_)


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
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        reg = preparar_registo(con, tabela, dados, atual)
        con.execute(
            f"UPDATE {tabela} SET {', '.join(f'{c} = ?' for c in reg)}, demo = 0 WHERE id = ?",
            [*reg.values(), id_],
        )
        planos = _atualizar_planos(con, tabela, dados, reg, _perfil(request))
        return {**_obter(con, tabela, id_), "planos_atualizados": planos}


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


@app.post("/api/qr-at/interpretar")
def interpretar_qr(dados: dict = Body(...)):
    return qr_at.interpretar(str(dados.get("texto") or ""))


@app.delete("/api/registos/{tabela}/{id_}")
def apagar_registo(tabela: str, id_: int):
    cfg = _tabela(tabela)
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        con.execute(f"DELETE FROM {tabela} WHERE id = ?", (id_,))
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
        if _perfil(request) == "motorista" and not _motorista_pode_anexar(atual):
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


def _motorista_pode_anexar(registo: dict) -> bool:
    if registo.get("criado_por") != "motorista" or not registo.get("criado_em"):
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
    return FileResponse(caminho, headers={"Cache-Control": "private, max-age=86400"})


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


@app.get("/api/alertas")
def alertas(dias: int = 30):
    with conexao() as con:
        return rel.alertas_prazos(con, dias=dias)


@app.get("/api/meus-registos")
def meus_registos(request: Request, limite: int = 30):
    limite = max(1, min(int(limite), 100))
    with conexao() as con:
        return rel.ultimos_lancamentos(con, limite, so_motorista=_perfil(request) == "motorista")


@app.get("/api/anos")
def anos():
    with conexao() as con:
        return rel.anos_disponiveis(con)


@app.get("/api/efatura/pendentes")
def efatura_pendentes(matricula: str | None = None):
    with conexao() as con:
        return rel.faturas_pendentes(con, matricula)


@app.get("/api/calcular-iva")
def calcular_iva(valor: str, taxa: str | None = None, modo: str = "sem_iva"):
    v = parse_numero(valor)
    if v is None:
        raise ValueError("Indique o valor")
    t = parse_numero(taxa)
    t = TAXA_IVA_PADRAO if t is None else t
    if modo == "final":
        return iva_a_partir_final(v, t)
    if modo == "sem_iva":
        return iva_a_partir_sem_iva(v, t)
    raise ValueError("Modo inválido (sem_iva ou final)")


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
                           mapeamento: str | None = Form(None)):
    conteudo = await _ler_extrato(ficheiro)
    with conexao() as con:
        return extratos.processar(con, conteudo, ficheiro.filename or "", tipo, _mapa_json(mapeamento),
                                  destino, categoria, gravar=False)


@app.post("/api/importar/extrato/confirmar")
async def confirmar_extrato(ficheiro: UploadFile = File(...), tipo: str = Form(...),
                            mapeamento: str = Form(...), destino: str | None = Form(None),
                            categoria: str | None = Form(None)):
    conteudo = await _ler_extrato(ficheiro)
    with conexao() as con:
        r = extratos.processar(con, conteudo, ficheiro.filename or "", tipo, _mapa_json(mapeamento),
                               destino, categoria, gravar=True)
        if r["em_falta"]:
            raise ValueError("Faltam colunas obrigatórias: " + ", ".join(r["em_falta"]))
        return r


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


@app.post("/api/importar/gasoleo-csv")
async def importar_gasoleo(ficheiro: UploadFile = File(...)):
    conteudo = await ficheiro.read(MAX_UPLOAD + 1)
    if len(conteudo) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede 20 MB")
    with conexao() as con:
        return importacao.importar_gasoleo_csv(con, conteudo)


# ---------------------------------------------------------------- motoristas (vários PINs)
def _nome_motorista(valor) -> str:
    nome = re.sub(r"\s+", " ", str(valor or "")).strip()
    if not 1 <= len(nome) <= 40 or re.search(r"[\x00-\x1f,:|]", nome):
        raise ValueError("O nome do motorista tem de ter 1 a 40 caracteres (sem vírgulas, dois pontos ou barras)")
    return nome


def _pin_valido(valor) -> str:
    pin = str(valor or "").strip()
    if not 4 <= len(pin) <= 12:
        raise ValueError("O PIN tem de ter entre 4 e 12 caracteres")
    return pin


def _motoristas_listados(con: sqlite3.Connection) -> list[dict]:
    lista = [{"id": None, "nome": n, "ativo": True, "origem": "env"} for n in auth.nomes_motoristas_env()]
    for r in con.execute("SELECT id, nome, ativo FROM motoristas ORDER BY nome COLLATE NOCASE"):
        lista.append({"id": r["id"], "nome": r["nome"], "ativo": bool(r["ativo"]), "origem": "bd"})
    return lista


@app.get("/api/motoristas")
def listar_motoristas():
    with conexao() as con:
        return _motoristas_listados(con)


@app.post("/api/motoristas", status_code=201)
def criar_motorista(dados: dict = Body(...)):
    nome, pin = _nome_motorista(dados.get("nome")), _pin_valido(dados.get("pin"))
    with conexao() as con:
        if nome.lower() in {n.lower() for n in auth.motoristas()} | {auth.NOME_ADMIN.lower()}:
            raise ValueError("Já existe um motorista com esse nome")
        if auth.pin_em_uso(pin):
            raise ValueError("Esse PIN já está a ser usado. Escolha outro.")
        con.execute("INSERT INTO motoristas (nome, pin_hash, criado_em) VALUES (?, ?, ?)",
                    (nome, auth.hash_pin(pin), datetime.now().isoformat(timespec="seconds")))
        return _motoristas_listados(con)


@app.put("/api/motoristas/{id_}")
def editar_motorista(id_: int, dados: dict = Body(...)):
    with conexao() as con:
        atual = con.execute("SELECT * FROM motoristas WHERE id = ?", (id_,)).fetchone()
        if not atual:
            raise HTTPException(404, "Motorista não encontrado")
        if dados.get("pin") not in (None, ""):
            pin = _pin_valido(dados["pin"])
            if auth.pin_em_uso(pin, ignorar_nome=atual["nome"]):
                raise ValueError("Esse PIN já está a ser usado. Escolha outro.")
            con.execute("UPDATE motoristas SET pin_hash = ? WHERE id = ?", (auth.hash_pin(pin), id_))
        if "ativo" in dados:
            con.execute("UPDATE motoristas SET ativo = ? WHERE id = ?", (1 if dados["ativo"] else 0, id_))
        return _motoristas_listados(con)


@app.delete("/api/motoristas/{id_}")
def desativar_motorista(id_: int):
    """Desativa (a sessão deixa de funcionar); os lançamentos mantêm o nome em registado_por."""
    with conexao() as con:
        if not con.execute("SELECT 1 FROM motoristas WHERE id = ?", (id_,)).fetchone():
            raise HTTPException(404, "Motorista não encontrado")
        con.execute("UPDATE motoristas SET ativo = 0 WHERE id = ?", (id_,))
        return _motoristas_listados(con)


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
        return saft.gravar(con, faturas, _utilizador(request))


# ---------------------------------------------------------------- dados de exemplo e backups
@app.get("/api/demo")
def estado_demo():
    with conexao() as con:
        n = demo.contar(con)
    return {"carregado": n > 0, "registos": n}


@app.post("/api/demo")
def carregar_demo():
    with conexao() as con:
        return demo.carregar(con)


@app.delete("/api/demo")
def limpar_demo():
    with conexao() as con:
        return demo.limpar(con)


@app.post("/api/backup")
def backup_agora():
    destino = db.fazer_backup(forcar=True)
    if not destino:
        raise ValueError("Ainda não existe base de dados para copiar")
    return {"ficheiro": destino.name}


@app.get("/api/backups")
def listar_backups():
    """Backups .zip (pasta local e pasta externa configurada), com data e tamanho."""
    return {"pasta_externa": str(backup_zip.pasta_destino()), "backups": backup_zip.listar_zips()}


@app.post("/api/backups/zip")
def criar_backup_zip():
    """Backup completo manual (BD via Connection.backup() + comprovativos + chave)."""
    destino = backup_zip.criar_zip()
    return {"ficheiro": destino.name, "pasta": str(destino.parent)}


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


# ---------------------------------------------------------------- frontend (tem de ficar no fim)
if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static_prefixo")  # /static/vendor/... (bibliotecas locais)
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
