#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Génère le schéma d'architecture complet du projet (PNG + SVG).

Usage :  python docs/generer_architecture.py
Sortie : docs/architecture_pipeline.png  (capture pour le rapport)
         docs/architecture_pipeline.svg  (version vectorielle)

Uniquement matplotlib (requirements-dev.txt).
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

SORTIE = Path(__file__).resolve().parent

# Palette douce, lisible en impression
ENCRE = "#111827"
GRIS = "#6b7280"
BANDE_1 = "#eef2ff"   # interface
BANDE_2 = "#e6f4f1"   # API
BANDE_3 = "#fdf6e3"   # pipeline
BANDE_4 = "#f3f4f6"   # ingestion
CONTENEUR = "#374151"
CHIP_IFACE = "#c7d2fe"
CHIP_API = "#a7dbd3"
CHIP_PIPE = "#f5d99a"
CHIP_ING = "#e5e7eb"
SERVICES = "#dbeafe"
FLECHE = "#374151"


def boite(ax, x, y, w, h, facecolor, edge=CONTENEUR, lw=1.4, radius=0.12):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.02,rounding_size={radius}",
        facecolor=facecolor, edgecolor=edge, linewidth=lw, zorder=2)
    ax.add_patch(patch)
    return patch


def puce(ax, x, y, w, h, texte, facecolor, taille=9.5, gras=False):
    boite(ax, x, y, w, h, facecolor, lw=1.0)
    ax.text(x + w / 2, y + h / 2, texte, ha="center", va="center",
            fontsize=taille, color=ENCRE,
            fontweight="bold" if gras else "normal", zorder=3)


def fleche(ax, x1, y1, x2, y2, label=None, pointille=False, couleur=FLECHE,
           decalage=(0.12, 0)):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(arrowstyle="-|>", color=couleur, lw=1.6,
                        linestyle="--" if pointille else "-", shrinkA=2, shrinkB=2),
        zorder=4)
    if label:
        ax.text((x1 + x2) / 2 + decalage[0], (y1 + y2) / 2 + decalage[1], label,
                fontsize=8, color=GRIS, ha="left", va="center", zorder=4)


