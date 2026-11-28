@echo off
setlocal
REM Roda o motor Python e abre a interface JavaFX. Pode ser executado de qualquer lugar (duplo clique).
cd /d "%~dp0"

set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul || (
  echo [erro] Python nao encontrado. Instale o Python 3.10+ marcando "Add python.exe to PATH".
  goto fim_erro
)
where java >nul 2>nul || (
  echo [erro] Java nao encontrado. Instale o JDK 21 e adicione ao PATH.
  goto fim_erro
)
where mvn >nul 2>nul || (
  echo [erro] Maven nao encontrado. Instale o Maven e adicione a pasta bin ao PATH.
  goto fim_erro
)

echo [1/3] Instalando dependencias do motor...
%PY% -m pip install -q -r engine\requirements.txt || goto fim_erro

echo [2/3] Analisando as coletas de data\800xA\brutos ...
pushd engine
%PY% -m agente800xa analyze --input ..\data\800xA\brutos --out ..\output
if errorlevel 1 ( popd & goto fim_erro )
popd

echo [3/3] Abrindo a interface...
pushd app-javafx
set "AGENTE_PYTHON=%PY%"
call mvn -q javafx:run
popd
exit /b 0

:fim_erro
echo.
echo Ocorreu um erro. Veja a mensagem acima.
pause
exit /b 1
