@echo off
setlocal
REM ============================================================================
REM  Agente 800xA - roda o motor Python e abre a interface JavaFX.
REM  Pode ser executado de qualquer lugar (duplo clique).
REM  Se Java 21 ou Maven nao estiverem instalados, baixa versoes portateis
REM  (Eclipse Temurin JDK 21 e Apache Maven) para a pasta .tools do projeto.
REM  Nada e instalado no Windows e o PATH do sistema nao e alterado.
REM ============================================================================
cd /d "%~dp0"
set "TOOLS=%~dp0.tools"
if not exist "%TOOLS%" mkdir "%TOOLS%"

REM ---------------- Python ----------------
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul && goto java
echo [erro] Python nao encontrado. Instale o Python 3.10+ marcando "Add python.exe to PATH".
goto fim_erro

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
echo [1/3] Instalando dependencias do motor Python...
%PY% -m pip install -q -r engine\requirements.txt
if errorlevel 1 goto fim_erro

echo [2/3] Analisando as coletas de data\800xA\brutos ...
pushd engine
%PY% -m agente800xa analyze --input ..\data\800xA\brutos --out ..\output
if errorlevel 1 ( popd & goto fim_erro )
popd

echo [3/3] Abrindo a interface (na primeira vez o Maven baixa o JavaFX, aguarde)...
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
