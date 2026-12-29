"""
2_Questions.py — Assistant Questions & Réponses (partie B1, Jour 5 rattrapage + Jour 6).

Route API : POST /api/query avec question, n_results, category et source_file facultatifs.
Le fichier filtré est le nom stocké (ex. 'a1b2c3d4_guide.txt'), tel que renvoyé par /api/documents.
Une panne de l'API s'affiche dans la conversation : la page ne plante pas.
"""

import sys
from pathlib import Path
from html import escape

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # -> interface/

import streamlit as st

import api_client
import nav
import theme
from config import CATEGORY_LABELS

health, _erreur_api = nav.setup("questions", "Questions & Réponses", "◼")

PORTEES = ["Tous les documents", "Par catégorie", "Par fichier"]
AUCUN_FICHIER = "— Aucun document indexé —"
AVATARS = {"user": ":material/person:", "assistant": ":material/auto_awesome:"}
SUGGESTIONS = [
    "Conditions pour obtenir une bourse ?",
    "Comment se déroule l'inscription ?",
    "Pièces pour une demande de stage ?",
]
MESSAGE_ACCUEIL = {
    "role": "assistant",
    "content": (
        "Je vous aide à comprendre les documents administratifs universitaires. "
        "Je réponds avec les informations disponibles et je signale les points non précisés. "
        "Les faits documentaires sont sourcés ; les éventuelles explications générales "
        "sont signalées comme telles. Utilisez les filtres pour cibler votre recherche."
    ),
    "sources": [],
    "meta": None,
}

st.session_state.setdefault("chat", [dict(MESSAGE_ACCUEIL)])
st.session_state.setdefault("pending", None)

# Même catalogue indexé et dédoublonné que la gestion documentaire.
fichiers: list[str] = []
file_names: dict[str, str] = {}
erreur_fichiers = None
try:
    docs = api_client.documents()
    file_names = {doc["filename"]: doc.get("display_name", doc["filename"]) for doc in docs}
    fichiers = sorted(file_names, key=lambda filename: file_names[filename].casefold())
except api_client.ApiError as exc:
    erreur_fichiers = exc.message

# ---------------------------------------------------------------------------
# En-tête
# ---------------------------------------------------------------------------
theme.page_header(
    "Questions & Réponses",
    "Interrogez votre base documentaire. Chaque réponse est sourcée et vérifiable.",
    eyebrow="Étape 2",
)

# ---------------------------------------------------------------------------
# Filtres
# ---------------------------------------------------------------------------
f1, f2, f3, f4 = st.columns([1.2, 1.3, 1, 0.9], gap="small")
with f1:
    portee = st.selectbox("Périmètre", PORTEES)
with f2:
    if portee == "Par catégorie":
        cible = st.selectbox("Catégorie", CATEGORY_LABELS)
        filtre_categorie, filtre_fichier = cible, None
        libelle = cible
    elif portee == "Par fichier":
        options = fichiers or [AUCUN_FICHIER]
        cible = st.selectbox("Fichier", options, disabled=not fichiers, format_func=lambda filename: file_names.get(filename, filename))
        filtre_categorie = None
        filtre_fichier = cible if fichiers else None
        libelle = file_names.get(cible, cible) if fichiers else "aucun document indexé"
    else:
        st.selectbox("Catégorie", ["—"], disabled=True)
        filtre_categorie, filtre_fichier = None, None
        libelle = "Tous les documents"
with f3:
    n_sources = st.slider("Sources affichées", 1, 20, 4)
with f4:
    st.markdown(
        f'<div style="font-size:.78rem;font-weight:550;color:{theme.MUTED};margin-bottom:.35rem">Session</div>',
        unsafe_allow_html=True,
    )
    if theme.button("Réinitialiser", full=True):
        st.session_state["chat"] = [dict(MESSAGE_ACCUEIL)]
        st.rerun()

opts_col, _ = st.columns([1.3, 2], gap="small")
with opts_col:
    hybride = st.toggle(
        "Recherche hybride (mots-clés + sens)",
        value=True,
        help="Combine le classement lexical (BM25) et la similarité vectorielle : "
             "utile pour les montants, numéros d'article et dates exactes. "
             "Désactivée, la recherche reste purement sémantique.",
    )

theme.html(
    f'<div style="display:flex;align-items:center;gap:.45rem;font-size:.78rem;color:{theme.MUTED};'
    f'margin:.15rem 0 .3rem 0">{theme.icon("search", 14, theme.MUTED)}'
    f'Recherche limitée à <b style="color:{theme.INK}">{escape(libelle)}</b></div>'
)
if erreur_fichiers:
    theme.error_box(erreur_fichiers)
theme.divider()


