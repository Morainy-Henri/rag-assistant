# Contrat JSON de l'API (pour l'interface Streamlit)

Base URL locale par défaut : `http://127.0.0.1:8000`. Les réponses sont en JSON, sauf les téléchargements binaires. L'upload utilise un corps `multipart/form-data`. Les noms de champs ci-dessous reflètent l'API actuelle.

## Référentiel des catégories

Définitions partagées : `src/categories.py`. Les cinq libellés actuels sont **Textes réglementaires**, **Guides d'information**, **Démarches administratives**, **Organisation et calendriers**, **Formulaires à remplir**.

Les anciens noms `Règlements`, `Guides pratiques`, `Procédures`, `Organisation & plannings` et `Formulaires & documents ponctuels` restent acceptés et sont normalisés. Le catalogue normalise les catégories avant de filtrer les sources ChromaDB correspondantes ; aucune migration destructive ni réindexation n'est requise. Les réponses et les nouvelles indexations utilisent les noms actuels.

## `GET /api/health`

Réponse `200` :

```json
{
  "status": "ok",
  "modele_llm": "llama3.2",
  "modele_embedding": "paraphrase-multilingual-MiniLM-L12-v2",
  "nb_documents": 16,
  "nb_chunks": 200,
  "index_disponible": true,
  "ollama_disponible": true,
  "modele_llm_present": true,
  "erreur_index": null,
  "categories": {
    "Textes réglementaires": 4,
    "Guides d'information": 4,
    "Démarches administratives": 3,
    "Organisation et calendriers": 3,
    "Formulaires à remplir": 2
  }
}
```

Les nombres illustrent le corpus initial. Ils proviennent maintenant du **catalogue ChromaDB canonique**, pas des compteurs du registre : une fiche par contenu vérifiable, `nb_chunks` passages de ses sources canoniques, sans recompter les copies regroupées. `status: "ok"` signifie que l'API et l'index sont accessibles, pas qu'Ollama répond. Un index absent/inaccessible donne `200` avec `status: "index_indisponible"`, `index_disponible: false`, `erreur_index` explicite et compteurs à zéro **non interprétables comme un index vide**. Les routes de catalogue renvoient alors `503`.

