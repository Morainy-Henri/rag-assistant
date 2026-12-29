# DocuClassif AI — Space Hugging Face (sdk: docker, app_port: 7860)
# Un seul conteneur : Ollama + API FastAPI + interface Streamlit.

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OLLAMA_HOST=127.0.0.1:11434 \
    OMP_NUM_THREADS=2

# curl : installation d'Ollama ; libgomp1 : exécution de torch sur CPU.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates bash libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Ollama (binaire Linux) — la version est figée pour des builds reproductibles.
RUN curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.5.7 sh

WORKDIR /app

# Dépendances Python du projet (API, RAG, interface).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code, corpus, chunks versionnés et interface.
COPY src/ src/
COPY interface/ interface/
COPY data/ data/
COPY docs/ docs/

# Modèles pré-téléchargés au build : les redémarrages du Space n'ont
# plus rien à télécharger (l'image est mise en cache par Hugging Face).
#   - embedding : nécessaire pour indexer et rechercher ;
#   - LLM : llama3.2:1b, rapide sur les 2 vCPU du Space gratuit
#     (la version de référence locale reste llama3.2).
RUN ollama serve > /tmp/ollama-build.log 2>&1 \
    && sleep 4 \
    && ollama pull llama3.2:1b \
    && python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')" \
    && pkill ollama || true

# Configuration du projet : modèle du Space, adresse Ollama interne.
ENV RAG_LLM_MODEL=llama3.2:1b \
    OLLAMA_BASE_URL=http://127.0.0.1:11434 \
    DOCUCLASSIF_API_URL=http://127.0.0.1:8000

COPY hf-space/start.sh /app/start.sh
RUN chmod +x /app/start.sh

# HF route le port déclaré dans README.md (app_port: 7860) vers ce conteneur.
EXPOSE 7860

CMD ["/app/start.sh"]
