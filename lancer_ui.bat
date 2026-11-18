@echo off
REM ===========================================================
REM  lancer_ui.bat - Interface DocuClassif AI
REM  Toujours lancer le point d'entree du depot sur le port 8501.
REM ===========================================================
setlocal
cd /d "%~dp0"

set "PY="
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY (
  py --version >nul 2>&1
  if not errorlevel 1 set "PY=py"
)
if not defined PY (
  python --version >nul 2>&1
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERREUR] Python introuvable.
  pause
  exit /b 1
)

if not exist "interface\app.py" (
  echo [ERREUR] interface\app.py introuvable.
  echo Recuperez la version complete du depot avec Git ^(voir README.md^).
  pause
  exit /b 1
)

%PY% -c "import streamlit" >nul 2>&1
if errorlevel 1 (
  echo Installation des dependances...
  %PY% -m pip install -r interface\requirements.txt
  if errorlevel 1 (
    echo [ERREUR] Installation impossible. Consultez le message ci-dessus.
    pause
    exit /b 1
  )
)

echo.
echo Interface avec recherche semantique : http://localhost:8501
echo Si le port 8501 est occupe, fermez l'ancienne console Streamlit puis relancez.
echo Le lancement ne bascule pas sur un autre port.
echo Ctrl+C pour arreter.
echo.
%PY% -m streamlit run interface\app.py --server.address 0.0.0.0 --server.port 8501 --browser.gatherUsageStats false
if errorlevel 1 (
  echo [ERREUR] Streamlit n'a pas demarre correctement. Consultez le message ci-dessus.
  pause
  exit /b 1
)
pause
exit /b 0
