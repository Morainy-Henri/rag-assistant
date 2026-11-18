"""
Upload, contrôle du domaine et validation humaine en quatre étapes.

Étapes : dépôt → extraction → proposition de catégorie → confirmation.
Routes API : POST /api/upload (extraction + classification), POST /api/confirm (indexation).

Si le domaine est reconnu et la catégorie exploitable, selon la confiance :
  - > 80 %          : catégorie proposée, boutons Confirmer / Changer ;
  - 60 % à 80 %     : alternatives avec probabilités, choix dans la liste ;
  - < 60 %          : sélection manuelle obligatoire (aucune catégorie préchoisie).
Hors domaine, incertitude ou évaluation indisponible : choix manuel obligatoire,
mais la confirmation reste autorisée et rend le document indexable.
"""

import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # -> interface/

import streamlit as st

import api_client
import nav
import theme
from config import CATEGORY_DESCRIPTIONS, CATEGORY_LABELS, EXEMPLE_TEXTE

health, _erreur_api = nav.setup("upload", "Upload & Classification", "◼")

ETAPES = ["Dépôt", "Extraction", "Proposition", "Confirmation"]
PLACEHOLDER = "— Choisissez une catégorie —"

# --- État de la page -------------------------------------------------------
st.session_state.setdefault("up_step", 0)
st.session_state.setdefault("up_result", None)     # réponse de /api/upload
st.session_state.setdefault("up_nom", "")
st.session_state.setdefault("up_done", None)       # réponse de /api/confirm
st.session_state.setdefault("up_changer", False)   # cas confiance haute : sélection ouverte
st.session_state.setdefault("up_target", None)
st.session_state.setdefault("up_nonce", 0)
st.session_state.setdefault("up_historique", [])   # classifications confirmées (session)


def reinitialiser(clear_target: bool = False) -> None:
    st.session_state["up_step"] = 0
    st.session_state["up_result"] = None
    st.session_state["up_done"] = None
    st.session_state["up_changer"] = False
    st.session_state["up_nonce"] += 1
    if clear_target:
        st.session_state["up_target"] = None


def charger_exemple() -> None:
    st.session_state["extrait"] = EXEMPLE_TEXTE


def pourcentage(valeur: float) -> int:
    return round(valeur * 100)


def jauge_confiance(valeur: float) -> str:
    pct = pourcentage(valeur)
    couleur = theme.GREEN if pct > 80 else (theme.AMBER if pct >= 60 else theme.RED)
    libelle = "Confiance catégorie élevée" if pct > 80 else ("Confiance catégorie moyenne" if pct >= 60 else "Confiance catégorie faible")
    return (
        f'<div style="display:flex;justify-content:space-between;font-size:.78rem;'
        f'color:{theme.MUTED};margin:.55rem 0 .25rem 0">'
        f'<span>{libelle}</span><b style="color:{theme.INK}">{pct} %</b></div>'
        f'<div style="height:6px;border-radius:99px;background:#efefef;overflow:hidden">'
        f'<div style="height:6px;width:{pct}%;background:{couleur};border-radius:99px"></div></div>'
    )


def barres_alternatives(items: list[dict]) -> str:
    lignes = []
    for item in items:
        couleur = theme.category_color(item["categorie"])
        pct = pourcentage(item["probabilite"])
        lignes.append(
            f'<div class="dc-alt-row"><span class="name">{escape(item["categorie"])}</span>'
            f'<span class="bar"><i style="width:{pct}%;background:{couleur}"></i></span>'
            f'<span class="pct">{pct} %</span></div>'
        )
    return "".join(lignes)


def show_domain_assessment(result: dict) -> None:
    domain = result.get("domaine") or {}
    status = domain.get("statut", "indisponible")
    percentage = domain.get("pourcentage_hors_domaine")
    if not isinstance(percentage, (int, float)) or not 0 <= percentage <= 100:
        status = "indisponible"
    if status == "hors_domaine":
        st.warning(
            f"Hors du périmètre Administration universitaire — estimation hors domaine : {percentage:g} %."
        )
    elif status == "a_verifier":
        st.warning(f"Domaine à vérifier — estimation hors domaine : {percentage:g} %.")
    elif status == "dans_domaine":
        st.caption(f"Adéquation estimée au domaine administratif universitaire : {100 - percentage:g} %.")
    else:
        st.warning("Évaluation du domaine indisponible : aucun pourcentage n'est annoncé.")
    reason = domain.get("justification")
    if reason:
        theme.html(f'<p class="dc-search-meta">{escape(str(reason))}</p>')
    if status != "indisponible":
        st.caption("Estimation du modèle local, non calibrée et distincte de la confiance dans la catégorie.")
    if status != "dans_domaine":
        st.info(
            "Cet avertissement ne bloque pas votre choix. Sélectionnez une catégorie puis validez : "
            "le document pourra être utilisé dans la recherche et les questions après indexation réussie."
        )


