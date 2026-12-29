"""Vérification Ollama du /api/health, serveur HTTP simulé.

Exécution : python -m pytest tests/ -q
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.api.main import check_ollama


class _Reponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("corps illisible")
        return self._payload


class _FakeRequests:
    # check_ollama attrape requests.RequestException : le double expose la
    # même famille d'erreurs pour simuler un serveur injoignable.
    RequestException = ConnectionError

    def __init__(self, reponse=None, erreur=None):
        self.reponse = reponse
        self.erreur = erreur
        self.derniere_url = None

    def get(self, url, timeout):
        self.derniere_url = url
        if self.erreur is not None:
            raise self.erreur
        return self.reponse


def _installer(monkeypatch, fake):
    monkeypatch.setitem(sys.modules, "requests", fake)


def test_modele_present_meme_avec_un_tag_de_version(monkeypatch):
    fake = _FakeRequests(_Reponse(payload={"models": [
        {"name": "llama3.2:latest"}, {"name": "mistral"},
    ]}))
    _installer(monkeypatch, fake)
    assert check_ollama("llama3.2") == (True, True)
    assert fake.derniere_url.endswith("/api/tags")


def test_modele_absent_de_la_liste(monkeypatch):
    _installer(monkeypatch, _FakeRequests(_Reponse(payload={"models": [{"name": "mistral"}]})))
    assert check_ollama("llama3.2") == (True, False)


def test_serveur_injoignable(monkeypatch):
    _installer(monkeypatch, _FakeRequests(erreur=ConnectionError("refusé")))
    assert check_ollama("llama3.2") == (False, None)


def test_reponse_inattendue(monkeypatch):
    _installer(monkeypatch, _FakeRequests(_Reponse(status_code=500)))
    assert check_ollama("llama3.2") == (True, None)


def test_corps_illisible(monkeypatch):
    _installer(monkeypatch, _FakeRequests(_Reponse(payload=None)))
    assert check_ollama("llama3.2") == (True, None)
