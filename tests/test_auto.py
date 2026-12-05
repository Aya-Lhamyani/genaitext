"""Tests de la détection automatique d'intention (SQL, explication, fiche) : routeur, API /ask et interface."""
import json
import re
import zlib
from pathlib import Path

import numpy as np
import pytest
import requests
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.main as main
from core.llm import LLMClient, LLMResponse, QuotaError
from core.rag import BaseConnaissances, charger_cours
from core.routeur import detecter_intention, par_regles

RACINE = Path(__file__).parent.parent
APP = str(RACINE / "app.py")
DDL = (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")

SQL = {"needs_clarification": False, "clarification_question": "",
       "sql": "SELECT city FROM customers GROUP BY city ORDER BY COUNT(*) DESC LIMIT 1",
       "explanation": [{"part": "GROUP BY city", "meaning": "regroupe par ville"}],
       "expected_result": "une ville", "assumptions": []}

FICHE = {"titre": "La jointure INNER JOIN", "resume": "Une jointure relie deux tables.",
         "points_cles": ["INNER JOIN garde les correspondances"],
         "exemple_sql": "SELECT city FROM customers", "explication_exemple": "Liste les villes.",
         "erreurs_courantes": ["Oublier la condition ON"], "a_retenir": "Toujours écrire ON.",
         "couvert_par_cours": True}


class FauxLLM(LLMClient):
    """routeur = ce que renvoie la détection d'intention (None = texte illisible)."""
    def __init__(self, routeur=None):
        self.routeur = routeur
        self.appels_routeur = 0

    def complete(self, system, messages, max_tokens=4096):
        if "Tu classes la demande" in system:
            self.appels_routeur += 1
            texte = json.dumps(self.routeur) if self.routeur is not None else "je ne sais pas"
            return LLMResponse(texte, 0.01, "faux")
        if "document pédagogique" in system:
            return LLMResponse(json.dumps(FICHE), 0.01, "faux")
        if "EXTRAITS DE COURS" in system:
            return LLMResponse("Un JOIN relie deux tables [1].", 0.01, "faux")
        return LLMResponse(json.dumps(SQL), 0.01, "faux")


class LLMSature(LLMClient):
    def complete(self, system, messages, max_tokens=4096):
        raise QuotaError("quota atteint")


class FauxEmbedder:
    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


def brancher(monkeypatch, llm):
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    monkeypatch.setattr(main, "get_embedder", lambda: FauxEmbedder())
    monkeypatch.setattr(main, "get_base_connaissances",
                        lambda: BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), FauxEmbedder()))
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    return TestClient(main.app)


# ---------- Routeur ----------
def test_routeur_sql():
    r = detecter_intention(FauxLLM({"intention": "sql"}), "Quels clients habitent à Rabat ?", "schéma")
    assert r.intention == "sql" and r.source == "llm"


def test_routeur_learn():
    assert detecter_intention(FauxLLM({"intention": "learn"}), "C'est quoi un JOIN ?", "schéma").intention == "learn"


def test_routeur_fiche_resume_et_notion():
    r = detecter_intention(FauxLLM({"intention": "fiche", "type_document": "resume", "notion": "JOIN"}),
                           "Fais-moi un résumé de JOIN", "schéma")
    assert r.intention == "fiche" and r.type_document == "resume" and r.notion == "JOIN"


def test_routeur_texte_illisible_bascule_sur_les_regles():
    r = detecter_intention(FauxLLM(None), "Explique-moi LEFT JOIN avec un exemple", "schéma")
    assert r.intention == "learn" and r.source == "regles"


def test_routeur_intention_inconnue_bascule_sur_les_regles():
    r = detecter_intention(FauxLLM({"intention": "poster"}), "Quels clients habitent à Rabat ?", "schéma")
    assert r.intention == "sql" and r.source == "regles"


def test_routeur_erreur_du_fournisseur_remonte():
    with pytest.raises(QuotaError):
        detecter_intention(LLMSature(), "Quels clients habitent à Rabat ?", "schéma")


@pytest.mark.parametrize("question, attendu", [
    ("Quels clients habitent à Rabat ?", "sql"),
    ("Which students have a grade above 15?", "sql"),
    ("C'est quoi une clé étrangère ?", "learn"),
    ("Quelle est la différence entre WHERE et HAVING ?", "learn"),
    ("How do window functions work?", "learn"),
    ("Fais-moi une fiche de révision sur GROUP BY", "fiche"),
    ("Give me a cheat sheet on subqueries", "fiche"),
    ("Résumé de JOIN", "fiche"),
])
def test_regles(question, attendu):
    assert par_regles(question).intention == attendu


