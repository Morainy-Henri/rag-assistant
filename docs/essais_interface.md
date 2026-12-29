# Essais via l'interface après un pull

Les anciens scripts, jeux de stress et résultats de test ont été retirés. Ce parcours unique sert à vérifier les changements visibles, avec vos modèles locaux et votre index réel.

## 1. Récupérer et lancer la bonne version

Depuis le dépôt, conserver d'abord les éventuelles modifications locales :

```bash
git status --short
git fetch origin
git switch arena/a5ee285c-rag-assistant
git pull --ff-only origin arena/a5ee285c-rag-assistant
```

Avec le bon environnement Python activé, exécuter `python -m pip install -r requirements.txt` pour inclure le verrou local `filelock`. Arrêter les anciennes consoles API et Streamlit, puis exécuter `start.bat` sous Windows. Si l'API est gérée séparément, la redémarrer puis lancer `lancer_ui.bat`. Ouvrir `http://localhost:8501` et actualiser le navigateur.

**Repère attendu : `v1.3 · Gestion documentaire`**, sur l'accueil et dans la sidebar. Les anciens noms de catégories sont reconnus ; ne pas reconstruire l'index pour les renommer.

Le modèle Ollama `llama3.2` est nécessaire pour les estimations et les réponses rédigées. ChromaDB et le modèle d'embedding local sont nécessaires pour indexer et rechercher. Si l'index n'existe pas encore, voir le README ; ne pas utiliser `--rebuild` sur des uploads à conserver.

## 2. Vérifier la distinction des catégories

Sur l'accueil, puis dans **Upload → Proposition → Distinguer les cinq catégories**, vérifier les définitions et les exemples :

| Document / fonction dominante | Catégorie attendue |
| --- | --- |
| Règlement des examens : droits, interdictions, sanctions | Textes réglementaires |
| Guide expliquant les aides et donnant des conseils | Guides d'information |
| Notice détaillant comment déposer une demande précise | Démarches administratives |
| Calendrier universitaire, organigramme ou compte rendu | Organisation et calendriers |
| Demande vierge avec identité, champs et signature | Formulaires à remplir |

Une date dans un guide ne suffit pas à en faire un calendrier. Un guide qui cite quelques étapes n'est pas forcément une démarche. Le titre seul ne décide pas : vérifier la fonction principale et corriger manuellement si nécessaire.

Dans **Recherche sémantique**, filtrer un document déjà indexé par sa nouvelle catégorie. Il doit rester trouvable, même si l'index avait été créé avec les anciens libellés. Vérifier aussi les filtres de **Questions** et les catégories du **Tableau de bord**.

## 3. Document administratif universitaire

1. Dans **Upload**, cliquer sur **Charger un exemple**, puis **Analyser le document**.
2. Dans l'extraction et la proposition, vérifier que l'adéquation au domaine est affichée séparément de la confiance dans la catégorie.
3. Vérifier la justification et la catégorie suggérée ; aucune valeur précise de score n'est imposée.
4. Confirmer ou corriger la catégorie. Vérifier le nombre de passages et le message d'indexation réelle.

Les pourcentages sont des **estimations non calibrées du modèle**, pas une précision mesurée sur le corpus.

## 4. Hors domaine : alerter, puis respecter le choix humain

Dans **Upload → Extrait de texte**, coller par exemple :

```text
GUIDE DE CUISINE — RISOTTO AUX CHAMPIGNONS
Ce guide explique comment préparer un risotto à la maison. Pour deux personnes,
prévoir 180 grammes de riz et des champignons. Ajouter le bouillon progressivement
et remuer pendant 17 minutes. Laisser reposer deux minutes avant de servir.
Ces conseils de cuisine ne concernent ni une université ni une démarche administrative.
```

1. Analyser, puis continuer vers la proposition. Vérifier l'avertissement **Hors du périmètre Administration universitaire**, son **pourcentage estimé hors domaine** et sa justification. Un score de catégorie élevé ne doit pas masquer cet avertissement.
2. Avant confirmation, ouvrir **Recherche sémantique** : cet upload en attente ne doit pas être dans les sources de l'index.
3. Revenir dans **Upload**. Aucune catégorie ne doit être présélectionnée pour un document hors domaine. Le bouton **Valider et utiliser ce document** reste inactif tant qu'une catégorie n'est pas choisie.
4. Choisir **Guides d'information**, puis **Valider et utiliser ce document**. Cette validation doit être acceptée malgré l'avertissement initial.
5. Après **indexation réussie**, ouvrir **Recherche sémantique**, actualiser, sélectionner le nouveau fichier et sa catégorie. Rechercher « durée de cuisson du risotto » : le passage du document doit être utilisable.
6. Dans **Questions**, sélectionner ce fichier et demander « D'après ce guide, pendant combien de minutes faut-il remuer le risotto ? ». Vérifier la réponse dans les sources : le document indique **17 minutes**. L'assistant ne doit pas rejeter le document pour son seul avertissement initial, ni présenter la recette comme une règle universitaire.

