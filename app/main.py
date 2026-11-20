"""API FastAPI do KAVENTRA (serve também o frontend PWA)."""
from __future__ import annotations

import asyncio
import mimetypes
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import database as db
from . import demo
from . import excel
from . import importacao
from . import relatorios as rel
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


app = FastAPI(title="KAVENTRA", version="1.0.0", lifespan=lifespan)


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


# ---------------------------------------------------------------- configuração
@app.get("/api/config")
def config():
    return {
        "produtos": list(db.PRODUTOS),
        "estados_oficina": list(db.ESTADOS_OFICINA),
        "categorias_outros": list(db.CATEGORIAS_OUTROS),
        "estados_outros": list(db.ESTADOS_OUTROS),
        "taxa_iva_padrao": TAXA_IVA_PADRAO,
        "matricula_geral": db.MATRICULA_GERAL,
        "url_rede": f"http://{ip_local()}:8000",
    }


# ---------------------------------------------------------------- viaturas
@app.get("/api/viaturas")
def listar_viaturas():
    contagens = " + ".join(
        f"(SELECT COUNT(*) FROM {t} x WHERE x.matricula = v.matricula)" for t in rel.TABELAS
    )
    with conexao() as con:
        rows = con.execute(
            f"SELECT v.matricula, v.descricao, v.ativa, v.demo, {contagens} AS n_registos "
            "FROM viaturas v ORDER BY v.matricula = ?, v.ativa DESC, v.matricula",
            (db.MATRICULA_GERAL,),
        ).fetchall()
    return [
        {**dict(r), "ativa": bool(r["ativa"]), "demo": bool(r["demo"]), "geral": r["matricula"] == db.MATRICULA_GERAL}
        for r in rows
    ]


@app.post("/api/viaturas", status_code=201)
def criar_viatura(dados: dict = Body(...)):
    m = db.normalizar_matricula(dados.get("matricula"))
    if not m:
        raise ValueError("Indique a matrícula")
    with conexao() as con:
        if con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
            raise ValueError(f"A matrícula {m} já existe")
        con.execute(
            "INSERT INTO viaturas (matricula, descricao, ativa) VALUES (?, ?, ?)",
            (m, _texto(dados.get("descricao")), 1 if dados.get("ativa", True) else 0),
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
        con.execute(
            "UPDATE viaturas SET matricula = ?, descricao = ?, ativa = ? WHERE matricula = ?",
            (nova_m, descricao, ativa, atual_m),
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

    m = db.normalizar_matricula(reg.get("matricula"))
    if not m:
        raise ValueError("Indique a matrícula")
    if not con.execute("SELECT 1 FROM viaturas WHERE matricula = ?", (m,)).fetchone():
        raise ValueError(f"A matrícula {m} não existe. Crie-a primeiro em Viaturas.")
    if m == db.MATRICULA_GERAL and tabela != "outros_gastos":
        raise ValueError("A matrícula GERAL só pode ser usada em Outros Gastos")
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
        if reg["categoria"] not in db.CATEGORIAS_OUTROS:
            raise ValueError("Categoria inválida")
        reg["estado_efatura"] = reg.get("estado_efatura") or db.ESTADOS_OUTROS[0]
        if reg["estado_efatura"] not in db.ESTADOS_OUTROS:
            raise ValueError("Estado e-Fatura inválido")
        if reg["estado_efatura"] == "Isento IVA" and reg.get("taxa_iva") is None:
            reg["taxa_iva"] = 0.0

    reg = completar_valores(reg)
    return {k: reg[k] for k in cfg["campos"]}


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


@app.post("/api/registos/{tabela}", status_code=201)
def criar_registo(tabela: str, dados: dict = Body(...)):
    _tabela(tabela)
    with conexao() as con:
        reg = preparar_registo(con, tabela, dados)
        cols = list(reg)
        cur = con.execute(
            f"INSERT INTO {tabela} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            [reg[c] for c in cols],
        )
        return _obter(con, tabela, cur.lastrowid)


@app.put("/api/registos/{tabela}/{id_}")
def editar_registo(tabela: str, id_: int, dados: dict = Body(...)):
    _tabela(tabela)
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        reg = preparar_registo(con, tabela, dados, atual)
        con.execute(
            f"UPDATE {tabela} SET {', '.join(f'{c} = ?' for c in reg)}, demo = 0 WHERE id = ?",
            [*reg.values(), id_],
        )
        return _obter(con, tabela, id_)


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
async def enviar_comprovativo(tabela: str, id_: int, ficheiro: UploadFile = File(...)):
    cfg = _tabela(tabela)
    if not cfg["comprovativo"]:
        raise HTTPException(400, "Este tipo de registo não tem comprovativo")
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
    nome = f"{tabela}_{id_}_{uuid.uuid4().hex[:12]}{ext}"
    with conexao() as con:
        atual = _obter(con, tabela, id_)
        (db.comprovativos_dir() / nome).write_bytes(conteudo)
        con.execute(f"UPDATE {tabela} SET comprovativo_path = ? WHERE id = ?", (nome, id_))
    _apagar_ficheiro(atual.get("comprovativo_path"))
    return {"comprovativo_path": nome}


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


# ---------------------------------------------------------------- relatórios
@app.get("/api/dashboard")
def dashboard(ano: int = Query(...), mes: int | None = None):
    with conexao() as con:
        return rel.dashboard(con, ano, mes or None)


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
        conteudo = excel.gerar_excel(con, ano, mes)
    nome = f"KAVENTRA_{ano}-{mes:02d}.xlsx" if mes else f"KAVENTRA_{ano}.xlsx"
    return Response(
        content=conteudo,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


@app.post("/api/importar/gasoleo-csv")
async def importar_gasoleo(ficheiro: UploadFile = File(...)):
    conteudo = await ficheiro.read(MAX_UPLOAD + 1)
    if len(conteudo) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede 20 MB")
    with conexao() as con:
        return importacao.importar_gasoleo_csv(con, conteudo)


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


# ---------------------------------------------------------------- frontend (tem de ficar no fim)
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
