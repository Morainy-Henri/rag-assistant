---
title: DocuClassif AI
emoji: 🎓
colorFrom: indigo
colorTo: teal
sdk: gradio
app_file: app.py
pinned: false
license: mit
short_description: Assistant RAG documentaire local (Streamlit + FastAPI + Ollama)
---

# DocuClassif AI — Space Hugging Face (SDK Gradio)

Assistant de questions-réponses sur les documents administratifs universitaires,
exécuté **entièrement dans ce Space** : interface Streamlit + API FastAPI +
pipeline RAG (réécriture de question, recherche hybride BM25 + vecteurs, seuil de
similarité, génération sourcée).

## Comment ce Space fonctionne (SDK Gradio, sans Docker)

Au démarrage, `app.py` :
1. télécharge le binaire **Ollama** (release GitHub, ~1 Go) dans le Space ;
2. lance `ollama serve` puis télécharge le modèle **`llama3.2:1b`** (~800 Mo) ;
3. construit l'index **ChromaDB** depuis le corpus versionné (200 chunks) ;
4. démarre l'**API FastAPI** (port interne 8000) puis l'**interface Streamlit**
   sur le port public 7860.

Le premier démarrage prend **5 à 10 minutes** (téléchargements) ; les
redémarrages suivants reprennent ces étapes (le stockage du Space est éphémère).

## Notes

- **Latence** : 2 vCPU gratuits → réponse en ~15 à 40 s (modèle `llama3.2:1b`
  sur CPU ; la version de référence du projet utilise `llama3.2` en local).
- **Documents ajoutés via l'interface** : perdus au redémarrage du Space ;
  le corpus de base est reconstruit automatiquement.
- **Confidentialité** : aucune donnée n'est envoyée à un service externe.

Code source : [dépôt GitHub](https://github.com/Morainy-Henri/rag-assistant)
(contrat d'API : `docs/api_contract.md`, architecture : `docs/architecture_pipeline.png`).
