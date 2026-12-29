"""Exploration de l'index ChromaDB via l'API, sans génération de réponse."""

import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

import api_client
import nav
import theme

nav.setup("search", "Recherche sémantique", ":material/search:")

ALL_CATEGORIES = "Toutes les catégories"
ALL_DOCUMENTS = "Tous les documents indexés"
st.session_state.setdefault("semantic_result", None)
st.session_state.setdefault("semantic_error", None)
# Les widgets sont nettoyés par Streamlit en quittant la page. Conserver les
# paramètres soumis séparément permet de les retrouver au retour.
last_request = st.session_state.setdefault("semantic_request", {})
st.session_state.setdefault("semantic_query", last_request.get("query", ""))
st.session_state.setdefault("semantic_category", last_request.get("category") or ALL_CATEGORIES)
st.session_state.setdefault("semantic_file", last_request.get("source_file") or ALL_DOCUMENTS)
st.session_state.setdefault("semantic_limit", last_request.get("n_results", 5))


def clear_results() -> None:
    st.session_state["semantic_result"] = None
    st.session_state["semantic_error"] = None
    st.session_state.pop("semantic_catalog_revision", None)


def clear_search() -> None:
    clear_results()
    st.session_state["semantic_request"] = {}
    st.session_state["semantic_query"] = ""
    st.session_state["semantic_category"] = ALL_CATEGORIES
    st.session_state["semantic_file"] = ALL_DOCUMENTS
    st.session_state["semantic_limit"] = 5


def show_excerpt(hit: dict) -> None:
    # Le contenu des documents reste du texte : pas de HTML ou d'images Markdown
    # provenant d'un upload, ni de chargement de ressources externes.
    section = escape(hit.get("section") or f"Passage {hit['chunk_index'] + 1}")
    if hit.get("similarite") is not None:
        score = f"Similarité cosinus : {hit['similarite']:.3f}"
    elif hit.get("distance") is not None:
        score = f"Distance : {hit['distance']:.3f} (plus faible = plus proche)"
    else:
        score = "Score indisponible"
    page = hit.get("page")
    if page:
        page_end = hit.get("page_end") or page
        score += f" · p. {page}" if page_end == page else f" · p. {page}-{page_end}"
    text = escape(hit["extrait"]).replace("\n", "<br>")
    theme.html(
        f'<div class="dc-search-section">{section}</div>'
        f'<p class="dc-search-meta">{score}</p>'
        f'<div class="dc-search-excerpt">{text}</div>'
    )


head, refresh = st.columns([3, 1], gap="small")
with head:
    theme.page_header(
        "Recherche sémantique",
        "Retrouvez les passages proches de votre besoin, même avec des mots différents.",
        eyebrow="Documents administratifs universitaires",
    )
with refresh:
    theme.button("Actualiser l'index", full=True, on_click=clear_results)

documents: list[dict] = []
catalog_error: str | None = None
try:
    documents = api_client.search_documents()
except api_client.ApiError as exc:
    catalog_error = (
        "L'API active ne propose pas la recherche sémantique (HTTP 404). "
        "Récupérez la même version du dépôt pour l'API et l'interface, "
        "puis redémarrez le backend."
        if exc.status == 404 else exc.message
    )

catalog_revision = tuple((doc.get("document_id", doc["filename"]), doc.get("revision", "")) for doc in documents)
if st.session_state["semantic_result"] is not None and st.session_state.get("semantic_catalog_revision") != catalog_revision:
    clear_results()
    st.info("La base documentaire a changé. Relancez la recherche pour consulter des résultats à jour.")

search_ready = catalog_error is None and bool(documents)
if catalog_error is not None:
    clear_results()
    st.error(catalog_error)
    theme.button("Réessayer", key="semantic_retry")
elif not documents:
    clear_results()
    st.info("Aucun document indexé pour le moment. Déposez un document, puis confirmez son indexation.")
    if theme.button("Importer un document", primary=True):
        nav.start_upload()
else:
    st.caption(
        f"{len(documents)} document(s) indexé(s) · "
        f"{sum(doc['chunks_count'] for doc in documents)} passages · "
        "Recherche locale, sans appel à Ollama."
    )
categories = [ALL_CATEGORIES] + sorted({doc["categorie"] for doc in documents})
names = {doc["filename"]: doc.get("display_name", doc["filename"]) for doc in documents}
filenames = [ALL_DOCUMENTS] + sorted(names, key=lambda filename: names[filename].casefold())
# Un document supprimé ou une catégorie modifiée dans l'index ne laisse pas un
# ancien choix invalide dans les widgets lors de la prochaine visite.
for key, options in (("semantic_category", categories), ("semantic_file", filenames)):
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]

