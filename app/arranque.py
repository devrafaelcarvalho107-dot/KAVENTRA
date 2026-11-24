"""Arranque automático do KAVENTRA no Windows através do Agendador de Tarefas.

Tarefa `KAVENTRA_Servidor`: ao iniciar sessão do utilizador atual, 10 segundos depois, sem janela de consola
(pythonw.exe do ambiente virtual do projeto + caminho absoluto de servidor_tray.py, pasta de trabalho = raiz).
Substitui o antigo atalho na pasta de arranque (shell:startup), que falhava com frequência.

Uso na linha de comandos (é o que o ATIVAR_ARRANQUE_WINDOWS.bat faz):
    python -m app.arranque ativar | desativar | estado
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
NOME_TAREFA = "KAVENTRA_Servidor"
SCRIPT_TRAY = BASE_DIR / "servidor_tray.py"
ATRASO = "PT10S"
SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW
PASTA_ARRANQUE = (
    Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
)


def pythonw_do_projeto(base: Path = BASE_DIR) -> Path:
    """pythonw.exe do ambiente virtual do projeto (.venv ou venv); em último caso o do interpretador atual."""
    for pasta in (".venv", "venv"):
        candidato = base / pasta / "Scripts" / "pythonw.exe"
        if candidato.exists():
            return candidato
    atual = Path(sys.executable)
    junto = atual.with_name("pythonw.exe")
    return junto if junto.exists() else atual


def _lit(texto: str | Path) -> str:
    """Literal PowerShell entre plicas."""
    return "'" + str(texto).replace("'", "''") + "'"


def script_registo(pythonw: Path | None = None, script: Path | None = None, base: Path | None = None) -> str:
    """Código PowerShell que cria (ou substitui) a tarefa agendada."""
    pythonw = pythonw or pythonw_do_projeto()
    script = script or SCRIPT_TRAY
    base = base or BASE_DIR
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        "$u = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name",
        f"$a = New-ScheduledTaskAction -Execute {_lit(pythonw)} -Argument {_lit(chr(34) + str(script) + chr(34))}"
        f" -WorkingDirectory {_lit(base)}",
        "$t = New-ScheduledTaskTrigger -AtLogOn -User $u",
        f"$t.Delay = '{ATRASO}'",
        "$p = New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited",
        "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable"
        " -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)",
        f"Register-ScheduledTask -TaskName {_lit(NOME_TAREFA)} -Action $a -Trigger $t -Principal $p -Settings $s"
        f" -Description 'Servidor KAVENTRA (gestao financeira e de frota) em segundo plano' -Force | Out-Null",
    ])


def _powershell(codigo: str, timeout: int = 60) -> subprocess.CompletedProcess:
    codificado = base64.b64encode(codigo.encode("utf-16-le")).decode("ascii")
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", codificado],
        capture_output=True, text=True, timeout=timeout, creationflags=SEM_JANELA if os.name == "nt" else 0,
    )


def tarefa_existe() -> bool:
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["schtasks", "/query", "/tn", NOME_TAREFA], capture_output=True, timeout=30,
                           creationflags=SEM_JANELA)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):  # schtasks indisponível ou sem resposta
        return False


def limpar_atalhos_antigos() -> list[str]:
    """Remove atalhos KAVENTRA*.lnk da pasta de arranque (método antigo). Devolve os nomes removidos."""
    removidos: list[str] = []
    try:
        for f in PASTA_ARRANQUE.glob("KAVENTRA*.lnk"):
            f.unlink()
            removidos.append(f.name)
    except OSError:
        pass
    return removidos


def ativar() -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Só disponível no Windows."
    try:
        r = _powershell(script_registo())
    except Exception as e:  # noqa: BLE001
        return False, f"Falha ao executar o PowerShell: {e}"
    if r.returncode != 0 or not tarefa_existe():
        return False, (r.stderr or r.stdout or "Falha ao registar a tarefa agendada.").strip()
    limpar_atalhos_antigos()
    return True, f"Tarefa '{NOME_TAREFA}' registada: arranca ao iniciar sessão (atraso de 10 s)."


def desativar() -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Só disponível no Windows."
    if tarefa_existe():
        try:
            r = _powershell(f"Unregister-ScheduledTask -TaskName {_lit(NOME_TAREFA)} -Confirm:$false -ErrorAction Stop")
        except Exception as e:  # noqa: BLE001
            return False, f"Falha ao executar o PowerShell: {e}"
        if r.returncode != 0 and tarefa_existe():
            return False, (r.stderr or r.stdout or "Falha ao remover a tarefa agendada.").strip()
    limpar_atalhos_antigos()
    return True, f"Tarefa '{NOME_TAREFA}' removida."


def alternar() -> tuple[bool, str]:
    return desativar() if tarefa_existe() else ativar()


def main(argv: list[str]) -> int:
    acao = (argv[1] if len(argv) > 1 else "estado").lower()
    if acao == "ativar":
        ok, msg = ativar()
    elif acao == "desativar":
        ok, msg = desativar()
    elif acao == "estado":
        ok, msg = True, f"Tarefa '{NOME_TAREFA}': " + ("ATIVA" if tarefa_existe() else "não registada")
    else:
        ok, msg = False, "Uso: python -m app.arranque ativar | desativar | estado"
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
