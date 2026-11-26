"""Gera `static/styles.css` (Tailwind pré-compilado) sem Node nem bundler.

Recolhe todas as palavras candidatas a classe em `static/index.html` e nos ficheiros `.js` da aplicação, abre uma
página temporária com a biblioteca local `static/vendor/tailwindcss.js` no Chrome/Edge sem janela (`--dump-dom`) e
guarda o CSS que o Tailwind gerou. Correr de novo sempre que se acrescentarem classes novas na interface:

    .\\venv\\Scripts\\python.exe ferramentas\\gerar_css.py
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
STATIC = RAIZ / "static"
TAILWIND = STATIC / "vendor" / "tailwindcss.js"
DESTINO = STATIC / "styles.css"
CABECALHO = ("/* KAVENTRA · Tailwind CSS v3 pré-compilado (gerado por ferramentas/gerar_css.py a partir das classes de "
             "index.html e dos .js da aplicação). Não editar à mão. */\n")
NAVEGADORES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)
TOKEN = re.compile(r"^!?-?[a-z0-9@][a-z0-9:\-\[\]/.%#_(),>&=*+]*$", re.IGNORECASE)


def fontes() -> list[Path]:
    return [STATIC / "index.html", *sorted(STATIC.glob("*.js")), *sorted((STATIC / "js").glob("*.js"))]


def candidatos() -> list[str]:
    vistos: set[str] = set()
    for p in fontes():
        if p.name == "sw.js":
            continue
        texto = p.read_text(encoding="utf-8")
        for t in re.split(r"[\s\"'`{}<>;|]+", texto):
            t = t.strip(",")
            if 1 < len(t) < 80 and TOKEN.match(t):
                vistos.add(t)
    return sorted(vistos)


def navegador() -> str:
    for c in (os.environ.get("KAVENTRA_CHROME"), *NAVEGADORES, shutil.which("chrome"), shutil.which("msedge")):
        if c and Path(c).exists():
            return c
    raise SystemExit("Chrome/Edge não encontrado (definir KAVENTRA_CHROME com o caminho do executável).")


def gerar() -> str:
    classes = " ".join(candidatos())
    pagina = ("<!doctype html><html><head><meta charset='utf-8'>"
              f"<script src='{TAILWIND.as_uri()}'></script></head><body>"
              f"<div class=\"{html.escape(classes, quote=True)}\"></div></body></html>")
    with tempfile.TemporaryDirectory() as pasta:
        ficheiro = Path(pasta) / "gerar.html"
        ficheiro.write_text(pagina, encoding="utf-8")
        r = subprocess.run([navegador(), "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
                            f"--user-data-dir={Path(pasta) / 'perfil'}", "--virtual-time-budget=8000", "--dump-dom",
                            ficheiro.as_uri()], capture_output=True, timeout=120)
    dom = r.stdout.decode("utf-8", errors="replace")
    estilos = re.findall(r"<style[^>]*>(.*?)</style>", dom, re.S)
    css = max(estilos, key=len) if estilos else ""
    if "--tw-" not in css:
        raise SystemExit("O Tailwind não gerou CSS (verificar o navegador e static/vendor/tailwindcss.js).")
    return html.unescape(css) if "&gt;" in css else css


def main() -> int:
    css = gerar()
    DESTINO.write_text(CABECALHO + css.strip() + "\n", encoding="utf-8", newline="\n")
    print(f"{DESTINO.relative_to(RAIZ)}: {DESTINO.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