# ---------------------------------------------------------------------------
# En-tête + étapes
# ---------------------------------------------------------------------------
target = st.session_state["up_target"]
theme.page_header(
    "Remplacer un document" if target else "Upload & Classification",
    "Administration universitaire : vérifiez la catégorie et le domaine, puis validez votre choix.",
    eyebrow="Documents administratifs universitaires",
)
if target and st.session_state["up_step"] < 3:
    theme.html(f'<div class="dc-note">Nouvelle version de <b>{escape(target["display_name"])}</b>. '
               "L'ancienne version reste active jusqu'à la réussite du remplacement.</div>")
    if theme.button("Annuler et revenir à la gestion"):
        ident = target["document_id"]
        reinitialiser(clear_target=True)
        nav.open_documents(ident)
theme.stepper(ETAPES, st.session_state["up_step"])

if health is None:
    theme.error_box(_erreur_api or api_client.MESSAGE_API_DOWN)

# ---------------------------------------------------------------------------
# Étape 1 — Dépôt
# ---------------------------------------------------------------------------
if st.session_state["up_step"] == 0:
    col_main, col_side = st.columns([1.45, 1], gap="medium")
    with col_main:
        uploaded = st.file_uploader("Fichier à analyser", type=["pdf", "docx", "txt"], key=f"upload_file_{st.session_state['up_nonce']}")
        st.caption("Formats acceptés : PDF, DOCX, TXT — 20 Mo maximum.")
        extrait = st.text_area(
            "Extrait de texte (optionnel)",
            placeholder="Collez ici un texte si vous voulez tester la classification sans fichier…",
            height=110,
            key="extrait",
        )
        c1, c2 = st.columns([1.1, 1], gap="small")
        with c1:
            analyser = theme.button("Analyser le document", primary=True, full=True)
        with c2:
            theme.button("Charger un exemple", full=True, on_click=charger_exemple)

    with col_side:
        theme.html(
            '<div class="dc-card"><h5>Comment ça marche</h5>'
            "<p>1. Vous déposez un fichier ou collez un texte.<br>"
            "2. Le texte est extrait, puis le modèle propose une catégorie.<br>"
            "3. Vous confirmez, ou vous choisissez une autre catégorie.<br>"
            "Le document n'est indexé qu'après votre validation.</p></div>"
        )
        st.caption("« Charger un exemple » insère un extrait réel du guide des bourses.")

    if analyser:
        if uploaded is not None:
            nom, contenu = uploaded.name, uploaded.getvalue()
        elif extrait.strip():
            nom, contenu = "extrait_saisi.txt", extrait.encode("utf-8")
        else:
            nom, contenu = "", None
            st.warning("Déposez un fichier ou collez un extrait de texte avant d'analyser.")
        if contenu is not None:
            try:
                with st.spinner("Extraction et classification en cours (le modèle local peut prendre un moment)…"):
                    resultat = api_client.upload(nom, contenu)
            except api_client.ApiError as exc:
                st.error(exc.message)
            else:
                st.session_state["up_result"] = resultat
                st.session_state["up_nom"] = nom
                st.session_state["up_changer"] = False
                st.session_state["up_step"] = 1
                st.rerun()

# ---------------------------------------------------------------------------
# Étape 2 — Extraction
# ---------------------------------------------------------------------------
elif st.session_state["up_step"] == 1:
    res = st.session_state["up_result"]
    theme.html(
        '<div class="dc-card">'
        f'<div style="font-size:.8rem;color:{theme.MUTED};margin-bottom:.4rem">'
        f'{theme.icon("file", 14, theme.MUTED)} Fichier : <b style="color:{theme.INK}">{escape(res["filename"])}</b></div>'
        f'<h5>Texte extrait (aperçu)</h5>'
        f'<div style="white-space:pre-wrap;font-size:.8rem;color:{theme.MUTED};'
        f'background:{theme.BG_SOFT};border:1px solid {theme.BORDER};border-radius:10px;'
        f'padding:.7rem .85rem;max-height:260px;overflow:auto">{escape(res.get("text_preview", ""))}</div>'
        "</div>"
    )
    show_domain_assessment(res)
    c1, c2, _ = st.columns([1.2, 1, 2], gap="small")
    with c1:
        if theme.button("Continuer vers la proposition", primary=True, full=True):
            st.session_state["up_step"] = 2
            st.rerun()
    with c2:
        if theme.button("Recommencer", full=True):
            reinitialiser()
            st.rerun()