# ---------- API /ask ----------
def corps(**extra):
    d = {"question": "Quelle ville a le plus de clients ?", "ddl": DDL, "dialecte": "sqlite",
         "avec_exemples": False, "session_id": "s1"}
    d.update(extra)
    return d


def test_ask_sql(monkeypatch):
    client = brancher(monkeypatch, FauxLLM({"intention": "sql"}))
    d = client.post("/ask", json=corps()).json()
    assert d["mode"] == "sql" and d["valid"] is True
    assert d["auto"] is True and d["intention_source"] == "llm"


def test_ask_learn(monkeypatch):
    client = brancher(monkeypatch, FauxLLM({"intention": "learn"}))
    d = client.post("/ask", json=corps(question="Comment fonctionne une jointure ?")).json()
    assert d["mode"] == "learn" and "JOIN relie" in d["texte"]


def test_ask_fiche_resume(monkeypatch):
    client = brancher(monkeypatch, FauxLLM({"intention": "fiche", "type_document": "resume", "notion": "JOIN"}))
    d = client.post("/ask", json=corps(question="Fais-moi un résumé de JOIN")).json()
    assert d["mode"] == "fiche" and d["type_document"] == "resume" and d["notion"] == "JOIN"


def test_ask_historique_garde_le_mode_detecte(monkeypatch):
    client = brancher(monkeypatch, FauxLLM({"intention": "learn"}))
    client.post("/ask", json=corps(question="C'est quoi un JOIN ?"))
    h = client.get("/history/s1").json()
    assert len(h) == 1 and h[0]["mode"] == "learn" and h[0]["question"] == "C'est quoi un JOIN ?"


def test_ask_dialecte_inconnu(monkeypatch):
    client = brancher(monkeypatch, FauxLLM({"intention": "sql"}))
    assert client.post("/ask", json=corps(dialecte="oracle")).status_code == 422


def test_ask_quota_donne_503(monkeypatch):
    client = brancher(monkeypatch, LLMSature())
    r = client.post("/ask", json=corps())
    assert r.status_code == 503 and "Quota" in r.json()["detail"]


# ---------- Interface ----------
def lancer(monkeypatch, routeur):
    llm = FauxLLM(routeur)
    client = brancher(monkeypatch, llm)

    def requete_vers_api(methode, url, **kw):
        kw.pop("timeout", None)
        return client.request(methode, re.sub(r"^https?://[^/]+", "", url), **kw)

    monkeypatch.setattr(requests, "request", requete_vers_api)
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at, llm


def test_interface_sans_choix_de_mode(monkeypatch):
    at, llm = lancer(monkeypatch, {"intention": "sql"})
    assert len(at.sidebar.radio) == 0  # plus aucun choix de mode : il est détecté d'après la question
    at.chat_input[0].set_value("Quelle ville a le plus de clients ?").run()
    assert not at.exception
    assert llm.appels_routeur == 1


def test_interface_detecte_explication(monkeypatch):
    at, _ = lancer(monkeypatch, {"intention": "learn"})
    at.chat_input[0].set_value("Comment fonctionne une jointure ?").run()
    assert not at.exception
    assert any("JOIN relie" in m.value for m in at.markdown)
    assert any("Explication" in m.value and "Détecté automatiquement" in m.value for m in at.markdown)


def test_interface_detecte_sql(monkeypatch):
    at, _ = lancer(monkeypatch, {"intention": "sql"})
    at.chat_input[0].set_value("Quelle ville a le plus de clients ?").run()
    assert not at.exception
    assert any("GROUP BY city" in c.value for c in at.code)
    assert any("Requête SQL" in m.value and "Détecté automatiquement" in m.value for m in at.markdown)


def test_interface_detecte_fiche(monkeypatch):
    at, _ = lancer(monkeypatch, {"intention": "fiche", "type_document": "fiche", "notion": "JOIN"})
    at.chat_input[0].set_value("Fais-moi une fiche de révision sur JOIN").run()
    assert not at.exception
    assert any("Une jointure relie" in m.value for m in at.markdown)
    assert any("SELECT city FROM customers" in c.value for c in at.code)