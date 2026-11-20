"""Utilitários de rede: descobrir o IP local (Wi-Fi) do PC servidor."""
from __future__ import annotations

import socket


def ip_local() -> str:
    """IP da interface usada para sair para a rede (normalmente o Wi-Fi).

    O "connect" UDP não envia pacotes; serve só para o sistema escolher a interface.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        s.close()
