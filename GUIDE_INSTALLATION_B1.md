# Installation et mise à jour de l'interface

Les anciennes instructions de remplacement par ZIP et de lancement des scripts de test ont été retirées.

1. Suivre le [README — installation](README.md#installation) pour l'environnement Python et les modèles locaux.
2. Suivre le [parcours après un pull](docs/essais_interface.md#1-récupérer-et-lancer-la-bonne-version) pour la branche et le redémarrage de l'API et de Streamlit.
3. Dans l'environnement Python du projet : `python -m pip install -r requirements.txt` (inclut `filelock`, le verrou des écritures documentaires).
4. Vérifier **`v1.3 · Gestion documentaire`**, puis effectuer les [essais dans l'interface](docs/essais_interface.md).

Conserver les fichiers `interface/` du dépôt Git ; ne pas recopier une ancienne archive `interface_B1.zip`. Les lanceurs `start.bat` et `lancer_ui.bat` utilisent le point d'entrée `interface/app.py` sur le port **8501**. Fermer l'ancienne console si ce port est déjà occupé.

Les changements de libellés sont compatibles avec les anciens registres et index. Aucune suppression ni reconstruction de la base n'est nécessaire pour cette mise à jour.

La page **Gestion des documents** est accessible depuis l'accueil et la sidebar. Le [parcours CRUD](docs/essais_interface.md#6-gestion-des-documents--crud) couvre ajout, lecture/téléchargement, modification, remplacement et suppression. Faire les essais de suppression avec un fichier dédié ; sauvegarder `data/` avant toute opération destructive.
