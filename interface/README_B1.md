# DocuClassif AI — Interface

Interface Streamlit connectée à l'API FastAPI locale, dédiée à l'administration universitaire. Pas de ressource graphique distante ni d'envoi de documents à un service cloud.

## Lancement

Depuis la racine, avec l'environnement virtuel activé :

```bash
# Backend ; Ollama est requis pour classer et rédiger les réponses.
python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000

# Interface, dans une autre console.
python -m streamlit run interface/app.py --server.address 0.0.0.0 --server.port 8501 --browser.gatherUsageStats false
```

Sous Windows : `start.bat` pour l'ensemble, ou `lancer_ui.bat` si l'API est gérée séparément. `DOCUCLASSIF_API_URL` règle l'adresse de l'API **vue du serveur Streamlit**, par défaut `http://127.0.0.1:8000`.

Après un pull : `python -m pip install -r requirements.txt` depuis la racine, puis redémarrer API et interface.

Repère actuel : **`v1.3 · Gestion documentaire`**. Si ce repère manque après un pull, vérifier la [branche et le redémarrage](../docs/essais_interface.md#1-récupérer-et-lancer-la-bonne-version). Ne pas recopier une ancienne archive ZIP.

## Pages

| Fichier | Rôle |
| --- | --- |
| `app.py` | Accueil, accès directs, état de l'API et cinq catégories |
| `pages/1_Upload.py` | Dépôt → extraction → catégorie et domaine → confirmation / indexation |
| `pages/2_Questions.py` | Conversation, filtres catégorie/fichier, sources intégrales |
| `pages/3_Dashboard.py` | Statistiques documentaires réelles et export CSV |
| `pages/4_Recherche_semantique.py` | Passages de l'index, sans génération par Ollama |
| `pages/5_Documents.py` | CRUD réel : consulter / télécharger, renommer, recatégoriser, remplacer et supprimer |

`nav.py` fournit la sidebar refermable/rouvrable ; `theme.py` et `assets/style.css` fournissent le style. `api_client.py` centralise les appels HTTP. `config.py` importe les catégories depuis le référentiel partagé `src/categories.py`.

## Catégories et validation

Les cinq catégories sont définies par leur fonction : **Textes réglementaires**, **Guides d'information**, **Démarches administratives**, **Organisation et calendriers**, **Formulaires à remplir**. L'aide **Distinguer les cinq catégories** précise les frontières. Les anciens libellés sont reconnus par le backend et les filtres, sans réindexation.

La confiance dans la catégorie est distincte de l'adéquation au domaine administratif universitaire. Le pourcentage hors domaine est une estimation non calibrée du modèle, pas une probabilité mesurée. L'extraction et la proposition signalent les cas hors domaine ou incertains.

**Un avertissement ne bloque pas la confirmation.** L'utilisateur choisit explicitement une catégorie, puis **Valider et utiliser ce document**. Après indexation réussie, ce document est disponible dans la recherche et les questions, même s'il avait été signalé hors domaine. Un upload en attente n'est pas utilisé. Le registre conserve l'analyse initiale et la validation manuelle.

Si le modèle ne répond pas, aucun score de domaine fictif n'est affiché ; le choix manuel reste possible. Si l'indexation échoue, le document est marqué non indexé, avec **Réessayer l'indexation** : la validation ne suffit pas à prétendre qu'il est déjà utilisable.

## Recherche et disponibilité

L'accueil comporte **Ouvrir la recherche sémantique**, même si la sidebar est repliée. Le formulaire reste visible mais inactif si l'API / l'index est indisponible ou vide ; **Actualiser l'index** relit les sources après résolution. Les filtres viennent uniquement de ChromaDB, les résultats sont regroupés par document canonique et la similarité n'est pas une probabilité d'exactitude.

Les questions utilisent les passages indexés et citent les extraits. Une panne du moteur est signalée, pas remplacée par une réponse simulée. Le tableau de bord lit les données exposées par l'API et n'invente pas de statistiques d'activité.

## Gestion documentaire connectée

**Gérer les documents** sur l'accueil et **Gestion des documents** dans la sidebar ouvrent la même page. Le catalogue contient uniquement les documents réellement indexés, regroupés par contenu vérifiable, jamais une ligne par chunk ou identifiant de copie. Les mêmes identités/noms/catégories alimentent les questions, la recherche et les statistiques.

- **Ajouter un document** réutilise le dépôt et la validation. **Gérer ce document** ouvre sa fiche après réussite.
- **Consulter** donne accès à tous les passages paginés et aux téléchargements originaux / texte indexé. Le navigateur ne reçoit pas l'adresse locale du backend : les octets transitent par le serveur Streamlit.
- **Modifier** permet de renommer et de changer la catégorie, sans recalcul des embeddings. **Remplacer le fichier** réutilise l'analyse de domaine et la confirmation, puis remplace les vecteurs et l'original (vecteurs réutilisés si le texte est identique) ; en cas d'erreur récupérable, l'ancienne version est conservée.
- **Supprimer** demande une confirmation explicite et retire toutes les copies regroupées ainsi que leurs données gérées. Cette action est définitive : utiliser un fichier d'essai dédié.
- Les écritures envoient la révision de la fiche : une modification concurrente déclenche un rechargement / conflit, pas un écrasement silencieux. Le choix reste attaché à l'identifiant, même si le nom change l'ordre alphabétique.

Mettre à jour les dépendances racine (notamment `filelock`). Pas de réindexation globale pour cette livraison. Sauvegarder `data/` avant les opérations destructrices ; l'application reste destinée à un usage local de confiance.

## Essais après un pull

Les anciens scripts de test ont été supprimés. Suivre le [parcours unique dans l'interface](../docs/essais_interface.md), notamment le cas hors domaine → validation manuelle → recherche / question.

Contrat backend : [`docs/api_contract.md`](../docs/api_contract.md).
