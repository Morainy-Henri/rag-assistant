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

Le Space est un **dépôt Git séparé** sur huggingface.co. Tout le nécessaire
est prêt dans `hf-space/` : `Dockerfile` (Ollama + dépendances + modèles
téléchargés au build), `start.sh` (Ollama → index → API → interface) et le
`README.md` du Space (métadonnées HF).

### Étapes (gratuites, compte HF standard)

```bash
# 1. Créer le Space (une fois) : https://huggingface.co/new-space
#    → Nom : rag-assistant-uvk · SDK : Docker · Public (gratuit)
#    ou en ligne de commande après `pip install -U huggingface_hub` :

# 2. Se connecter et cloner le Space vide
huggingface-cli login
git clone https://huggingface.co/spaces/VOTRE-UTILISATEUR/rag-assistant-uvk
cd rag-assistant-uvk

# 3. Copier le projet + les fichiers de déploiement à la racine du Space
#    (depuis la racine du dépôt GitHub) :
cp -r src interface data docs hf-space/Dockerfile hf-space/start.sh .
cp hf-space/README.md README.md        # le Space exige son propre README (métadonnées)

# 4. Publier
git add . && git commit -m "Déploiement DocuClassif AI sur Hugging Face Spaces" && git push
```

Le premier build télécharge les modèles (~10 min) ; ensuite, les redémarrages
sont rapides (modèles dans l'image). L'URL à rendre :
`https://huggingface.co/spaces/VOTRE-UTILISATEUR/rag-assistant-uvk`

### À connaître avant la démo

- **Latence** : 2 vCPU gratuits → réponse en ~10 à 40 s (modèle `llama3.2:1b`
  dans le Space ; `llama3.2` reste la référence en local).
- **Uploads** : les documents ajoutés dans l'interface du Space ne survivent
  pas au redémarrage (système de fichiers éphémère) ; le corpus de base est
  reconstruit automatiquement.
- **Coût** : 0 €. Space Docker public gratuit (2 vCPU / 16 Go), modèles
  open-source, aucune clé d'API.