# ---------------------------------------------------------------------------
# Rendu d'un message
# ---------------------------------------------------------------------------
def afficher_message(msg: dict) -> None:
    with st.chat_message(msg["role"], avatar=AVATARS[msg["role"]]):
        if msg.get("erreur"):
            theme.error_box(msg["content"])
            return
        st.markdown(msg["content"])
        if msg.get("mode_degrade"):
            theme.html(
                '<div class="dc-note">Mode dégradé : le moteur RAG n\'est pas disponible. '
                "Les extraits ci-dessous sont proposés sans rédaction de réponse.</div>"
            )
        if msg.get("sources"):
            with st.expander(f"Sources · {len(msg['sources'])}", expanded=msg.get("ouvert", False)):
                for i, src in enumerate(msg["sources"], 1):
                    st.text(f"{i}. {src.get('display_name', src['fichier'])}")
                    infos = [src["categorie"]]
                    page = src.get("page")
                    if page:
                        page_end = src.get("page_end") or page
                        infos.append(f"p. {page}" if page_end == page else f"p. {page}-{page_end}")
                    similarite = src.get("similarite")
                    if similarite is not None:
                        infos.append(f"similarité {similarite:.2f}")
                    st.caption(" · ".join(infos))
                    st.caption(src["extrait"])
        if msg.get("meta"):
            m = msg["meta"]
            lignes = [
                ("Latence", f"{m['temps_ms'] / 1000:.1f} s"),
                ("Extraits utilisés", str(m.get("nb_chunks_utilises", m["nb_chunks_trouves"]))),
                ("Mode de recherche", m.get("mode_recherche", "sémantique")),
            ]
            reformulee = m.get("question_reformulee")
            if reformulee:
                lignes.append(("Recherchée comme", reformulee[:100] + ("…" if len(reformulee) > 100 else "")))
            lignes.append(("Périmètre", m["filtre"]))
            theme.kv(lignes)


# ---------------------------------------------------------------------------
# Question : suggestion cliquée ou saisie
# ---------------------------------------------------------------------------
pending = st.session_state.pop("pending", None)
saisie = st.chat_input("Posez votre question sur les documents…")
question = saisie or pending

if question:
    # Conversation précédente : la question est réécrite en question
    # autonome côté API (« Et pour les bourses ? » -> sujet réel).
    # On écarte le message d'accueil et les messages d'erreur.
    historique = [
        {"role": message["role"], "content": message["content"]}
        for message in st.session_state["chat"]
        if message["role"] in ("user", "assistant")
        and message.get("content")
        and not message.get("erreur")
        and (message["role"] == "user" or message.get("meta") is not None)
    ][-4:]  # 2 échanges, comme le défaut RAG_HISTORY_TURNS côté API
    st.session_state["chat"].append({"role": "user", "content": question})
    if portee == "Par fichier" and not fichiers:
        st.session_state["chat"].append({
            "role": "assistant", "erreur": True,
            "content": "Aucun document indexé n'est disponible. Ajoutez et validez un document d'abord.",
        })
    else:
        try:
            with st.spinner("Recherche dans les documents et rédaction de la réponse…"):
                resultat = api_client.query(
                    question,
                    n_results=n_sources,
                    category=filtre_categorie,
                    source_file=filtre_fichier,
                    hybrid=hybride,
                    history=historique,
                )
        except api_client.ApiError as exc:
            st.session_state["chat"].append({"role": "assistant", "erreur": True, "content": exc.message})
        else:
            reponse = resultat.get("reponse", "")
            st.session_state["chat"].append({
                "role": "assistant",
                "content": reponse,
                "mode_degrade": reponse.startswith("[MOCK]"),
                "sources": resultat.get("sources", []),
                "ouvert": True,
                "meta": {
                    "temps_ms": float(resultat.get("temps_ms", 0.0)),
                    "nb_chunks_trouves": resultat.get("nb_chunks_trouves", 0),
                    "nb_chunks_utilises": resultat.get("nb_chunks_utilises", resultat.get("nb_chunks_trouves", 0)),
                    "mode_recherche": resultat.get("mode_recherche", "sémantique"),
                    "question_reformulee": resultat.get("question_reformulee"),
                    "filtre": resultat.get("filtre", libelle),
                },
            })

for message in st.session_state["chat"]:
    afficher_message(message)

# Suggestions : seulement au début de la conversation
if len(st.session_state["chat"]) <= 1:
    st.markdown(
        f'<div style="font-size:.78rem;font-weight:550;color:{theme.MUTED};margin:.2rem 0 .1rem 0">'
        "Exemples de questions</div>",
        unsafe_allow_html=True,
    )
    cols = st.columns(3, gap="small")
    for col, suggestion in zip(cols, SUGGESTIONS):
        with col:
            if theme.button(suggestion, full=True):
                st.session_state["pending"] = suggestion
                st.rerun()

st.caption(
    "Les règles, dates et montants doivent être étayés par les extraits cités. "
    "Une réponse peut être partielle : vérifiez les sources et les points non précisés."
)
