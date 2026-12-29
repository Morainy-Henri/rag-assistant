"""Recherche du récupérateur de bout en bout, avec ChromaDB et l'embedder simulés.

Vérifie le seuil de similarité, la fusion hybride et la remontée des pages
sans installer ChromaDB ni sentence-transformers.

Exécution : python -m pytest tests/ -q
"""

import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import src.rag.retriever as retriever_module
from src.document_store import IndexedDocument
from src.rag.retriever import DocumentRetriever


ROWS = [
    {"id": "doc_chunk_0", "document": "Les frais d'inscription s'élèvent à 150 000 Ar par année universitaire.",
     "metadata": {"source": "guide.txt", "chunk_index": 0, "section": "2.1 Frais", "page": 2, "page_end": 2}},
    {"id": "doc_chunk_1", "document": "Le prêt de livres à la bibliothèque dure deux semaines.",
     "metadata": {"source": "guide.txt", "chunk_index": 1, "section": "3. Prêt"}},
    {"id": "doc_chunk_2", "document": "La bibliothèque ouvre du lundi au vendredi.",
     "metadata": {"source": "guide.txt", "chunk_index": 2, "section": "3. Prêt"}},
]

# État partagé : la question vue par l'embedder simulé, pour que la
# « collection » simule un modèle vectoriel qui rate un passage lexical.
QUESTION = {"texte": ""}
DISTANCES_PROCHE = [0.2, 0.7, 0.95]     # le 1er passage est proche
DISTANCES_RATEES = [0.7, 0.75, 0.95]    # le modèle vectoriel rate les deux premiers


class FakeCollection:
    metadata = {"hnsw:space": "cosine"}

    def query(self, query_embeddings, n_results, where, include):
        n = min(n_results, len(ROWS))
        distances = DISTANCES_RATEES if "150 000" in QUESTION["texte"] else DISTANCES_PROCHE
        return {
            "documents": [[row["document"] for row in ROWS[:n]]],
            "metadatas": [[row["metadata"] for row in ROWS[:n]]],
            "distances": [distances[:n]],
        }

    def get(self, include=None):
        return {"ids": [row["id"] for row in ROWS],
                "documents": [row["document"] for row in ROWS],
                "metadatas": [row["metadata"] for row in ROWS]}


class FakeEmbedder:
    def encode(self, text, **kwargs):
        # L'embedder réel renvoie un numpy array : .tolist() doit exister.
        QUESTION["texte"] = text
        return SimpleNamespace(tolist=lambda: [0.1])


def _document() -> IndexedDocument:
    info = {"document_id": "identifiant", "filename": "guide.txt", "display_name": "Guide",
            "categorie": "Guides d'information", "chunks_count": len(ROWS)}
    return IndexedDocument(info=info, sources=["guide.txt"], rows=ROWS,
                           entry={}, original=None)


def _install(monkeypatch) -> None:
    document = _document()

    @contextmanager
    def index_view():
        yield FakeCollection(), [document], {}

    store = SimpleNamespace(index_view=index_view)
    monkeypatch.setattr(retriever_module, "get_document_store", lambda: store)
    monkeypatch.setattr(DocumentRetriever, "get_embedder", lambda self: FakeEmbedder())
    return document


def _retriever() -> DocumentRetriever:
    return DocumentRetriever.__new__(DocumentRetriever)


def test_sans_seuil_tous_les_extraits_reviennent(monkeypatch):
    _install(monkeypatch)
    chunks = _retriever().search("frais d'inscription", n_results=3)
    assert len(chunks) == 3
    assert chunks[0]["similarite"] == 0.8          # distance 0.2
    assert chunks[0]["page"] == 2 and chunks[0]["page_end"] == 2
    assert chunks[1]["page"] is None               # métadonnée absente


def test_seuil_ecarte_les_extraits_hors_sujet(monkeypatch):
    _install(monkeypatch)
    chunks = _retriever().search("frais d'inscription", n_results=3, min_similarity=0.5)
    # seul le chunk proche (similarité 0.8) dépasse le seuil
    assert [chunk["chunk_index"] for chunk in chunks] == [0]


def test_hybride_secourt_le_terme_exact_sous_le_seuil_vectoriel(monkeypatch):
    _install(monkeypatch)
    chunks = _retriever().search(
        "frais d'inscription 150 000 Ar", n_results=3,
        hybrid=True, min_similarity=0.5,
    )
    # Le passage « frais d'inscription 150 000 Ar » est retrouvé par le
    # classement lexical malgré sa faible similarité vectorielle.
    premier = chunks[0]
    assert premier["chunk_index"] == 0
    assert "150 000 Ar" in premier["text"]
    assert premier["similarite"] is None           # venu du seul BM25
    assert premier["page"] == 2


def test_hybride_sans_terme_communde_redonne_le_classement_vectoriel(monkeypatch):
    _install(monkeypatch)
    chunks = _retriever().search("zzz inconnu", n_results=3, hybrid=True)
    assert chunks and chunks[0]["chunk_index"] == 0
