"""Vigilante do servidor (watchdog): de minuto a minuto confirma que a API local responde e que o
endereço público do túnel (Tailscale Funnel / Cloudflare) continua acessível. Ao fim de 2 falhas
seguidas do endereço público reinicia o túnel e regista o ocorrido em dados/servidor.log.

A lógica está separada do ícone (servidor_tray.py) para poder ser testada sem rede.
"""
from __future__ import annotations

import logging
import threading
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable

INTERVALO_S = 60
TIMEOUT_PUBLICO_S = 10
FALHAS_PARA_REINICIAR = 2
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 3


def configurar_log(caminho: Path) -> logging.Logger:
    """dados/servidor.log com rotação (5 MB x 3 cópias)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("kaventra")
    logger.setLevel(logging.INFO)
    alvo = str(caminho.resolve())
    if not any(isinstance(h, RotatingFileHandler) and h.baseFilename == alvo for h in logger.handlers):
        h = RotatingFileHandler(caminho, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(h)
    logger.propagate = False
    return logger


def responde(url: str, timeout: float) -> bool:
    """True se GET {url} devolver 2xx/3xx. Qualquer erro de rede conta como falha."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "KAVENTRA-vigilante"}),
                                    timeout=timeout) as r:
            return 200 <= r.status < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


class Vigilante:
    def __init__(self, url_local: str, obter_url_publica: Callable[[], str | None],
                 reiniciar_tunel: Callable[[], None], logger: logging.Logger,
                 verificar: Callable[[str, float], bool] = responde,
                 intervalo: float = INTERVALO_S) -> None:
        self.url_local = url_local.rstrip("/") + "/api/health"
        self.obter_url_publica = obter_url_publica
        self.reiniciar_tunel = reiniciar_tunel
        self.log = logger
        self.verificar = verificar
        self.intervalo = intervalo
        self.falhas_publico = 0
        self.local_ok = True
        self.reinicios = 0
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    def verificar_uma_vez(self) -> str:
        """Uma ronda. Devolve 'ok', 'local_falhou', 'publico_falhou', 'tunel_reiniciado' ou 'sem_tunel'."""
        if not self.verificar(self.url_local, 5):
            if self.local_ok:
                self.log.error("A API local não responde (%s)", self.url_local)
            self.local_ok = False
            return "local_falhou"  # sem servidor local não adianta mexer no túnel
        if not self.local_ok:
            self.log.info("A API local voltou a responder")
        self.local_ok = True

        url = (self.obter_url_publica() or "").rstrip("/")
        if not url:
            self.falhas_publico = 0
            return "sem_tunel"
        if self.verificar(url + "/api/health", TIMEOUT_PUBLICO_S):
            if self.falhas_publico:
                self.log.info("Endereço público acessível de novo (%s)", url)
            self.falhas_publico = 0
            return "ok"
        self.falhas_publico += 1
        self.log.warning("Endereço público sem resposta (%s) - falha %d", url, self.falhas_publico)
        if self.falhas_publico < FALHAS_PARA_REINICIAR:
            return "publico_falhou"
        self.log.warning("A reiniciar o túnel após %d falhas seguidas", self.falhas_publico)
        try:
            self.reiniciar_tunel()
            self.reinicios += 1
            self.log.info("Túnel reiniciado")
        except Exception:  # noqa: BLE001 - o vigilante nunca pode morrer
            self.log.exception("Erro ao reiniciar o túnel")
        self.falhas_publico = 0
        return "tunel_reiniciado"

    def _ciclo(self) -> None:
        while not self._parar.wait(self.intervalo):
            try:
                self.verificar_uma_vez()
            except Exception:  # noqa: BLE001
                self.log.exception("Erro no vigilante")

    def iniciar(self) -> None:
        self._parar.clear()
        self._thread = threading.Thread(target=self._ciclo, name="kaventra-vigilante", daemon=True)
        self._thread.start()
        self.log.info("Vigilante ativo (verificação a cada %d s)", int(self.intervalo))

    def parar(self) -> None:
        self._parar.set()
