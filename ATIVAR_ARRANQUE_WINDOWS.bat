@echo off
REM KAVENTRA - regista a tarefa agendada "KAVENTRA_Servidor" (arranque ao iniciar sessao no Windows, sem janela).
REM Duplo clique para ativar. Para desativar: ATIVAR_ARRANQUE_WINDOWS.bat desativar
REM (tambem pode usar o menu "Iniciar com o Windows" do icone junto ao relogio).
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Ambiente Python nao encontrado. Execute primeiro o INSTALAR.bat.
    pause
    exit /b 1
)
set "ACAO=%~1"
if "%ACAO%"=="" set "ACAO=ativar"
"%PY%" -m app.arranque %ACAO%
if errorlevel 1 (
    echo.
    echo Falhou. Veja a mensagem acima.
    pause
    exit /b 1
)
echo.
schtasks /query /tn "KAVENTRA_Servidor" 2>nul
timeout /t 5 >nul
