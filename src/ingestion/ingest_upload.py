"""Préparation des passages et des vecteurs d'un document validé.

Les écritures ChromaDB/registre sont centralisées dans DocumentStore pour que
l'ajout, le remplacement et la suppression utilisent le même verrou et les
mêmes garanties de compensation.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from src.ingestion.chunk import split_into_chunks
from src.ingestion.ingest import EMBEDDING_MODEL

BATCH_SIZE = 64


class UploadedDocumentIngestionError(RuntimeError):
    """Erreur exploitable pendant la préparation d'un upload."""


@lru_cache(maxsize=1)
def _embedding_model() -> Any:
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(EMBEDDING_MODEL)
    except Exception as exc:
        raise UploadedDocumentIngestionError(
            "Le modèle d'embedding est indisponible. Installez requirements.txt et "
            f"vérifiez le cache local de {EMBEDDING_MODEL}."
        ) from exc


def chunk_text(text: str) -> list:
    if not isinstance(text, str) or not text.strip():
        return []
    return split_into_chunks(text)


def prepare_document(text: str) -> list[dict]:
    if len(text.strip()) < 50:
        raise UploadedDocumentIngestionError("Texte insuffisant : 50 caractères minimum.")
    chunks = chunk_text(text)
    if not chunks:
        raise UploadedDocumentIngestionError("Aucun passage exploitable n'a été produit.")
    try:
        vectors = _embedding_model().encode(
            [chunk.text for chunk in chunks], batch_size=BATCH_SIZE,
            show_progress_bar=False, normalize_embeddings=True, convert_to_numpy=True,
        ).tolist()
    except Exception as exc:
        raise UploadedDocumentIngestionError("Échec du calcul des embeddings.") from exc
    if len(vectors) != len(chunks):
        raise UploadedDocumentIngestionError("Nombre de vecteurs incohérent.")
    return [{"document": chunk.text, "section": chunk.section,
             "page": chunk.page, "page_end": chunk.page_end, "embedding": vector}
            for chunk, vector in zip(chunks, vectors)]


def ingest_uploaded_document(filename: str, text: str, categorie: str, *, pages: int | None = None) -> int:
    """Entrée Python conservée ; écrit via le même service que le CRUD HTTP."""
    from src.document_store import DocumentError, get_document_store
    try:
        return get_document_store().index_text(filename, text, categorie, pages=pages)
    except DocumentError as exc:
        raise UploadedDocumentIngestionError(str(exc)) from exc
