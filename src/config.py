"""Configuration centralisée du projet, modifiable sans toucher au code.

Ce module ne dépend d'aucun autre module du projet : les parties ingestion,
RAG et API le lisent toutes les trois. Toutes les valeurs proviennent de
variables d'environnement (facultatives, lues au démarrage) :

- RAG_LLM_MODEL : nom du modèle Ollama (défaut llama3.2).
- RAG_EMBEDDING_MODEL : modèle d'embedding Sentence Transformers ; doit
  rester le même modèle que celui utilisé pour indexer (sinon la recherche
  refuse de charger un index incompatible).
- OLLAMA_BASE_URL : adresse du serveur Ollama (défaut http://127.0.0.1:11434).
- RAG_MIN_SIMILARITY : seuil de similarité cosinus en dessous duquel un
  extrait n'est pas donné au modèle (défaut 0.30 ; 0 désactive le seuil).
- RAG_HYBRID : « 0 » désactive la recherche hybride par défaut (BM25 +
  vecteurs) au profit de la seule recherche sémantique.
- RAG_LLM_TIMEOUT : délai maximal en secondes d'une génération de réponse
  (défaut 120) ; au-delà, la requête échoue au lieu de rester bloquée.
- RAG_REWRITE_TIMEOUT : délai maximal de la réécriture de question
  conversationnelle (défaut 60).
- RAG_HISTORY_TURNS : nombre maximum de messages de conversation envoyés au
  modèle pour comprendre une question de suivi (défaut 4, soit 2 échanges).
"""

from __future__ import annotations

import os

LLM_MODEL = os.environ.get("RAG_LLM_MODEL", "llama3.2").strip() or "llama3.2"
EMBEDDING_MODEL = (
    os.environ.get("RAG_EMBEDDING_MODEL", "").strip()
    or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
OLLAMA_BASE_URL = os.environ.get(
    "OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value == value else default  # rejette NaN


def _env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except ValueError:
        return default
    return max(low, min(high, value))


MIN_SIMILARITY = min(1.0, max(0.0, _env_float("RAG_MIN_SIMILARITY", 0.30)))
HYBRID_DEFAULT = os.environ.get("RAG_HYBRID", "1").strip().lower() not in {
    "0", "false", "no", "off",
}
LLM_TIMEOUT_GENERATION = max(5.0, _env_float("RAG_LLM_TIMEOUT", 120.0))
LLM_TIMEOUT_REWRITE = max(5.0, _env_float("RAG_REWRITE_TIMEOUT", 60.0))
HISTORY_TURNS = _env_int("RAG_HISTORY_TURNS", 4, low=0, high=8)
