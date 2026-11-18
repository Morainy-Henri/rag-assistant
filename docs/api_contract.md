# Contrat JSON de l'API (pour l'interface Streamlit)

Base URL locale par défaut : `http://127.0.0.1:8000`. Toutes les réponses sont en JSON, sauf le formulaire d'upload (`multipart/form-data`). Les noms de champs ci-dessous reflètent l'API actuelle.

## Référentiel des catégories

Définitions partagées : `src/categories.py`. Les cinq libellés actuels sont **Textes réglementaires**, **Guides d'information**, **Démarches administratives**, **Organisation et calendriers**, **Formulaires à remplir**.

Les anciens noms `Règlements`, `Guides pratiques`, `Procédures`, `Organisation & plannings` et `Formulaires & documents ponctuels` restent acceptés et sont normalisés. Les filtres ChromaDB recherchent les deux noms ensemble ; aucune migration destructive ni réindexation n'est requise. Les réponses et les nouvelles indexations utilisent les noms actuels.

## `GET /api/health`

Réponse `200` :

```json
{
  "status": "ok",
  "modele_llm": "llama3.2",
  "modele_embedding": "paraphrase-multilingual-MiniLM-L12-v2",
  "nb_documents": 16,
  "nb_chunks": 200,
  "categories": {
    "Textes réglementaires": 4,
    "Guides d'information": 4,
    "Démarches administratives": 3,
    "Organisation et calendriers": 3,
    "Formulaires à remplir": 2
  }
}
```

Les nombres sont des exemples correspondant au corpus initial, ils évolueront avec le registre. `status == "ok"` signifie que l'API répond; cela ne garantit pas à lui seul qu'Ollama répond aux requêtes.

## `POST /api/upload`

Envoyer un fichier avec le champ de formulaire `file` (PDF, TXT ou DOCX; maximum 20 Mo). Exemple de réponse `200` :

```json
{
  "categorie": "Guides d'information",
  "confiance": 0.93,
  "justification": "...",
  "alternatives": [],
  "needs_confirmation": true,
  "classification_disponible": true,
  "domaine": {
    "statut": "dans_domaine",
    "pourcentage_hors_domaine": 5.0,
    "justification": "Explique une aide destinée aux étudiants et ses conditions administratives.",
    "methode": "modele_local"
  },
  "file_id": "a1b2c3d4",
  "filename": "guide.txt",
  "text_preview": "..."
}
```

`filename` est le nom d'origine. Le `file_id` doit être transmis à `/api/confirm`. Un seul appel à Ollama évalue la fonction documentaire, ses alternatives et le domaine. `needs_confirmation` est toujours vrai : rien n'est indexé à l'upload.

### Évaluation du domaine, indépendante de la catégorie

- `domaine.statut` : `dans_domaine` (adéquation ≥ 0,70), `a_verifier` (0,40 ≤ adéquation < 0,70), `hors_domaine` (adéquation < 0,40), ou `indisponible`.
- `pourcentage_hors_domaine = 100 × (1 − adéquation)`, arrondi à une décimale, entre 0 et 100. Ce n'est **pas** le complément de `confiance`, ni un score calibré ou une proportion mesurée du texte.
- `methode` : `modele_local` ou `indisponible`. L'analyse porte sur au plus 6 000 caractères de texte (début, milieu, fin si nécessaire).
- Réponse de modèle absente / JSON invalide : upload accepté avec `classification_disponible: false`, `categorie: "Inconnu"`, `confiance: 0`, alternatives vides, domaine `indisponible` et pourcentage `null`. Aucune pseudo-confiance lexicale n'est inventée.
- Score de domaine absent / invalide mais catégorie exploitable : la catégorie peut rester proposée, mais le domaine est `indisponible`, pourcentage `null`. Ces dimensions restent distinctes.
- `hors_domaine`, `a_verifier` et `indisponible` demandent un choix manuel dans l'interface, **sans bloquer** `/api/confirm`. Un type de document peut être reconnu avec une confiance élevée tout en étant hors domaine.

