# DocuClassif AI — assistant documentaire RAG (Université de la Vakinankaratra)

---
title: DocuClassif AI
emoji: 🎓
colorFrom: indigo
colorTo: teal
sdk: docker
app_port: 7860
pinned: false
license: mit
---

Assistant de questions-réponses sur les documents administratifs universitaires,
exécuté **entièrement dans ce conteneur** : interface Streamlit + API FastAPI +
pipeline RAG (réécriture de question, recherche hybride BM25 + vecteurs, seuil de
similarité, génération sourcée par Ollama).

## Contenu du conteneur

| Composant | Rôle |
|---|---|
| Streamlit (port 7860, public) | Interface 5 pages : Upload, Questions, Tableau de bord, Recherche sémantique, Documents |
| FastAPI (port 8000, interne) | `/api/query`, `/api/upload`, `/api/confirm`, `/api/search`, `/api/documents`, `/api/health` |
| Ollama + `llama3.2:1b` | Génération sourcée et classification locale (modèle téléchargé au build) |
| ChromaDB | Index vectoriel construit au démarrage depuis le corpus versionné (200 chunks) |
| Sentence-Transformers | Embeddings multilingues (`paraphrase-multilingual-MiniLM-L12-v2`), pré-téléchargés au build |

## Notes importantes

- **Latence** : le Space gratuit fournit 2 vCPU ; comptez ~10 à 40 s par réponse
  (génération CPU). Le modèle `llama3.2:1b` est privilégié ici pour la fluidité ;
  la version de référence du projet utilise `llama3.2` en local.
- **Documents ajoutés via l'interface** : conservés pendant la vie du conteneur ;
  ils repartent au redémarrage (système de fichiers éphémère du Space). Le corpus
  de base, lui, est reconstruit automatiquement à chaque démarrage.
- **Confidentialité** : aucune donnée n'est envoyée à un service externe ; le
  modèle et l'index tournent dans le conteneur.

## Références

Code source et documentation complète : [dépôt GitHub](https://github.com/Morainy-Henri/rag-assistant)
(contrat d'API dans `docs/api_contract.md`, architecture dans `docs/architecture_pipeline.png`).
