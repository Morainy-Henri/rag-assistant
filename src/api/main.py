"""API FastAPI du projet de classification et de recherche documentaire."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from src.api.routes.search import router as search_router
from src.api.routes.documents import router as documents_router, document_call
from src.document_store import DocumentError, get_document_store
from src.document_files import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, DocumentFileError, extract_text, safe_filename
from src.categories import CATEGORY_LABELS, normalize_category
from src.rag import settings
from src.rag.classifier import (
    classification_unavailable,
    classify_with_alternatives,
)

try:
    from src.rag.rag_pipeline import RAGPipeline
    _rag_pipeline = None
    def get_rag_pipeline():
        global _rag_pipeline
        if _rag_pipeline is None:
            _rag_pipeline = RAGPipeline()
        return _rag_pipeline
    print("✅ RAGPipeline chargée")
except Exception as e:
    print(f"⚠️ RAGPipeline indisponible ({e})")
    get_rag_pipeline = None

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LLM_MODEL = "llama3.2"
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

CATEGORIES = CATEGORY_LABELS

# --- JOUR 6 A1 : LOGS ---
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("api")
logger.info("=== API DocuClassif AI démarrée ===")

app = FastAPI(
    title="DocuClassif AI — API",
    description="API de classification et de recherche dans les documents institutionnels",
    version="1.3.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(search_router)
app.include_router(documents_router)

# --- JOUR 6 A1 : GESTION D'ERREURS GLOBALE ---
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    logger.error(f"Erreur non gérée sur {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"erreur": "Une erreur interne est survenue", "detail": str(exc)}
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(f"HTTP {exc.status_code} sur {request.url}: {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"erreur": exc.detail, "status_code": exc.status_code}
    )


# ---------------------------------------------------------------------------
# Modèles de requête/réponse
# ---------------------------------------------------------------------------
class DomainAssessment(BaseModel):
    statut: Literal["dans_domaine", "a_verifier", "hors_domaine", "indisponible"]
    pourcentage_hors_domaine: float | None = Field(default=None, ge=0, le=100)
    justification: str
    methode: Literal["modele_local", "indisponible"]


class ClassificationResult(BaseModel):
    categorie: str
    confiance: float = Field(ge=0, le=1)
    justification: str
    alternatives: list[dict[str, Any]] = Field(default_factory=list)
    needs_confirmation: bool
    classification_disponible: bool
    domaine: DomainAssessment
    file_id: str
    filename: str
    text_preview: str


class ConfirmRequest(BaseModel):
    file_id: str
    categorie: str


class HistoryTurn(BaseModel):
    """Un message précédent de la conversation, pour les questions de suivi."""
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    category: str | None = None
    source_file: str | None = None
    n_results: int = Field(default=4, ge=1, le=20)
    # Recherche hybride (BM25 lexical + vecteurs) : None = réglage serveur.
    hybrid: bool | None = None
    # Seuil de similarité cosinus appliqué aux extraits donnés au modèle.
    # None = réglage serveur ; 0 désactive le filtrage.
    min_similarity: float | None = Field(default=None, ge=0, le=1)
    # Conversation précédente (4 messages = 2 échanges recommandés) : la
    # question est réécrite en question autonome avant la recherche.
    history: list[HistoryTurn] = Field(default_factory=list, max_length=8)


class QueryResponse(BaseModel):
    question: str
    reponse: str
    question_reformulee: str | None = None
    sources: list[dict[str, Any]]
    filtre: str
    temps_ms: float
    nb_chunks_trouves: int
    nb_chunks_utilises: int
    mode_recherche: str
    seuil_similarite: float


class HealthResponse(BaseModel):
    status: str
    modele_llm: str
    modele_embedding: str
    nb_documents: int
    nb_chunks: int
    categories: dict[str, int]
    index_disponible: bool
    ollama_disponible: bool
    modele_llm_present: bool | None = None
    erreur_index: str | None = None


# ---------------------------------------------------------------------------
# Fichiers et données
# ---------------------------------------------------------------------------
def extract_uploaded_text(filename: str, content: bytes) -> tuple[str, int]:
    try:
        return extract_text(filename, content)
    except DocumentFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def classify_text_real(text: str) -> dict[str, Any]:
    try:
        result = classify_with_alternatives(text, model_name=LLM_MODEL)
        return {
            **result["primary"],
            "alternatives": result["alternatives"],
            "needs_confirmation": True,
            "classification_disponible": result["classification_disponible"],
            "domaine": result["domaine"],
        }
    except Exception as exc:
        logger.warning("Classification locale indisponible : %s", exc)
        return classification_unavailable()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
def check_ollama(model: str) -> tuple[bool, bool | None]:
    """Ping léger d'Ollama (/api/tags) : aucune génération, aucun réseau externe.

    Retourne (serveur joignable, modèle présent) ; la présence du modèle est
    None quand la liste ne peut pas être lue."""
    import requests
    try:
        response = requests.get(
            f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=(1.0, 2.0))
    except requests.RequestException:
        return False, None
    if response.status_code != 200:
        return True, None
    try:
        names = [str(item.get("name", "")) for item in response.json().get("models", [])]
    except Exception:
        return True, None
    base = model.casefold()
    present = any(name.casefold() == base or name.casefold().startswith(base + ":")
                  for name in names)
    return True, present


@app.get("/api/health", response_model=HealthResponse, tags=["Système"])
def health_check() -> HealthResponse:
    try:
        documents = get_document_store().list_documents()
        index_available, error = True, None
    except DocumentError as exc:
        documents, index_available, error = [], False, str(exc)
    counts = Counter(document["categorie"] for document in documents)
    ollama_up, model_present = check_ollama(LLM_MODEL)
    return HealthResponse(
        status="ok" if index_available else "index_indisponible",
        modele_llm=LLM_MODEL, modele_embedding=EMBEDDING_MODEL.rsplit("/", 1)[-1],
        nb_documents=len(documents), nb_chunks=sum(doc["chunks_count"] for doc in documents),
        categories={category: counts.get(category, 0) for category in CATEGORIES},
        index_disponible=index_available,
        ollama_disponible=ollama_up, modele_llm_present=model_present,
        erreur_index=error,
    )


@app.post("/api/upload", response_model=ClassificationResult, tags=["Documents"])
async def upload_document(file: UploadFile = File(...)) -> ClassificationResult:
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="Le fichier n'a pas de nom.")
        try:
            safe_name = safe_filename(file.filename)
        except DocumentFileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if Path(safe_name).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Formats acceptés : PDF, TXT et DOCX.")
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Le fichier dépasse la limite de 20 Mo.")
        if not content:
            raise HTTPException(status_code=400, detail="Le fichier est vide.")
        text, _page_count = await run_in_threadpool(extract_uploaded_text, safe_name, content)
    finally:
        await file.close()
    if len(text.strip()) < 50:
        raise HTTPException(status_code=422, detail="Le fichier ne contient pas assez de texte exploitable (50 caractères minimum).")
    result = await run_in_threadpool(classify_text_real, text)
    analysis = {key: result[key] for key in ("categorie", "confiance", "classification_disponible", "domaine")}
    file_id = await run_in_threadpool(
        document_call, get_document_store().save_upload, safe_name, content, analysis,
    )
    logger.info("Upload %s -> %s (%s caractères), catégorie %s", safe_name, file_id, len(text), result["categorie"])
    return ClassificationResult(
        **result, file_id=file_id, filename=safe_name,
        text_preview=text[:300] + ("..." if len(text) > 300 else ""),
    )


@app.post("/api/confirm", tags=["Documents"])
def confirm_classification(request: ConfirmRequest) -> dict[str, Any]:
    return document_call(get_document_store().confirm_upload, request.file_id, request.categorie)


@app.post("/api/query", response_model=QueryResponse, tags=["Recherche"])
def query_documents(request: QueryRequest) -> QueryResponse:
    """Recherche réelle : une panne du moteur ne simule pas une réponse documentaire."""
    category = normalize_category(request.category) if request.category else None
    if category and category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Catégorie invalide. Choix : {CATEGORIES}")

    unavailable_message = (
        "Le moteur documentaire est indisponible. Vérifiez qu'Ollama (llama3.2), "
        "la base ChromaDB et le modèle d'embedding sont disponibles, puis réessayez. "
        "Ce problème technique ne signifie pas que l'information est absente des documents."
    )
    if get_rag_pipeline is None:
        raise HTTPException(status_code=503, detail=unavailable_message)

    try:
        rag = get_rag_pipeline()
        result = rag.query(
            question=request.question,
            n_results=request.n_results,
            category=category,
            source_file=request.source_file,
            hybrid=request.hybrid,
            min_similarity=request.min_similarity,
            history=[turn.model_dump() for turn in request.history],
        )
        logger.info(
            "Query RAG: '%s' -> %s chunks (%s utilisés, mode %s, reformulée=%s), %sms",
            request.question[:40], result["nb_chunks_trouves"],
            result["nb_chunks_utilises"], result["mode_recherche"],
            (result.get("question_reformulee") or "-")[:60], result["temps_ms"],
        )
        return QueryResponse(**result)
    except Exception as exc:
        logger.error("Erreur RAG: %s", exc, exc_info=True)
        raise HTTPException(status_code=503, detail=unavailable_message) from exc


@app.get("/api/categories", tags=["Documents"])
def get_categories() -> dict[str, Any]:
    documents = document_call(get_document_store().list_documents)
    categories = {}
    for category in CATEGORIES:
        filenames = sorted(doc["filename"] for doc in documents if doc["categorie"] == category)
        categories[category] = {"nb_documents": len(filenames), "documents": filenames}
    return {"categories": categories, "total_documents": len(documents)}


@app.get("/health", include_in_schema=False)
def legacy_health() -> dict[str, str]:
    return {"status": "ok", "message": "DocuClassif AI - API fonctionnelle"}

@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"application": "DocuClassif AI", "version": "1.3.0", "documentation": "/docs"}