# ---------------------------------------------------------------------------
# Étape 3 — Proposition (3 cas selon la confiance)
# ---------------------------------------------------------------------------
elif st.session_state["up_step"] == 2:
    res = st.session_state["up_result"]
    proposee = res["categorie"]
    confiance = float(res["confiance"])
    classification_available = bool(res.get("classification_disponible", True))
    domain_status = (res.get("domaine") or {}).get("statut", "indisponible")
    manual_required = (
        not classification_available or proposee not in CATEGORY_LABELS
        or domain_status != "dans_domaine" or confiance < 0.60
    )
    cas = "faible" if manual_required else api_client.confidence_band(confiance)
    alternatives = api_client.normalize_alternatives(res.get("alternatives"))
    file_id = res["file_id"]
    nom = st.session_state["up_nom"]

    show_domain_assessment(res)
    with st.expander("Distinguer les cinq catégories"):
        for label in CATEGORY_LABELS:
            st.markdown(f"**{label}**")
            st.caption(CATEGORY_DESCRIPTIONS[label])

    couleur = theme.category_color(proposee)
    score_html = jauge_confiance(confiance) if classification_available else "<p>Score de catégorie non évalué.</p>"
    proposed_label = proposee if proposee in CATEGORY_LABELS else "Catégorie à choisir"
    justification = res.get("justification", "")
    res_col, opt_col = st.columns([1.15, 1], gap="medium")
    with res_col:
        theme.html(
            f'<div class="dc-card" style="border-top:3px solid {couleur}">'
            f'<div style="display:flex;align-items:center;gap:.45rem;font-size:.76rem;color:{theme.MUTED}">'
            f'{theme.icon("file", 14, theme.MUTED)} {escape(nom)}</div>'
            f'<div style="font-size:1.35rem;font-weight:640;letter-spacing:-.02em;margin:.45rem 0 .1rem 0;color:{couleur}">'
            f"{escape(proposed_label)}</div>"
            f'<p style="margin:0;font-size:.82rem;color:{theme.MUTED}">Catégorie proposée par le modèle</p>'
            f"{score_html}"
            f'<p style="margin:.7rem 0 0 0;font-size:.78rem;color:{theme.MUTED}">{escape(justification)}</p>'
            "</div>"
        )

    with opt_col:
        if manual_required:
            st.write("**Choix manuel requis**")
            st.write(
                "Aucune catégorie n'est présélectionnée. Choisissez la fonction du document ; "
                "votre validation permettra son indexation malgré l'avertissement éventuel."
            )
        elif cas == "haute":
            theme.html(
                '<div class="dc-card"><h5>Confiance élevée</h5>'
                '<p style="margin-bottom:0">La catégorie proposée est très probable. '
                "Confirmez-la, ou changez-la si elle ne convient pas.</p></div>"
            )
        elif cas == "moyenne":
            liste = [{"categorie": proposee, "probabilite": confiance}] + [
                a for a in alternatives if a["categorie"] != proposee
            ]
            liste.sort(key=lambda a: a["probabilite"], reverse=True)
            theme.html(
                '<div class="dc-card"><h5>Plusieurs catégories possibles</h5>'
                '<p style="margin-bottom:.5rem">Choisissez la catégorie la plus juste.</p>'
                f"{barres_alternatives(liste)}</div>"
            )

    st.write("")

    # --- Actions selon le cas ---------------------------------------------
    if cas == "haute":
        if not st.session_state["up_changer"]:
            c1, c2, c3 = st.columns([1.3, 1.3, 1], gap="small")
            with c1:
                confirmer = theme.button("Confirmer la catégorie", primary=True, full=True)
            with c2:
                if theme.button("Changer de catégorie", full=True):
                    st.session_state["up_changer"] = True
                    st.rerun()
            with c3:
                rejeter = theme.button("Rejeter", full=True)
            choix = proposee if confirmer else None
        else:
            c1, c2, c3 = st.columns([1.6, 1.3, 1], gap="small")
            with c1:
                choix_liste = st.selectbox(
                    "Catégorie",
                    CATEGORY_LABELS,
                    index=CATEGORY_LABELS.index(proposee),
                )
            with c2:
                confirmer = theme.button("Confirmer ma sélection", primary=True, full=True)
            with c3:
                rejeter = theme.button("Rejeter", full=True)
            choix = choix_liste if confirmer else None

    elif cas == "moyenne":
        c1, c2, c3 = st.columns([1.6, 1.3, 1], gap="small")
        with c1:
            choix_liste = st.selectbox(
                "Catégorie",
                CATEGORY_LABELS,
                index=CATEGORY_LABELS.index(proposee),
            )
        with c2:
            confirmer = theme.button("Valider ce choix", primary=True, full=True)
        with c3:
            rejeter = theme.button("Rejeter", full=True)
        choix = choix_liste if confirmer else None

    else:  # score faible, domaine à vérifier ou modèle indisponible
        c1, c2, c3 = st.columns([1.6, 1.3, 1], gap="small")
        with c1:
            choix_liste = st.selectbox(
                "Catégorie (obligatoire)",
                [PLACEHOLDER] + CATEGORY_LABELS,
                index=0,
            )
        choisie = choix_liste != PLACEHOLDER
        with c2:
            confirmer = theme.button(
                "Valider et utiliser ce document", primary=True, full=True, disabled=not choisie,
                help=None if choisie else "Choisissez une catégorie pour activer la confirmation.",
            )
        with c3:
            rejeter = theme.button("Rejeter", full=True)
        choix = choix_liste if (confirmer and choisie) else None

    if rejeter:
        reinitialiser()
        st.rerun()

    if choix:
        try:
            with st.spinner("Indexation du document…"):
                reponse = (
                    api_client.replace_document(target["document_id"], file_id, choix, target["revision"])
                    if target else api_client.confirm(file_id, choix)
                )
        except api_client.ApiError as exc:
            st.error(exc.message)
        else:
            st.session_state["up_done"] = reponse
            st.session_state["up_step"] = 3
            indexe = bool(reponse.get("indexe", False))
            if indexe:
                nav.documents_changed()
            document_id = reponse.get("document_id") or file_id
            st.session_state["up_historique"] = [row for row in st.session_state["up_historique"] if row.get("_document_id") != document_id]
            st.session_state["up_historique"].insert(0, {
                "_document_id": document_id,
                "Fichier": reponse.get("display_name", nom),
                "Catégorie": choix,
                "Confiance catégorie": f"{pourcentage(confiance)} %" if classification_available else "Non évaluée",
                "Statut": "Indexé" if indexe else "Confirmé, non indexé",
            })
            st.rerun()