L'analyse initiale est conservée dans un fichier associé à l'upload, sous `data/uploads/` (ignoré par Git), puis dans l'entrée du registre lors de la confirmation.

Erreurs importantes : `400` (extension non supportée), `413` (fichier > 20 Mo), `422` (fichier illisible ou texte exploitable insuffisant).

## `POST /api/confirm`

Corps JSON :

```json
{
  "file_id": "a1b2c3d4",
  "categorie": "Guides d'information"
}
```

Réponse `200` après indexation réussie :

```json
{
  "status": "success",
  "message": "...",
  "file_id": "a1b2c3d4",
  "source_file": "a1b2c3d4_guide.txt",
  "categorie": "Guides d'information",
  "indexe": true,
  "nb_chunks": 1,
  "validation_manuelle": true
}
```

Utiliser `source_file` (nom stocké, préfixé par l'identifiant) comme filtre fichier de `/api/query` ou `/api/search`, pas le seul nom d'origine.

La catégorie choisie par l'utilisateur est prioritaire sur la suggestion et sur l'avertissement de domaine. Le registre conserve `validation_manuelle: true` et, lorsqu'elle existe, `classification_initiale` avec l'évaluation d'origine. Un document signalé hors domaine puis confirmé suit l'indexation normale et n'est pas exclu des recherches ou du RAG. Les passages pertinents peuvent être utilisés, sans transformer leur contenu externe en règle universitaire.

Une indexation impossible donne une confirmation `200` avec `indexe: false`, `nb_chunks: 0` et un message précisant que le document n'est pas encore utilisable. L'utilisateur peut réessayer la confirmation après réparation du moteur, sans reclassement automatique imposé. Les nouveaux essais du même upload mettent à jour ses chunks au lieu de les dupliquer.

Erreurs de requête : `400` (catégorie ou identifiant invalide), `404` (upload temporaire absent). Une confirmation sans ancien fichier d'analyse reste autorisée.

## `POST /api/query`

Corps JSON :

```json
{
  "question": "Quelles sont les règles de prêt à la bibliothèque ?",
  "n_results": 4,
  "category": "Textes réglementaires",
  "source_file": "06_reglement_bibliotheque.txt"
}
```

`question` est obligatoire (1–2000 caractères). `n_results` est facultatif (1–20, défaut 4); `category` et `source_file` sont facultatifs et peuvent être combinés. La catégorie doit être l'une des cinq valeurs retournées par `/api/categories`, ou un ancien alias reconnu. La réponse utilise le nouveau libellé.

Réponse `200` :

```json
{
  "question": "...",
  "reponse": "...",
  "sources": [
    {"fichier": "06_reglement_bibliotheque.txt", "categorie": "Textes réglementaires", "extrait": "..."}
  ],
  "filtre": "catégorie=Textes réglementaires + fichier=06_reglement_bibliotheque.txt",
  "temps_ms": 1234.5,
  "nb_chunks_trouves": 2
}
```

La réponse peut être partielle : l'assistant restitue les éléments établis et précise les points non renseignés dans les extraits consultés. Les faits documentaires citent leur fichier ; les éventuelles explications générales d'un terme administratif sont signalées comme telles. `sources[].extrait` contient le texte entier du chunk récupéré, pour vérifier les affirmations.

Sans extrait exploitable dans le périmètre sélectionné, la route renvoie `200`, `sources: []`, `nb_chunks_trouves: 0` et un message invitant à reformuler ou à élargir les filtres. Cela ne constitue pas une vérification exhaustive de toute la base.

Erreurs : `400` (catégorie inconnue), `422` (question/corps invalide), `503` (pipeline RAG, ChromaDB, modèle local ou Ollama indisponible, ou génération vide). Une panne ne déclenche plus de recherche simulée dans le JSON des chunks et ne renvoie plus de réponse `[MOCK]`. Le message de l'erreur 503 distingue explicitement une indisponibilité technique d'une information manquante ; le détail technique reste dans les logs serveur.

## Recherche sémantique sans Ollama

### `GET /api/search/documents`

Retourne une liste de documents **effectivement présents dans ChromaDB**, regroupés par métadonnée `source`. Le registre JSON et les uploads non indexés ne sont pas utilisés pour construire cette liste. Le paramètre optionnel `?category=...` filtre la liste.

Exemple de format (`200`) :

```json
[
  {"filename": "02_guide_bourses.txt", "categorie": "Guides d'information", "chunks_count": 17}
]
```

Une collection existante mais vide donne `[]`. Une collection absente/inaccessible donne `503`, pas une liste vide. Cette route ne charge pas le modèle d'embedding et ne dépend pas d'Ollama.

### `POST /api/search`

Corps JSON :

```json
{
  "query": "une aide financière pour poursuivre mes études",
  "n_results": 5,
  "category": "Guides d'information",
  "source_file": "02_guide_bourses.txt"
}
```

`query` est obligatoire (1–2000 caractères, espaces seuls refusés, espaces périphériques retirés). `n_results` est optionnel (1–20, défaut 5) et limite le nombre de **passages**, pas de documents. Les filtres optionnels `category` et `source_file` se combinent avec un ET ; le nom de fichier est celui retourné par `/api/search/documents`.

Exemple de format de réponse (`200`, valeurs illustratives) :

```json
{
  "query": "une aide financière pour poursuivre mes études",
  "resultats": [
    {
      "fichier": "02_guide_bourses.txt",
      "categorie": "Guides d'information",
      "extrait": "Texte intégral du passage récupéré…",
      "section": "2.2 La bourse sociale",
      "chunk_index": 3,
      "distance": 0.23,
      "similarite": 0.77
    }
  ],
  "nb_resultats": 1,
  "nb_documents": 1,
  "temps_ms": 42.5,
  "filtre": "catégorie=Guides d'information + fichier=02_guide_bourses.txt"
}
```

- Les passages sont triés par distance croissante et dédoublonnés par source et indice de chunk ; `chunk_index` est basé sur zéro. La page regroupe ensuite les passages d'une même source, en conservant l'ordre du meilleur passage de chaque document.
- `similarite = 1 - distance`, bornée à [−1, 1], **uniquement** si les métadonnées de l'index déclarent la métrique `cosine`. Sinon elle vaut `null` et la distance brute reste disponible. Ce score n'est pas une probabilité d'exactitude ni une classification du domaine du document.
- Une recherche sémantique renvoie les voisins les plus proches ; elle ne garantit pas leur pertinence absolue, même pour une demande hors sujet.
- Aucun passage dans le périmètre donne `200`, `resultats: []`, `nb_resultats: 0`, `nb_documents: 0`. Un filtre fichier devenu obsolète ne recherche pas dans les autres fichiers.
- Les ressources sont chargées à la demande, mais ni les résultats ni le catalogue des sources ne sont mis en cache : les nouvelles indexations sont visibles au prochain appel.
- Erreurs : `400` (catégorie inconnue), `422` (saisie invalide), `503` (index, modèle d'embedding ou moteur de recherche indisponible). Aucun appel au LLM ni repli sur des résultats simulés.

## `GET /api/categories` et `GET /api/documents`

- `/api/categories` renvoie `{"categories": {<catégorie>: {"nb_documents": ..., "documents": [...] }}, "total_documents": ...}`.
- `/api/documents` renvoie une liste d'objets `filename`, `categorie`, `date_ajout`, `type_original`, `chunks_count`. Le paramètre `?category=...` filtre la liste.
- Le dashboard doit utiliser ces routes pour afficher les statistiques documentaires, et `/api/health` pour l'état de l'API.

Les erreurs FastAPI de validation sont typiquement `{"detail": [...]}` (422). Les erreurs de route utilisent `{"erreur": "...", "status_code": ...}` ; un client doit aussi tolérer `detail` et ne pas supposer que ce champ est toujours une chaîne.
