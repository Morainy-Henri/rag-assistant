"""Exploration sémantique des documents indexés, sans génération par un LLM."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from src.categories import CATEGORY_LABELS as CATEGORIES, normalize_category
from src.api.routes.documents import DocumentInfo as IndexedDocument
from src.rag.retriever import SearchUnavailableError, get_retriever

router = APIRouter(prefix="/api/search", tags=["Recherche"])
logger = logging.getLogger("api.search")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    category: str | None = None
    source_file: str | None = Field(default=None, max_length=1024)
    n_results: int = Field(default=5, ge=1, le=20)


class SearchHit(BaseModel):
    document_id: str
    display_name: str
    fichier: str
    categorie: str
    extrait: str
    section: str
    chunk_index: int
    distance: float | None
    similarite: float | None = Field(default=None, ge=-1, le=1)
    page: int | None = None
    page_end: int | None = None


class SearchResponse(BaseModel):
    query: str
    resultats: list[SearchHit]
    nb_resultats: int
    nb_documents: int
    temps_ms: float
    filtre: str


def validate_category(category: str | None) -> str | None:
    category = normalize_category(category) if category else None
    if category and category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Catégorie invalide. Choix : {CATEGORIES}")
    return category


def unavailable_error(exc: Exception) -> HTTPException:
    logger.error("Recherche sémantique indisponible : %s", exc, exc_info=True)
    message = str(exc) if isinstance(exc, SearchUnavailableError) else (
        "La recherche sémantique est temporairement indisponible. "
        "Vérifiez l'index ChromaDB et le modèle d'embedding, puis réessayez. "
        "Ce service ne nécessite pas Ollama."
    )
    return HTTPException(status_code=503, detail=message)


@router.get("/documents", response_model=list[IndexedDocument])
def indexed_documents(category: str | None = Query(default=None)) -> list[IndexedDocument]:
    """Filtres à jour, construits exclusivement à partir des métadonnées de l'index."""
    category = validate_category(category)
    try:
        documents = get_retriever().indexed_documents()
        return [
            IndexedDocument(**document) for document in documents
            if not category or document["categorie"] == category
        ]
    except Exception as exc:
        raise unavailable_error(exc) from exc


@router.post("", response_model=SearchResponse)
def semantic_search(request: SearchRequest) -> SearchResponse:
    """Retrouve des passages proches en sens, même sans mots-clés identiques."""
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Saisissez une recherche non vide.")
    category = validate_category(request.category)
    started = time.perf_counter()
    try:
        chunks = get_retriever().search(
            question=query,
            n_results=request.n_results,
            category=category,
            source_file=request.source_file,
        )
        hits = [SearchHit(
            document_id=chunk["document_id"],
            display_name=chunk["display_name"],
            fichier=chunk["source"],
            categorie=chunk["categorie"],
            extrait=chunk["text"],
            section=chunk["section"],
            chunk_index=chunk["chunk_index"],
            distance=chunk["distance"],
            similarite=chunk["similarite"],
            page=chunk.get("page"),
            page_end=chunk.get("page_end"),
        ) for chunk in chunks]
        filters = []
        if category:
            filters.append(f"catégorie={category}")
        if request.source_file:
            filters.append(f"fichier={request.source_file}")
        elapsed = round((time.perf_counter() - started) * 1000, 1)
        logger.info("Recherche sémantique : %s passage(s), %sms", len(hits), elapsed)
        return SearchResponse(
            query=query,
            resultats=hits,
            nb_resultats=len(hits),
            nb_documents=len({hit.fichier for hit in hits}),
            temps_ms=elapsed,
            filtre=" + ".join(filters) or "tous les documents indexés",
        )
    except Exception as exc:
        raise unavailable_error(exc) from exc
