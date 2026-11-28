@echo off
setlocal
REM ============================================================================
REM  Agente 800xA - instala a IA generativa LOCAL (Qwen3 8B pelo Ollama).
REM  1) instala o Ollama (winget; se nao houver winget, baixa o instalador oficial)
REM  2) baixa o modelo qwen3:8b (~5 GB, so na primeira vez)
REM  3) configura o agente para usar a IA local (config\ia.json; a chave do Claude, se houver, e mantida)
REM  Depois disso, nada da analise sai do computador.
REM ============================================================================
cd /d "%~dp0"
set "MODEL=qwen3:8b"

where ollama >nul 2>nul && goto modelo
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" goto add_path

echo [1/3] Instalando o Ollama...
where winget >nul 2>nul
if errorlevel 1 goto baixar
winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
if not errorlevel 1 goto add_path
:baixar
echo        Baixando o instalador oficial (ollama.com)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile '%TEMP%\OllamaSetup.exe'"
if errorlevel 1 goto erro
"%TEMP%\OllamaSetup.exe" /SILENT
del "%TEMP%\OllamaSetup.exe" 2>nul

:add_path
set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
where ollama >nul 2>nul || goto erro

:modelo
echo [2/3] Baixando o modelo %MODEL% (~5 GB na primeira vez)...
REM garante que o servidor do Ollama esta rodando
curl -s http://localhost:11434/api/tags >nul 2>nul || (start "" /min ollama serve & timeout /t 5 >nul)
ollama pull %MODEL%
if errorlevel 1 goto erro

echo [3/3] Configurando o agente para usar a IA local...
set "PY=python"
where python >nul 2>nul || set "PY=py"
%PY% -c "import json,os; p=os.path.join('config','ia.json'); os.makedirs('config',exist_ok=True); c=json.load(open(p,encoding='utf-8')) if os.path.exists(p) else {}; c.update(enabled=True,provider='local',local_model='%MODEL%'); c.setdefault('local_url','http://localhost:11434'); json.dump(c,open(p,'w',encoding='utf-8'),indent=1)"
if errorlevel 1 goto erro

echo.
echo IA local pronta. Abra o agente (executar.bat) e use "Reanalisar".
echo Para voltar ao Claude: no app, "IA generativa..." ^> Provedor ^> Claude.
pause
exit /b 0

:erro
echo.
echo [erro] Nao foi possivel concluir. Instale o Ollama manualmente em https://ollama.com/download
echo        e depois rode:  ollama pull %MODEL%
pause
exit /b 1
