"""Recherche hybride : BM25 lexical + similarité vectorielle, fusion RRF.

Pourquoi : la recherche vectorielle seule manque les requêtes à termes
exactes (numéros d'article, montants, « 12/20 », noms de pièces) que le
corpus réglementaire contient en grand nombre. Le BM25 lexical les retrouve
sans modèle ; la fusion Reciprocal Rank Fusion (RRF) combine les deux
classements sans avoir à calibrer des échelles de score différentes.

Uniquement la bibliothèque standard : aucun service externe ni modèle.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Callable, Iterable

# Paramètres BM25 usuels (Robertson & Zaragoza) : k1 dose la saturation des
# termes, b la normalisation par la longueur du document.
BM25_K1 = 1.5
BM25_B = 0.75
# RRF : constante d'amortissement des rangs (valeur de référence, Cormack et al.).
RRF_K = 60

# Mots outils français : trop fréquents pour discriminer un passage.
# Volontairement restreinte aux mots sans portée administrative, stockés
# sous la forme normalisée par tokenize (sans accents).
STOPWORDS = {
    "au", "aux", "avec", "ce", "ces", "cet", "cette", "chaque", "comme",
    "dans", "de", "des", "du", "donc", "dont", "elle", "elles", "en", "et",
    "est", "etre", "etait", "ete", "etaient", "eux", "il", "ils", "je",
    "la", "le", "les", "leur", "lui", "ma", "mais", "me", "meme", "mes",
    "moi", "mon", "ne", "nos", "notre", "nous", "on", "ou", "par", "pas",
    "pour", "qu", "que", "quel", "quelle", "quelles", "quels", "qui",
    "quoi", "sa", "sans", "se", "ses", "son", "sur", "sont", "ta", "te",
    "tes", "toi", "ton", "tous", "tout", "toute", "toutes", "un", "une",
    "vos", "votre", "vous", "ca", "aussi", "alors", "ainsi", "peut",
    "peuvent", "doit", "doivent", "plus", "moins", "tres", "bien",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Mots minuscules sans accents ; garde les nombres (« 12 », « 2027 »)."""
    if not text:
        return []
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return [
        token for token in _TOKEN_RE.findall(without_accents)
        if token not in STOPWORDS and (token.isdigit() or len(token) >= 2)
    ]


class BM25Index:
    """Index BM25 en mémoire, reconstruit à chaque requête sur le seul
    périmètre sélectionné (le corpus reste petit : quelques millisecondes)."""

    def __init__(self, documents: Iterable[list[str]]):
        self._doc_freq: dict[str, int] = {}
        self._doc_len: list[int] = []
        self._term_freqs: list[dict[str, int]] = []
        total_len = 0
        for tokens in documents:
            length = len(tokens)
            self._doc_len.append(length)
            total_len += length
            counts: dict[str, int] = {}
            for token in tokens:
                counts[token] = counts.get(token, 0) + 1
            self._term_freqs.append(counts)
            for token in counts:
                self._doc_freq[token] = self._doc_freq.get(token, 0) + 1
        self._avg_len = (total_len / len(self._doc_len)) if self._doc_len else 0.0

    def search(self, query_tokens: list[str], limit: int) -> list[tuple[int, float]]:
        """Retourne les (index, score) décroissants des `limit` meilleurs."""
        if not query_tokens or not self._doc_len or self._avg_len <= 0:
            return []
        n_docs = len(self._doc_len)
        scores: dict[int, float] = {}
        for token in set(query_tokens):
            doc_freq = self._doc_freq.get(token)
            if not doc_freq:
                continue
            # IDF non négatif (variante Lucene), robuste sur les termes très fréquents.
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            for doc_index, counts in enumerate(self._term_freqs):
                freq = counts.get(token)
                if not freq:
                    continue
                length = self._doc_len[doc_index]
                normalized = freq * (BM25_K1 + 1.0) / (
                    freq + BM25_K1 * (1.0 - BM25_B + BM25_B * length / self._avg_len))
                scores[doc_index] = scores.get(doc_index, 0.0) + idf * normalized
        ranked = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
        return ranked[:limit] if limit else ranked


def reciprocal_rank_fusion(ranked_lists: list[list[Any]],
                           key: Callable[[Any], Any],
                           weights: list[float] | None = None) -> list[Any]:
    """Fusionne des classements par score RRF : somme de w / (k + rang).

    Les éléments sont dédupliqués par `key` ; l'ordre des listes à égalité
    de score est conservé (tri stable)."""
    if not ranked_lists:
        return []
    weights = weights if weights is not None else [1.0] * len(ranked_lists)
    fused: dict[Any, float] = {}
    first_seen: dict[Any, Any] = {}
    for weight, ranked in zip(weights, ranked_lists):
        for rank, item in enumerate(ranked):
            item_key = key(item)
            fused[item_key] = fused.get(item_key, 0.0) + weight / (RRF_K + rank + 1)
            first_seen.setdefault(item_key, item)
    # dict conserve l'ordre d'insertion : à score égal, la première liste
    # (vectorielle) passe devant ; sorted est stable.
    ordered = sorted(fused.items(), key=lambda pair: -pair[1])
    return [first_seen[item_key] for item_key, _score in ordered]
