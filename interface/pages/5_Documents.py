"""Gestion des documents : catalogue indexé, consultation, modification et suppression."""

import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

import api_client
import nav
import theme
from config import CATEGORY_LABELS

nav.setup("documents", "Gestion des documents", ":material/folder_open:")

heading, add, refresh = st.columns([2.5, 1.2, 1], gap="small")
with heading:
    theme.page_header(
        "Gestion des documents",
        "Consultez, modifiez et supprimez les documents réellement utilisés par l'assistant.",
        eyebrow="Administration universitaire",
    )
with add:
    if theme.button("Ajouter un document", primary=True, full=True):
        nav.start_upload()
with refresh:
    if theme.button("Actualiser", full=True):
        nav.documents_changed()
        st.session_state.pop("documents_open", None)
        st.rerun()

notice = st.session_state.pop("documents_notice", None)
if notice:
    st.success(notice)

try:
    documents = api_client.documents()
except api_client.ApiError as exc:
    st.error(exc.message)
    st.caption("Aucune liste de secours : rétablissez l'API et ChromaDB, puis cliquez sur Actualiser.")
    st.stop()

if any("document_id" not in doc for doc in documents):
    st.error("L'API utilise une ancienne version. Récupérez les changements et redémarrez le backend et Streamlit.")
    st.stop()

if not documents:
    st.info("Aucun document indexé pour le moment. Ajoutez un document, choisissez sa catégorie et validez son indexation.")
    st.caption("Les uploads non confirmés et les indexations en échec ne figurent pas dans ce catalogue.")
    st.session_state.pop("documents_open", None)
    st.stop()

theme.stat_cards([
    {"label": "Documents indexés", "value": len(documents), "delta": "une fiche par contenu", "tone": "indigo"},
    {"label": "Passages utilisables", "value": sum(doc["chunks_count"] for doc in documents), "tone": "teal"},
    {"label": "Catégories présentes", "value": len({doc["categorie"] for doc in documents}), "tone": "blue"},
])

search, category_filter = st.columns([2, 1], gap="small")
with search:
    query = st.text_input("Rechercher un document", placeholder="Nom ou catégorie…", max_chars=160)
with category_filter:
    category = st.selectbox("Filtrer par catégorie", ["Toutes les catégories"] + CATEGORY_LABELS)
filtered = [doc for doc in documents
            if (category == "Toutes les catégories" or doc["categorie"] == category)
            and (not query.strip() or query.strip().casefold() in (doc["display_name"] + " " + doc["categorie"]).casefold())]

st.caption(
    "Seuls les documents présents dans ChromaDB sont affichés. Les passages et les copies de contenu identique "
    "sont regroupés ; deux fichiers de même nom mais de contenus différents restent distincts."
)
if not filtered:
    st.info("Aucun document ne correspond à ces filtres.")
    st.stop()

theme.dataframe([
    {"Document": doc["display_name"], "Catégorie": doc["categorie"], "Format": doc["type_original"],
     "Passages": doc["chunks_count"], "Ajouté le": doc["date_ajout"],
     "Original": "Disponible" if doc["original_available"] else "Texte indexé seulement"}
    for doc in filtered
], hide_index=True, height=min(320, 40 + 35 * len(filtered)))

by_id = {doc["document_id"]: doc for doc in filtered}
options = list(by_id)
# La sélection durable est un identifiant, pas l'indice du widget : un renommage
# peut modifier l'ordre alphabétique et Streamlit peut recréer la liste d'options.
requested = st.session_state.pop("documents_focus", st.session_state.get("documents_current"))
selected = requested if requested in by_id else options[0]
st.session_state["documents_selection"] = selected


def remember_selection() -> None:
    st.session_state["documents_current"] = st.session_state["documents_selection"]

name_counts: dict[str, int] = {}
for doc in filtered:
    name_counts[doc["display_name"]] = name_counts.get(doc["display_name"], 0) + 1


