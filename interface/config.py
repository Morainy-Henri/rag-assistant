"""Constantes de l'interface ; catégories partagées avec l'API et l'ingestion."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
from src.categories import CATEGORY_DEFINITIONS, CATEGORY_DESCRIPTIONS, CATEGORY_LABELS

APP_NAME = "DocuClassif AI"
APP_TAGLINE = (
    "Classification et assistant documentaire pour l'administration universitaire"
)
APP_VERSION = "v1.2 · Validation documentaire"

# Adresse de l'API FastAPI, vue depuis le serveur Streamlit (jamais depuis le navigateur).
# Surchargeable avec la variable d'environnement DOCUCLASSIF_API_URL.
DEFAULT_API_URL = "http://127.0.0.1:8000"

CATEGORIES = [
    {"label": item["label"], "desc": item["summary"]}
    for item in CATEGORY_DEFINITIONS
]

# Seuils de confiance de la page Upload (score entre 0 et 1).
SEUIL_CONFIANCE_HAUTE = 0.80   # strictement au-dessus : catégorie proposée à confirmer
SEUIL_CONFIANCE_MOYENNE = 0.60  # entre 0.60 et 0.80 : alternatives avec probabilités

# Texte d'exemple pour le bouton « Charger un exemple » (extrait réel du corpus).
EXEMPLE_TEXTE = (
    "GUIDE DES BOURSES ET AIDES FINANCIÈRES\n\n"
    "Campagne d'attribution des bourses - Année académique 2026-2027\n\n"
    "1. À propos de ce guide\n\n"
    "Ce guide présente l'ensemble des dispositifs d'aide financière proposés par "
    "l'Université de la Vakinankaratra à ses étudiants. Il précise les critères "
    "d'éligibilité, les montants, le calendrier de la campagne 2026-2027, les pièces "
    "à fournir et les voies de recours.\n\n"
    "À retenir : la campagne de dépôt des demandes court du 15 octobre au 30 novembre 2026."
)
