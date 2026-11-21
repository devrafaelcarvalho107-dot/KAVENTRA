"""Acesso pela Internet (4G/5G) através de um túnel HTTPS para localhost:8000.

Por ordem de preferência (KAVENTRA_TUNEL=auto):
1. Cloudflare Named Tunnel (CLOUDFLARE_TUNNEL_TOKEN + KAVENTRA_PUBLIC_URL): URL fixo.
2. Tailscale Funnel (`tailscale funnel --bg 8000`): URL fixo https://<pc>.<tailnet>.ts.net.
3. Túnel temporário trycloudflare.com: funciona logo, mas o URL muda a cada arranque.

Nenhum túnel arranca sem a password de administrador definida no .env.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import auth
from . import config

PORTA = 8000
SEM_JANELA = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
URL_TEMPORARIO = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
URL_QUALQUER = re.compile(r"https://\S+")

INSTRUCOES_FIXAR = [
    "Opção A · Tailscale Funnel (gratuito, mais simples):",
    "1. Instale o Tailscale no PC servidor (tailscale.com/download) e entre com a sua conta.",
    "2. Na consola do Tailscale (login.tailscale.com/admin) ative HTTPS e Funnel em Settings → Feature previews / DNS.",
    "3. No .env ponha KAVENTRA_TUNEL=tailscale e reinicie o KAVENTRA pelo ícone junto ao relógio.",
    "4. O endereço fica https://<nome-do-pc>.<tailnet>.ts.net e nunca muda.",
    "Opção B · Cloudflare Named Tunnel (precisa de um domínio na Cloudflare):",
    "1. Em one.dash.cloudflare.com → Networks → Tunnels crie um túnel e copie o token.",
    "2. Em Public Hostname aponte, por exemplo, frota.seudominio.pt para http://localhost:8000.",
    "3. No .env ponha CLOUDFLARE_TUNNEL_TOKEN=<token> e KAVENTRA_PUBLIC_URL=https://frota.seudominio.pt.",
    "4. Reinicie o KAVENTRA. Depois volte a ler o QR Code nos telemóveis uma última vez.",
]

_estado: dict = {}
_trinco = threading.Lock()


def _definir(**valores) -> None:
    with _trinco:
        _estado.update(valores)


def estado() -> dict:
    with _trinco:
        base = {"tipo": None, "url": None, "fixo": False, "ativo": False, "aviso": None, "erro": None}
        base.update(_estado)
    if not base["fixo"]:
        base["instrucoes"] = INSTRUCOES_FIXAR
    return base


def qr_svg(texto: str) -> str | None:
    try:
        import qrcode
        from qrcode.image.svg import SvgPathImage
    except ImportError:
        return None
    img = qrcode.make(texto, image_factory=SvgPathImage, box_size=12, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def localizar(nome: str) -> str | None:
    """Procura o executável em bin/, no PATH e nas pastas de instalação habituais."""
    candidatos = [config.BASE_DIR / "bin" / f"{nome}.exe", config.BASE_DIR / "bin" / nome]
    no_path = shutil.which(nome)
    if no_path:
        candidatos.insert(0, Path(no_path))
    for raiz in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if raiz:
            candidatos += [Path(raiz) / "Tailscale" / f"{nome}.exe", Path(raiz) / "cloudflared" / f"{nome}.exe"]
    for c in candidatos:
        if c and Path(c).is_file():
            return str(c)
    return None


def _correr(args: list[str], timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, creationflags=SEM_JANELA,
    )


class GestorTunel:
    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------ arranque
    def iniciar(self) -> None:
        self._parar.clear()
        self._thread = threading.Thread(target=self._arrancar, name="kaventra-tunel", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        _definir(ativo=False)

    def reiniciar(self) -> None:
        """Usado pelo vigilante quando o endereço público deixa de responder."""
        self.parar()
        if self._thread is not None:
            self._thread.join(timeout=15)
        self.iniciar()

    def _arrancar(self) -> None:
        modo = (config.obter("KAVENTRA_TUNEL", "auto") or "auto").lower()
        _definir(tipo=None, url=None, fixo=False, ativo=False, aviso=None, erro=None)
        if modo == "nenhum":
            _definir(aviso="Acesso pela Internet desligado (KAVENTRA_TUNEL=nenhum).")
            return
        if not auth.ativa():
            _definir(erro="Defina KAVENTRA_ADMIN_PASSWORD no .env antes de abrir o acesso pela Internet.")
            return
        token = config.obter("CLOUDFLARE_TUNNEL_TOKEN")
        cloudflared = localizar("cloudflared")
        tailscale = localizar("tailscale")

        if modo in ("auto", "cloudflare") and token:
            if cloudflared:
                return self._cloudflare_fixo(cloudflared, token)
            _definir(erro="CLOUDFLARE_TUNNEL_TOKEN definido, mas falta o cloudflared (winget install Cloudflare.cloudflared).")
            if modo == "cloudflare":
                return
        if modo in ("auto", "tailscale") and tailscale:
            if self._tailscale(tailscale):
                return
            if modo == "tailscale":
                return
        if modo in ("auto", "temporario"):
            if cloudflared:
                return self._temporario(cloudflared)
            if not _estado.get("erro"):
                _definir(erro="Para aceder fora do Wi-Fi instale o Tailscale ou o cloudflared (ver README).")

    # ------------------------------------------------------------ Tailscale Funnel
    def _tailscale(self, exe: str) -> bool:
        try:
            r = _correr([exe, "funnel", "--bg", str(PORTA)], timeout=25)
            saida = (r.stdout or "") + (r.stderr or "")
            if r.returncode != 0:
                link = URL_QUALQUER.search(saida)
                _definir(tipo="tailscale", erro="O Tailscale Funnel não está ativo: " + (
                    f"autorize em {link.group(0)}" if link else saida.strip()[:300]))
                return False
            st = json.loads(_correr([exe, "status", "--json"], timeout=15).stdout or "{}")
            nome = (st.get("Self") or {}).get("DNSName", "").rstrip(".")
            if not nome:
                _definir(tipo="tailscale", erro="Não foi possível obter o nome Tailscale deste PC.")
                return False
        except subprocess.TimeoutExpired:
            _definir(tipo="tailscale", erro="O Tailscale pediu autorização do Funnel. Execute 'tailscale funnel 8000' uma vez.")
            return False
        except (OSError, ValueError) as exc:
            _definir(tipo="tailscale", erro=f"Erro ao configurar o Tailscale: {exc}")
            return False
        _definir(tipo="tailscale", url=f"https://{nome}", fixo=True, ativo=True, erro=None,
                 aviso=None)
        return True

    # ------------------------------------------------------------ Cloudflare
    def _cloudflare_fixo(self, exe: str, token: str) -> None:
        url = config.obter("KAVENTRA_PUBLIC_URL").rstrip("/") or None
        aviso = None if url else "Defina KAVENTRA_PUBLIC_URL no .env com o endereço público do túnel."
        _definir(tipo="cloudflare", url=url, fixo=bool(url), aviso=aviso)
        env = {**os.environ, "TUNNEL_TOKEN": token}  # o token não aparece na lista de processos
        self._vigiar([exe, "tunnel", "--no-autoupdate", "run"], env, temporario=False)

    def _temporario(self, exe: str) -> None:
        _definir(tipo="temporario", fixo=False,
                 aviso="Túnel TEMPORÁRIO: o endereço muda sempre que o PC reinicia e a app instalada "
                       "nos telemóveis deixa de abrir. Siga os passos abaixo para fixar o URL.")
        self._vigiar([exe, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{PORTA}"],
                     None, temporario=True)

    def _vigiar(self, args: list[str], env: dict | None, temporario: bool) -> None:
        """Mantém o cloudflared a correr; volta a arrancá-lo se terminar."""
        espera = 5
        while not self._parar.is_set():
            try:
                self._proc = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    encoding="utf-8", errors="replace", env=env, creationflags=SEM_JANELA,
                )
            except OSError as exc:
                _definir(ativo=False, erro=f"Não foi possível arrancar o cloudflared: {exc}")
                return
            inicio = time.time()
            for linha in self._proc.stdout:  # type: ignore[union-attr]
                if temporario and (m := URL_TEMPORARIO.search(linha)):
                    _definir(url=m.group(0), ativo=True, erro=None)
                elif "Registered tunnel connection" in linha:
                    _definir(ativo=True, erro=None)
            self._proc.wait()
            _definir(ativo=False)
            if self._parar.is_set():
                return
            espera = 5 if time.time() - inicio > 120 else min(espera * 2, 300)
            _definir(erro=f"O túnel caiu; nova tentativa dentro de {espera} s.")
            self._parar.wait(espera)
