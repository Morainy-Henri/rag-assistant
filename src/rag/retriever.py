"""Recherche dans l'index réel, partagée par le RAG et l'exploration sémantique.

Aucune dépendance à Ollama : seuls ChromaDB et le modèle d'embedding utilisé
à l'indexation sont nécessaires. Les ressources lourdes sont chargées à la demande.
"""

from __future__ import annotations

import math
from functools import lru_cache
from threading import Lock
from typing import Any

from src.categories import normalize_category
from src.document_store import DocumentError, get_document_store
from src.config import EMBEDDING_MODEL
from src.ingestion.ingest import CHROMA_PATH, COLLECTION_NAME
from src.rag import hybrid


class SearchUnavailableError(RuntimeError):
    """Erreur de recherche dont le message peut être affiché à l'utilisateur."""


class DocumentRetriever:
    def __init__(self) -> None:
        self._client: Any = None
        self._embedder: Any = None
        self._client_lock = Lock()
        self._model_lock = Lock()

    def get_collection(self, *, create: bool = False) -> Any:
        """Lecture sans création ; seul un ajout confirmé peut initialiser un index absent."""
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
            try:
                collection = self._client.get_collection(COLLECTION_NAME)
            except Exception as missing:
                from chromadb.errors import NotFoundError
                if not create or not isinstance(missing, NotFoundError):
                    raise
                collection = self._client.get_or_create_collection(
                    COLLECTION_NAME, metadata={"hnsw:space": "cosine", "embedding_model": EMBEDDING_MODEL},
                )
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
        """Catalogue canonique identique à la gestion documentaire et au tableau de bord."""
        try:
            return get_document_store().list_documents()
        except DocumentError as exc:
            raise SearchUnavailableError(str(exc)) from exc

    def search(
        self,
        question: str,
        n_results: int = 4,
        category: str | None = None,
        source_file: str | None = None,
        *,
        hybrid: bool = False,
        min_similarity: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Interroge seulement la source canonique de chaque contenu indexé.

        Les anciens noms de sources restent acceptés comme filtres d'un groupe.
        Le calcul du vecteur est hors verrou ; le périmètre est relu ensuite pour
        ne pas rechercher une version supprimée ou remplacée pendant ce calcul.

        min_similarity écarte les extraits trop éloignés de la question (seule
        la similarité cosinus est filtrable) ; on garde une marge de candidats
        pour retrouver les meilleurs après filtrage. hybrid=True ajoute le
        classement lexical BM25 : les extraits à termes exacts (montants,
        numéros d'article) remontent même quand le modèle vectoriel les voit
        loin. Les extraits venus du seul BM25 n'ont pas de similarité cosinus.
        """
        store = get_document_store()
        category = normalize_category(category) if category else None

        def select(documents):
            return [doc for doc in documents
                    if (not category or doc.info["categorie"] == category)
                    and (not source_file or source_file == doc.id or source_file in doc.sources)]

        try:
            with store.index_view() as (_, documents, _):
                if not select(documents):
                    return []
            embedding = self.get_embedder().encode(
                question.strip(), normalize_embeddings=True, convert_to_numpy=True,
            ).tolist()
            with store.index_view() as (collection, documents, _):
                selected = select(documents)
                if not selected:
                    return []
                total_rows = sum(len(doc.rows) for doc in selected)
                # Assez de candidats pour filtrer puis fusionner sans perte.
                candidate_k = max(n_results, 12) if (hybrid or min_similarity > 0) else n_results
                names = [doc.filename for doc in selected]
                where = {"source": {"$in": names}} if len(names) > 1 else {"source": names[0]}
                results = collection.query(
                    query_embeddings=[embedding], n_results=min(candidate_k, total_rows),
                    where=where, include=["documents", "metadatas", "distances"],
                )
                mapping = {doc.filename: doc for doc in selected}
                cosine = (collection.metadata or {}).get("hnsw:space") == "cosine"
                chunks = []
                texts = (results.get("documents") or [[]])[0]
                metadatas = (results.get("metadatas") or [[]])[0]
                distances = (results.get("distances") or [[]])[0]
                for index, text in enumerate(texts):
                    metadata = metadatas[index] or {}
                    doc = mapping.get(metadata.get("source"))
                    if doc is None or not text or not text.strip():
                        continue
                    distance = float(distances[index]) if index < len(distances) and distances[index] is not None else None
                    if distance is not None and not math.isfinite(distance):
                        distance = None
                    similarity = max(-1.0, min(1.0, 1.0 - distance)) if cosine and distance is not None else None
                    chunks.append({
                        "text": text, "source": doc.filename, "document_id": doc.id,
                        "display_name": doc.info["display_name"], "categorie": doc.info["categorie"],
                        "distance": distance, "similarite": round(similarity, 4) if similarity is not None else None,
                        "chunk_index": int(metadata.get("chunk_index", 0)),
                        "section": str(metadata.get("section") or ""),
                        "page": metadata.get("page"), "page_end": metadata.get("page_end"),
                    })
                chunks.sort(key=lambda chunk: chunk["distance"] if chunk["distance"] is not None else math.inf)
                seen, unique = set(), []
                for chunk in chunks:
                    key = (chunk["document_id"], chunk["chunk_index"])
                    if key not in seen:
                        unique.append(chunk)
                        seen.add(key)
                chunks = unique
                if min_similarity > 0:
                    # Un extrait sans similarité mesurable (espace non cosinus)
                    # n'est pas filtré : le seuil ne s'applique qu'au cosinus.
                    chunks = [chunk for chunk in chunks
                              if chunk["similarite"] is None or chunk["similarite"] >= min_similarity]
                if hybrid:
                    chunks = self._fuse_with_bm25(chunks, selected, question, n_results)
                return chunks[:n_results]
        except DocumentError as exc:
            raise SearchUnavailableError(str(exc)) from exc

    @staticmethod
    def _chunk_from_row(doc, row: dict[str, Any]) -> dict[str, Any]:
        """Extrait venant du seul classement lexical : pas de distance cosinus."""
        metadata = row["metadata"] or {}
        return {
            "text": row["document"], "source": doc.filename, "document_id": doc.id,
            "display_name": doc.info["display_name"], "categorie": doc.info["categorie"],
            "distance": None, "similarite": None,
            "chunk_index": int(metadata.get("chunk_index", 0)),
            "section": str(metadata.get("section") or ""),
            "page": metadata.get("page"), "page_end": metadata.get("page_end"),
        }

    def _fuse_with_bm25(self, vector_chunks: list[dict[str, Any]],
                        selected: list, question: str, n_results: int) -> list[dict[str, Any]]:
        """Classement hybride : RRF entre l'ordre vectoriel et l'ordre BM25."""
        rows = [(doc, row) for doc in selected for row in doc.rows]
        if not rows:
            return list(vector_chunks)
        index = hybrid.BM25Index(hybrid.tokenize(row["document"]) for _doc, row in rows)
        query_tokens = hybrid.tokenize(question)
        lexical_ranked = index.search(query_tokens, limit=max(n_results * 3, 12))
        if not lexical_ranked:
            return list(vector_chunks)
        lexical_chunks = []
        for row_index, _score in lexical_ranked:
            doc, row = rows[row_index]
            lexical_chunks.append(self._chunk_from_row(doc, row))

        def key_of(chunk: dict[str, Any]) -> tuple[str, int]:
            return (chunk["source"], chunk["chunk_index"])

        fused = hybrid.reciprocal_rank_fusion(
            [vector_chunks, lexical_chunks], key=key_of, weights=[1.0, 1.0])
        return fused


@lru_cache(maxsize=1)
def get_retriever() -> DocumentRetriever:
    return DocumentRetriever()
