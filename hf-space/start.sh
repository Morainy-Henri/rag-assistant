#!/usr/bin/env bash
# Démarrage du Space : Ollama → index ChromaDB → API → interface Streamlit.
# Le port public est celui déclaré dans README.md (app_port: 7860).
set -e

PORT_PUBLIC="${PORT:-7860}"
MODELE="${RAG_LLM_MODEL:-llama3.2:1b}"

echo "==> 1/4 Démarrage d'Ollama (modèle : ${MODELE})"
ollama serve > /tmp/ollama.log 2>&1 &
for i in $(seq 1 30); do
    curl -sf http://127.0.0.1:11434/api/tags > /dev/null && break
    sleep 1
done
# Le modèle est déjà dans l'image ; un pull de secours ne coûte rien s'il manque.
ollama list | grep -q "${MODELE}" || ollama pull "${MODELE}"

echo "==> 2/4 Index ChromaDB (reconstruit si absent, corpus versionné)"
if [ ! -s data/chroma_db/chroma.sqlite3 ] 2> /dev/null; then
    python src/ingestion/ingest.py || echo "⚠️ Indexation impossible au démarrage : /api/health restera 'index indisponible'."
fi

echo "==> 3/4 API FastAPI (interne : 8000)"
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 > /tmp/api.log 2>&1 &
for i in $(seq 1 60); do
    curl -sf http://127.0.0.1:8000/api/health > /dev/null && break
    sleep 1
done
echo "    Santé : $(curl -s http://127.0.0.1:8000/api/health | head -c 300)"

echo "==> 4/4 Interface Streamlit (public : ${PORT_PUBLIC})"
export DOCUCLASSIF_API_URL=http://127.0.0.1:8000
exec streamlit run interface/app.py \
    --server.port="${PORT_PUBLIC}" \
    --server.address=0.0.0.0