def selection_label(ident: str) -> str:
    doc = by_id[ident]
    suffix = f" — contenu distinct {ident[:6]}" if name_counts[doc["display_name"]] > 1 else ""
    return doc["display_name"] + suffix


ident = st.selectbox("Document à gérer", options, format_func=selection_label,
                     key="documents_selection", on_change=remember_selection)
st.session_state["documents_current"] = ident
offset_key = f"documents_offset_{ident}"
offset = st.session_state.get(offset_key, 0)
try:
    detail = api_client.document(ident, offset=offset)
except api_client.ApiError as exc:
    st.error(exc.message)
    st.caption("Le document a peut-être été supprimé depuis une autre fenêtre. Actualisez la liste.")
    st.stop()

if offset >= detail["chunks_count"]:
    st.session_state[offset_key] = 0
    st.rerun()

opened = st.session_state.get("documents_open")
if not opened or opened["id"] != ident:
    st.session_state["documents_open"] = {"id": ident, "revision": detail["revision"]}
elif opened["revision"] != detail["revision"]:
    st.warning("Ce document a été modifié depuis son ouverture. Rechargez sa fiche avant toute autre action.")
    if theme.button("Recharger la fiche", primary=True):
        st.session_state.pop("documents_open", None)
        st.session_state.pop("document_download", None)
        st.session_state["documents_focus"] = ident
        st.rerun()
    st.stop()

theme.divider()
theme.html(f'<h3 class="dc-document-title">{escape(detail["display_name"])}</h3>')
st.caption(f"{detail['categorie']} · {detail['type_original']} · {detail['chunks_count']} passage(s) · ajouté le {detail['date_ajout']}")
if detail["copies_count"] > 1:
    st.info(f"{detail['copies_count']} sources indexées de contenu identique sont regroupées dans cette fiche. Les actions concernent toutes leurs copies.")

action = st.radio("Action sur le document", ["Consulter", "Modifier", "Supprimer"], horizontal=True,
                  key=f"document_action_{ident}")

if action == "Consulter":
    st.subheader("Contenu indexé")
    st.caption("Ces passages sont ceux utilisés par la recherche et les questions. Ils peuvent se recouper aux limites du découpage.")
    for passage in detail["passages"]:
        number = passage["chunk_index"] + 1
        section = passage["section"] or "Sans section"
        section = section[:120] + "…" if len(section) > 120 else section
        with st.expander(f"Passage {number} — {section}", expanded=True):
            theme.html(f'<div class="dc-search-excerpt">{escape(passage["texte"]).replace(chr(10), "<br>")}</div>')
    st.caption(f"Passages {min(offset + 1, detail['chunks_count'])} à {min(offset + 5, detail['chunks_count'])} sur {detail['chunks_count']}")
    previous, following, _ = st.columns([1, 1, 2], gap="small")
    with previous:
        if theme.button("Passages précédents", disabled=offset == 0, full=True):
            st.session_state[offset_key] = max(0, offset - 5)
            st.rerun()
    with following:
        if theme.button("Passages suivants", disabled=offset + 5 >= detail["chunks_count"], full=True):
            st.session_state[offset_key] = offset + 5
            st.rerun()

    st.subheader("Téléchargements")
    if not detail["original_available"]:
        st.info("L'original n'est plus sur le disque. Le texte indexé reste disponible ci-dessus et en téléchargement.")
    original, extracted = st.columns(2, gap="small")
    download_kind = None
    with original:
        if theme.button("Préparer le fichier original", disabled=not detail["original_available"], full=True):
            download_kind = True
    with extracted:
        if theme.button("Préparer le texte indexé", full=True):
            download_kind = False
    if download_kind is not None:
        try:
            with st.spinner("Préparation du téléchargement…"):
                payload = api_client.download_document(ident, original=download_kind)
            st.session_state["document_download"] = {**payload, "id": ident, "revision": detail["revision"]}
        except api_client.ApiError as exc:
            st.error(exc.message)
    payload = st.session_state.get("document_download")
    if payload and payload["id"] == ident and payload["revision"] == detail["revision"]:
        st.download_button("Enregistrer le fichier", data=payload["content"], file_name=payload["filename"],
                           mime=payload["mime"], type="primary")

    analysis = detail.get("classification_initiale") or {}
    domain = analysis.get("domaine") or {}
    if domain:
        with st.expander("Évaluation initiale et validation humaine"):
            percentage = domain.get("pourcentage_hors_domaine")
            st.text(f"Statut initial : {domain.get('statut', 'indisponible')}")
            if isinstance(percentage, (int, float)):
                st.caption(f"Estimation initiale hors domaine : {percentage:g} % (modèle local, non calibrée).")
            if domain.get("justification"):
                st.text(domain["justification"])
            st.caption("La validation humaine reste prioritaire : ce document indexé est utilisable malgré un éventuel avertissement initial.")
    with st.expander("Référence technique"):
        st.caption("Identifiant stable du document")
        st.code(ident, language=None)
        st.caption("Sources internes regroupées — ne sont pas des documents supplémentaires")
        st.code("\n".join(detail["sources"]), language=None)

