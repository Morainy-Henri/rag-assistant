"""Référentiel unique des cinq fonctions documentaires de l'administration universitaire.

Les anciens libellés restent des alias de lecture et de filtre : aucune
reconstruction de ChromaDB n'est nécessaire après un pull.
"""

from __future__ import annotations

import unicodedata

CATEGORY_DEFINITIONS = (
    {
        "label": "Textes réglementaires",
        "legacy": "Règlements",
        "summary": "Règles collectives, droits et sanctions",
        "description": (
            "Fixe les règles générales obligatoires de l'établissement : droits, devoirs, "
            "interdictions et sanctions. Exemples : règlement intérieur, règlement des examens, "
            "statuts. Une démarche pour obtenir un service n'est pas un texte réglementaire ; "
            "une convention individuelle à compléter est un formulaire."
        ),
    },
    {
        "label": "Guides d'information",
        "legacy": "Guides pratiques",
        "summary": "Explications, conseils et FAQ",
        "description": (
            "Explique un dispositif ou accompagne son utilisation : contexte, conditions, "
            "conseils, questions fréquentes. Exemples : guide des bourses, livret étudiant, FAQ. "
            "Quelques étapes citées ne changent pas sa fonction explicative. Si l'objet principal "
            "est une demande précise à exécuter, choisir Démarches administratives."
        ),
    },
    {
        "label": "Démarches administratives",
        "legacy": "Procédures",
        "summary": "Actions et pièces pour une demande précise",
        "description": (
            "Explique comment réaliser une opération administrative précise : actions à "
            "effectuer, pièces à joindre, destinataire et ordre de traitement. Exemples : "
            "inscription, demande de bourse, recours. La numérotation n'est pas obligatoire. "
            "Un simple calendrier de dates n'est pas une démarche."
        ),
    },
    {
        "label": "Organisation et calendriers",
        "legacy": "Organisation & plannings",
        "summary": "Structures, dates et comptes rendus",
        "description": (
            "Décrit qui fait quoi, quand ont lieu les activités ou ce qui s'est passé dans "
            "l'institution : organigramme, annuaire des services, calendrier universitaire, "
            "emploi du temps, compte rendu de conseil. Informe sur le fonctionnement ; "
            "ne constitue ni une démarche à exécuter ni un règlement général."
        ),
    },
    {
        "label": "Formulaires à remplir",
        "legacy": "Formulaires & documents ponctuels",
        "summary": "Champs, demandes types et conventions individuelles",
        "description": (
            "Document individuel à compléter, signer ou déposer, reconnaissable à ses champs "
            "d'identité, rubriques, cases ou emplacements de signature. Exemples : demande de "
            "bourse vierge, modèle d'attestation, convention de stage personnalisable. "
            "La notice expliquant son dépôt relève des Démarches administratives. "
            "Ce n'est pas une catégorie fourre-tout pour les documents ponctuels."
        ),
    },
)

CATEGORY_LABELS = [item["label"] for item in CATEGORY_DEFINITIONS]
CATEGORY_DESCRIPTIONS = {item["label"]: item["description"] for item in CATEGORY_DEFINITIONS}


def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.strip().casefold().replace("’", "'"))
    return "".join(char for char in normalized if not unicodedata.combining(char))


_ALIASES = {
    _fold(alias): item["label"]
    for item in CATEGORY_DEFINITIONS
    for alias in (item["label"], item["legacy"])
}


def normalize_category(value: object) -> str:
    """Traduit un alias connu ; une valeur inconnue reste rejetable par l'appelant."""
    if not isinstance(value, str):
        return "Inconnu"
    return _ALIASES.get(_fold(value), value.strip())


def category_storage_values(category: str) -> list[str]:
    """Valeurs à rechercher ensemble dans les index anciens, récents ou mixtes."""
    canonical = normalize_category(category)
    for item in CATEGORY_DEFINITIONS:
        if item["label"] == canonical:
            return [canonical, item["legacy"]]
    return [canonical]
