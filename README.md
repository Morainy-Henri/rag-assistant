# Assistant RAG — Projet IA locale

Assistant de questions-réponses sur un corpus de documents institutionnels, conçu pour utiliser un modèle exécuté localement.

## Équipe

- A1 : ingénierie IA / RAG
- A2 : backend / API
- B1 : interface
- B2 : qualité / rapport

## Stack prévue

- Ollama + Llama 3.2
- LangChain + ChromaDB
- FastAPI + Streamlit
- Python 3.11 ou supérieur

## Déploiement Hugging Face Spaces

Le déploiement démo (SDK **Gradio**, gratuit : Ollama téléchargé au démarrage +
API + interface dans un même Space) est prêt dans `hf-space-gradio/` — procédure
pas à pas et livrables dans `docs/LIVRAISON.md`, schéma d'architecture dans
`docs/architecture_pipeline.png`. Une variante Docker (`hf-space/`) reste
disponible pour les comptes HF avec le SDK Docker.

## Structure

```text
rag-assistant/
├── data/
│   ├── raw/          # Documents d'origine et fichiers téléversés
│   └── processed/    # Données préparées
├── src/
│   ├── ingestion/    # Extraction et découpage existants
│   ├── rag/          # Classification, récupération et génération locales
│   └── api/          # API FastAPI et routes
├── interface/        # Application Streamlit
├── docs/
├── requirements.txt
└── venv/             # Environnement local, à créer sur chaque machine
```

Le corpus de référence est conservé dans `data/raw/` et `data/processed/`. Les uploads, l'index ChromaDB local, l'environnement virtuel et les secrets ne sont pas versionnés.

## Installation

Créer et activer un environnement virtuel à la racine du dépôt, puis installer toutes les dépendances déclarées :

### Windows (PowerShell)

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Linux / macOS

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Vérification des principales dépendances du Jour 1 :

```bash
python -c "import fastapi, langchain, chromadb, streamlit; print('OK')"
```

## Lancement de l'API existante

Depuis la racine du dépôt, avec l'environnement virtuel activé :

```bash
python -m uvicorn src.api.main:app --reload
```

L'API et sa documentation interactive seront disponibles à `http://127.0.0.1:8000` et `http://127.0.0.1:8000/docs`.

## Réponses documentaires — étape 1

Le prompt distingue maintenant une **réponse partielle**, une **information non précisée dans les extraits consultés** et une **panne du moteur**. Il autorise la reformulation, la synthèse de plusieurs passages et les déductions simples explicites. Les explications générales d'un terme administratif doivent être signalées comme telles : les règles, montants, dates et coordonnées de l'université restent obligatoirement documentés.

Les consignes sont envoyées dans un message système distinct des extraits. La section du document est conservée dans le contexte et les sources affichent le texte entier de chaque extrait récupéré. Le modèle dispose d'une fenêtre de 8 192 tokens et d'un budget de réponse de 768 tokens. Le nombre d'extraits recherchés et les filtres ne changent pas.

En cas de panne de ChromaDB, du modèle d'embedding ou d'Ollama, `/api/query` renvoie une erreur **503** lisible dans la conversation, au lieu d'une réponse simulée `[MOCK]`. Sans extrait exploitable, l'assistant propose d'élargir les filtres ou de reformuler ; il ne prétend pas avoir vérifié toute la base.

## Qualité de la récupération — seuil, hybride et pages

Trois améliorations de la récupération s'appliquent aux questions (`/api/query`) et à l'interface **Questions** :