elif action == "Modifier":
    st.subheader("Nom et catégorie")
    st.caption("Le nom est un libellé d'affichage : il ne casse pas les références internes. La catégorie est appliquée à tous les passages, sans appel à Ollama.")
    with st.form(f"document_edit_{ident}_{detail['revision']}", border=False):
        display_name = st.text_input("Nom d'affichage", value=detail["display_name"], max_chars=160)
        current = detail["categorie"]
        choices = CATEGORY_LABELS if current in CATEGORY_LABELS else ["— Choisissez une catégorie —"] + CATEGORY_LABELS
        selected_category = st.selectbox("Nouvelle catégorie", choices, index=choices.index(current) if current in choices else 0)
        submitted = st.form_submit_button("Enregistrer les modifications", type="primary")
    if submitted:
        if not display_name.strip() or selected_category not in CATEGORY_LABELS:
            st.warning("Indiquez un nom et choisissez une catégorie avant d'enregistrer.")
        else:
            try:
                with st.spinner("Mise à jour du document…"):
                    api_client.update_document(ident, display_name.strip(), selected_category, detail["revision"])
            except api_client.ApiError as exc:
                st.error(exc.message)
            else:
                nav.documents_changed()
                st.session_state.pop("documents_open", None)
                st.session_state["documents_notice"] = "Modifications enregistrées dans le backend et l'index."
                st.rerun()
    theme.divider()
    st.subheader("Remplacer le contenu")
    st.write("Déposez une nouvelle version, vérifiez son analyse et validez sa catégorie. L'ancienne version reste utilisée si l'indexation échoue.")
    if theme.button("Remplacer le fichier", full=False):
        nav.start_upload({"document_id": ident, "display_name": detail["display_name"], "revision": detail["revision"]})

else:
    st.subheader("Suppression définitive")
    st.warning(
        "Cette action supprime le document et ses copies regroupées : passages dans ChromaDB, registre, "
        "originaux et textes préparés gérés par l'application. Il ne sera plus utilisé dans les recherches "
        "et les nouvelles réponses. Cette action est irréversible."
    )
    st.caption("Les anciens messages de conversation ne sont pas effacés : ils décrivent des réponses déjà produites.")
    agreed = st.checkbox("Je confirme la suppression définitive de ce document", key=f"delete_agree_{ident}_{detail['revision']}")
    if theme.button("Supprimer définitivement", primary=True, disabled=not agreed):
        try:
            with st.spinner("Suppression du document et de ses passages…"):
                result = api_client.delete_document(ident, detail["revision"])
        except api_client.ApiError as exc:
            st.error(exc.message)
        else:
            nav.documents_changed()
            st.session_state.pop("documents_open", None)
            st.session_state["documents_focus"] = None
            st.session_state["documents_notice"] = result["message"]
            st.rerun()
