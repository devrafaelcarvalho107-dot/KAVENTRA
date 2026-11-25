"""Vigilante do servidor (watchdog): de 30 em 30 segundos confirma que a API local responde e que o
endereço público do túnel (Tailscale Funnel / Cloudflare) continua acessível. Ao fim de 2 falhas
seguidas da API local reinicia o servidor FastAPI (v6.12); ao fim de 2 falhas do endereço público
reinicia o túnel. Tudo fica registado em dados/servidor.log (com rotação).

A lógica está separada do ícone (servidor_tray.py) para poder ser testada sem rede.
"""
from __future__ import annotations

import logging
import threading
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable

INTERVALO_S = 30  # v6.12: era 60
TIMEOUT_PUBLICO_S = 10
FALHAS_PARA_REINICIAR = 2
INTERVALO_TAREFA_S = 1800  # verifica meia em meia hora se já existe o backup automático do dia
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
                 intervalo: float = INTERVALO_S,
                 tarefa_diaria: Callable[[], object] | None = None,
                 intervalo_tarefa: float = INTERVALO_TAREFA_S,
                 reiniciar_servidor: Callable[[], object] | None = None) -> None:
        self.url_local = url_local.rstrip("/") + "/api/health"
        self.obter_url_publica = obter_url_publica
        self.reiniciar_tunel = reiniciar_tunel
        self.log = logger
        self.verificar = verificar
        self.intervalo = intervalo
        self.falhas_publico = 0
        self.falhas_local = 0
        self.reiniciar_servidor = reiniciar_servidor
        self.reinicios_servidor = 0
        self.local_ok = True
        self.reinicios = 0
        self.tarefa_diaria = tarefa_diaria
        self.intervalo_tarefa = intervalo_tarefa
        self._ultima_tarefa: float | None = None
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    def correr_tarefa_diaria(self, agora: float | None = None) -> bool:
        """Corre a tarefa diária (backup automático) no arranque e depois, no máximo, de `intervalo_tarefa` em
        `intervalo_tarefa` segundos. A própria tarefa é idempotente (só faz algo se ainda não existir o backup
        do dia), por isso uma falha (ex.: pasta externa offline) é repetida mais tarde, sem sobrecarregar.
        Nunca levanta exceções. Devolve True se a tarefa correu."""
        if self.tarefa_diaria is None:
            return False
        agora = time.monotonic() if agora is None else agora
        if self._ultima_tarefa is not None and agora - self._ultima_tarefa < self.intervalo_tarefa:
            return False
        self._ultima_tarefa = agora
        try:
            resultado = self.tarefa_diaria()
            if isinstance(resultado, dict):
                if resultado.get("criado"):
                    self.log.info("Backup automático criado: %s", resultado.get("ficheiro"))
                if resultado.get("removidos"):
                    self.log.info("Backups automáticos antigos removidos: %s", ", ".join(resultado["removidos"]))
                if resultado.get("erro"):
                    self.log.warning("Backup automático: %s", resultado["erro"])
        except Exception:  # noqa: BLE001 - o vigilante nunca pode morrer
            self.log.exception("Erro no backup automático diário")
        return True

    def verificar_uma_vez(self) -> str:
        """Uma ronda. Devolve 'ok', 'local_falhou', 'servidor_reiniciado', 'publico_falhou', 'tunel_reiniciado'
        ou 'sem_tunel'."""
        if not self.verificar(self.url_local, 5):
            if self.local_ok:
                self.log.error("A API local não responde (%s)", self.url_local)
            self.local_ok = False
            self.falhas_local += 1
            if self.reiniciar_servidor is None or self.falhas_local < FALHAS_PARA_REINICIAR:
                return "local_falhou"  # sem servidor local não adianta mexer no túnel
            self.log.warning("A reiniciar o servidor após %d falhas seguidas da API local", self.falhas_local)
            self.falhas_local = 0
            try:
                self.reiniciar_servidor()
                self.reinicios_servidor += 1
                self.log.info("Servidor reiniciado pelo vigilante")
            except Exception:  # noqa: BLE001 - o vigilante nunca pode morrer
                self.log.exception("Erro ao reiniciar o servidor")
            return "servidor_reiniciado"
        if not self.local_ok:
            self.log.info("A API local voltou a responder")
        self.local_ok = True
        self.falhas_local = 0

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
        self.correr_tarefa_diaria()  # no arranque: cria o backup do dia se ainda não existir
        while not self._parar.wait(self.intervalo):
            try:
                self.verificar_uma_vez()
            except Exception:  # noqa: BLE001
                self.log.exception("Erro no vigilante")
            self.correr_tarefa_diaria()

    def iniciar(self) -> None:
        self._parar.clear()
        self._thread = threading.Thread(target=self._ciclo, name="kaventra-vigilante", daemon=True)
        self._thread.start()
        self.log.info("Vigilante ativo (verificação a cada %d s)", int(self.intervalo))

    def parar(self) -> None:
        self._parar.set()
