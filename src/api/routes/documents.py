"""CRUD documentaire réel, partagé par la gestion, les filtres et le tableau de bord."""

from __future__ import annotations

import logging
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field

from src.document_store import DocumentError, get_document_store
from src.categories import CATEGORY_LABELS, normalize_category

router = APIRouter(prefix="/api/documents", tags=["Documents"])
logger = logging.getLogger(__name__)


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    display_name: str
    categorie: str
    date_ajout: str
    date_modification: str
    type_original: str
    chunks_count: int
    copies_count: int
    original_available: bool
    original_name: str
    revision: str


class DocumentUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=160)
    categorie: str = Field(min_length=1, max_length=100)
    revision: str = Field(min_length=64, max_length=64)


class DocumentReplacement(BaseModel):
    file_id: str = Field(pattern=r"^[0-9a-f]{8}$")
    categorie: str = Field(min_length=1, max_length=100)
    revision: str = Field(min_length=64, max_length=64)


def document_call(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except DocumentError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Opération documentaire impossible")
        raise HTTPException(status_code=503, detail="L'opération documentaire est indisponible. Réessayez et consultez les logs si le problème persiste.") from exc


def validate_category(category: str | None) -> str | None:
    if category is None:
        return None
    category = normalize_category(category)
    if category not in CATEGORY_LABELS:
        raise HTTPException(status_code=400, detail="Choisissez une des cinq catégories documentaires.")
    return category


@router.get("", response_model=list[DocumentInfo])
def list_documents(category: str | None = Query(default=None)) -> list[dict]:
    """Une ligne par contenu réellement indexé ; jamais par passage ni upload en attente."""
    return document_call(get_document_store().list_documents, validate_category(category))


@router.get("/{document_id}")
def document_detail(document_id: str, offset: int = Query(default=0, ge=0),
                    limit: int = Query(default=5, ge=1, le=20)) -> dict[str, Any]:
    return document_call(get_document_store().detail, document_id, offset, limit)


@router.get("/{document_id}/download")
def download_document(document_id: str, format: Literal["original", "text"] = "original") -> Response:
    content, filename, mime = document_call(get_document_store().download, document_id, original=format == "original")
    return Response(content=content, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    })


@router.patch("/{document_id}")
def update_document(document_id: str, request: DocumentUpdate) -> dict[str, Any]:
    """Modifie le nom d'affichage et toutes les métadonnées de catégorie, sans LLM."""
    return document_call(get_document_store().update, document_id, request.display_name,
                         request.categorie, request.revision)


@router.put("/{document_id}/content")
def replace_document(document_id: str, request: DocumentReplacement) -> dict[str, Any]:
    """Remplace depuis un upload analysé puis validé ; conserve l'ancienne version en cas d'échec."""
    return document_call(get_document_store().replace, document_id, request.file_id,
                         request.categorie, request.revision)


@router.delete("/{document_id}")
def delete_document(document_id: str, revision: str = Query(min_length=64, max_length=64)) -> dict[str, Any]:
    return document_call(get_document_store().delete, document_id, revision)
