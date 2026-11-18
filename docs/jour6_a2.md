# Intégration API, index et interface

## Architecture actuelle

- `src/api/main.py` expose l'upload, la confirmation, les questions et l'état de l'index ; `routes/documents.py` porte le CRUD HTTP réel.
- `src/categories.py` partage les cinq catégories et leurs anciens alias avec l'API, l'ingestion, le classifieur et l'interface.
- `src/rag/classifier.py` évalue séparément la fonction documentaire et le domaine administratif universitaire, via le modèle local.
- `src/ingestion/ingest_upload.py` prépare les passages/vecteurs ; `src/document_store.py` centralise les écritures persistantes, le dédoublonnage, le verrou et la compensation des erreurs. Le catalogue est construit depuis ChromaDB, jamais depuis les compteurs du registre.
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

## Gestion documentaire

La page `interface/pages/5_Documents.py` couvre le CRUD complet : ajout via le dépôt validé, lecture paginée et téléchargement, nom/catégorie, remplacement réindexé et suppression confirmée. Les identités sont stables ; un ancien formulaire est refusé par révision (`409`). Une suppression retire aussi les chunks préparés et fichiers gérés pour empêcher leur réingestion involontaire ; une reconstruction qui ferait disparaître les uploads/remplacements est refusée.

Le réimport d'un contenu identique réutilise la fiche et les vecteurs existants, mais applique le choix humain de catégorie. Les doublons ne sont pas déduits du seul nom de fichier. Les copies historiques vérifiables sont regroupées ; la recherche utilise une source canonique par groupe.

Les vérifications isolées de développement ne sont pas ajoutées au dépôt. Les modèles de contrôle vérifient le câblage, les erreurs et les écritures réelles ChromaDB, pas la pertinence ou la précision du modèle local. Le parcours utilisateur de référence reste [l'essai via l'interface](essais_interface.md#6-gestion-des-documents--crud).
