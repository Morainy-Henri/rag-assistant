"""Configuration centralisée : variables d'environnement et valeurs par défaut.

Exécution : python -m pytest tests/ -q
"""

import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config


def _recharger(monkeypatch, **variables):
    for cle, valeur in variables.items():
        monkeypatch.setenv(cle, valeur)
    return importlib.reload(config)


def _restaurer(monkeypatch):
    for cle in ("RAG_LLM_MODEL", "RAG_EMBEDDING_MODEL", "OLLAMA_BASE_URL",
                "RAG_MIN_SIMILARITY", "RAG_HYBRID", "RAG_LLM_TIMEOUT",
                "RAG_REWRITE_TIMEOUT", "RAG_HISTORY_TURNS"):
        monkeypatch.delenv(cle, raising=False)
    return importlib.reload(config)


def test_valeurs_par_defaut(monkeypatch):
    config = _restaurer(monkeypatch)
    assert config.LLM_MODEL == "llama3.2"
    assert config.EMBEDDING_MODEL == "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    assert config.OLLAMA_BASE_URL == "http://127.0.0.1:11434"
    assert config.MIN_SIMILARITY == 0.30
    assert config.HYBRID_DEFAULT is True
    assert config.HISTORY_TURNS == 4


def test_variables_denvironnement_prennent_le_pas(monkeypatch):
    config = _recharger(monkeypatch, RAG_LLM_MODEL="llama3.2:8k",
                        OLLAMA_BASE_URL="http://127.0.0.1:11500/",
                        RAG_MIN_SIMILARITY="0.45", RAG_HYBRID="0",
                        RAG_HISTORY_TURNS="6")
    assert config.LLM_MODEL == "llama3.2:8k"
    assert config.OLLAMA_BASE_URL == "http://127.0.0.1:11500"  # / final retiré
    assert config.MIN_SIMILARITY == 0.45
    assert config.HYBRID_DEFAULT is False
    assert config.HISTORY_TURNS == 6
    _restaurer(monkeypatch)


def test_valeurs_invalides_reviennent_aux_defauts(monkeypatch):
    config = _recharger(monkeypatch, RAG_LLM_MODEL="   ",
                        RAG_MIN_SIMILARITY="n'importe quoi",
                        RAG_HISTORY_TURNS="trop")
    assert config.LLM_MODEL == "llama3.2"
    assert config.MIN_SIMILARITY == 0.30
    assert config.HISTORY_TURNS == 4
    _restaurer(monkeypatch)


def test_valeurs_bornees(monkeypatch):
    config = _recharger(monkeypatch, RAG_MIN_SIMILARITY="7", RAG_HISTORY_TURNS="99",
                        RAG_LLM_TIMEOUT="0.5")
    assert config.MIN_SIMILARITY == 1.0      # borné en haut
    assert config.HISTORY_TURNS == 8         # borné au maximum
    assert config.LLM_TIMEOUT_GENERATION == 5.0  # plancher de sécurité
    _restaurer(monkeypatch)
