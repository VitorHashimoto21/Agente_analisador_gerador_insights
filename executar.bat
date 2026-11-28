@echo off
setlocal
REM ============================================================================
REM  Agente 800xA - prepara o ambiente e abre a interface JavaFX (vazia).
REM  A analise so acontece quando voce envia as planilhas pelo app.
REM  Pode ser executado de qualquer lugar (duplo clique).
REM
REM  Na PRIMEIRA vez baixa tudo o que falta (depois so abre o app):
REM   - Python 3.12 (para o usuario, via winget ou instalador oficial)
REM   - IA local: Ollama + modelo Qwen3 8B (~5 GB), ver instalar_ia_local.bat
REM   - Java 21 e Maven portateis na pasta .tools (o PATH do sistema nao muda)
REM   - bibliotecas do Python e o JavaFX
REM  Para pular a IA local (o app usa so os textos das regras): set AGENTE_SEM_IA_LOCAL=1
REM ============================================================================
cd /d "%~dp0"
set "TOOLS=%~dp0.tools"
if not exist "%TOOLS%" mkdir "%TOOLS%"

REM ---------------- Python ----------------
REM "python" pode ser so o atalho da Microsoft Store: testa se roda de verdade
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto ia
set "PY=py"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto ia
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY%" goto ia
echo [setup] Instalando o Python 3.12 (so na primeira vez)...
where winget >nul 2>nul || goto baixar_python
winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements >nul
if exist "%PY%" goto ia
:baixar_python
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%TEMP%\python-setup.exe'"
if errorlevel 1 goto erro_download
"%TEMP%\python-setup.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
del "%TEMP%\python-setup.exe" 2>nul
if exist "%PY%" goto ia
echo [erro] Nao foi possivel instalar o Python. Instale o Python 3.10+ marcando "Add python.exe to PATH".
goto fim_erro

REM ---------------- IA generativa local (Ollama + Qwen3 8B) ----------------
:ia
if "%AGENTE_SEM_IA_LOCAL%"=="1" goto java
call "%~dp0instalar_ia_local.bat" auto
cd /d "%~dp0"

REM ---------------- Java 21 ----------------
:java
if exist "%TOOLS%\jdk\bin\java.exe" goto java_portatil
where java >nul 2>nul || goto baixar_java
java -version 2>&1 | findstr /r /c:"version \"2[1-9]" /c:"version \"[3-9][0-9]" >nul && goto maven
:baixar_java
echo [setup] Baixando Java 21 portatil (Eclipse Temurin, ~190 MB). So acontece na primeira vez...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -Uri 'https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse' -OutFile '%TOOLS%\jdk.zip'; Expand-Archive -Path '%TOOLS%\jdk.zip' -DestinationPath '%TOOLS%\jdk_tmp' -Force"
if errorlevel 1 goto erro_download
for /d %%d in ("%TOOLS%\jdk_tmp\*") do move "%%d" "%TOOLS%\jdk" >nul
rmdir /s /q "%TOOLS%\jdk_tmp" 2>nul
del "%TOOLS%\jdk.zip" 2>nul
if not exist "%TOOLS%\jdk\bin\java.exe" goto erro_download
:java_portatil
set "JAVA_HOME=%TOOLS%\jdk"
set "PATH=%TOOLS%\jdk\bin;%PATH%"

REM ---------------- Maven ----------------
:maven
set "MVN=mvn"
where mvn >nul 2>nul && goto rodar
set "MVN=%TOOLS%\maven\bin\mvn.cmd"
if exist "%MVN%" goto rodar
echo [setup] Baixando Maven portatil (~10 MB). So acontece na primeira vez...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -Uri 'https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.zip' -OutFile '%TOOLS%\maven.zip'; Expand-Archive -Path '%TOOLS%\maven.zip' -DestinationPath '%TOOLS%' -Force"
if errorlevel 1 goto erro_download
if exist "%TOOLS%\apache-maven-3.9.9" move "%TOOLS%\apache-maven-3.9.9" "%TOOLS%\maven" >nul
del "%TOOLS%\maven.zip" 2>nul
if not exist "%MVN%" goto erro_download

REM ---------------- Execucao ----------------
:rodar
echo [1/2] Instalando dependencias do motor Python...
"%PY%" -m pip install -q --no-warn-script-location -r engine\requirements.txt
if errorlevel 1 goto fim_erro

echo [2/2] Abrindo a interface (na primeira vez o Maven baixa o JavaFX, aguarde)...
echo        No app, clique em "Enviar arquivos..." e escolha as planilhas .xlsx.
pushd app-javafx
set "AGENTE_PYTHON=%PY%"
call "%MVN%" -q javafx:run
if errorlevel 1 ( popd & goto fim_erro )
popd
exit /b 0

:erro_download
echo [erro] Nao foi possivel baixar/extrair. Verifique a internet ou um proxy/firewall bloqueando o download.
:fim_erro
echo.
echo Ocorreu um erro. Veja a mensagem acima (pode mandar um print).
pause
exit /b 1
