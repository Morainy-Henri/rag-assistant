"""Réglages du RAG modifiables sans toucher au code.

Variables d'environnement (facultatives, lues au démarrage) :
- RAG_MIN_SIMILARITY : seuil de similarité cosinus en dessous duquel un
  extrait n'est pas donné au modèle (défaut 0.30 ; 0 désactive le seuil).
- RAG_HYBRID : « 0 » désactive la recherche hybride par défaut (BM25 +
  vecteurs) au profit de la seule recherche sémantique.
"""

from __future__ import annotations

import os


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value == value else default  # rejette NaN


MIN_SIMILARITY = min(1.0, max(0.0, _env_float("RAG_MIN_SIMILARITY", 0.30)))
HYBRID_DEFAULT = os.environ.get("RAG_HYBRID", "1").strip().lower() not in {
    "0", "false", "no", "off",
}
