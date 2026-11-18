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

## Structure

```text
rag-assistant/
├── data/
│   ├── raw/          # Documents d'origine et fichiers téléversés
│   └── processed/    # Données préparées
├── src/
│   ├── ingestion/    # Extraction et découpage existants
│   ├── rag/          # Réservé à la logique RAG
│   └── api/          # API FastAPI et routes
├── interface/        # Réservé à l'interface
├── tests/
├── docs/
├── requirements.txt
└── venv/             # Environnement local, à créer sur chaque machine
```

Les deux petits PDF de test du dépôt ont été conservés dans `data/raw/` sous des noms distincts. Les autres fichiers de données, l'environnement virtuel et les secrets ne sont pas versionnés.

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

### Vérifier depuis l'interface

1. Après récupération des changements, redémarrer l'API et Streamlit (`start.bat` sous Windows si utilisé). Aucun nouveau paquet ni aucune réindexation ne sont nécessaires pour cette étape si le projet fonctionnait déjà.
2. Vérifier qu'Ollama et `llama3.2` sont disponibles. Ouvrir **Questions**, cliquer sur **Réinitialiser**, puis choisir **Par fichier → `02_guide_bourses.txt`**, avec 4 sources.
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

Les étapes interface/sidebar, catégories, contrôle du domaine des uploads, gestion des fichiers/doublons et nettoyage des anciens tests restent séparées et attendent validation.
