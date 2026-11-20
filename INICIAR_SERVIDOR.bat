@echo off
chcp 65001 >nul
title KAVENTRA - Servidor
cd /d "%~dp0"

if not exist "venv\Scripts\activate.bat" (
    echo A preparar o ambiente pela primeira vez. Aguarde...
    python -m venv venv
    if errorlevel 1 (
        echo.
        echo ERRO: Python nao encontrado. Instale o Python 3.11+ em https://www.python.org
        pause
        exit /b 1
    )
    call venv\Scripts\activate.bat
    python -m pip install --upgrade pip >nul
    pip install -r requirements.txt
) else (
    call venv\Scripts\activate.bat
)

python run.py --abrir
pause
