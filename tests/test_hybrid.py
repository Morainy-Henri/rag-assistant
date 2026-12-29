"""Tests du module hybride : tokenisation, BM25, fusion RRF.

Exécution : python -m pytest tests/ -q (pytest requis : requirements-dev.txt)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.rag.hybrid import BM25Index, reciprocal_rank_fusion, tokenize


def test_tokenize_sans_accents_avec_nombres():
    assert tokenize("Moyenne ≥ 12/20 à l'examen") == ["moyenne", "12", "20", "examen"]
    # les accents sont retirés : règlement == reglement
    assert tokenize("Règlement") == tokenize("reglement") == ["reglement"]


def test_tokenize_ignore_mots_vides_et_lettres_seules():
    assert tokenize("le de la et un bourse") == ["bourse"]
    assert tokenize("à é 5") == ["5"]


def test_bm25_retrouve_le_terme_exact():
    documents = [
        tokenize("Le prêt intérieur est limité à deux semaines."),
        tokenize("Les frais d'inscription s'élèvent à 150 000 Ar."),
        tokenize("La bibliothèque ouvre du lundi au vendredi."),
    ]
    index = BM25Index(documents)
    results = index.search(tokenize("frais d'inscription 150 000 Ar"), limit=3)
    assert results and results[0][0] == 1  # le document du montant


def test_bm25_aucun_resultat_sans_terme_communa():
    index = BM25Index([tokenize("a"), tokenize("b")])
    assert index.search(tokenize("zzz"), limit=3) == []


def test_rrf_fusion_prefere_les_elements_presents_dans_les_deux_listes():
    items_a = [{"k": "a", "r": 1}, {"k": "b", "r": 2}, {"k": "c", "r": 3}]
    items_b = [{"k": "b", "r": 1}, {"k": "z", "r": 2}]
    fusion = reciprocal_rank_fusion([items_a, items_b], key=lambda item: item["k"])
    clefs = [item["k"] for item in fusion]
    # « b » cumule les deux listes : il doit passer devant « a » (1re de A seul)
    assert clefs[0] == "b"
    assert set(clefs) == {"a", "b", "c", "z"}


def test_rrf_liste_vide_ne_casse_rien():
    items = [{"k": "a"}]
    assert [item["k"] for item in reciprocal_rank_fusion([items, []], key=lambda item: item["k"])] == ["a"]
    assert reciprocal_rank_fusion([], key=lambda item: item) == []