def figure():
    fig, ax = plt.subplots(figsize=(16.5, 10.2), dpi=150)
    ax.set_xlim(0, 16.5)
    ax.set_ylim(0, 10.4)
    ax.axis("off")

    # ---- Titre ------------------------------------------------------------
    ax.text(8.25, 10.05, "DocuClassif AI — Architecture complète du pipeline RAG",
            ha="center", fontsize=19, fontweight="bold", color=ENCRE)
    ax.text(8.25, 9.72, "Exécution 100 % locale (Ollama · ChromaDB · Sentence-Transformers) — "
                        "aucune donnée n'est envoyée à l'extérieur",
            ha="center", fontsize=10.5, color=GRIS)

    # ---- Bande 1 : interface ----------------------------------------------
    boite(ax, 0.5, 8.15, 11.1, 1.25, BANDE_1)
    ax.text(0.78, 9.08, "Interface Streamlit (B1)", fontsize=12.5,
            fontweight="bold", color=ENCRE)
    puces_iface = ["1 · Upload", "2 · Questions", "3 · Tableau de bord",
                   "4 · Recherche sémantique", "5 · Documents (CRUD)"]
    x = 0.78
    for libelle in puces_iface:
        puce(ax, x, 8.35, 2.02, 0.5, libelle, CHIP_IFACE, taille=8.8)
        x += 2.13

    fleche(ax, 6.05, 8.15, 6.05, 7.78, "HTTP (localhost :8000)", decalage=(0.15, 0.02))

    # ---- Bande 2 : API ------------------------------------------------------
    boite(ax, 0.5, 6.55, 11.1, 1.2, BANDE_2)
    ax.text(0.78, 7.47, "API FastAPI (A2)", fontsize=12.5, fontweight="bold", color=ENCRE)
    puces_api = [
        ("/api/upload → /api/confirm", "classification + indexation"),
        ("/api/query", "pipeline RAG complet"),
        ("/api/search", "exploration sémantique"),
        ("/api/documents", "CRUD persistant"),
        ("/api/health", "état Ollama / index"),
    ]
    x = 0.78
    for principal, desc in puces_api:
        boite(ax, x, 6.72, 2.02, 0.62, CHIP_API, lw=1.0)
        ax.text(x + 1.01, 7.14, principal, ha="center", fontsize=7.8,
                fontweight="bold", color=ENCRE, zorder=3)
        ax.text(x + 1.01, 6.90, desc, ha="center", fontsize=7.6, color=GRIS, zorder=3)
        x += 2.13

    fleche(ax, 6.05, 6.55, 6.05, 6.28)

    # ---- Bande 3 : pipeline RAG ----------------------------------------------
    boite(ax, 0.5, 4.75, 11.1, 1.5, BANDE_3)
    ax.text(0.78, 5.93, "Pipeline RAG (A1) — par question", fontsize=12.5,
            fontweight="bold", color=ENCRE)
    etapes = [
        ("①  Réécriture de la question", "suivi de conversation →\nquestion autonome"),
        ("②  Recherche hybride", "BM25 lexical + vecteurs\nfusion RRF"),
        ("③  Seuil de similarité", "cosinus ≥ 0.30\nfichier · section · page"),
        ("④  Génération sourcée", "llama3.2 local\n[Source : fichier, p. X]"),
    ]
    x = 0.78
    centres = []
    for titre, desc in etapes:
        boite(ax, x, 4.95, 2.5, 0.88, CHIP_PIPE, lw=1.0)
        ax.text(x + 1.25, 5.62, titre, ha="center", fontsize=8.4,
                fontweight="bold", color=ENCRE, zorder=3)
        ax.text(x + 1.25, 5.27, desc, ha="center", fontsize=7.3, color=GRIS, zorder=3)
        centres.append(x + 2.5)
        x += 2.7
    for i in range(3):
        fleche(ax, centres[i], 5.39, centres[i] + 0.24, 5.39)

    # ---- Bande 4 : chaîne d'ingestion ---------------------------------------
    boite(ax, 0.5, 2.55, 11.1, 1.35, BANDE_4)
    ax.text(0.78, 3.60, "Chaîne d'ingestion (corpus → index)", fontsize=12.5,
            fontweight="bold", color=ENCRE)
    chaine = [
        ("PDF bruts", "data/raw/"),
        ("extract.py", "une marque par page"),
        ("clean.py", "bruit retiré,\nfrontières gardées"),
        ("chunk.py", "extraits paginés\n(page / page_end)"),
        ("ingest.py", "embeddings\n+ ChromaDB"),
    ]
    x = 0.78
    centres = []
    for titre, desc in chaine:
        boite(ax, x, 2.72, 1.92, 0.78, CHIP_ING, lw=1.0)
        ax.text(x + 0.96, 3.30, titre, ha="center", fontsize=8.8,
                fontweight="bold", color=ENCRE, zorder=3)
        ax.text(x + 0.96, 2.98, desc, ha="center", fontsize=7.2, color=GRIS, zorder=3)
        centres.append(x + 1.92)
        x += 2.14
    for i in range(4):
        fleche(ax, centres[i], 3.11, centres[i] + 0.22, 3.11)

    # ---- Colonne droite : services locaux ------------------------------------
    services = [
        ("Ollama (local)", "llama3.2 · génération + classification\ntempérature 0.1 · délai max 120 s"),
        ("ChromaDB (cosine)", "200 chunks / 16 documents\ncopies dédoublonnées · registre JSON"),
        ("Sentence-Transformers", "paraphrase-multilingual\nMiniLM-L12-v2 · vecteurs normalisés"),
        ("Données versionnées", "corpus · chunks JSON · registre\nCRUD persistant compensé"),
    ]
    y = 8.15
    for titre, desc in services:
        boite(ax, 12.0, y, 4.0, 1.25, SERVICES, lw=1.2)
        ax.text(14.0, y + 0.93, titre, ha="center", fontsize=10.5,
                fontweight="bold", color=ENCRE, zorder=3)
        ax.text(14.0, y + 0.42, desc, ha="center", fontsize=7.8, color=GRIS, zorder=3)
        y -= 1.85

    # ---- Liaisons services ↔ pipeline ---------------------------------------
    fleche(ax, 12.0, 8.75, 11.62, 5.62, pointille=True, couleur="#9ca3af")       # Ollama → pipeline
    fleche(ax, 12.0, 6.9, 11.62, 5.39, pointille=True, couleur="#9ca3af")        # ChromaDB → pipeline
    fleche(ax, 12.0, 5.05, 11.62, 5.05, pointille=True, couleur="#9ca3af")       # Embeddings → recherche
    fleche(ax, 12.0, 3.2, 11.62, 3.11, pointille=True, couleur="#9ca3af")        # Données ↔ ingestion

    # ---- Pied ----------------------------------------------------------------
    ax.text(0.5, 0.28,
            "Université de la Vakinankaratra (UVK) — assistant documentaire local · "
            "interface Streamlit · API FastAPI · pytest (39 tests)",
            fontsize=8.5, color=GRIS)
    return fig


def main():
    fig = figure()
    png = SORTIE / "architecture_pipeline.png"
    svg = SORTIE / "architecture_pipeline.svg"
    fig.savefig(png, dpi=150, bbox_inches="tight", facecolor="white")
    fig.savefig(svg, bbox_inches="tight", facecolor="white")
    print(f"Écrit : {png}\nÉcrit : {svg}")


if __name__ == "__main__":
    main()