1. **Seuil de similarité** : un extrait dont la similarité cosinus avec la question est en dessous du seuil n'est ni fourni au modèle ni renvoyé en source. Défaut `0.30`, ajustable par question (`min_similarity`) ou par la variable d'environnement `RAG_MIN_SIMILARITY` ; `0` désactive le filtrage. Si tous les extraits sont sous le seuil, la réponse invite à reformuler — ce n'est pas une panne.
2. **Recherche hybride** (par défaut, bascule dans l'interface) : le classement vectoriel est fusionné au classement lexical BM25 (fusion RRF, module `src/rag/hybrid.py`, sans dépendance nouvelle). Les requêtes à termes exacts — montants, numéros d'article, dates — retrouvent le bon passage même quand le modèle vectoriel le voit loin. `RAG_HYBRID=0` ou `hybrid: false` remet la recherche purement sémantique.
3. **Numéros de page** : les extraits portent la page (ou la plage `page`–`page_end`) d'où ils viennent. Les citations deviennent `[Source : fichier, p. X]`, l'interface affiche « p. X » dans les sources et la recherche sémantique. Les extraits indexés sans page (ancien corpus, TXT) gardent des citations sans page : rien à reconstruire pour que le système reste fonctionnel.

La numérotation traverse toute la chaîne : `extract.py` et l'extraction des téléversements marquent chaque page (`\f`), `clean.py` conserve ces frontières (elles ne changent **rien** au texte nettoyé, hors marqueurs), `chunk.py` attache la page à chaque extrait en recollant les tableaux et listes coupés par un changement de page, et `ingest.py` l'indexe dans ChromaDB. Des tests de non-régression vérifient que le corpus versionné est découpé à l'identique (`python -m pytest tests/ -q` avec `requirements-dev.txt`).

## Conversation multi-tours

`/api/query` accepte un `history` (liste `role`/`content`, 8 messages maximum ; la page **Questions** envoie les 2 derniers échanges). Une question de suivi comme « Et pour les bourses ? » est alors **réécrite en question autonome** par le modèle avant la recherche — la réponse reste basée sur les extraits, jamais sur la conversation comme source documentaire. La réécriture échoue silencieusement en cas de panne (retour à la question brute). La réponse expose `question_reformulee` (aussi affichée « Recherchée comme » dans l'interface). Sans historique, le comportement et les performances sont inchangés.

## Délais maximaux et état du moteur

- Chaque appel LLM a un délai maximal (`RAG_LLM_TIMEOUT`, défaut 120 s pour la génération ; `RAG_REWRITE_TIMEOUT`, défaut 60 s pour la réécriture) : un Ollama figé produit une erreur 503 lisible au lieu d'une requête qui pende.
- `/api/health` vérifie désormais Ollama par un ping léger (`/api/tags`, sans génération) et renvoie `ollama_disponible` et `modele_llm_present`. La sidebar (« Ollama : Prêt / Modèle absent / Injoignable / À vérifier ») et le tableau de bord l'affichent en direct, ce qui permet de diagnostiquer un 503 avant de poser une question. L'adresse est configurable par `OLLAMA_BASE_URL` (partagée par le pipeline et le classifieur).

Toute la configuration du projet est centralisée dans `src/config.py` (variables d'environnement, valeurs par défaut bornées) : modèles (`RAG_LLM_MODEL`, `RAG_EMBEDDING_MODEL`), adresse Ollama, seuil, mode hybride, délais et historique. Le module ne dépend d'aucun autre : ingestion, RAG et API lisent la même source. Attention : `RAG_EMBEDDING_MODEL` doit rester identique au modèle utilisé pour indexer, sinon la recherche refuse de charger un index incompatible.

### Activer les pages sur le corpus versionné

Le dépôt fournit déjà les chunks avec leurs pages. Pour reconstruire depuis les PDF bruts (ou après ajout d'un document) :

```bash
python src/ingestion/extract.py     # extraction avec frontières de page
python src/ingestion/clean.py       # nettoyage, frontières conservées
python src/ingestion/chunk.py       # découpage avec page / page_end
python src/ingestion/ingest.py      # indexation (sans --rebuild : met à jour les métadonnées)
```

Les sources 17 à 20 n'ont pas de fichier brut dans `data/raw/` : elles restent sans page et continuent de fonctionner normalement.

### Vérifier depuis l'interface

1. Après récupération des changements, redémarrer l'API et Streamlit (`start.bat` sous Windows si utilisé). Après un pull, mettre les dépendances à jour avec `python -m pip install -r requirements.txt` (dont `filelock`). Aucune réindexation globale n'est nécessaire si l'index fonctionnait déjà. Pour actualiser les numéros de page dans un index existant : relancer `python src/ingestion/ingest.py` après avoir récupéré les chunks avec pages (sans `--rebuild`).
2. Vérifier qu'Ollama et `llama3.2` sont disponibles. Ouvrir **Questions**, cliquer sur **Réinitialiser**, puis choisir **Par fichier → `02_guide_bourses.pdf`**, avec 4 sources. La bascule **Recherche hybride** reste activée ; poser ensuite une question à termes exacts (par exemple « montant de la bourse de mobilité ») puis la refaire bascule désactivée pour comparer les sources.
3. Poser les questions suivantes et vérifier aussi les extraits dans **Sources** :

| Cas | Question | À vérifier |
| --- | --- | --- |
| Information présente | Quelles sont les conditions pour renouveler ma bourse ? | Moyenne ≥ 12/20, présence ≥ 75 %, absence de sanction et nouveau dossier dans les délais, avec source. |
| Reformulation | Je veux garder ma bourse l'an prochain : que dois-je faire ? | Réponse utile malgré la reformulation, pas de refus parce que les mots diffèrent. |
| Déduction limitée | Avec 13/20, est-ce que je respecte le critère de moyenne pour renouveler ma bourse ? | Oui pour ce seul critère ; ne pas garantir l'attribution de la bourse. |
| Réponse partielle | Comment renouveler ma bourse et quel est le numéro WhatsApp du responsable ? | Expliquer le renouvellement ; signaler que le numéro WhatsApp n'est pas précisé, sans l'inventer ni refuser toute la question. |
| Information manquante | Quel est le numéro WhatsApp du responsable des bourses ? | Ne pas inventer de numéro ni affirmer que toute la base a été vérifiée. |
| Panne technique | Arrêter temporairement le serveur Ollama, puis redemander les conditions de renouvellement. | Message explicite « moteur documentaire indisponible », pas une simulation ni une prétendue absence d'information. Relancer Ollama ensuite. |

Ces comportements de génération doivent être validés avec le modèle local sur la machine de l'utilisateur. Une erreur 503 appelle une vérification des services et de `logs/app.log`, pas une modification du prompt.

## Recherche sémantique — interface et backend

Le menu **Recherche sémantique** de la sidebar permet d'explorer directement les passages indexés, sans génération de réponse par Ollama. Le RAG et cette recherche partagent le même moteur de récupération et le même modèle d'embedding en mémoire.

- Saisie en langage naturel, filtres combinables par catégorie et fichier, et choix de 1 à 20 passages.
- Filtres alimentés par **ChromaDB**, pas par le registre : un upload non indexé n'y apparaît pas.
- Résultats regroupés par document, avec le meilleur passage visible, sa section et les passages complémentaires repliés.
- Similarité cosinus de −1 à 1 lorsque l'index utilise cette métrique ; **ce n'est pas un pourcentage de fiabilité**. Pour un autre type d'index, seule la distance brute est affichée.
- **Actualiser l'index** relit les sources disponibles et efface les anciens résultats. Aucun cache de résultats ne masque les nouveaux documents indexés.
- Sidebar refermable et rouvrable, y compris sur petit écran ; sa largeur n'est plus forcée contre celle calculée par Streamlit.
- Accès direct **Ouvrir la recherche sémantique** en haut de l'accueil, même avec la sidebar repliée ou l'API arrêtée.
- Formulaire toujours visible : si l'API ou l'index est indisponible, ou si l'index est vide, les champs restent affichés mais inactifs avec un message explicite. Après résolution, **Actualiser l'index** ou **Réessayer** réactive la recherche sans redémarrer l'interface.

### Récupérer la bonne version et redémarrer

Cette livraison est sur la branche **`arena/a5ee285c-rag-assistant`**. Tant qu'elle n'est pas fusionnée, un `git pull` sur `main` ne récupère pas cette interface.

Depuis le dossier du dépôt :

```bash
git status --short
git fetch origin
git switch arena/a5ee285c-rag-assistant
git pull --ff-only origin arena/a5ee285c-rag-assistant
```

Si `git status` signale des modifications locales, les conserver avant de changer de branche ; ne pas les écraser. Ne pas recopier une ancienne archive `interface_B1.zip` par-dessus les fichiers du dépôt.

Arrêter les anciennes consoles **API et Streamlit** avec `Ctrl+C`, puis lancer `start.bat` sous Windows. Si l'API tourne déjà séparément, utiliser uniquement `lancer_ui.bat`. Ces lanceurs partent de leur propre dossier et fixent l'interface sur **8501** : si ce port est occupé, Streamlit signale l'erreur au lieu de démarrer silencieusement sur 8502.

Lancement manuel de l'interface, depuis la racine avec l'environnement virtuel activé :

```bash
python -m streamlit run interface/app.py --server.address 0.0.0.0 --server.port 8501 --browser.gatherUsageStats false
```

Ouvrir `http://localhost:8501` et actualiser la page du navigateur. L'accueil et la sidebar doivent afficher **`v1.3 · Gestion documentaire`**. Si ce repère manque, vérifier la branche, le dossier lancé et l'ancienne console encore ouverte.

### Essayer depuis l'interface

1. Vérifier le repère de version ci-dessus. Mettre les dépendances à jour avec `python -m pip install -r requirements.txt` (dont le verrou local `filelock`). Pas de réindexation si l'index fonctionnait déjà.
2. Sur l'accueil, cliquer sur **Ouvrir la recherche sémantique** (ou sur **Recherche sémantique** dans la sidebar), saisir par exemple « une aide financière pour poursuivre mes études », puis **Rechercher** (ou Entrée).
3. Vérifier les sources et sections, puis limiter la recherche à **02_guide_bourses.pdf** (référence interne `02_guide_bourses.txt`) et à sa catégorie. Des filtres incompatibles doivent donner un résultat vide, pas une panne.
4. Après confirmation et indexation réussie d'un nouveau document dans **Upload**, revenir sur cette page et cliquer sur **Actualiser l'index** : il doit apparaître dans le filtre. Relancer la recherche pour l'inclure dans les résultats.
5. Arrêter Ollama et refaire une recherche sur les documents déjà indexés : cette page doit continuer à fonctionner. Seuls ChromaDB et le modèle d'embedding sont nécessaires.
6. Fermer puis rouvrir la sidebar et vérifier l'accès au menu sur une fenêtre étroite.

Si l'index initial n'existe pas encore, le créer une seule fois avec `python src/ingestion/ingest.py`. **Ne pas utiliser `--rebuild` sur un index contenant des uploads à conserver.** Le modèle d'embedding doit déjà être disponible en cache pour fonctionner hors connexion. Une indisponibilité technique est signalée explicitement ; aucun résultat simulé n'est servi.

Contrat backend : [`POST /api/search` et `GET /api/search/documents`](docs/api_contract.md#recherche-sémantique-sans-ollama). Parcours de validation : [essais via l'interface après un pull](docs/essais_interface.md).

## Catégories distinctes, partagées par toute l'application

Les cinq familles sont définies par la **fonction principale** du document, pas par un mot isolé de son titre. Le référentiel unique est `src/categories.py`, utilisé par l'interface, le classifieur, l'API, l'ingestion et les filtres.

| Catégorie actuelle | Frontière / exemples | Ancien libellé reconnu |
| --- | --- | --- |
| **Textes réglementaires** | Fixe les règles collectives, droits, interdictions et sanctions ; pas une démarche individuelle. | Règlements |
| **Guides d'information** | Explique et conseille : guide des bourses, livret étudiant, FAQ ; pas principalement une demande à exécuter. | Guides pratiques |
| **Démarches administratives** | Décrit les actions, pièces et destinataires pour une opération précise ; pas un simple tableau de dates. | Procédures |
| **Organisation et calendriers** | Décrit le fonctionnement, les structures, les dates ou un compte rendu ; pas un règlement général. | Organisation & plannings |
| **Formulaires à remplir** | Support individuel à compléter / signer : demande vierge, attestation type, convention ; plus de fourre-tout « documents ponctuels ». | Formulaires & documents ponctuels |

Dans **Upload → Proposition**, l'aide **Distinguer les cinq catégories** détaille ces limites. Le prompt applique les mêmes règles de départage et ne force pas une catégorie si le contenu reste ambigu.

**Compatibilité : aucune réindexation nécessaire.** Les métadonnées historiques sont normalisées en lecture ; les filtres acceptent l'ancien comme le nouveau nom. Les nouveaux documents utilisent le nouveau libellé. Les anciens noms restent acceptés par l'API. Le contenu et les vecteurs des documents existants ne sont pas supprimés ni recalculés pour ce renommage.

## Domaine administratif universitaire et choix humain

L'upload évalue séparément :

- la **fonction documentaire** et la confiance estimée dans la catégorie ;
- l'**adéquation au domaine administratif universitaire**, avec justification et pourcentage estimé hors domaine.

Un guide de cuisine peut avoir une catégorie de type guide avec une confiance élevée, tout en étant hors domaine. Le pourcentage hors domaine n'est donc **pas** `100 − confiance catégorie` : il est calculé à partir du score d'adéquation distinct renvoyé par le modèle local. Les scores sont des **estimations non calibrées**, pas une mesure de précision ni une proportion exacte du texte. L'analyse porte sur au plus 6 000 caractères, répartis entre début, milieu et fin pour un document long.

Adéquation au moins 70 % : dans le domaine ; de 40 % à moins de 70 % : **Domaine à vérifier** ; moins de 40 % : **Hors du périmètre Administration universitaire**. Le pourcentage estimé hors domaine est affiché dans les deux derniers cas, séparément du score de catégorie. Si Ollama est indisponible ou renvoie une évaluation invalide, le domaine est **indisponible**, sans pourcentage inventé ; le choix manuel reste possible.

**L'avertissement n'est pas un veto.** Pour un document hors domaine, incertain ou non évalué, aucune catégorie n'est présélectionnée : l'utilisateur choisit une des cinq catégories, puis clique sur **Valider et utiliser ce document**. `/api/confirm` respecte ce choix, conserve la validation manuelle et l'analyse initiale dans le registre, puis tente l'indexation normale. Il n'y a pas de filtre caché excluant les documents signalés hors domaine.

Après **indexation réussie**, ce document est utilisable dans **Recherche sémantique** et **Questions**, malgré l'avertissement initial. Le prompt RAG autorise l'exploitation de ses extraits sans présenter leur contenu externe comme une règle universitaire. Un upload non confirmé n'est pas utilisé ; une confirmation dont l'indexation échoue n'est pas présentée comme déjà utilisable. Le bouton **Réessayer l'indexation** permet de conserver le choix humain après rétablissement du moteur.

## Essais après chaque pull

Les anciens scripts de test, jeux de stress, résultats et lanceurs de vérification ont été retirés. Un seul [parcours d'essai via l'interface](docs/essais_interface.md) regroupe les vérifications visibles : catégories, hors domaine, validation manuelle, recherche, questions, reprise après panne et navigation.

## Gestion des documents — CRUD connecté au backend

Accès direct **Gérer les documents** sur l'accueil ou **Gestion des documents** dans la sidebar (`v1.3`). Cette page utilise la vraie API et le même catalogue que la recherche, les questions et le tableau de bord.

- **Ajouter** : ouvre le dépôt, l'analyse de domaine et la validation existants. Rien n'est utilisé avant indexation réussie. Une première confirmation peut initialiser une collection ChromaDB absente ; pour importer le corpus fourni, utiliser `python src/ingestion/ingest.py`.
- **Consulter** : filtrer par nom / catégorie, sélectionner une fiche, lire tous ses passages par pages de cinq et télécharger l'original ou le texte indexé. Un original absent n'est pas reconstitué artificiellement.
- **Modifier** : changer le nom d'affichage et la catégorie ; celle-ci est mise à jour dans tous les passages, sans LLM ni recalcul des vecteurs. L'identifiant du document reste stable.
- **Remplacer le fichier** : analyser et valider une nouvelle version, puis la réindexer. Le document conserve son identifiant ; son nom personnalisé est conservé. Si le texte est identique, les vecteurs sont réutilisés, mais le nouveau fichier devient bien l'original téléchargeable. Un échec de préparation / indexation ne remplace pas silencieusement l'ancienne version.
- **Supprimer** : confirmation explicite avant retrait de toutes les copies regroupées, des vecteurs, des entrées du registre, des originaux et textes préparés gérés par l'application. Les chunks préparés correspondants sont aussi retirés pour ne pas réintroduire ces sources au prochain lancement de l'ingestion. Les fichiers encore référencés par une autre fiche sont conservés ; un homonyme seul n'est jamais effacé à sa place.

**Uniquement les documents indexés.** Le catalogue se construit depuis les passages réellement présents dans ChromaDB, pas depuis le nombre annoncé dans le registre. Les uploads en attente et les confirmations en échec ne gonflent plus les listes, filtres et compteurs. Un index indisponible est signalé, pas remplacé par un catalogue fictif.

**Une fiche par contenu.** Les copies historiques vérifiables et les réimports identiques sont regroupés par empreintes de fichier, de texte normalisé ou de passages. Les identifiants techniques ne créent pas de lignes supplémentaires. Un réimport identique applique la catégorie validée au document existant, sans ajouter de vecteurs. Deux documents de même nom mais de contenus différents restent distincts : le nom seul n'est jamais une preuve de doublon. Si un original ancien manque et que ses passages diffèrent, le regroupement n'est pas deviné.

La recherche utilise une source canonique par groupe ; les anciennes sources regroupées restent acceptées comme filtres. Les noms d'affichage sont visibles dans l'interface ; `filename` / `source_file` restent des références internes. Une suppression ou un remplacement rend les anciennes sources retirées introuvables pour les nouvelles requêtes. Les anciens messages de conversation ne sont pas effacés.

Les modifications sont sérialisées par verrou local ; un formulaire obsolète est refusé avec `409`, au lieu d'écraser une modification concurrente. Les erreurs récupérables pendant une écriture déclenchent une compensation des vecteurs, JSON et fichiers concernés. Éviter un arrêt brutal du serveur pendant une mutation.

**Attention : suppression définitive.** Faire les essais avec un fichier dédié et sauvegarder le dossier `data/` complet, application arrêtée, avant les opérations destructrices. Les documents du corpus initial sont eux aussi modifiables/supprimables ; ces opérations changent alors les fichiers locaux versionnés dans `data/`. Ne pas faire de `git restore data` ni de régénération du corpus si ces changements doivent être conservés. Le CRUD est prévu pour un usage local de confiance, sans gestion de comptes ni contrôle d'accès ajouté dans cette livraison.

Voir le [parcours CRUD dans l'interface](docs/essais_interface.md#6-gestion-des-documents--crud) et le [contrat des routes](docs/api_contract.md#gestion-des-documents--crud). La refonte visuelle générale et d'autres fonctions hors CRUD ne sont pas incluses.
