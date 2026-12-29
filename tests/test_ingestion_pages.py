"""Tests du découpage avec numéros de page et de la conservation des frontières.

Exécution : python -m pytest tests/ -q
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.chunk import Chunk, split_into_chunks
from src.ingestion.clean import clean_text_with_stats

PAGE = "\x0c"


def test_sans_frontiere_aucune_page():
    texte = "Article 1er. - Champ.\n\nLe présent règlement s'applique à tous les étudiants inscrits à l'UVK.\n\nArticle 2. - Devoirs.\n\nChaque étudiant respecte les personnes et les biens du campus universitaire."
    chunks = split_into_chunks(texte)
    assert chunks and all(chunk.page is None and chunk.page_end is None for chunk in chunks)
    assert all(isinstance(chunk, Chunk) for chunk in chunks)


def test_frontieres_de_page_numerotent_les_extraits():
    page1 = ("TITRE I - DISPOSITIONS GÉNÉRALES\n\nArticle 1er. - Champ d'application.\n\n"
             "Le présent règlement s'applique à tous les étudiants inscrits à l'université "
             "dès la validation de leur inscription administrative et jusqu'à la radiation "
             "de leur dossier, quel que soit leur cycle de formation.")
    page2 = ("TITRE II - DROITS ET DEVOIRS\n\nArticle 2. - Devoirs généraux.\n\n"
             "Chaque étudiant respecte les personnes et les biens du campus universitaire "
             "et préserve le matériel mis à sa disposition pendant toute la durée de "
             "l'année académique en cours.")
    texte = f"{page1}\n{PAGE}\n\n{page2}"
    chunks = split_into_chunks(texte)
    assert len(chunks) == 2
    assert chunks[0].page == 1 and chunks[0].page_end == 1
    assert chunks[1].page == 2 and chunks[1].page_end == 2


def test_marqueur_jamais_dans_le_texte_des_extraits():
    texte = f"Premier paragraphe du document de démonstration.\n{PAGE}\n\nDeuxième paragraphe du document de démonstration, un peu plus long pour rester un vrai bloc."
    chunks = split_into_chunks(texte)
    assert all(PAGE not in chunk.text for chunk in chunks)
    # le contenu est intact
    contenu = " ".join(chunk.text for chunk in chunks)
    assert "Premier paragraphe" in contenu and "Deuxième paragraphe" in contenu


def test_tableau_recolle_a_travers_une_page():
    avant = "Période Dates Événement\nVacances 29 mars 2027 Printemps\nExamens 17 mai 2027 Semestre 2"
    apres = "Jurys 21 juin 2027 Délibérations\nRentrée 4 octobre 2027 Année suivante"
    texte = f"{avant}\n{PAGE}\n\n{apres}"
    chunks = split_into_chunks(texte)
    # Le tableau est reconstitué : un seul extrait qui couvre les deux pages
    tableau = [chunk for chunk in chunks if "Période" in chunk.text]
    assert tableau and "Jurys" in tableau[0].text
    assert tableau[0].page == 1 and tableau[0].page_end == 2


def test_titre_numerote_apres_un_tableau_n_est_pas_recolle():
    tableau = "Période Dates Événement\nVacances 29 mars 2027 Printemps"
    titre = "2.3 La bourse de mobilité"
    texte = f"{tableau}\n{PAGE}\n\n{titre}"
    chunks = split_into_chunks(texte)
    chunk_tableau = next(chunk for chunk in chunks if "Période" in chunk.text)
    # Le titre reste un bloc séparé : il n'est jamais collé comme une
    # ligne du tableau (recollement réservé aux fragments de lignes).
    assert "Printemps\n2.3 La bourse" not in chunk_tableau.text


def test_clean_conserve_les_frontieres_de_page():
    brut = f"Ligne de garde du document.\n{PAGE}\n\nArticle 1. - Le présent article ouvre le règlement intérieur de l'université et s'applique à tous."
    nettoye, stats = clean_text_with_stats(brut)
    assert PAGE in nettoye
    assert stats["frontieres_pages_conservees"] >= 1


def test_clean_sans_page_n_ajoute_rien():
    brut = "Premier paragraphe quelconque.\n\nDeuxième paragraphe quelconque du même document."
    nettoye, stats = clean_text_with_stats(brut)
    assert PAGE not in nettoye
    assert stats["frontieres_pages_conservees"] == 0


def test_clean_texte_identique_hors_marqueurs():
    """Les frontières ne changent pas le texte visible : le nettoyage reste
    identique à celui d'un texte sans sauts de page."""
    contenu = ("Article 1. - Champ d'application du règlement intérieur général de "
               "l'université.\n\nArticle 2. - Les étudiants respectent le silence en "
               "bibliothèque pendant les horaires d'ouverture.")
    sans_page, _ = clean_text_with_stats(contenu)
    avec_page, _ = clean_text_with_stats(contenu.replace("Article 2.", f"{PAGE}\n\nArticle 2."))
    def normalise(texte):
        return " ".join(texte.replace(PAGE, " ").split())
    assert normalise(sans_page) == normalise(avec_page)


def test_corpus_reel_non_regressé():
    """Le corpus versionné reste découpé à l'identique (texte hors pages)."""
    import json
    chunks_path = Path(__file__).resolve().parents[1] / "data" / "chunks" / "all_chunks.json"
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    par_source: dict[str, list[dict]] = {}
    for chunk in chunks:
        par_source.setdefault(chunk["source"], []).append(chunk)
    for source, rows in par_source.items():
        cleaned_path = Path(__file__).resolve().parents[1] / "data" / "processed" / source
        texte = cleaned_path.read_text(encoding="utf-8")
        regen = split_into_chunks(texte)
        assert len(regen) == len(rows), f"{source} : {len(regen)} chunks régénérés != {len(rows)} versionnés"
        for chunk, row in zip(regen, rows):
            assert " ".join(chunk.text.split()) == " ".join(row["text"].split()), \
                f"{source} chunk {row['chunk_index']} : texte régénéré différent"
            if "page" in row:
                assert chunk.page == row["page"], f"{source} chunk {row['chunk_index']} : page différente"