# ---------------------------------------------------------------------------
# Étape 4 — Confirmation
# ---------------------------------------------------------------------------
elif st.session_state["up_step"] == 3:
    done = st.session_state["up_done"]
    indexe = bool(done.get("indexe", False))
    nb_chunks = done.get("nb_chunks", done.get("chunks_count", 0))
    theme.html(
        f'<div style="display:flex;gap:.4rem;align-items:center;margin-bottom:.5rem">'
        f'{theme.badge("Classification confirmée")}'
        f'<span style="font-size:.8rem;color:{theme.MUTED}">{escape(done.get("message", ""))}</span></div>'
    )
    theme.html(
        '<div class="dc-card">'
        f'<div style="font-size:.76rem;color:{theme.MUTED}">{"Document indexé" if indexe else "Document confirmé"}</div>'
        f'<div style="font-weight:600;margin:.2rem 0 .6rem 0">{escape(done.get("display_name") or st.session_state["up_nom"])}</div>'
        f'<div class="dc-kv"><span>Catégorie <b>{escape(done.get("categorie", ""))}</b></span>'
        f"<span>Chunks indexés <b>{nb_chunks}</b></span></div></div>"
    )
    if indexe:
        st.success("Votre choix est pris en compte : le document est utilisable dans la recherche et les questions.")
    else:
        theme.html(
            '<div class="dc-note">Le document est confirmé mais pas indexé : vérifiez que ChromaDB '
            "et le modèle d'embedding sont disponibles (voir logs/app.log).</div>"
        )
        if theme.button("Réessayer l'indexation", primary=True):
            try:
                with st.spinner("Nouvelle tentative d'indexation…"):
                    response = (
                        api_client.replace_document(target["document_id"], done["file_id"], done["categorie"], target["revision"])
                        if target else api_client.confirm(done["file_id"], done["categorie"])
                    )
            except api_client.ApiError as exc:
                st.error(exc.message)
            else:
                st.session_state["up_done"] = response
                if response.get("indexe"):
                    nav.documents_changed()
                if st.session_state["up_historique"]:
                    st.session_state["up_historique"][0]["Statut"] = (
                        "Indexé" if response.get("indexe") else "Confirmé, non indexé"
                    )
                st.rerun()
    st.write("")
    c1, c2, c3 = st.columns([1.2, 1, 1.4], gap="small")
    with c1:
        if theme.button("Gérer ce document", primary=True, full=True, disabled=not indexe):
            ident = done.get("document_id")
            st.session_state["up_target"] = None
            nav.open_documents(ident)
    with c2:
        if theme.button("Poser une question", full=True):
            st.switch_page("pages/2_Questions.py")
    with c3:
        if theme.button("Analyser un autre document", full=True):
            reinitialiser(clear_target=True)
            st.rerun()

# ---------------------------------------------------------------------------
# Historique de la session
# ---------------------------------------------------------------------------
theme.section("Classifications confirmées", "cette session")
if st.session_state["up_historique"]:
    theme.dataframe([{key: value for key, value in row.items() if not key.startswith("_")}
                     for row in st.session_state["up_historique"]], hide_index=True)
else:
    theme.html(
        '<div class="dc-empty">Aucune classification confirmée pour le moment.</div>'
    )
