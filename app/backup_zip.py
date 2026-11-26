"""Backup completo e restauro: ZIP com a base de dados, as fotografias dos comprovativos e a chave de sessão.

A base de dados corre em modo WAL: a cópia é SEMPRE feita com a API nativa `sqlite3.Connection.backup()`
(consistente mesmo com o servidor a escrever) e nunca se copiam os ficheiros `-wal` / `-shm`.

O destino é configurável (KAVENTRA_BACKUP_DIR no .env), por exemplo uma pasta sincronizada do OneDrive ou do
Google Drive. Por omissão fica em dados/backups/.

Restauro: antes de substituir os dados é criada uma cópia de salvaguarda `pre_restore_*.db` em dados/backups/.

v6.16: tudo o que vai para a pasta externa (ZIP diário, ZIP mensal, ZIP manual e a base de dados solta) é cifrado
(`.enc`, ver `cifra.py`); o restauro aceita `.zip` e `.zip.enc`. As cópias locais em dados/backups/ ficam em claro.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from . import cifra, config
from . import database as db

log = logging.getLogger("kaventra")

ZIPS_A_MANTER = 20
PREFIXO_ZIP = "KAVENTRA_backup_"
PREFIXO_AUTO = "auto_"
DIAS_RETENCAO_AUTO = 30
RE_NOME_AUTO = re.compile(r"^auto_(\d{4}-\d{2}-\d{2})\.zip(?:\.enc)?$")
PREFIXO_BD_EXTERNA = "KAVENTRA_db_"
RE_NOME_BD_EXTERNA = re.compile(r"^KAVENTRA_db_(\d{4}-\d{2}-\d{2})(?:_\d{6})?\.db(?:\.enc)?$")
# v6.15: cópia mensal permanente (nunca apagada pela retenção) em dados/backups/mensal/
PASTA_MENSAL = "mensal"
PREFIXO_MENSAL = "kaventra_"
RE_NOME_MENSAL = re.compile(r"^kaventra_\d{4}-\d{2}\.zip(?:\.enc)?$")
RE_NOME_ZIP = re.compile(r"^(?:KAVENTRA_backup_[\w.\-]+|auto_\d{4}-\d{2}-\d{2}|kaventra_\d{4}-\d{2})\.zip(?:\.enc)?$")
# v6.15: data e resultado (OK | Erro) da última cópia para a pasta externa, mostrados no painel de backups
FICHEIRO_ESTADO_EXTERNA = "ultima_copia_externa.json"
ENTRADA_BD = "dados/transportes.db"
ENTRADA_CHAVE = "dados/segredo.key"
PREFIXO_COMPROVATIVOS = "dados/comprovativos/"
TABELAS_OBRIGATORIAS = ("viaturas", "gasoleo", "oficina", "faturacao", "outros_gastos")
MAX_ZIP_RESTAURO = 2 * 1024**3  # 2 GB


def pasta_destino() -> Path:
    escolhida = config.obter("KAVENTRA_BACKUP_DIR")
    return Path(escolhida).expanduser() if escolhida else db.backups_dir()


def copiar_bd_consistente(destino: Path) -> bool:
    """Copia transportes.db para `destino` com a API de backup do SQLite. False se ainda não existe BD."""
    if not db.db_path().exists():
        return False
    origem = db.ligar()
    dest = sqlite3.connect(destino)
    try:
        origem.backup(dest)
    finally:
        dest.close()
        origem.close()
    return True


def criar_zip(destino: str | Path | None = None) -> Path:
    destino = Path(destino) if destino else pasta_destino()
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"{PREFIXO_ZIP}{datetime.now():%Y-%m-%d_%H%M%S}.zip"
    if _e_pasta_externa(destino):  # v6.16: nunca deixar um ZIP em claro na pasta externa
        with tempfile.TemporaryDirectory() as tmp:
            claro = Path(tmp) / final.name
            _escrever_zip(claro)
            final = cifra.cifrar_ficheiro(claro, final.with_name(final.name + cifra.EXTENSAO))
    else:
        _escrever_zip(final)
    _limpar_antigos(destino)
    return final


def _e_pasta_externa(pasta: Path) -> bool:
    ext = _pasta_externa_distinta()
    if ext is None:
        return False
    try:
        return Path(pasta).resolve() == ext.resolve()
    except OSError:
        return False


def _escrever_zip(final: Path) -> None:
    """Escreve o ZIP completo em `final` (via ficheiro .part, para nunca deixar um ZIP incompleto)."""
    parcial = final.with_suffix(".zip.part")
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "transportes.db"
        copiar_bd_consistente(copia)
        with zipfile.ZipFile(parcial, "w", compression=zipfile.ZIP_DEFLATED) as z:
            if copia.exists():
                z.write(copia, ENTRADA_BD)
            chave = db.DATA_DIR / "segredo.key"
            if chave.is_file():
                z.write(chave, ENTRADA_CHAVE)
            pasta = db.comprovativos_dir()
            if pasta.is_dir():
                for f in sorted(pasta.iterdir()):
                    if f.is_file():
                        # Fotografias já vêm comprimidas: guardar sem recomprimir
                        z.write(f, f"{PREFIXO_COMPROVATIVOS}{f.name}", compress_type=zipfile.ZIP_STORED)
    parcial.replace(final)


def _limpar_antigos(destino: Path) -> None:
    zips = [f for f in destino.glob(f"{PREFIXO_ZIP}*") if RE_NOME_ZIP.match(f.name)]
    for antigo in sorted(zips, key=lambda f: f.name)[:-ZIPS_A_MANTER]:
        try:
            antigo.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- backup automático diário (v6.4)
def nome_auto(dia: date) -> str:
    return f"{PREFIXO_AUTO}{dia:%Y-%m-%d}.zip"


def limpar_auto_antigos(pasta: Path, hoje: date | None = None, dias: int = DIAS_RETENCAO_AUTO) -> list[str]:
    """Apaga só `auto_AAAA-MM-DD.zip` com mais de `dias` dias (pela data do nome). Os backups manuais
    (KAVENTRA_backup_*), `pre_restore_*` e `pre_zerar_*` nunca são tocados."""
    hoje = hoje or date.today()
    limite = hoje - timedelta(days=dias)
    removidos: list[str] = []
    try:
        candidatos = list(pasta.glob(f"{PREFIXO_AUTO}*.zip")) + list(pasta.glob(f"{PREFIXO_AUTO}*.zip.enc"))
    except OSError:
        return removidos
    for f in candidatos:
        m = RE_NOME_AUTO.match(f.name)
        if not m or not f.is_file():
            continue
        try:
            data = date.fromisoformat(m.group(1))
            if data < limite:
                f.unlink()
                removidos.append(f.name)
        except (ValueError, OSError):
            continue
    return removidos


def _pasta_externa_distinta() -> Path | None:
    """Pasta externa configurada (KAVENTRA_BACKUP_DIR), se existir e for diferente de dados/backups."""
    escolhida = config.obter("KAVENTRA_BACKUP_DIR")
    if not escolhida:
        return None
    ext = Path(escolhida).expanduser()
    try:
        if ext.resolve() == db.backups_dir().resolve():
            return None
    except OSError:
        return None
    return ext


def _ficheiro_estado_externa() -> Path:
    return db.backups_dir() / FICHEIRO_ESTADO_EXTERNA


def registar_copia_externa(ok: bool, ficheiro: str | None = None, erro: str | None = None) -> None:
    """Grava a data/hora e o resultado da última tentativa de cópia externa (fora da BD: sobrevive a restauros)."""
    estado = {"data": datetime.now().isoformat(timespec="seconds"), "estado": "OK" if ok else "Erro",
              "ficheiro": ficheiro, "erro": None if ok else erro}
    try:
        db.garantir_pastas()
        _ficheiro_estado_externa().write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        log.warning("Não foi possível registar o estado da cópia externa: %s", e)


def estado_copia_externa() -> dict | None:
    """Última cópia externa registada: {data, estado: OK|Erro, ficheiro, erro}, ou None se nunca houve."""
    f = _ficheiro_estado_externa()
    if not f.is_file():
        return None
    try:
        estado = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("Estado da cópia externa ilegível: %s", e)
        return None
    return estado if isinstance(estado, dict) else None


def pasta_mensal() -> Path:
    return db.backups_dir() / PASTA_MENSAL


def nome_mensal(dia: date) -> str:
    return f"{PREFIXO_MENSAL}{dia:%Y-%m}.zip"


def garantir_mensal(hoje: date | None = None, origem: Path | None = None) -> str | None:
    """v6.15: `dados/backups/mensal/kaventra_AAAA-MM.zip`, criado uma vez por mês (a partir do ZIP diário, se
    houver) e nunca apagado pela retenção. Devolve o nome se foi criado agora, None se já existia."""
    hoje = hoje or date.today()
    pasta = pasta_mensal()
    destino = pasta / nome_mensal(hoje)
    if destino.is_file():
        return None
    pasta.mkdir(parents=True, exist_ok=True)
    if origem is not None and origem.is_file():
        parcial = destino.with_suffix(".zip.part")
        shutil.copy2(origem, parcial)
        parcial.replace(destino)
    else:
        _escrever_zip(destino)
    return destino.name


def copiar_mensal_externa(ext: Path, hoje: date | None = None) -> str | None:
    """v6.16: cópia cifrada do ZIP mensal na pasta externa (`kaventra_AAAA-MM.zip.enc`), uma vez por mês e nunca
    apagada. Devolve o nome se foi criada agora."""
    local = pasta_mensal() / nome_mensal(hoje or date.today())
    destino = ext / (local.name + cifra.EXTENSAO)
    if not local.is_file() or destino.is_file():
        return None
    cifra.cifrar_ficheiro(local, destino)
    return destino.name


def copiar_bd_externa(hoje: date | None = None, manual: bool = False) -> dict:
    """v6.12: cópia da base de dados (.db, via Connection.backup()) para a pasta externa (OneDrive, Google Drive,
    disco USB), com retenção de 30 dias. Automático: `KAVENTRA_db_AAAA-MM-DD.db.enc` (uma por dia); manual:
    `KAVENTRA_db_AAAA-MM-DD_HHMMSS.db.enc` (v6.16: cifrada, ver `cifra.py`). A pasta tem de existir (disco desligado = offline): nunca é criada aqui
    para não gravar no disco errado. Nunca levanta exceções: devolve {ficheiro, copiado, removidos, erro}."""
    hoje = hoje or date.today()
    resultado: dict = {"ficheiro": None, "copiado": False, "removidos": [], "erro": None}
    ext = _pasta_externa_distinta()
    if ext is None or not db.db_path().exists():
        return resultado
    nome = f"{PREFIXO_BD_EXTERNA}{hoje.isoformat()}" + (f"_{datetime.now():%H%M%S}" if manual else "") + ".db" + cifra.EXTENSAO
    resultado["ficheiro"] = nome
    try:
        if not ext.is_dir():
            raise OSError(f"a pasta {ext} não está disponível (disco desligado ou sincronização em pausa?)")
        destino = ext / nome
        if manual or not destino.is_file():
            with tempfile.TemporaryDirectory() as tmp:
                claro = Path(tmp) / "transportes.db"
                copiar_bd_consistente(claro)
                cifra.cifrar_ficheiro(claro, destino)
            resultado["copiado"] = True
        resultado["removidos"] = limpar_bd_externa_antiga(ext, hoje)
    except (OSError, sqlite3.Error, cifra.ErroCifra) as e:
        resultado["erro"] = f"Cópia externa da base de dados falhou: {e}"
    if resultado["copiado"] or resultado["erro"]:  # cópia já existente (mesmo dia) não muda a data registada
        registar_copia_externa(not resultado["erro"], nome, resultado["erro"])
    return resultado


def limpar_bd_externa_antiga(pasta: Path, hoje: date | None = None, dias: int = DIAS_RETENCAO_AUTO) -> list[str]:
    """Apaga só `KAVENTRA_db_AAAA-MM-DD*.db[.enc]` com mais de `dias` dias (pela data do nome)."""
    limite = (hoje or date.today()) - timedelta(days=dias)
    removidos: list[str] = []
    try:
        candidatos = list(pasta.glob(f"{PREFIXO_BD_EXTERNA}*.db")) + list(pasta.glob(f"{PREFIXO_BD_EXTERNA}*.db.enc"))
    except OSError:
        return removidos
    for f in candidatos:
        m = RE_NOME_BD_EXTERNA.match(f.name)
        if not m or not f.is_file():
            continue
        try:
            if date.fromisoformat(m.group(1)) < limite:
                f.unlink()
                removidos.append(f.name)
        except (ValueError, OSError):
            continue
    return removidos


def backup_automatico_se_necessario(hoje: date | None = None) -> dict:
    """Garante o `auto_AAAA-MM-DD.zip` de hoje em dados/backups/ e, se configurada, a cópia na pasta externa;
    depois aplica a retenção de 30 dias. Idempotente: chamar várias vezes no mesmo dia não repete o trabalho.
    A cópia externa falhar (disco desligado, OneDrive em pausa) nunca apaga nem impede a cópia local."""
    hoje = hoje or date.today()
    resultado: dict = {"ficheiro": nome_auto(hoje), "criado": False, "externa": None, "removidos": [], "erro": None}
    if not db.db_path().exists():
        resultado["ficheiro"] = None
        return resultado
    db.garantir_pastas()
    local = db.backups_dir() / resultado["ficheiro"]
    if not local.is_file():
        _escrever_zip(local)
        resultado["criado"] = True
    try:
        resultado["mensal"] = garantir_mensal(hoje, local)
    except OSError as e:
        resultado["mensal"] = None
        resultado["erro"] = f"Cópia mensal falhou: {e}"
        log.error(resultado["erro"])

    ext = _pasta_externa_distinta()
    if ext is not None:
        try:
            ext.mkdir(parents=True, exist_ok=True)
            destino = ext / (local.name + cifra.EXTENSAO)  # v6.16: cifrado
            if not destino.is_file():
                cifra.cifrar_ficheiro(local, destino)
            resultado["externa"] = True
            resultado["mensal_externa"] = copiar_mensal_externa(ext, hoje)
        except (OSError, cifra.ErroCifra) as e:
            resultado["externa"] = False
            erro_zip = f"Cópia externa falhou: {e}"
            resultado["erro"] = "; ".join(x for x in (resultado["erro"], erro_zip) if x)
            registar_copia_externa(False, local.name, erro_zip)
    for pasta in [db.backups_dir()] + ([ext] if ext is not None else []):
        resultado["removidos"] += limpar_auto_antigos(pasta, hoje)
    if ext is not None:  # v6.12: também a base de dados solta (.db), abrível sem descompactar
        bd = copiar_bd_externa(hoje)
        resultado["bd_externa"] = bd["ficheiro"] if bd["copiado"] or not bd["erro"] else None
        resultado["removidos"] += bd["removidos"]
        if bd["erro"]:
            resultado["erro"] = "; ".join(e for e in (resultado["erro"], bd["erro"]) if e)
    return resultado


def definir_pasta_externa(pasta: str) -> str:
    """Grava (ou limpa, se vazia) KAVENTRA_BACKUP_DIR no .env depois de confirmar que a pasta é gravável."""
    pasta = (pasta or "").strip()
    if pasta:
        caminho = Path(pasta).expanduser()
        try:
            caminho.mkdir(parents=True, exist_ok=True)
            teste = caminho / ".kaventra_teste"
            teste.write_text("ok", encoding="utf-8")
            teste.unlink()
        except OSError as e:
            raise ValueError(f"Não foi possível gravar nessa pasta: {e}") from e
        pasta = str(caminho)
    config.gravar("KAVENTRA_BACKUP_DIR", pasta)
    return pasta


# ---------------------------------------------------------------- listagem
def _pastas() -> list[tuple[str, Path]]:
    """(origem, pasta): a pasta local e, se configurada e diferente, a externa."""
    pastas = [("local", db.backups_dir()), ("mensal", pasta_mensal())]
    ext = pasta_destino()
    try:
        if ext.resolve() != db.backups_dir().resolve():
            pastas.append(("externa", ext))
    except OSError:
        pass
    return pastas


def listar_zips() -> list[dict]:
    """Backups .zip existentes (mais recentes primeiro), com data e tamanho."""
    itens = []
    for origem, pasta in _pastas():
        try:
            # dicionário por nome: no Windows o glob ignora maiúsculas (kaventra_* também apanha KAVENTRA_backup_*)
            ficheiros = list({f.name: f for prefixo in (PREFIXO_ZIP, PREFIXO_AUTO, PREFIXO_MENSAL)
                              for f in list(pasta.glob(f"{prefixo}*.zip")) + list(pasta.glob(f"{prefixo}*.zip.enc"))
                              if f.is_file() and RE_NOME_ZIP.match(f.name)}.values())
        except OSError:
            continue
        for f in ficheiros:
            try:
                st = f.stat()
            except OSError:
                continue
            itens.append({
                "origem": origem, "nome": f.name, "pasta": str(pasta), "cifrado": f.name.endswith(cifra.EXTENSAO),
                "data": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "tamanho": st.st_size,
            })
    itens.sort(key=lambda i: i["data"], reverse=True)
    return itens


def caminho_zip(origem: str, nome: str) -> Path:
    """Caminho de um backup escolhido na lista (valida o nome para não sair da pasta)."""
    if not RE_NOME_ZIP.match(nome or "") or Path(nome).name != nome:
        raise ValueError("Nome de backup inválido")
    for o, pasta in _pastas():
        if o == origem and (pasta / nome).is_file():
            return pasta / nome
    raise LookupError("Backup não encontrado")


# ---------------------------------------------------------------- restauro
def _validar_bd(ficheiro: Path) -> None:
    try:
        con = sqlite3.connect(f"file:{ficheiro.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise ValueError(f"Base de dados do backup inválida: {e}") from e
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("A base de dados do backup está corrompida")
        tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError as e:
        raise ValueError("O ficheiro do backup não é uma base de dados KAVENTRA") from e
    finally:
        con.close()
    em_falta = [t for t in TABELAS_OBRIGATORIAS if t not in tabelas]
    if em_falta:
        raise ValueError("O backup não tem as tabelas esperadas (" + ", ".join(em_falta) + ")")


def _substituir_bd(origem: Path) -> None:
    """Substitui o conteúdo da BD ativa pela do backup (API de backup: seguro com o servidor ligado)."""
    for tentativa in range(10):
        fonte = sqlite3.connect(origem)
        destino = db.ligar()
        try:
            fonte.backup(destino)
            return
        except sqlite3.OperationalError:
            if tentativa == 9:
                raise ValueError("A base de dados está ocupada. Tente de novo dentro de instantes.") from None
            time.sleep(0.5)
        finally:
            destino.close()
            fonte.close()


TABELAS_PRESERVADAS = ("utilizadores", "auditoria_log")


def _guardar_acessos() -> dict[str, list[dict]]:
    """Utilizadores e auditoria vivos: um restauro de dados nunca pode devolver acessos revogados nem apagar o histórico."""
    guardado: dict[str, list[dict]] = {}
    con = db.ligar()
    try:
        for tabela in TABELAS_PRESERVADAS:
            try:
                guardado[tabela] = [dict(r) for r in con.execute(f"SELECT * FROM {tabela}")]
            except sqlite3.Error:
                guardado[tabela] = []
    finally:
        con.close()
    return guardado


def _repor_acessos(guardado: dict[str, list[dict]]) -> None:
    con = db.ligar()
    try:
        for tabela, linhas in guardado.items():
            con.execute(f"DELETE FROM {tabela}")
            for linha in linhas:
                colunas = ", ".join(linha)
                marcas = ", ".join("?" for _ in linha)
                con.execute(f"INSERT INTO {tabela} ({colunas}) VALUES ({marcas})", tuple(linha.values()))
        con.commit()
    finally:
        con.close()


def restaurar_zip(zip_path: str | Path) -> dict:
    """Restaura um ZIP criado por `criar_zip` (`.zip` ou, v6.16, `.zip.enc` cifrado: verificado e desencriptado
    para uma pasta temporária). Faz antes `pre_restore_*.db` (cópia da BD atual)."""
    zip_path = Path(zip_path)
    if cifra.esta_cifrado(zip_path):
        with tempfile.TemporaryDirectory() as tmp:
            claro = Path(tmp) / "backup.zip"
            cifra.decifrar_ficheiro(zip_path, claro)
            resultado = _restaurar_zip_claro(claro)
        resultado.update(restaurado=zip_path.name, desencriptado=True)
        return resultado
    return _restaurar_zip_claro(zip_path)


def _restaurar_zip_claro(zip_path: Path) -> dict:
    if not zipfile.is_zipfile(zip_path):
        raise ValueError("O ficheiro não é um ZIP válido")
    with zipfile.ZipFile(zip_path) as z:
        nomes = z.namelist()
        if ENTRADA_BD not in nomes:
            raise ValueError("O ZIP não contém dados/transportes.db (não é um backup KAVENTRA)")
        if sum(i.file_size for i in z.infolist()) > MAX_ZIP_RESTAURO:
            raise ValueError("O ZIP é demasiado grande")
        db.garantir_pastas()
        with tempfile.TemporaryDirectory() as tmp:
            extraida = Path(tmp) / "transportes.db"
            with z.open(ENTRADA_BD) as src, open(extraida, "wb") as dst:
                shutil.copyfileobj(src, dst)
            _validar_bd(extraida)

            salvaguarda = db.backups_dir() / f"pre_restore_{datetime.now():%Y-%m-%d_%H%M%S}.db"
            tinha_bd = copiar_bd_consistente(salvaguarda)
            acessos = _guardar_acessos()
            _substituir_bd(extraida)

        comprovativos = 0
        pasta = db.comprovativos_dir()
        for nome in nomes:
            if not nome.startswith(PREFIXO_COMPROVATIVOS) or nome.endswith("/"):
                continue
            base = Path(nome[len(PREFIXO_COMPROVATIVOS):])
            if base.name != str(base) or base.name in ("", ".", ".."):
                continue  # ignora subpastas e tentativas de sair da pasta (zip-slip)
            with z.open(nome) as src, open(pasta / base.name, "wb") as dst:
                shutil.copyfileobj(src, dst)
            comprovativos += 1
        chave = db.DATA_DIR / "segredo.key"
        if ENTRADA_CHAVE in nomes and not chave.exists():
            chave.write_bytes(z.read(ENTRADA_CHAVE))  # a chave atual mantém-se (não termina sessões)

    # v6.15: logo a seguir ao restauro corre migrar() (via inicializar): um backup de uma versão antiga recebe
    # as colunas, tabelas e índices novos antes de repor os acessos e de voltar a servir pedidos
    db.inicializar()
    _repor_acessos(acessos)
    return {"restaurado": zip_path.name, "comprovativos": comprovativos, "migrado": True,
            "salvaguarda": salvaguarda.name if tinha_bd else None}
