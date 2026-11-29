"""Tests de la reprise automatique (429) et du modèle de secours, sans réseau."""
from types import SimpleNamespace

import pytest

from core.llm import OpenAICompatibleClient, QuotaError


class Erreur429(Exception):
    status_code = 429


class FauxOpenAI:
    """Imite client.chat.completions.create : chaque appel consomme un comportement de la liste."""
    def __init__(self, comportements):
        self.comportements = list(comportements)
        self.appels = []
        self.chat = self
        self.completions = self

    def create(self, **kw):
        self.appels.append(kw["model"])
        c = self.comportements.pop(0)
        if isinstance(c, Exception):
            raise c
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=c))])


def fabriquer(comportements, **kw):
    c = OpenAICompatibleClient("m1", "http://localhost", "cle", delai_initial=0.0, **kw)
    c.client = FauxOpenAI(comportements)
    return c


@pytest.fixture(autouse=True)
def sans_attente(monkeypatch):
    monkeypatch.setattr("core.llm.time.sleep", lambda s: None)


def test_reprise_apres_un_429():
    c = fabriquer([Erreur429("429 trop de requêtes"), "OK"])
    r = c.complete("sys", [{"role": "user", "content": "q"}])
    assert r.text == "OK" and r.model == "m1"
    assert c.client.appels == ["m1", "m1"]


def test_quota_apres_tous_les_essais():
    c = fabriquer([Erreur429("429")] * 4, max_essais=4)
    with pytest.raises(QuotaError):
        c.complete("sys", [{"role": "user", "content": "q"}])
    assert len(c.client.appels) == 4


def test_quota_journalier_sans_reprise():
    c = fabriquer([Erreur429("Quota exceeded: RequestsPerDay")])
    with pytest.raises(QuotaError):
        c.complete("sys", [{"role": "user", "content": "q"}])
    assert len(c.client.appels) == 1


def test_modele_de_secours():
    c = fabriquer([Erreur429("429"), "OK"], modele_secours="m2", max_essais=1)
    r = c.complete("sys", [{"role": "user", "content": "q"}])
    assert r.text == "OK" and r.model == "m2"
    assert c.client.appels == ["m1", "m2"]


def test_autre_erreur_non_masquee():
    c = fabriquer([ValueError("boom")])
    with pytest.raises(ValueError):
        c.complete("sys", [{"role": "user", "content": "q"}])
    assert len(c.client.appels) == 1