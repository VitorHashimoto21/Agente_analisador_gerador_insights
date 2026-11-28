@echo off
setlocal
REM ============================================================================
REM  Agente 800xA - prepara a IA generativa LOCAL (Qwen3 8B pelo Ollama).
REM  1) instala o Ollama, se faltar (winget; sem winget, baixa o instalador oficial)
REM  2) inicia o servidor do Ollama, se nao estiver rodando
REM  3) baixa o modelo qwen3:8b (~5 GB, so na primeira vez)
REM  O agente ja usa o qwen3:8b por padrao; nao precisa de configuracao.
REM
REM  Uso direto (duplo clique): prepara tudo e mostra o resultado.
REM  Uso pelo executar.bat ("instalar_ia_local.bat auto"): roda sem pausas e, se
REM  algo falhar, so avisa (o app abre do mesmo jeito, com os textos das regras).
REM  Para nao preparar a IA local pelo executar.bat: set AGENTE_SEM_IA_LOCAL=1
REM ============================================================================
cd /d "%~dp0"
set "MODEL=qwen3:8b"
set "AUTO=0"
if /i "%~1"=="auto" set "AUTO=1"

REM ---------------- 1) Ollama ----------------
set "OLLAMA=ollama"
where ollama >nul 2>nul && goto servidor
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if exist "%OLLAMA%" goto servidor
echo [IA local] Instalando o Ollama (so na primeira vez)...
where winget >nul 2>nul || goto baixar
winget install -e --id Ollama.Ollama --silent --accept-source-agreements --accept-package-agreements >nul
if exist "%OLLAMA%" goto servidor
:baixar
echo [IA local] Baixando o instalador oficial do Ollama...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile '%TEMP%\OllamaSetup.exe'"
if errorlevel 1 goto erro
"%TEMP%\OllamaSetup.exe" /VERYSILENT /NORESTART
del "%TEMP%\OllamaSetup.exe" 2>nul
if not exist "%OLLAMA%" goto erro

REM ---------------- 2) servidor ----------------
:servidor
call :ollama_ok && goto modelo
echo [IA local] Iniciando o Ollama...
start "" /min "%OLLAMA%" serve
for /l %%i in (1,1,30) do (
    call :ollama_ok && goto modelo
    ping -n 2 127.0.0.1 >nul
)
goto erro

REM ---------------- 3) modelo ----------------
:modelo
"%OLLAMA%" list 2>nul | findstr /b /c:"%MODEL% " >nul && goto ok
echo [IA local] Baixando o modelo %MODEL% (~5 GB, so na primeira vez; pode demorar)...
"%OLLAMA%" pull %MODEL%
if errorlevel 1 goto erro

:ok
echo [IA local] Pronta: %MODEL% pelo Ollama.
if "%AUTO%"=="1" exit /b 0
echo.
echo Abra o agente (executar.bat) e use "Reanalisar".
pause
exit /b 0

:erro
echo [IA local] Nao foi possivel preparar a IA local. Instale o Ollama em https://ollama.com/download
echo            e rode:  ollama pull %MODEL%
if "%AUTO%"=="1" (
    echo            O app abre normalmente, com os textos das regras.
    exit /b 0
)
pause
exit /b 1

:ollama_ok
REM curl.exe vem no Windows 10/11; -f falha se a resposta nao for 2xx
curl.exe -s -f -m 3 -o nul http://127.0.0.1:11434/api/tags >nul 2>nul
exit /b %errorlevel%
