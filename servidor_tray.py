"""KAVENTRA em segundo plano, com ícone na área de notificação do Windows (junto ao relógio).

Arranque sem janela: INICIAR_KAVENTRA.vbs (usa pythonw.exe). Arranque com o Windows: tarefa
agendada KAVENTRA_Servidor (app/arranque.py, ATIVAR_ARRANQUE_WINDOWS.bat).
Fechar o browser NÃO para o servidor; só "Sair / Parar Servidor" no menu do ícone.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

PORTA = 8000
URL_LOCAL = f"http://localhost:{PORTA}"
SEM_JANELA = 0x08000000

# Registo com rotação em dados/servidor.log (5 MB x 3): arranques, erros, backups e reinícios do túnel
from app.vigilante import configurar_log  # noqa: E402

LOG_FICHEIRO = BASE_DIR / "dados" / "servidor.log"
_logger = configurar_log(LOG_FICHEIRO)


class _ParaLog:
    """pythonw.exe não tem consola: tudo o que for escrito em stdout/stderr vai para o registo."""
    def __init__(self, nivel: int) -> None:
        self.nivel = nivel

    def write(self, texto: str) -> int:
        for linha in str(texto).rstrip().splitlines():
            if linha.strip():
                _logger.log(self.nivel, linha.rstrip())
        return len(texto)

    def flush(self) -> None:
        pass


if sys.stdout is None or sys.executable.lower().endswith("pythonw.exe"):
    sys.stdout, sys.stderr = _ParaLog(20), _ParaLog(40)


def log(msg: str, erro: bool = False) -> None:
    (_logger.error if erro else _logger.info)(msg)


# ---------------------------------------------------------------- Windows
def mensagem(texto: str, titulo: str = "KAVENTRA", icone: int = 0x40) -> None:
    ctypes.windll.user32.MessageBoxW(None, texto, titulo, icone | 0x40000)  # MB_TOPMOST


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_mutex = None


def instancia_unica() -> bool:
    global _mutex
    _mutex = _kernel32.CreateMutexW(None, False, "Local\\KAVENTRA_Servidor")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def impedir_suspensao(ativo: bool) -> None:
    """Enquanto o servidor corre, o Windows não entra em suspensão (o ecrã pode desligar).
    SetThreadExecutionState vale para a thread que o chama: usar sempre através de GuardaSuspensao."""
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED if ativo else ES_CONTINUOUS
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


class GuardaSuspensao:
    """Thread de longa duração que mantém o pedido «sistema necessário» ao Windows (v6.12).
    O estado escolhido no menu do ícone fica no .env (KAVENTRA_IMPEDIR_SUSPENSAO=1|0)."""
    CHAVE = "KAVENTRA_IMPEDIR_SUSPENSAO"

    def __init__(self) -> None:
        from app import config
        self.ativo = config.obter(self.CHAVE, "1").strip() != "0"
        self._mudou = threading.Event()
        self._parar = False
        self._thread = threading.Thread(target=self._correr, name="kaventra-suspensao", daemon=True)

    def _correr(self) -> None:
        while True:
            impedir_suspensao(self.ativo and not self._parar)
            if self._parar:
                return
            self._mudou.wait()
            self._mudou.clear()

    def iniciar(self) -> None:
        self._thread.start()
        log(f"Impedir suspensão do PC: {'ativo' if self.ativo else 'desligado'}")

    def alternar(self) -> None:
        from app import config
        self.ativo = not self.ativo
        config.gravar(self.CHAVE, "1" if self.ativo else "0")
        self._mudou.set()
        log(f"Impedir suspensão do PC: {'ativo' if self.ativo else 'desligado'}")
        notificar("O PC já não entra em suspensão enquanto o KAVENTRA estiver ligado." if self.ativo
                  else "O Windows volta a poder suspender o PC (o servidor fica inacessível durante a suspensão).")

    def parar(self) -> None:
        self._parar = True
        self._mudou.set()
        self._thread.join(timeout=2)


def copiar(texto: str) -> None:
    subprocess.run(["clip"], input=texto.encode("utf-16-le"), creationflags=SEM_JANELA, check=False)


def arranque_ativo() -> bool:
    """Estado real: existe a tarefa agendada KAVENTRA_Servidor?"""
    from app import arranque
    return arranque.tarefa_existe()


def alternar_arranque() -> None:
    """Liga/desliga o arranque com o Windows (Agendador de Tarefas, tarefa KAVENTRA_Servidor)."""
    from app import arranque
    ok, msg = arranque.alternar()
    log(f"Arranque com o Windows: {msg}", erro=not ok)
    if not ok:
        notificar("Não foi possível alterar o arranque com o Windows. Veja dados/servidor.log")
    elif arranque.tarefa_existe():
        notificar("O KAVENTRA passa a arrancar sozinho quando inicia sessão no Windows.")
    else:
        notificar("Já não arranca com o Windows.")


# ---------------------------------------------------------------- servidor
class Servidor:
    def __init__(self) -> None:
        from app import tunel

        self.tunel = tunel.GestorTunel()
        self._bloqueio = threading.Lock()
        self._novo_uvicorn()

    def _novo_uvicorn(self) -> None:
        """Cada arranque precisa de um uvicorn.Server novo (um servidor parado não volta a arrancar)."""
        import uvicorn

        cfg = uvicorn.Config("app.main:app", host="0.0.0.0", port=PORTA, log_level="warning",
                             log_config=None, access_log=False)
        self.uvicorn = uvicorn.Server(cfg)
        self._thread = threading.Thread(target=self._correr, name="kaventra-http", daemon=True)

    def _correr(self) -> None:
        try:
            self.uvicorn.run()
        except BaseException:  # noqa: BLE001
            log("Servidor terminou com erro:\n" + traceback.format_exc(), erro=True)

    def _arrancar_http(self) -> bool:
        self._thread.start()
        for _ in range(100):
            if self.uvicorn.started:
                return True
            if not self._thread.is_alive():
                return False
            time.sleep(0.1)
        return self.uvicorn.started

    def iniciar(self) -> bool:
        if not self._arrancar_http():
            return False
        self.tunel.iniciar()
        return True

    def reiniciar(self) -> bool:
        """Chamado pelo vigilante quando /api/health deixa de responder: para o uvicorn bloqueado e arranca
        um novo na mesma porta (algumas tentativas, enquanto o Windows liberta a porta). O túnel mantém-se."""
        with self._bloqueio:
            self.uvicorn.should_exit = True
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                self.uvicorn.force_exit = True
                self._thread.join(timeout=5)
            for tentativa in range(1, 6):
                self._novo_uvicorn()
                if self._arrancar_http():
                    log(f"Servidor HTTP reiniciado (tentativa {tentativa})")
                    return True
                time.sleep(2)
            log("Não foi possível reiniciar o servidor HTTP", erro=True)
            return False

    def parar(self) -> None:
        self.tunel.parar()
        self.uvicorn.should_exit = True
        self._thread.join(timeout=10)


def url_telemovel() -> str:
    from app import tunel
    from app.rede import ip_local

    return tunel.estado().get("url") or f"http://{ip_local()}:{PORTA}"


# ---------------------------------------------------------------- ícone
_icone = None


def notificar(texto: str) -> None:
    if _icone is not None:
        try:
            _icone.notify(texto, "KAVENTRA")
            return
        except Exception:  # noqa: BLE001 - notificação do Windows indisponível: fica só no log
            pass
    log(texto)


def desenhar_icone():
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(15, 118, 110))
    try:
        fonte = ImageFont.truetype("arialbd.ttf", 40)
    except OSError:
        fonte = ImageFont.load_default()
    d.text((32, 33), "K", fill="white", font=fonte, anchor="mm")
    return img


def mostrar_qr() -> None:
    import qrcode
    from PIL import ImageDraw

    url = url_telemovel()
    img = qrcode.make(url, box_size=10, border=3).convert("RGB")
    legenda = img.resize((img.width, img.height + 40))
    legenda.paste((255, 255, 255), (0, 0, legenda.width, legenda.height))
    legenda.paste(img, (0, 0))
    ImageDraw.Draw(legenda).text((legenda.width // 2, img.height + 14), url, fill="black", anchor="mm")
    caminho = BASE_DIR / "dados" / "qr_acesso.png"
    legenda.save(caminho)
    os.startfile(caminho)  # abre no visualizador de imagens do Windows


def escolher_pasta_backup() -> None:
    import tkinter as tk
    from tkinter import filedialog

    from app import backup_zip, config

    raiz = tk.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)
    pasta = filedialog.askdirectory(title="Pasta para os backups (ex.: OneDrive ou Google Drive)",
                                    initialdir=str(backup_zip.pasta_destino()))
    raiz.destroy()
    if pasta:
        config.gravar("KAVENTRA_BACKUP_DIR", str(Path(pasta)))
        notificar(f"Os backups passam a ser gravados em {pasta}")


def backup_agora() -> None:
    from app import backup_zip

    try:
        zipf = backup_zip.criar_zip()
        log(f"Backup manual criado: {zipf}")
        externa = backup_zip.copiar_bd_externa()
        if externa.get("erro"):
            log(f"Cópia externa da base de dados: {externa['erro']}", erro=True)
        notificar(f"Backup criado: {zipf.name}\n{zipf.parent}")
    except Exception as exc:  # noqa: BLE001
        log("Erro no backup:\n" + traceback.format_exc(), erro=True)
        mensagem(f"Não foi possível criar o backup:\n{exc}", icone=0x10)


def abrir_log() -> None:
    LOG_FICHEIRO.touch(exist_ok=True)
    subprocess.Popen(["notepad.exe", str(LOG_FICHEIRO)])


def em_fundo(funcao):
    """As ações do menu correm numa thread para não bloquear o ícone."""
    def acao(_icon=None, _item=None):
        def correr():
            try:
                funcao()
            except Exception as exc:  # noqa: BLE001
                log(traceback.format_exc(), erro=True)
                mensagem(f"Erro: {exc}", icone=0x10)
        threading.Thread(target=correr, daemon=True).start()
    return acao


def main() -> None:
    global _icone
    if not instancia_unica():
        webbrowser.open(URL_LOCAL)  # já está a correr: só abre o painel
        return

    try:
        import pystray
    except ImportError:
        mensagem("Falta instalar componentes. Execute INICIAR_SERVIDOR.bat uma vez.", icone=0x10)
        return

    from app import config

    novas = config.criar_env_se_faltar()
    servidor = Servidor()
    if not servidor.iniciar():
        mensagem(f"O KAVENTRA não conseguiu arrancar. A porta {PORTA} pode estar ocupada por outro "
                 f"programa (por exemplo o INICIAR_SERVIDOR.bat).\n\nVeja dados\\servidor.log", icone=0x10)
        log(f"Falha no arranque (porta {PORTA})", erro=True)
        return
    suspensao = GuardaSuspensao()
    suspensao.iniciar()
    log(f"Servidor iniciado na porta {PORTA}")
    try:  # com a tarefa agendada ativa, o atalho antigo da pasta de arranque lançaria uma 2.ª instância
        from app import arranque
        if arranque.tarefa_existe():
            arranque.limpar_atalhos_antigos()
    except Exception:  # noqa: BLE001
        log(traceback.format_exc(), erro=True)

    from app import backup_zip, tunel
    from app.vigilante import Vigilante

    vigilante = Vigilante(URL_LOCAL, lambda: tunel.estado().get("url"), servidor.tunel.reiniciar, _logger,
                          tarefa_diaria=backup_zip.backup_automatico_se_necessario,
                          reiniciar_servidor=servidor.reiniciar)
    vigilante.iniciar()

    if novas:
        copiar(novas["admin"])
        mensagem(
            "Foram criadas as credenciais de acesso (ficheiro .env na pasta do KAVENTRA):\n\n"
            f"Password de administrador:  {novas['admin']}\n"
            f"PIN dos motoristas:  {novas['pin']}\n\n"
            "A password de administrador foi copiada. Guarde-as num local seguro.\n"
            "Pode alterá-las no ficheiro .env (depois reinicie o KAVENTRA)."
        )

    def link_telemovel():
        url = url_telemovel()
        copiar(url)
        notificar(f"Link copiado: {url}")

    def sair(icon, _item):
        icon.visible = False
        vigilante.parar()
        servidor.parar()
        suspensao.parar()
        log("Servidor parado")
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Abrir Painel no Browser", lambda *_: webbrowser.open(URL_LOCAL), default=True),
        pystray.MenuItem("Copiar Link de Acesso (Telemóvel)", em_fundo(link_telemovel)),
        pystray.MenuItem("Mostrar QR Code de Acesso", em_fundo(mostrar_qr)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Iniciar com o Windows", em_fundo(alternar_arranque),
                         checked=lambda _item: arranque_ativo()),
        pystray.MenuItem(lambda _item: f"Impedir suspensão do PC: {'Ativo' if suspensao.ativo else 'Desligado'}",
                         em_fundo(suspensao.alternar), checked=lambda _item: suspensao.ativo),
        pystray.MenuItem("Backup Manual Agora", em_fundo(backup_agora)),
        pystray.MenuItem("Escolher Pasta de Backup…", em_fundo(escolher_pasta_backup)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Abrir Log do Servidor", em_fundo(abrir_log)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair / Parar Servidor", sair),
    )
    _icone = pystray.Icon("KAVENTRA", desenhar_icone(), "KAVENTRA - servidor ativo", menu)
    if "--abrir" in sys.argv:
        threading.Timer(1.5, webbrowser.open, args=(URL_LOCAL,)).start()
    _icone.run()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        log(traceback.format_exc(), erro=True)
        raise
