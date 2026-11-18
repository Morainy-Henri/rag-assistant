"""
app.py — Accueil de DocuClassif AI (partie B1, Jour 6).

Lancement :  streamlit run interface/app.py
L'API doit tourner (par défaut http://127.0.0.1:8000) pour afficher les chiffres réels.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -> interface/

import streamlit as st

import api_client
import nav
import theme
from config import APP_NAME, APP_TAGLINE, APP_VERSION, CATEGORIES

health, erreur = nav.setup("accueil", "Accueil", "◼")

# ---------------------------------------------------------------------------
# En-tête
# ---------------------------------------------------------------------------
theme.page_header(APP_NAME, APP_TAGLINE, eyebrow="Accueil")
if health is not None:
    etat = (
        theme.badge("100 % offline")
        + (theme.badge(f"API connectée · {health.get('nb_documents', 0)} document(s)")
           if health.get("index_disponible", True) else theme.badge("API connectée · index indisponible", warn=True))
    )
else:
    etat = theme.badge("API hors ligne", error=True)
theme.html(
    '<div style="display:flex;gap:.4rem;flex-wrap:wrap;margin:.2rem 0 .4rem 0">' + etat + "</div>"
)
st.caption(f"Version de l'interface : {APP_VERSION}")

# Accès directs visibles dès l'accueil, même si la sidebar est repliée ou si
# l'API est arrêtée. Les cartes ci-dessous restent purement descriptives.
manage, search, upload, questions = st.columns(4, gap="small")
with manage:
    if theme.button("Gérer les documents", key="home_documents", primary=True, full=True):
        nav.open_documents()
with search:
    if theme.button("Ouvrir la recherche sémantique", key="home_search", full=True):
        st.switch_page("pages/4_Recherche_semantique.py")
with upload:
    if theme.button("Uploader un document", full=True):
        nav.start_upload()
with questions:
    if theme.button("Poser une question", full=True):
        st.switch_page("pages/2_Questions.py")

# ---------------------------------------------------------------------------
# Fonctionnalités
# ---------------------------------------------------------------------------
theme.section("Ce que fait la plateforme", "5 modules")
theme.card_grid(
    [
        (
            "Gestion des documents",
            "Ajoutez, consultez et téléchargez vos documents. Modifiez leur catégorie ou leur "
            "contenu, puis supprimez-les avec tous leurs passages. Une fiche par contenu indexé.",
            "file",
            "blue",
        ),
        (
            "Classification automatique",
            "Un document PDF, DOCX ou TXT est classé dans l'une des 5 catégories "
            "institutionnelles, avec un score de confiance. La classification doit "
            "toujours être confirmée par un humain.",
            "upload",
            "indigo",
        ),
        (
            "Questions & réponses sourcées",
            "Interrogez la base documentaire en langage naturel. Filtrez par catégorie "
            "ou par fichier : chaque réponse cite les extraits utilisés.",
            "chat",
            "teal",
        ),
        (
            "Recherche sémantique",
            "Retrouvez directement les passages proches de votre besoin dans les "
            "documents indexés, sans attendre la rédaction d'une réponse par Ollama.",
            "search",
            "green",
        ),
        (
            "Tableau de bord",
            "Suivez la répartition des documents par catégorie, le nombre de chunks "
            "indexés et les formats présents dans la base réellement utilisée.",
            "chart",
            "orange",
        ),
    ],
    per_row=2,
)

# ---------------------------------------------------------------------------
# Catégories (volumes réels si l'API répond)
# ---------------------------------------------------------------------------
counts: dict[str, int] = {}
if health is not None:
    try:
        counts = {nom: info["nb_documents"] for nom, info in api_client.categories()["categories"].items()}
    except api_client.ApiError:
        counts = {}
total = health.get("nb_documents", 0) if health and health.get("index_disponible", True) else None
hint = f"{total} document(s) indexé(s)" if total is not None else ("Index indisponible" if health else "API indisponible")
theme.section("Les 5 catégories", hint)
chips = []
for cat in CATEGORIES:
    nombre = counts.get(cat["label"])
    suffixe = f"· {cat['desc']}" + (f" · {nombre} doc." if nombre is not None else "")
    chips.append((cat["label"], suffixe, "file"))
theme.chips(chips)

# ---------------------------------------------------------------------------
# Démarrage rapide
# ---------------------------------------------------------------------------
theme.section("Démarrage rapide", "3 étapes")
col1, col2, col3 = st.columns(3, gap="small")
with col1:
    theme.html(
        theme.card(
            "1 · Uploader",
            "Déposez un PDF, un DOCX ou un TXT. Le texte est extrait puis classé.",
            "upload",
            "indigo",
        )
    )
with col2:
    theme.html(
        theme.card(
            "2 · Valider",
            "Vérifiez la catégorie proposée et son score de confiance, puis confirmez.",
            "check",
            "teal",
        )
    )
with col3:
    theme.html(
        theme.card(
            "3 · Interroger",
            "Posez vos questions en français ; les réponses citent leurs sources.",
            "search",
            "orange",
        )
    )

if erreur:
    theme.error_box(erreur)
