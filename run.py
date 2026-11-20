"""Arranque do servidor KAVENTRA (rede local, porta 8000).

Uso:  python run.py [--abrir]
"""
from __future__ import annotations

import sys
import threading
import time
import webbrowser

import uvicorn

from app.rede import ip_local

PORTA = 8000


def _qr(url: str) -> None:
    try:
        import qrcode
    except ImportError:
        print("(instale 'qrcode' para ver o código QR)")
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    url = f"http://{ip_local()}:{PORTA}"
    linha = "=" * 60
    print(linha)
    print("  KAVENTRA - Rafael Transportes")
    print(f"  Neste PC:              http://localhost:{PORTA}")
    print(f"  Telemóvel (mesmo Wi-Fi): {url}")
    print(linha)
    print("  Aponte a câmara do telemóvel para o código QR:")
    _qr(url)
    print("  Para parar o servidor: Ctrl+C")
    print(linha)

    if "--abrir" in sys.argv:
        def abrir() -> None:
            time.sleep(2)
            webbrowser.open(f"http://localhost:{PORTA}")
        threading.Thread(target=abrir, daemon=True).start()

    uvicorn.run("app.main:app", host="0.0.0.0", port=PORTA, log_level="warning")


if __name__ == "__main__":
    main()
