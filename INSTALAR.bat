@echo off
chcp 65001 >nul
title KAVENTRA - Instalacao
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo A criar o ambiente Python...
    python -m venv venv
    if errorlevel 1 (
        echo ERRO: Python nao encontrado. Instale o Python 3.11+ em https://www.python.org
        pause
        exit /b 1
    )
)
echo A instalar/atualizar componentes...
venv\Scripts\python.exe -m pip install --upgrade pip >nul
venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO na instalacao dos componentes.
    pause
    exit /b 1
)
echo Pronto.
exit /b 0
