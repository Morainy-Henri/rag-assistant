# Intégration API, index et interface

## Architecture actuelle

- `src/api/main.py` expose l'upload, la confirmation, les questions et le catalogue documentaire.
- `src/categories.py` partage les cinq catégories et leurs anciens alias avec l'API, l'ingestion, le classifieur et l'interface.
- `src/rag/classifier.py` évalue séparément la fonction documentaire et le domaine administratif universitaire, via le modèle local.
- `src/ingestion/ingest_upload.py` indexe le document uniquement après choix explicite de l'utilisateur.
- `src/rag/retriever.py` est partagé par les questions et la recherche sémantique, sans filtrage d'exclusion par domaine.

Le signalement initial hors domaine et la validation manuelle sont conservés dans le registre. Un document confirmé et indexé reste utilisable malgré ce signalement. Le prompt RAG autorise l'exploitation de ses extraits sans transformer un contenu externe en règle universitaire.

## Prérequis

Ollama et `llama3.2` sont nécessaires pour les estimations de classification/domaine et les réponses rédigées. ChromaDB et le modèle `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` sont nécessaires pour indexer et rechercher. Un modèle absent ou une panne ne doit pas donner un faux score ou une fausse réponse.

Si l'index initial n'existe pas, le créer une fois avec :

```bash
python src/ingestion/ingest.py
```

Ne pas utiliser `--rebuild` sur une base contenant des uploads à conserver. Les anciens libellés de catégorie sont traduits en lecture et recherchés avec les nouveaux : pas de réindexation nécessaire pour cette mise à jour.

## Validation par l'interface

Les anciens scripts automatiques, jeux de stress et résultats ont été retirés pour privilégier les essais après chaque pull. Suivre [le parcours unique](essais_interface.md), puis consigner les observations réelles dans le [rapport](rapport.md).

Le [contrat JSON](api_contract.md) décrit les champs, les erreurs et la différence entre une confirmation et une indexation réussie. Aucun résultat de qualité ou de latence n'est prérempli.