# Un seul envoi par clic ou touche Entrée, pas de calcul à chaque frappe.
with st.form("semantic_search_form", border=False):
    query = st.text_input(
        "Votre recherche",
        placeholder="Ex. : une aide financière pour poursuivre mes études",
        max_chars=2000,
        value=None,
        key="semantic_query",
        disabled=not search_ready,
    )
    cat, source, limit = st.columns([1.2, 1.8, 1], gap="small")
    with cat:
        category = st.selectbox("Catégorie", categories, key="semantic_category", disabled=not search_ready)
    with source:
        source_file = st.selectbox(
            "Document", filenames, key="semantic_file", disabled=not search_ready,
            format_func=lambda filename: names.get(filename, filename),
            help="Les filtres se combinent : le document doit appartenir à la catégorie choisie.",
        )
    with limit:
        n_results = st.slider("Passages maximum", 1, 20, key="semantic_limit", disabled=not search_ready)
    submitted = st.form_submit_button("Rechercher", type="primary", disabled=not search_ready)

theme.button("Effacer la recherche", key="semantic_clear", on_click=clear_search)

if submitted:
    clear_results()
    request = {
        "query": (query or "").strip(),
        "n_results": n_results,
        "category": None if category == ALL_CATEGORIES else category,
        "source_file": None if source_file == ALL_DOCUMENTS else source_file,
    }
    st.session_state["semantic_request"] = request
    if not search_ready:
        st.warning("La recherche sera activée lorsque l'API et au moins un document indexé seront disponibles.")
    elif not request["query"]:
        st.warning("Saisissez une recherche avant de continuer.")
    else:
        try:
            with st.spinner("Recherche des passages les plus proches…"):
                st.session_state["semantic_result"] = api_client.semantic_search(**request)
                st.session_state["semantic_catalog_revision"] = catalog_revision
        except api_client.ApiError as exc:
            st.session_state["semantic_error"] = exc.message

if st.session_state["semantic_error"]:
    st.error(st.session_state["semantic_error"])

result = st.session_state["semantic_result"]
if result is not None:
    theme.divider()
    st.subheader("Résultats")
    # Afficher les paramètres effectivement exécutés, pas des filtres modifiés
    # mais pas encore soumis dans le formulaire.
    theme.html(
        f'<p class="dc-search-meta">Recherche : <b>{escape(result["query"])}</b><br>'
        f'Périmètre : {escape(result["filtre"])}</p>'
    )
    hits = result.get("resultats", [])
    if not hits:
        st.info("Aucun passage trouvé dans ce périmètre. Élargissez les filtres ou reformulez votre recherche.")
    else:
        st.caption(
            f"{result['nb_resultats']} passage(s) · {result['nb_documents']} document(s) · "
            f"{result['temps_ms'] / 1000:.2f} s"
        )
        st.caption(
            "Les documents sont classés selon leur passage le plus proche, sans garantie de réponse à votre besoin. "
            "La similarité cosinus va de −1 à 1 ; ce n'est pas une probabilité d'exactitude."
        )
        # Un document n'apparaît qu'une fois ; ses autres passages sont repliés.
        groups: dict[str, list[dict]] = {}
        for hit in hits:
            groups.setdefault(hit["fichier"], []).append(hit)
        for rank, (filename, passages) in enumerate(groups.items(), 1):
            theme.html(
                f'<h3 class="dc-search-source">{rank}. {escape(passages[0].get("display_name", filename))}</h3>'
                f'<p class="dc-search-meta">{escape(passages[0]["categorie"])} · '
                f'{len(passages)} passage(s) trouvé(s)</p>'
            )
            show_excerpt(passages[0])
            if len(passages) > 1:
                with st.expander(f"Voir {len(passages) - 1} autre(s) passage(s) de ce document"):
                    for hit in passages[1:]:
                        show_excerpt(hit)
            theme.divider()
elif search_ready:
    st.caption("Décrivez votre besoin en langage naturel. Les résultats proviennent uniquement de l'index documentaire.")
else:
    st.caption(
        "Le formulaire reste visible mais inactif. Après le démarrage de l'API "
        "ou l'indexation d'un document, cliquez sur Actualiser l'index pour l'utiliser."
    )
