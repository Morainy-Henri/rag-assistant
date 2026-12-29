"""Fusion hybride du récupérateur, sans ChromaDB ni modèle d'embedding.

Exécution : python -m pytest tests/ -q
"""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.rag.retriever import DocumentRetriever


def _retriever() -> DocumentRetriever:
    # Sans __init__ : aucun client ChromaDB ni modèle d'embedding chargé.
    return DocumentRetriever.__new__(DocumentRetriever)


def _doc(filename, rows):
    return SimpleNamespace(
        filename=filename, id="identifiant_" + filename,
        info={"display_name": filename, "categorie": "Textes réglementaires"},
        rows=[{"id": f"{filename}_{i}", "document": text, "metadata": {"chunk_index": i, "section": "", **extra}}
              for i, (text, extra) in enumerate(rows)],
    )


def test_la_fusion_fait_monter_le_terme_exact():
    retriever = _retriever()
    doc = _doc("reglement.txt", [
        ("Le prêt est limité à deux semaines par mois civil.", {}),
        ("Les frais d'inscription s'élèvent à 150 000 Ar par année.", {}),
    ])
    # La similarité vectorielle place le prêt d'abord ; BM25 doit faire
    # remonter « frais d'inscription 150 000 Ar » présent dans le second.
    vector_chunks = [
        {"text": doc.rows[0]["document"], "source": "reglement.txt", "document_id": doc.id,
         "display_name": "reglement.txt", "categorie": "Textes réglementaires",
         "distance": 0.2, "similarite": 0.8, "chunk_index": 0, "section": ""},
        {"text": doc.rows[1]["document"], "source": "reglement.txt", "document_id": doc.id,
         "display_name": "reglement.txt", "categorie": "Textes réglementaires",
         "distance": 0.9, "similarite": 0.1, "chunk_index": 1, "section": ""},
    ]
    fused = retriever._fuse_with_bm25(vector_chunks, [doc], "frais d'inscription 150 000 Ar", n_results=2)
    assert fused[0]["chunk_index"] == 1
    assert [chunk["chunk_index"] for chunk in fused] == [1, 0]


def test_chunk_depuis_ligne_lexicale_sans_similarite():
    retriever = _retriever()
    doc = _doc("guide.txt", [("Un passage retrouvé par les mots-clés exacts.", {"page": 3, "page_end": 4})])
    chunk = retriever._chunk_from_row(doc, doc.rows[0])
    assert chunk["page"] == 3 and chunk["page_end"] == 4
    assert chunk["similarite"] is None and chunk["distance"] is None
    assert chunk["source"] == "guide.txt" and chunk["chunk_index"] == 0
