"""Point d'entrée du Space Hugging Face (SDK Gradio) — DocuClassif AI.

Le SDK Gradio exécute ce fichier au démarrage du Space. Il n'utilise pas
gradio lui-même : seul le port public 7860 doit répondre (c'est Streamlit).

Séquence :
  1. télécharger le binaire Ollama (release GitHub) dans ~/.local ;
  2. lancer `ollama serve` et télécharger le modèle (llama3.2:1b par défaut) ;
  3. construire l'index ChromaDB depuis le corpus versionné, si absent ;
  4. lancer l'API FastAPI en arrière-plan (port interne 8000) ;
  5. lancer l'interface Streamlit sur le port public du Space (7860).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parent
os.chdir(RACINE)
sys.path.insert(0, str(RACINE))

# --- Réglages du Space (surchargeables par variables d'environnement) -------
os.environ.setdefault("RAG_LLM_BACKEND", "ollama")
os.environ.setdefault("RAG_LLM_MODEL", "llama3.2:1b")   # rapide sur 2 vCPU
os.environ.setdefault("DOCUCLASSIF_API_URL", "http://127.0.0.1:8000")

PORT_PUBLIC = os.environ.get("PORT", "7860")
OLLAMA_VERSION = os.environ.get("OLLAMA_VERSION", "v0.5.7")
OLLAMA_DIR = Path.home() / ".local" / "ollama"
OLLAMA_BINAIRE = OLLAMA_DIR / "bin" / "ollama"
MODELE = os.environ["RAG_LLM_MODEL"]

URLS_OLLAMA = (
    f"https://github.com/ollama/ollama/releases/download/{OLLAMA_VERSION}/ollama-linux-amd64.tgz",
    "https://ollama.com/download/ollama-linux-amd64.tgz",
)


def _attendre(url: str, essais: int = 120) -> bool:
    import urllib.error
    for _ in range(essais):
        try:
            with urllib.request.urlopen(url, timeout=2) as reponse:
                if reponse.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    return False


def telecharger(url: str, destination: Path) -> None:
    """Téléchargement par morceaux avec affichage de la progression."""
    demande = urllib.request.Request(url, headers={"User-Agent": "docuclassif-space"})
    with urllib.request.urlopen(demande, timeout=60) as reponse, destination.open("wb") as sortie:
        total = int(reponse.headers.get("Content-Length") or 0)
        recu = 0
        while True:
            morceau = reponse.read(1024 * 1024)
            if not morceau:
                break
            sortie.write(morceau)
            recu += len(morceau)
            if total:
                print(f"\r    {recu / 1e6:.0f} / {total / 1e6:.0f} Mo", end="", flush=True)
    print()


def preparer_ollama() -> None:
    if OLLAMA_BINAIRE.exists():
        print("==> Ollama déjà présent dans le Space")
        return
    print("==> 1/5 Téléchargement du binaire Ollama (~1 Go, une seule fois par démarrage)")
    archive = Path("/tmp/ollama.tgz")
    for url in URLS_OLLAMA:
        try:
            telecharger(url, archive)
            if archive.stat().st_size < 100_000_000:
                raise RuntimeError("archive tronquée")
            break
        except Exception as erreur:
            print(f"    Échec via {url} : {erreur} — essai suivant")
    else:
        raise RuntimeError("Impossible de télécharger Ollama. Réessayez le Space (restart).")
    OLLAMA_DIR.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(OLLAMA_DIR)
    archive.unlink(missing_ok=True)
    if not OLLAMA_BINAIRE.exists():
        raise RuntimeError("Binaire ollama introuvable après extraction.")
    print("    Ollama prêt :", OLLAMA_BINAIRE)


def demarrer_ollama() -> None:
    print(f"==> 2/5 Démarrage d'Ollama et téléchargement du modèle {MODELE}")
    environnement = {
        **os.environ,
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_MODELS": str(Path.home() / ".ollama" / "models"),
    }
    subprocess.Popen([str(OLLAMA_BINAIRE), "serve"], env=environnement,
                     stdout=open("/tmp/ollama.log", "w"), stderr=subprocess.STDOUT)
    if not _attendre("http://127.0.0.1:11434/api/tags"):
        raise RuntimeError("ollama serve n'a pas répondu (voir /tmp/ollama.log).")
    liste = subprocess.run([str(OLLAMA_BINAIRE), "list"], capture_output=True, text=True,
                           env=environnement).stdout.casefold()
    if MODELE.casefold() not in liste:
        subprocess.run([str(OLLAMA_BINAIRE), "pull", MODELE], env=environnement, check=True)


def preparer_index() -> None:
    print("==> 3/5 Index ChromaDB (construit depuis le corpus versionné si absent)")
    if not (RACINE / "data" / "chroma_db" / "chroma.sqlite3").exists():
        subprocess.run([sys.executable, "src/ingestion/ingest.py"], check=False)


def demarrer_api() -> None:
    print("==> 4/5 API FastAPI (port interne 8000)")
    subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "src.api.main:app",
         "--host", "0.0.0.0", "--port", "8000"],
        stdout=open("/tmp/api.log", "w"), stderr=subprocess.STDOUT)
    if not _attendre("http://127.0.0.1:8000/api/health"):
        print("    ⚠️ API lente à répondre — les logs sont dans /tmp/api.log")
    else:
        try:
            import json
            with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=5) as reponse:
                print("    Santé :", json.dumps(json.load(reponse), ensure_ascii=False)[:300])
        except Exception:
            pass


def demarrer_interface() -> None:
    print(f"==> 5/5 Interface Streamlit sur le port public {PORT_PUBLIC}")
    os.environ["DOCUCLASSIF_API_URL"] = "http://127.0.0.1:8000"
    subprocess.run([
        sys.executable, "-m", "streamlit", "run", "interface/app.py",
        "--server.port", PORT_PUBLIC, "--server.address", "0.0.0.0",
        "--server.headless", "true",
    ], check=False)


def main() -> None:
    preparer_ollama()
    demarrer_ollama()
    preparer_index()
    demarrer_api()
    demarrer_interface()


if __name__ == "__main__":
    main()
