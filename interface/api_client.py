"""
api_client.py — Client de l'API FastAPI (partie B1, Jour 5 rattrapage + Jour 6).

Les appels HTTP sont faits par le serveur Streamlit, pas par le navigateur :
l'adresse 127.0.0.1 reste donc locale à la machine. Toute erreur réseau ou
HTTP est transformée en ApiError avec un message lisible : les pages l'affichent
sans faire planter Streamlit.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote, unquote

import requests

from config import DEFAULT_API_URL, SEUIL_CONFIANCE_HAUTE, SEUIL_CONFIANCE_MOYENNE

API_URL = os.environ.get("DOCUCLASSIF_API_URL", DEFAULT_API_URL).rstrip("/")

# Délais (secondes). L'upload et la requête RAG peuvent dépasser une minute
# quand Ollama tourne sur CPU.
TIMEOUT_RAPIDE = 4
TIMEOUT_LECTURE = 15
TIMEOUT_UPLOAD = 240
TIMEOUT_CONFIRM = 120
TIMEOUT_QUERY = 300
TIMEOUT_SEARCH = 180

MESSAGE_API_DOWN = (
    "L'API ne répond pas. Lancez le backend (start.bat, ou "
    "uvicorn src.api.main:app --port 8000), puis réessayez."
)


class ApiError(Exception):
    """Erreur d'appel à l'API, avec un message prêt à afficher."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def confidence_band(value: float) -> str:
    """Cas d'affichage selon la confiance : 'haute', 'moyenne' ou 'faible'."""
    if value > SEUIL_CONFIANCE_HAUTE:
        return "haute"
    if value >= SEUIL_CONFIANCE_MOYENNE:
        return "moyenne"
    return "faible"


def normalize_alternatives(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Uniformise les alternatives : {'categorie', 'probabilite'}, triées par probabilité."""
    result = []
    for item in items or []:
        if not isinstance(item, dict) or not item.get("categorie"):
            continue
        probabilite = item.get("probabilite", item.get("score", 0.0))
        try:
            probabilite = float(probabilite)
        except (TypeError, ValueError):
            probabilite = 0.0
        result.append({"categorie": str(item["categorie"]), "probabilite": probabilite})
    return sorted(result, key=lambda a: a["probabilite"], reverse=True)


def _error_from_response(response: requests.Response) -> str:
    """Extrait un message lisible d'une réponse d'erreur (formats FastAPI et maison)."""
    try:
        payload = response.json()
    except ValueError:
        return f"Erreur HTTP {response.status_code} de l'API."
    detail = payload.get("erreur", payload.get("detail", "")) if isinstance(payload, dict) else payload
    if isinstance(detail, list):  # erreurs de validation FastAPI (422)
        messages = [str(item.get("msg", item)) for item in detail if isinstance(item, dict)]
        return "Requête invalide : " + "; ".join(messages) if messages else "Requête invalide."
    if isinstance(detail, str) and detail:
        return detail
    return f"Erreur HTTP {response.status_code} de l'API."


def _request(method: str, path: str, timeout: float, *, json_response: bool = True, **kwargs: Any) -> Any:
    url = API_URL + path
    try:
        response = requests.request(method, url, timeout=timeout, **kwargs)
    except requests.exceptions.ConnectionError as exc:
        raise ApiError(MESSAGE_API_DOWN) from exc
    except requests.exceptions.Timeout as exc:
        raise ApiError(
            "L'API met trop de temps à répondre. Le modèle est peut-être occupé : réessayez."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise ApiError(f"Erreur de communication avec l'API : {exc}") from exc

    if response.status_code >= 400:
        raise ApiError(_error_from_response(response), response.status_code)
    if not json_response:
        return response
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError("Réponse de l'API illisible (JSON attendu).") from exc


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
def health() -> dict[str, Any]:
    """GET /api/health — état de l'API, nombre de documents et de chunks."""
    return _request("GET", "/api/health", TIMEOUT_RAPIDE)


def categories() -> dict[str, Any]:
    """GET /api/categories — {'categories': {nom: {'nb_documents', 'documents'}}, 'total_documents'}."""
    return _request("GET", "/api/categories", TIMEOUT_LECTURE)


def documents(category: str | None = None) -> list[dict[str, Any]]:
    """GET /api/documents — documents réellement indexés et dédoublonnés (identité, nom, catégorie…)."""
    params = {"category": category} if category else None
    return _request("GET", "/api/documents", TIMEOUT_LECTURE, params=params)


def search_documents() -> list[dict[str, Any]]:
    """GET /api/search/documents — sources réellement présentes dans ChromaDB."""
    return _request("GET", "/api/search/documents", TIMEOUT_LECTURE)


def semantic_search(
    query: str,
    n_results: int = 5,
    category: str | None = None,
    source_file: str | None = None,
) -> dict[str, Any]:
    """POST /api/search — passages classés par proximité, sans appel à Ollama."""
    body: dict[str, Any] = {"query": query, "n_results": n_results}
    if category:
        body["category"] = category
    if source_file:
        body["source_file"] = source_file
    return _request("POST", "/api/search", TIMEOUT_SEARCH, json=body)


def upload(filename: str, content: bytes) -> dict[str, Any]:
    """POST /api/upload — extraction du texte et classification proposée."""
    mime = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
    }.get(os.path.splitext(filename)[1].lower(), "application/octet-stream")
    return _request(
        "POST", "/api/upload", TIMEOUT_UPLOAD, files={"file": (filename, content, mime)}
    )