L'état du moteur est vérifié sans génération par un ping `GET /api/tags` d'Ollama (délai ~2 s maximum, adresse configurable par `OLLAMA_BASE_URL`) : `ollama_disponible` est `false` quand le serveur ne répond pas ; `modele_llm_present` vaut `true` si `modele_llm` figure dans les modèles installés, `false` si la liste est lisible sans lui, `null` si elle est illisible. La sidebar et le tableau de bord affichent cet état (« Prêt », « Modèle absent », « Injoignable », « À vérifier »).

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
  "document_id": "identifiant_opaque_du_document",
  "display_name": "guide.txt",
  "duplicate": false,
  "categorie": "Guides d'information",
  "indexe": true,
  "nb_chunks": 1,
  "validation_manuelle": true
}
```

Utiliser `source_file` comme filtre fichier de `/api/query` ou `/api/search`, pas le seul nom d'origine. `document_id` est l'identité opaque de la fiche, distincte de `file_id` (upload) et des identifiants des passages. Le nom visible est `display_name` ; il peut être modifié sans renommer cette référence interne.

Pour un réimport de contenu identique, `duplicate: true` signale la réutilisation de la fiche et des vecteurs existants. `document_id` et `source_file` désignent alors le document déjà indexé, et `nb_chunks` son nombre de passages, pas un nombre ajouté. La catégorie validée est appliquée à la fiche existante, sans doublon. Les confirmations concurrentes identiques sont vérifiées de nouveau sous verrou avant l'écriture.

La catégorie choisie par l'utilisateur est prioritaire sur la suggestion et sur l'avertissement de domaine. Le registre conserve `validation_manuelle: true` et, lorsqu'elle existe, `classification_initiale` avec l'évaluation d'origine. Un document signalé hors domaine puis confirmé suit l'indexation normale et n'est pas exclu des recherches ou du RAG. Les passages pertinents peuvent être utilisés, sans transformer leur contenu externe en règle universitaire.

Une indexation impossible donne une confirmation `200` avec `indexe: false`, `nb_chunks: 0` et un message précisant que le document n'est pas encore utilisable. L'utilisateur peut réessayer la confirmation après réparation du moteur, sans reclassement automatique imposé. Les nouveaux essais du même upload réutilisent le contenu indexé au lieu de le dupliquer. Un premier ajout confirmé peut initialiser la collection ChromaDB absente ; une simple lecture ne crée jamais de collection de secours.

Erreurs de requête : `400` (catégorie ou identifiant invalide), `404` (upload temporaire absent). Une confirmation sans ancien fichier d'analyse reste autorisée.

## `POST /api/query`

Corps JSON :

```json
{
  "question": "Quelles sont les règles de prêt à la bibliothèque ?",
  "n_results": 4,
  "category": "Textes réglementaires",
  "source_file": "06_reglement_bibliotheque.txt",
  "hybrid": true,
  "min_similarity": 0.30,
  "history": [
    {"role": "user", "content": "Quelles sont les conditions pour renouveler ma bourse ?"},
    {"role": "assistant", "content": "La moyenne minimale est de 12/20 [Source : 02_guide_bourses.txt]…"}
  ]
}
```

`question` est obligatoire (1–2000 caractères). `n_results` est facultatif (1–20, défaut 4); `category` et `source_file` sont facultatifs et peuvent être combinés. La catégorie doit être l'une des cinq valeurs retournées par `/api/categories`, ou un ancien alias reconnu. La réponse utilise le nouveau libellé.

Deux réglages facultatifs pilotent la récupération (absents ou `null` : réglage serveur) :
- `hybrid` (booléen, défaut serveur activé) : recherche hybride qui combine le classement vectoriel et un classement lexical BM25. Les passages à termes exacts (montants, numéros d'article, dates) remontent mieux ; les passages venus du seul classement lexical ont `similarite: null`. La page **Questions** propose la même bascule.
- `min_similarity` (nombre entre 0 et 1, défaut serveur 0.30) : seuil de similarité cosinus en dessous duquel un extrait n'est ni généré ni renvoyé. `0` désactive le filtrage. Sur un index sans métrique cosinus, le seuil n'est pas applicable.

`history` (facultatif, 8 messages maximum) : conversation précédente, chaque message avec `role` (`user` ou `assistant`) et `content` (1–2000 caractères). Une question de suivi (« Et pour les bourses ? ») est alors réécrite par le modèle en question autonome avant la recherche ; cette réécriture échoue silencieusement en cas de panne (retour à la question brute) et ajoute une latence d'un appel local. La conversation sert aussi à la génération, sans jamais remplacer les extraits comme source des règles. Sans `history`, le comportement est inchangé.

Réponse `200` :

```json
{
  "question": "...",
  "reponse": "...",
  "question_reformulee": "Quelles sont les règles de prêt à la bibliothèque universitaire ?",
  "sources": [
    {"document_id": "identifiant_opaque_du_document", "display_name": "06_reglement_bibliotheque.pdf", "fichier": "06_reglement_bibliotheque.txt", "categorie": "Textes réglementaires", "extrait": "...", "page": 3, "page_end": 3, "similarite": 0.62}
  ],
  "filtre": "catégorie=Textes réglementaires + fichier=06_reglement_bibliotheque.txt",
  "temps_ms": 1234.5,
  "nb_chunks_trouves": 2,
  "nb_chunks_utilises": 2,
  "mode_recherche": "hybride",
  "seuil_similarite": 0.3
}
```

`question_reformulee` est `null` sans historique ou si la réécriture n'a rien apporté ; c'est la question effectivement utilisée pour la recherche.

La réponse peut être partielle : l'assistant restitue les éléments établis et précise les points non renseignés dans les extraits consultés. Les faits documentaires citent leur fichier et, quand l'index connait la page de l'extrait, sa page (`[Source : fichier, p. X]`) ; les éventuelles explications générales d'un terme administratif sont signalées comme telles. `sources[].extrait` contient le texte entier du chunk récupéré, pour vérifier les affirmations. `page` / `page_end` valent `null` pour les extraits indexés sans frontière de page (anciens corpus, TXT simples). `nb_chunks_utilises` compte les extraits effectivement fournis au modèle après seuil.

Sans extrait exploitable dans le périmètre sélectionné (aucun trouvé ou tous sous le seuil), la route renvoie `200`, `sources: []`, `nb_chunks_trouves: 0` et un message invitant à reformuler ou à élargir les filtres. Cela ne constitue pas une vérification exhaustive de toute la base.

Erreurs : `400` (catégorie inconnue), `422` (question/corps invalide), `503` (pipeline RAG, ChromaDB, modèle local ou Ollama indisponible, ou génération vide). Une panne ne déclenche plus de recherche simulée dans le JSON des chunks et ne renvoie plus de réponse `[MOCK]`. Le message de l'erreur 503 distingue explicitement une indisponibilité technique d'une information manquante ; le détail technique reste dans les logs serveur.

## Recherche sémantique sans Ollama

### `GET /api/search/documents`

Retourne le **même catalogue canonique** que `/api/documents` : sources effectivement présentes dans ChromaDB, regroupées par contenu vérifiable, jamais une ligne par passage. Les anciens libellés de catégorie sont normalisés ; `?category=...` filtre la liste. Le registre complète les métadonnées et les empreintes, mais une entrée de registre sans passage indexé ne crée pas de fiche.

Les éléments ont le format décrit dans [Gestion des documents](#gestion-des-documents--crud), notamment `document_id`, `filename`, `display_name`, `categorie`, `chunks_count` et `revision`.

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
      "document_id": "identifiant_opaque_du_document",
      "display_name": "02_guide_bourses.pdf",
      "fichier": "02_guide_bourses.txt",
      "categorie": "Guides d'information",
      "extrait": "Texte intégral du passage récupéré…",
      "section": "2.2 La bourse sociale",
      "chunk_index": 3,
      "distance": 0.23,
      "similarite": 0.77,
      "page": 2,
      "page_end": 2
    }
  ],
  "nb_resultats": 1,
  "nb_documents": 1,
  "temps_ms": 42.5,
  "filtre": "catégorie=Guides d'information + fichier=02_guide_bourses.txt"
}
```

