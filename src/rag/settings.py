"""Réglages du RAG modifiables sans toucher au code.

Variables d'environnement (facultatives, lues au démarrage) :
- RAG_MIN_SIMILARITY : seuil de similarité cosinus en dessous duquel un
  extrait n'est pas donné au modèle (défaut 0.30 ; 0 désactive le seuil).
- RAG_HYBRID : « 0 » désactive la recherche hybride par défaut (BM25 +
  vecteurs) au profit de la seule recherche sémantique.
- OLLAMA_BASE_URL : adresse du serveur Ollama (défaut http://127.0.0.1:11434).
- RAG_LLM_TIMEOUT : délai maximal en secondes d'une génération de réponse
  (défaut 120) ; au-delà, la requête échoue au lieu de rester bloquée.
- RAG_REWRITE_TIMEOUT : délai maximal de la réécriture de question
  conversationnelle (défaut 60).
- RAG_HISTORY_TURNS : nombre maximum de messages de conversation envoyés au
  modèle pour comprendre une question de suivi (défaut 4, soit 2 échanges).
"""

from __future__ import annotations

import os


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
OLLAMA_BASE_URL = os.environ.get(
    "OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_TIMEOUT_GENERATION = max(5.0, _env_float("RAG_LLM_TIMEOUT", 120.0))
LLM_TIMEOUT_REWRITE = max(5.0, _env_float("RAG_REWRITE_TIMEOUT", 60.0))
HISTORY_TURNS = _env_int("RAG_HISTORY_TURNS", 4, low=0, high=8)