def confirm(file_id: str, categorie: str) -> dict[str, Any]:
    """POST /api/confirm — confirme la catégorie et lance l'indexation."""
    return _request(
        "POST", "/api/confirm", TIMEOUT_CONFIRM,
        json={"file_id": file_id, "categorie": categorie},
    )


def query(
    question: str,
    n_results: int = 4,
    category: str | None = None,
    source_file: str | None = None,
    hybrid: bool | None = None,
    min_similarity: float | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """POST /api/query — question RAG avec filtres, réglages et conversation."""
    body: dict[str, Any] = {"question": question, "n_results": n_results}
    if category:
        body["category"] = category
    if source_file:
        body["source_file"] = source_file
    if hybrid is not None:
        body["hybrid"] = hybrid
    if min_similarity is not None:
        body["min_similarity"] = min_similarity
    if history:
        body["history"] = history
    return _request("POST", "/api/query", TIMEOUT_QUERY, json=body)


# Gestion persistante ; les identifiants opaques ne sont jamais des chemins locaux.
def document(document_id: str, offset: int = 0, limit: int = 5) -> dict[str, Any]:
    return _request("GET", f"/api/documents/{quote(document_id, safe='')}", TIMEOUT_LECTURE,
                    params={"offset": offset, "limit": limit})


def update_document(document_id: str, display_name: str, categorie: str, revision: str) -> dict[str, Any]:
    return _request("PATCH", f"/api/documents/{quote(document_id, safe='')}", TIMEOUT_CONFIRM,
                    json={"display_name": display_name, "categorie": categorie, "revision": revision})


def replace_document(document_id: str, file_id: str, categorie: str, revision: str) -> dict[str, Any]:
    return _request("PUT", f"/api/documents/{quote(document_id, safe='')}/content", TIMEOUT_CONFIRM,
                    json={"file_id": file_id, "categorie": categorie, "revision": revision})


def delete_document(document_id: str, revision: str) -> dict[str, Any]:
    return _request("DELETE", f"/api/documents/{quote(document_id, safe='')}", TIMEOUT_CONFIRM,
                    params={"revision": revision})


def download_document(document_id: str, original: bool = True) -> dict[str, Any]:
    response = _request("GET", f"/api/documents/{quote(document_id, safe='')}/download", TIMEOUT_LECTURE,
                        json_response=False, params={"format": "original" if original else "text"})
    disposition = response.headers.get("Content-Disposition", "")
    prefix = "filename*=UTF-8''"
    name = unquote(disposition.split(prefix, 1)[1]) if prefix in disposition else "document"
    return {"content": response.content, "filename": name,
            "mime": response.headers.get("Content-Type", "application/octet-stream")}
