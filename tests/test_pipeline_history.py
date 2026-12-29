"""Pipeline conversationnel : réécriture de question et historique, LLM simulés.

Aucun Ollama ni ChromaDB : le pipeline est construit via __new__ et les
modèles sont remplacés par des doubles qui enregistrent leurs appels.

Exécution : python -m pytest tests/ -q
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.rag import settings
from src.rag.rag_pipeline import RAGPipeline


HISTOIRE = [
    {"role": "user", "content": "Quelles sont les conditions d'attribution des bourses ?"},
    {"role": "assistant", "content": "La bourse sociale exige un revenu familial inférieur à 300 000 Ar par mois [Source : 02_guide_bourses.txt]."},
]


class _Reponse:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    """Double de ChatOllama qui enregistre les messages reçus."""

    def __init__(self, content="réponse simulée", erreur=None):
        self.messages = None
        self.content = content
        self.erreur = erreur

    def invoke(self, messages):
        if self.erreur is not None:
            raise self.erreur
        self.messages = messages
        return _Reponse(self.content)


class FakeRetriever:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.appels = []

    def search(self, **kwargs):
        self.appels.append(kwargs)
        return self.chunks


def _pipeline(llm=None, rewriter=None, retriever=None) -> RAGPipeline:
    pipeline = RAGPipeline.__new__(RAGPipeline)
    pipeline.llm = llm or FakeLLM("Voici la réponse.")
    pipeline.rewriter = rewriter or FakeLLM("")
    pipeline.retriever = retriever or FakeRetriever()
    return pipeline


def _chunk(texte="Les frais d'inscription s'élèvent à 150 000 Ar.") -> dict:
    return {"text": texte, "source": "guide.txt", "document_id": "ident",
            "display_name": "guide.txt", "categorie": "Guides d'information",
            "distance": 0.2, "similarite": 0.8, "chunk_index": 0, "section": "",
            "page": 3, "page_end": 3}


def test_sans_historique_aucune_reecriture():
    retriever = FakeRetriever([_chunk()])
    rewriter = FakeLLM("Question réécrite ?")
    pipeline = _pipeline(rewriter=rewriter, retriever=retriever)
    result = pipeline.query("frais d'inscription ?", n_results=4)
    assert result["question_reformulee"] is None
    assert retriever.appels[0]["question"] == "frais d'inscription ?"
    assert rewriter.messages is None  # jamais appelé


def test_historique_reecrit_la_question_pour_la_recherche():
    retriever = FakeRetriever([_chunk()])
    rewriter = FakeLLM("Quelles sont les conditions d'attribution de la bourse sociale ?")
    pipeline = _pipeline(rewriter=rewriter, retriever=retriever)
    result = pipeline.query("Et pour les bourses ?", n_results=4, history=HISTOIRE)
    # la recherche utilise la reformulation…
    assert retriever.appels[0]["question"] == "Quelles sont les conditions d'attribution de la bourse sociale ?"
    # …mais la réponse porte sur la question d'origine
    assert result["question"] == "Et pour les bourses ?"
    assert result["question_reformulee"].startswith("Quelles sont les conditions")


def test_echec_de_reecriture_retombe_sur_la_question_brute():
    retriever = FakeRetriever([_chunk()])
    rewriter = FakeLLM(erreur=RuntimeError("Ollama indisponible"))
    pipeline = _pipeline(rewriter=rewriter, retriever=retriever)
    result = pipeline.query("Et pour les bourses ?", n_results=4, history=HISTOIRE)
    assert retriever.appels[0]["question"] == "Et pour les bourses ?"
    assert result["question_reformulee"] is None


def test_reecriture_inutile_ou_absurde_est_ignoree():
    pipeline = _pipeline()
    assert pipeline.rewrite_question("Question ?", HISTOIRE) is None  # vide
    rewriter = FakeLLM("Question ?")  # identique à la question
    pipeline = _pipeline(rewriter=rewriter)
    assert pipeline.rewrite_question("Question ?", HISTOIRE) is None
    rewriter = FakeLLM("x" * 501)  # trop longue : réponse hors sujet probable
    pipeline = _pipeline(rewriter=rewriter)
    assert pipeline.rewrite_question("Question ?", HISTOIRE) is None


def test_historique_tronque_aux_derniers_echanges():
    retriever = FakeRetriever([_chunk()])
    pipeline = _pipeline(retriever=retriever)
    longue = [
        {"role": "user", "content": f"question {i}"} if i % 2 == 0
        else {"role": "assistant", "content": f"réponse {i}"}
        for i in range(9)
    ]
    pipeline.query("question finale", n_results=4, history=longue)
    # La génération reçoit au plus HISTORY_TURNS messages de conversation
    _role, conversation = pipeline.llm.messages[1]
    if settings.HISTORY_TURNS == 0:
        assert "question 0" not in conversation
    else:
        assert "question 8" in conversation          # dernier échange conservé
        assert "question 6" in conversation
        assert "question 0" not in conversation       # anciens échanges écartés
        assert "question 2" not in conversation


def test_la_generation_marque_la_conversation_non_documentaire():
    llm = FakeLLM("Réponse.")
    pipeline = _pipeline(llm=llm)
    pipeline.generate_response("Et pour les bourses ?", [_chunk()], history=HISTOIRE)
    (_role_systeme, systeme), (_role_human, utilisateur) = llm.messages
    assert "CONTEXTE CONVERSATIONNEL" in systeme
    assert "CONVERSATION PRÉCÉDENTE" in utilisateur
    assert "conditions d'attribution" in utilisateur
    # la question reste identifiable après la conversation
    assert utilisateur.rstrip().endswith("Et pour les bourses ?")


def test_sans_historique_pas_de_bloc_conversationnel():
    llm = FakeLLM("Réponse.")
    pipeline = _pipeline(llm=llm)
    pipeline.generate_response("Question simple ?", [_chunk()])
    (_role_systeme, systeme), (_role_human, utilisateur) = llm.messages
    assert "CONTEXTE CONVERSATIONNEL" not in systeme
    assert "CONVERSATION PRÉCÉDENTE" not in utilisateur


def test_reponse_aus_contexte_reste_invite_a_reformuler():
    pipeline = _pipeline(retriever=FakeRetriever([_chunk(texte="   ")]))
    result = pipeline.query("Question ?", n_results=4, history=HISTOIRE)
    assert "reformuler" in result["reponse"].casefold()
    assert result["nb_chunks_utilises"] == 0


def test_reglages_environnement_invalides_reviennent_aux_defauts():
    from src.rag import settings as module
    import importlib
    import os
    sauvegardes = {cle: os.environ.get(cle) for cle in
                   ("RAG_MIN_SIMILARITY", "RAG_HISTORY_TURNS", "RAG_LLM_TIMEOUT")}
    try:
        os.environ["RAG_MIN_SIMILARITY"] = "pas-un-nombre"
        os.environ["RAG_HISTORY_TURNS"] = "99"
        os.environ["RAG_LLM_TIMEOUT"] = "0.5"
        importlib.reload(module)
        assert module.MIN_SIMILARITY == 0.30      # défaut
        assert module.HISTORY_TURNS == 8          # borné au maximum
        assert module.LLM_TIMEOUT_GENERATION == 5.0  # plancher
    finally:
        for cle, valeur in sauvegardes.items():
            if valeur is None:
                os.environ.pop(cle, None)
            else:
                os.environ[cle] = valeur
        importlib.reload(module)