- Une seule source canonique est interrogée par groupe de contenu ; les anciens alias regroupés restent acceptés comme filtres. Les passages sont triés par distance croissante et dédoublonnés par identité documentaire et indice de chunk ; `chunk_index` est basé sur zéro. La page regroupe ensuite les passages d'une même source, en conservant l'ordre du meilleur passage de chaque document. `page` / `page_end` valent `null` si l'extrait n'a pas de frontière de page indexée ; l'exploration sémantique n'applique ni seuil ni classement lexical (voir `POST /api/query`).
- `similarite = 1 - distance`, bornée à [−1, 1], **uniquement** si les métadonnées de l'index déclarent la métrique `cosine`. Sinon elle vaut `null` et la distance brute reste disponible. Ce score n'est pas une probabilité d'exactitude ni une classification du domaine du document.
- Une recherche sémantique renvoie les voisins les plus proches ; elle ne garantit pas leur pertinence absolue, même pour une demande hors sujet.
- Aucun passage dans le périmètre donne `200`, `resultats: []`, `nb_resultats: 0`, `nb_documents: 0`. Un filtre fichier devenu obsolète ne recherche pas dans les autres fichiers.
- Les ressources sont chargées à la demande, mais ni les résultats ni le catalogue des sources ne sont mis en cache : les nouvelles indexations sont visibles au prochain appel.
- Erreurs : `400` (catégorie inconnue), `422` (saisie invalide), `503` (index, modèle d'embedding ou moteur de recherche indisponible). Aucun appel au LLM ni repli sur des résultats simulés.

## Gestion des documents — CRUD

Routes persistantes de `src/api/routes/documents.py`, utilisées par la page **Gestion des documents**. Pas de stockage de démonstration en mémoire. L'application est locale et ne fournit pas d'authentification / permissions multi-utilisateur ; ne pas l'exposer publiquement sans contrôle d'accès adapté.

### Créer : `/api/upload`, puis `/api/confirm`

Ces deux routes décrites ci-dessus assurent le dépôt, l'analyse et la validation humaine avant indexation. Aucun second parcours de création ne contourne la confirmation ou l'avertissement de domaine.

### `GET /api/documents?category=...`

Liste indexée canonique ; une collection vide donne `[]`, un index absent/inaccessible donne `503`. Les cinq catégories et les anciens alias sont acceptés ; une catégorie inconnue donne `400`.

Chaque élément contient :

| Champ | Signification |
| --- | --- |
| `document_id` | Identité opaque de 32 caractères, stable au renommage et au remplacement |
| `filename` | Source interne canonique, utilisable comme filtre fichier ; peut changer au remplacement |
| `display_name` | Nom visible dans toutes les pages, sans préfixe d'upload par défaut |
| `categorie` | Catégorie actuelle des passages indexés, normalisée |
| `date_ajout`, `date_modification` | Date d'ajout et date/heure de la dernière modification lorsqu'elle est connue |
| `type_original` | Format original connu : PDF, DOCX, TXT… |
| `chunks_count` | Nombre réel de passages de la source canonique, pas une valeur déclarée dans le registre |
| `copies_count` | Nombre de sources **indexées** vérifiées et regroupées ; n'inclut pas un réimport évité |
| `original_available`, `original_name` | Disponibilité réelle et nom de l'original, ou référence connue |
| `revision` | Empreinte de révision à retransmettre pour modifier, remplacer ou supprimer |

Le regroupement utilise des empreintes binaires, du texte normalisé ou des passages identiques, ainsi que les identités persistées par l'application. Jamais le seul nom / préfixe numérique. Deux contenus différents sous le même nom restent distincts. Si un ancien original manque et que les passages ne correspondent pas, le service ne devine pas qu'il s'agit d'un doublon.

### `GET /api/documents/{document_id}?offset=0&limit=5`

Renvoie les champs ci-dessus, plus `sources` (références internes regroupées), `validation_manuelle`, `classification_initiale` lorsque disponible et `passages: [{"chunk_index": 0, "section": "...", "texte": "..."}]`. `offset` ≥ 0 ; `limit` de 1 à 20. La pagination porte sur les passages canoniques, ordonnés par indice. Une fiche supprimée ou non indexée donne `404`, même si une ancienne entrée de registre existe.

### `GET /api/documents/{document_id}/download?format=original`

- `format=original` (défaut) : octets du fichier original, vrai type MIME, `Content-Disposition: attachment` avec nom UTF-8. `404` si l'original n'est plus disponible ; le texte de l'index n'est jamais présenté comme cet original.
- `format=text` : export TXT des passages canoniques, avec numérotation. Les éventuels recouvrements de découpage sont conservés ; il ne s'agit pas d'une reproduction byte pour byte de l'original.
- `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`. Les fichiers sont lus sous le même verrou que les mutations ; aucun chemin local n'est accepté dans la requête.

### `PATCH /api/documents/{document_id}`

Corps JSON, tous les champs éditables sont transmis par le formulaire :

```json
{
  "display_name": "Guide des bourses 2026",
  "categorie": "Guides d'information",
  "revision": "<copier la révision de 64 caractères renvoyée par la fiche>"
}
```

Le nom, après retrait des espaces périphériques, contient 1 à 160 caractères, sans séparateur de chemin ni caractère de contrôle. Les anciens alias de catégorie sont normalisés. La révision illustrée est à remplacer par la vraie valeur retournée par le serveur.

Réponse `200` : fiche mise à jour. L'opération change les métadonnées de tous les passages et les entrées liées du registre, sans recalcul des vecteurs ni appel au modèle local. Le nom reste un libellé d'affichage, pas un renommage arbitraire du fichier sur disque.

### `PUT /api/documents/{document_id}/content`

Corps JSON : `file_id` du nouveau fichier passé par `/api/upload`, `categorie` explicitement validée et `revision` actuelle de la fiche. Même format de succès que `/api/confirm`, avec `document_id` conservé. Les passages et leurs vecteurs sont préparés **avant** de retirer l'ancienne version ; si le texte est identique, les vecteurs existants sont réutilisés. Le nom personnalisé est conservé ; si le nom visible était simplement celui de l'original, il suit le nouveau fichier.

Après réussite, l'ancienne source et ses copies regroupées quittent ChromaDB, le registre, les chunks préparés et les fichiers gérés. Seul le nouveau contenu est utilisé. Les anciens filtres fichier supprimés donnent un résultat vide, pas des passages d'un autre fichier. Un contenu déjà détenu par une autre fiche donne `409` sans écrasement ; un remplacement par le même contenu réutilise les vecteurs **et remplace effectivement le fichier original téléchargeable**, même si son format ou sa mise en page change.

Un échec de préparation ou une erreur récupérable pendant la mutation donne `503` et conserve/restaure l'ancienne version. Contrairement à une création en attente d'indexation, ce n'est pas une réussite `200` avec un faux nouveau contenu disponible.

### `DELETE /api/documents/{document_id}?revision=...`

La révision est obligatoire. L'interface demande aussi une case de confirmation avant l'envoi. Réponse `200` :

```json
{
  "status": "success",
  "document_id": "identifiant_opaque_du_document",
  "message": "Document supprimé de l'index, du registre et des fichiers gérés.",
  "nb_chunks_supprimes": 5,
  "nb_copies_supprimees": 1
}
```

Toutes les sources indexées regroupées et les copies liées non indexées sont retirées, avec leurs originaux / analyses d'upload / textes préparés gérés par l'application. Un fichier encore référencé par une autre fiche est conservé ; un TXT homonyme n'est pas pris pour l'original d'un PDF. Les chunks préparés sont supprimés pour ne pas réintroduire les sources à la prochaine ingestion. La suppression vaut aussi pour les documents du corpus initial : sauvegarder `data/` avant utilisation. Elle ne modifie pas les anciens messages de conversation, seulement les futures lectures/recherches/réponses.

### Concurrence et erreurs

- `400` : nom ou catégorie invalide ; `413` : upload > 20 Mo ; `422` : corps / pagination invalide ou fichier inexploitable.
- `404` : document non indexé, supprimé, upload absent ou original indisponible.
- `409` : révision obsolète ou contenu de remplacement déjà indexé dans une autre fiche. Recharger, vérifier, puis soumettre à nouveau ; ne pas réessayer automatiquement avec une révision inventée.
- `503` : index / embeddings / stockage indisponible, ou mutation annulée et compensée après erreur récupérable.
- `500` explicite en cas d'échec de la restauration elle-même ; les fichiers de secours locaux sont conservés et `logs/app.log` précise l'incident. Ne pas poursuivre les écritures avant résolution.

Les écritures utilisent un verrou local inter-processus (`filelock`) et des remplacements atomiques des JSON. Les mutations compensent les échecs récupérables sur ChromaDB et les fichiers concernés ; ce n'est pas une transaction distribuée garantie contre un arrêt brutal du processus ou une coupure électrique. Les dossiers locaux de compensation et le verrou sont ignorés par Git. Une reconstruction du corpus qui effacerait des uploads/remplacements est refusée ; ne pas employer `--rebuild` comme bouton d'actualisation.

## `GET /api/categories`

Renvoie `{"categories": {<catégorie>: {"nb_documents": ..., "documents": [...] }}, "total_documents": ...}` depuis **le même catalogue indexé et dédoublonné**. `documents` contient les sources canoniques. Un registre contenant des entrées sans vecteurs ne gonfle plus les totaux. Le tableau de bord utilise cette route, `/api/documents` et `/api/health` pour rester cohérent avec les filtres de recherche et la gestion.

Les erreurs FastAPI de validation sont typiquement `{"detail": [...]}` (422). Les erreurs de route utilisent `{"erreur": "...", "status_code": ...}` ; un client doit aussi tolérer `detail` et ne pas supposer que ce champ est toujours une chaîne.
