@echo off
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

echo Lancement DocuClassif AI - Mode 100%% OFFLINE
echo Fermez les anciennes consoles API et Streamlit avant de relancer.
echo.

REM 1. Ollama
echo [1/3] Lancement Ollama...
start "Ollama" cmd /k "ollama serve"
timeout /t 3 >nul

REM 2. API FastAPI, depuis la racine de ce depot.
echo [2/3] Lancement API FastAPI sur http://localhost:8000 ...
start "API FastAPI" cmd /k "%PY% -m uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000"
timeout /t 3 >nul

REM 3. Meme point d'entree et meme port que le lancement de l'UI seule.
echo [3/3] Lancement Streamlit sur http://localhost:8501 ...
start "Streamlit" cmd /c "call lancer_ui.bat"

echo.
echo Lancements demandes : verifiez les messages dans chaque console.
echo - API Docs : http://localhost:8000/docs
echo - Interface : http://localhost:8501
pause
