"""Recherche dans l'index réel, partagée par le RAG et l'exploration sémantique.

Aucune dépendance à Ollama : seuls ChromaDB et le modèle d'embedding utilisé
à l'indexation sont nécessaires. Les ressources lourdes sont chargées à la demande.
"""

from __future__ import annotations

import math
from functools import lru_cache
from threading import Lock
from typing import Any

from src.categories import category_storage_values, normalize_category
from src.ingestion.ingest import CHROMA_PATH, COLLECTION_NAME, EMBEDDING_MODEL


class SearchUnavailableError(RuntimeError):
    """Erreur de recherche dont le message peut être affiché à l'utilisateur."""


class DocumentRetriever:
    def __init__(self) -> None:
        self._client: Any = None
        self._embedder: Any = None
        self._client_lock = Lock()
        self._model_lock = Lock()

    def get_collection(self) -> Any:
        """Ouvre l'index existant, sans créer une collection vide à sa place."""
        with self._client_lock:
            if self._client is None:
                try:
                    import chromadb
                    self._client = chromadb.PersistentClient(path=str(CHROMA_PATH))
                except Exception as exc:
                    raise SearchUnavailableError(
                        "ChromaDB est indisponible. Vérifiez les dépendances et l'accès "
                        "au dossier data/chroma_db."
                    ) from exc
        try:
            # Pas de cache de la collection ni des résultats : les uploads indexés
            # et les éventuelles reconstructions sont visibles au prochain appel.
            collection = self._client.get_collection(COLLECTION_NAME)
        except Exception as exc:
            raise SearchUnavailableError(
                "L'index documentaire est introuvable ou inaccessible. S'il n'a pas "
                "encore été créé, lancez python src/ingestion/ingest.py. "
                "Ne reconstruisez pas un index existant contenant vos uploads."
            ) from exc
        indexed_model = (collection.metadata or {}).get("embedding_model")
        if indexed_model and indexed_model != EMBEDDING_MODEL:
            raise SearchUnavailableError(
                "L'index utilise un autre modèle d'embedding. La recherche nécessite "
                "le même modèle que celui utilisé pour indexer les documents."
            )
        return collection

    def get_embedder(self) -> Any:
        """Un seul modèle en mémoire pour les recherches et les questions RAG."""
        with self._model_lock:
            if self._embedder is None:
                try:
                    from sentence_transformers import SentenceTransformer
                    self._embedder = SentenceTransformer(EMBEDDING_MODEL)
                except Exception as exc:
                    raise SearchUnavailableError(
                        "Le modèle d'embedding est indisponible. Vérifiez que "
                        "sentence-transformers est installé et que le modèle "
                        f"{EMBEDDING_MODEL} est présent dans le cache local. "
                        "Ollama n'est pas nécessaire pour cette recherche."
                    ) from exc
        return self._embedder

    def indexed_documents(self) -> list[dict[str, Any]]:
        """Un document par source réellement présente dans ChromaDB, pas dans le registre."""
        collection = self.get_collection()
        data = collection.get(include=["metadatas"])
        documents: dict[str, dict[str, Any]] = {}
        for metadata in data.get("metadatas") or []:
            if not metadata or not isinstance(metadata.get("source"), str):
                continue
            source = metadata["source"]
            if not source.strip():
                continue
            if source not in documents:
                documents[source] = {
                    "filename": source,
                    "categorie": normalize_category(metadata.get("categorie") or "Non classifié"),
                    "chunks_count": 0,
                }
            documents[source]["chunks_count"] += 1
        return sorted(documents.values(), key=lambda item: item["filename"].casefold())

    def search(
        self,
        question: str,
        n_results: int = 4,
        category: str | None = None,
        source_file: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retourne les passages les plus proches, du plus proche au plus éloigné.

        La similarité cosinus n'est calculée que pour un index déclaré en mode
        cosine. Une distance d'un autre type n'est jamais présentée comme ce score.
        """
        collection = self.get_collection()
        count = collection.count()
        if not count:
            return []

        clauses = []
        if category:
            values = category_storage_values(category)
            clauses.append({"categorie": {"$in": values}} if len(values) > 1 else {"categorie": values[0]})
        if source_file:
            clauses.append({"source": source_file})
        where = {"$and": clauses} if len(clauses) > 1 else clauses[0] if clauses else None

        # Un filtre sans document ne nécessite pas de charger/encoder avec le modèle.
        if where and not collection.get(where=where, limit=1, include=["metadatas"])["ids"]:
            return []

        embedding = self.get_embedder().encode(
            question.strip(), normalize_embeddings=True, convert_to_numpy=True,
        ).tolist()
        results = collection.query(
            query_embeddings=[embedding],
            n_results=min(n_results, count),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]
        cosine = (collection.metadata or {}).get("hnsw:space") == "cosine"
        chunks = []
        for index, text in enumerate(documents):
            if not text or not text.strip():
                continue
            metadata = metadatas[index] or {}
            source = metadata.get("source")
            if not isinstance(source, str) or not source.strip():
                continue
            distance = distances[index] if index < len(distances) else None
            distance = float(distance) if distance is not None else None
            if distance is not None and not math.isfinite(distance):
                distance = None
            similarity = max(-1.0, min(1.0, 1.0 - distance)) if cosine and distance is not None else None
            chunks.append({
                "text": text,
                "source": source,
                "categorie": normalize_category(metadata.get("categorie") or "Non classifié"),
                "distance": distance,
                "similarite": round(similarity, 4) if similarity is not None else None,
                "chunk_index": int(metadata.get("chunk_index", 0)),
                "section": str(metadata.get("section") or ""),
            })

        chunks.sort(key=lambda chunk: chunk["distance"] if chunk["distance"] is not None else math.inf)
        unique_chunks = []
        seen = set()
        for chunk in chunks:
            key = (chunk["source"], chunk["chunk_index"])
            if key not in seen:
                unique_chunks.append(chunk)
                seen.add(key)
        return unique_chunks


@lru_cache(maxsize=1)
def get_retriever() -> DocumentRetriever:
    return DocumentRetriever()