Le registre conserve le signalement initial et la validation manuelle. Le domaine reste un avertissement : aucune exclusion cachée n'est appliquée aux passages d'un document confirmé et indexé.

## 5. Incertitude et panne technique

- **Domaine à vérifier** : une adéquation estimée de 40 % à moins de 70 % demande un choix manuel. Ce n'est pas une certitude de hors-domaine.
- **Modèle indisponible ou réponse invalide** : aucun pourcentage de domaine n'est inventé ; la catégorie est à choisir manuellement si elle n'a pas pu être évaluée. L'import et la confirmation restent possibles.
- **Indexation impossible** : le message doit dire « confirmé, mais pas encore indexé », sans prétendre que le document est utilisable. Après rétablissement de ChromaDB / des embeddings, cliquer sur **Réessayer l'indexation** ; la catégorie validée reste celle choisie par l'utilisateur.
- **API arrêtée / index vide** : la page de recherche reste visible, avec formulaire inactif et message explicite. Après rétablissement, **Actualiser l'index** réactive le formulaire.
- **Navigation** : fermer et rouvrir la sidebar, sur grand écran puis fenêtre étroite ; aucune page ne doit devenir inaccessible.

## 6. Gestion des documents — CRUD

Faire ce parcours avec **un fichier d'essai dédié**, pas un document important du corpus. Avant une suppression réelle, sauvegarder `data/` complet, API arrêtée. La suppression des originaux est définitive et concerne aussi les documents du corpus initial si vous les sélectionnez.

1. **Accès / liste réelle** : depuis l'accueil cliquer sur **Gérer les documents**, ou utiliser la sidebar **Gestion des documents**. Comparer le nombre avec **Tableau de bord** et les filtres de recherche. Un upload non confirmé ou en échec ne doit pas apparaître. Une ancienne copie vérifiable, différant seulement par un identifiant, doit être regroupée dans une seule fiche.
2. **Ajout** : cliquer sur **Ajouter un document**, déposer un TXT de plus de 50 caractères avec une information facilement vérifiable (ex. une durée de 17 jours), confirmer sa catégorie puis attendre l'indexation réussie. Cliquer sur **Gérer ce document** : sa fiche doit être sélectionnée, sans redémarrer l'API.
3. **Consultation / téléchargement** : lire les passages ; si le document est long, utiliser **Passages suivants / précédents**. Cliquer sur **Préparer le fichier original**, puis **Enregistrer le fichier** ; comparer avec le fichier déposé. **Préparer le texte indexé** télécharge les passages utilisés par le moteur. Si l'original manque, seul ce dernier reste proposé, avec un message explicite.
4. **Nom et catégorie** : choisir **Modifier**, changer **Nom d'affichage** et **Nouvelle catégorie**, puis **Enregistrer les modifications**. Revenir sur la fiche : le nom ne doit pas faire changer de document sélectionné. Vérifier les nouveaux nom et catégorie dans la recherche, les questions et le tableau de bord ; l'ancien filtre catégorie ne doit plus retrouver ce document.
5. **Remplacement** : depuis **Modifier → Remplacer le fichier**, déposer une nouvelle version (par exemple 42 jours au lieu de 17), lire l'analyse puis valider sa catégorie. L'ancienne version doit rester utilisée avant cette validation. Après réussite, **Gérer ce document** doit montrer les nouveaux passages ; une nouvelle recherche / question sur cette fiche doit utiliser 42 jours, pas l'ancienne version. Le nom personnalisé et l'identifiant de la fiche sont conservés. Si vous remplacez le fichier par une copie de même texte, vérifier aussi que le téléchargement restitue bien ce nouvel original ; les vecteurs sont alors réutilisés. Une alerte hors domaine reste informative et ne bloque pas votre validation.
6. **Échec de remplacement** : si les embeddings / ChromaDB sont indisponibles, le remplacement doit échouer explicitement sans annoncer la nouvelle version comme utilisable. Rétablir le moteur puis réessayer. L'ancienne fiche, ses passages et son original doivent rester conservés lors d'une erreur récupérable.
7. **Réimport identique** : ajouter le même contenu sous un autre nom. Après validation, un message doit annoncer qu'il existe déjà ; le nombre de fiches et de passages ne doit pas augmenter. La catégorie que vous validez est appliquée au document existant. Deux contenus réellement différents portant le même nom restent distincts.
8. **Concurrence** : ouvrir la même fiche dans deux fenêtres. Enregistrer un changement dans la première, puis tenter un changement depuis l'ancienne fiche de la seconde. Celle-ci doit demander **Recharger la fiche**, ou l'API refuser l'ancienne révision, sans écraser la première modification.
9. **Suppression** : sélectionner le fichier d'essai, choisir **Supprimer**. Le bouton **Supprimer définitivement** doit rester inactif sans la case de confirmation. Après confirmation et suppression, vérifier son absence de la gestion, des filtres, du tableau de bord et des nouvelles recherches / questions. Les anciennes réponses de conversation restent historiques.
10. **Persistance / disponibilité** : redémarrer API et interface, vérifier que les modifications sont conservées et que le document supprimé ne réapparaît pas. En cas de panne de l'index, la gestion doit afficher une erreur et **Actualiser**, pas une liste reconstruite à partir du registre. Vérifier aussi la page dans une fenêtre étroite et la fermeture/réouverture de la sidebar.

