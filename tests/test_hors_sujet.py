"""Tests de la détection des demandes hors sujet : réponse polie, sans appel au générateur de SQL."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

import api.main as main
from core.llm import LLMClient, LLMResponse
from core.routeur import detecter_intention

RACINE = Path(__file__).parent.parent
DDL = (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")


class LLMRouteur(LLMClient):
    """Ne répond qu'à la détection d'intention ; tout autre appel fait échouer le test."""
    def __init__(self, intention):
        self.intention = intention
        self.appels = 0

    def complete(self, system, messages, max_tokens=4096):
        self.appels += 1
        if "Tu classes la demande" in system:
            return LLMResponse(json.dumps({"intention": self.intention}), 0.01, "faux")
        raise AssertionError("Le générateur ne doit pas être appelé pour une demande hors sujet")


def brancher(monkeypatch, llm):
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    return TestClient(main.app)


def corps(question, **extra):
    d = {"question": question, "ddl": DDL, "dialecte": "sqlite", "avec_exemples": False, "session_id": "s1"}
    d.update(extra)
    return d


def test_routeur_reconnait_hors_sujet():
    r = detecter_intention(LLMRouteur("hors_sujet"), "Quelle est la météo à Rabat ?", "schéma")
    assert r.intention == "hors_sujet" and r.source == "llm"


def test_hors_sujet_repond_poliment_en_francais(monkeypatch):
    llm = LLMRouteur("hors_sujet")
    client = brancher(monkeypatch, llm)
    d = client.post("/ask", json=corps("Quelle est la météo à Rabat ?", langue="fr")).json()
    assert d["hors_sujet"] is True and d["mode"] == "learn" and d["sources"] == []
    assert "assistant SQL" in d["texte"] and d["langue"] == "fr"
    assert llm.appels == 1


def test_hors_sujet_en_anglais(monkeypatch):
    client = brancher(monkeypatch, LLMRouteur("hors_sujet"))
    d = client.post("/ask", json=corps("What is the weather like today?", langue="en")).json()
    assert d["langue"] == "en" and "SQL assistant" in d["texte"]


def test_hors_sujet_entre_dans_l_historique(monkeypatch):
    client = brancher(monkeypatch, LLMRouteur("hors_sujet"))
    client.post("/ask", json=corps("Écris-moi un poème", langue="fr"))
    h = client.get("/history/s1").json()
    assert len(h) == 1 and h[0]["reponse"]["hors_sujet"] is True