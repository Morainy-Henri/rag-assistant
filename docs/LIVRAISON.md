# Livraison — les trois éléments

## 1. Capture pipeline : architecture complète

Deux fichiers prêts à insérer dans le rapport :

- `docs/architecture_pipeline.png` — capture (150 dpi, ~2400×1500 px)
- `docs/architecture_pipeline.svg` — version vectorielle (qualité maximale)

Le schéma montre les quatre couches (interface Streamlit, API FastAPI, pipeline
RAG étape par étape, chaîne d'ingestion) et les quatre services locaux
(Ollama, ChromaDB, Sentence-Transformers, données versionnées).

Le script `docs/generer_architecture.py` (matplotlib) le regénère si besoin :

```bash
python docs/generer_architecture.py
```

## 2. Repository : code de l'IA et endpoint API

Le dépôt GitHub contient tout, validé par les tests :

- **Code IA** : `src/rag/` — `rag_pipeline.py` (réécriture de question +
  génération sourcée), `retriever.py` (seuil, recherche partagée),
  `hybrid.py` (BM25 + fusion RRF), `classifier.py` (classification locale) ;
  `src/ingestion/` (extraction paginée, nettoyage, découpage, indexation).
- **Endpoints API** : `src/api/main.py` et `src/api/routes/` — 11 routes :
  `/api/query`, `/api/upload`, `/api/confirm`, `/api/search`,
  `/api/documents` (CRUD), `/api/health`, `/api/categories`…
- **Fiabilité** : 39 tests pytest (`python -m pytest tests/ -q`),
  contrat d'API complet dans `docs/api_contract.md`, guide d'essai B2.

## 3. Lien Hugging Face Spaces : déploiement final

Le Space utilise le **SDK Gradio (gratuit)** — le SDK Docker est devenu payant.
Le dossier `hf-space-gradio/` contient tout : `app.py` télécharge Ollama et le
modèle au démarrage, construit l'index ChromaDB, puis lance API + interface.
Le dossier `hf-space/` (Docker) reste disponible pour un compte HF payant.

### Étapes gratuites (compte HF standard)

1. **Compte** : https://huggingface.co/join → vérifier l'e-mail.
2. **Clé** : https://huggingface.co/settings/tokens → New token → nom `space-rag`,
   type **Write** → copier la clé `hf_...`.
3. **Space** : https://huggingface.co/new-space → nom `rag-assistant-uvk`,
   SDK **Gradio → Blank**, hardware **CPU basic · FREE**, Public → Create Space.
4. **En local (PowerShell, à la racine du dépôt, après `git pull origin main`)** :

```powershell
mkdir ..\space-rag | Out-Null
Copy-Item -Recurse src, interface, docs ..\space-rag\
New-Item -ItemType Directory ..\space-rag\data | Out-Null
Copy-Item -Recurse data\raw, data\processed, data\chunks ..\space-rag\data\
Copy-Item data\documents_registry.json ..\space-rag\data\
Copy-Item hf-space-gradio\app.py, hf-space-gradio\requirements.txt ..\space-rag\
Copy-Item hf-space-gradio\README.md ..\space-rag\README.md -Force

cd ..
git clone https://huggingface.co/spaces/VOTRE-USER/rag-assistant-uvk
cd rag-assistant-uvk
Copy-Item -Recurse -Force ..\space-rag\* .
git add .
git commit -m "Deploiement DocuClassif AI"
git push     # identifiant : pseudo HF ; mot de passe : la clé hf_...
```

5. **Attendre le build** (~10 min, badge *Building* → *Running*) ; premier
   démarrage : téléchargements d'Ollama (~1 Go) et du modèle (~800 Mo).
6. **URL à rendre** : `https://huggingface.co/spaces/VOTRE-USER/rag-assistant-uvk`

### À connaître avant la démo

- **Latence** : 2 vCPU gratuits → réponse en ~15 à 40 s (modèle `llama3.2:1b`
  dans le Space ; `llama3.2` reste la référence en local).
- **Uploads** : perdus au redémarrage du Space (système de fichiers éphémère) ;
  le corpus de base est reconstruit automatiquement.
- **Coût** : 0 €. Space Gradio public gratuit (2 vCPU / 16 Go), modèles
  open-source, aucune clé d'API.

## Dépannage Space

- **Build error / badge rouge** : onglet **Logs** sur la page du Space → copier
  les dernières lignes → corriger puis `git push` à nouveau.
- **Restart** : bouton *Settings → Restart Space* ; le premier écran après
  redémarrage peut rester « Building » le temps des téléchargements.
- **Ollama indisponible au démarrage** : `app.py` retente à chaque démarrage ;
  vérifier les logs pour l'URL qui a échoué.