Un index existant mais vide affiche **Aucun document indexé pour le moment**, avec **Ajouter un document** toujours accessible. Un index absent/inaccessible est une erreur distincte. Ne pas lancer `--rebuild` pour « actualiser » le CRUD ; les modifications sont déjà persistées. Les reconstructions qui effaceraient des uploads ou remplacements sont refusées par l'outil d'ingestion.

## 7. Questions : recherche hybride, seuil et pages

Repère attendu : la bascule **Recherche hybride (mots-clés + sens)** sous les filtres de **Questions**, activée par défaut.

1. **Pages citées** : poser « Comment se déroule l'inscription ? » sans filtre. Dans **Sources**, les extraits issus des documents PDF du corpus montrent « p. X » (ou « p. X-Y ») à côté de la catégorie ; la réponse cite les fichiers, avec la page quand l'index la connait. Les sources sans page (TXT simples, anciens index) restent valides sans mention de page.
2. **Recherche hybride** : poser une question à termes exacts, par exemple « Quel est le montant mensuel de la bourse sociale pour un master ? ». Vérifier que les sources contiennent le montant exact (120 000 Ar dans le guide des bourses). Désactiver la bascule et reposer la même question : les réponses restent recevables, mais l'ordre des sources peut changer ; aucune erreur ne doit apparaître dans les deux modes.
3. **Seuil de similarité** : poser volontairement une question sans rapport (« recette de,riz » ou une phrase hors domaine). Si aucun extrait ne dépasse le seuil, la réponse invite à reformuler ou élargir les filtres, sans prétendre avoir vérifié toute la base ; c'est un comportement attendu, pas une panne. Le réglage fin se fait via `min_similarity` dans `/api/query` ou `RAG_MIN_SIMILARITY` au lancement de l'API.
4. **Latence et cohérence** : comparer la latence affichée dans les deux modes sur la même machine ; le mode hybride ajoute le classement lexical, sans appel réseau supplémentaire. `Extraits utilisés` peut être inférieur à `Sources affichées` quand le seuil écarte des extraits.

## 8. Conversation multi-tours et état du moteur

1. **Suivi de conversation** : dans **Questions**, poser « Quelles sont les conditions pour renouveler ma bourse ? », puis « Et pour les bourses de mobilité ? ». La deuxième réponse doit porter sur la mobilité, comme si la question avait été posée seule : dans les méta de la réponse, **Recherchée comme** montre la question autonome réécrite. Reposer ensuite la même question seule après **Réinitialiser** : les sources doivent être comparables.
2. **Sans réécriture** : vérifier qu'une première question isolée (après réinitialisation) n'affiche pas de ligne **Recherchée comme** — aucun appel de réécriture inutile.
3. **État du moteur** : la sidebar affiche **Ollama : Prêt** quand le serveur tourne avec `llama3.2` installé. Arrêter Ollama, rafraîchir une page : la ligne devient **Injoignable** (et le tableau de bord aussi). Relancer Ollama sans le modèle installé : **Modèle absent**. Cette lecture évite de poser une question pour découvrir un 503.
4. **Latence des suivis** : comparer la latence affichée d'une question avec historique et d'une question isolée ; la réécriture ajoute un appel local court, mesurable dans les méta.

## 9. Retour utile

Pour chaque anomalie, noter le repère de version, la page, les actions, le message affiché et le fichier concerné. Joindre une capture sans données sensibles. Pour une mauvaise réponse, comparer aussi les sources ; ne pas confondre une erreur du moteur avec une information absente du document.
