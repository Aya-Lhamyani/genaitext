"""Test de l'interface Streamlit branchée sur l'API FastAPI (TestClient), avec faux modèle et faux transformer."""
import json
import re
import zlib
from pathlib import Path

import numpy as np
import requests
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.main as main
from core.llm import LLMClient, LLMResponse
from core.rag import BaseConnaissances, charger_cours

RACINE = Path(__file__).parent.parent
APP = str(RACINE / "app.py")


class FauxLLM(LLMClient):
    def complete(self, system, messages, max_tokens=4096):
        if "EXTRAITS DE COURS" in system:
            return LLMResponse("Un JOIN relie deux tables [1].", 0.01, "faux")
        d = {"needs_clarification": False, "clarification_question": "",
             "sql": "SELECT city FROM customers GROUP BY city ORDER BY COUNT(*) DESC LIMIT 1",
             "explanation": [{"part": "GROUP BY city", "meaning": "regroupe par ville"}],
             "expected_result": "une ville", "assumptions": []}
        return LLMResponse(json.dumps(d), 0.01, "faux")


class FauxEmbedder:
    def __init__(self, *a, **k):
        pass

    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


def lancer(monkeypatch, base_exemples=None):
    """Démarre l'interface ; ses appels HTTP (requests) sont redirigés vers le backend FastAPI en mémoire."""
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: FauxLLM())
    monkeypatch.setattr(main, "get_embedder", lambda: FauxEmbedder())
    monkeypatch.setattr(main, "get_base_connaissances",
                        lambda: BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), FauxEmbedder()))
    monkeypatch.setattr(main, "exemples_disponibles", lambda: base_exemples is not None)
    if base_exemples is not None:
        monkeypatch.setattr(main, "get_base_exemples", lambda: base_exemples)

    client = TestClient(main.app)

    def requete_vers_api(methode, url, **kw):
        kw.pop("timeout", None)
        chemin = re.sub(r"^https?://[^/]+", "", url)
        return client.request(methode, chemin, **kw)

    monkeypatch.setattr(requests, "request", requete_vers_api)
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def test_mode_sql(monkeypatch):
    at = lancer(monkeypatch)
    at.chat_input[0].set_value("Which city has the most customers?").run()
    assert not at.exception
    assert any("GROUP BY city" in c.value for c in at.code)
    assert any("Verified query" in s.value for s in at.success)  # question en anglais -> réponse en anglais


def test_langue_suit_la_question(monkeypatch):
    at = lancer(monkeypatch)
    assert len(at.sidebar.selectbox) == 1  # plus de choix de langue : il reste seulement le dialecte
    at.chat_input[0].set_value("Which city has the most customers?").run()
    at.chat_input[0].set_value("Quelle ville a le plus de clients ?").run()
    assert not at.exception
    assert any("Verified query" in s.value for s in at.success)
    assert any("Requête vérifiée" in s.value for s in at.success)


def test_mots_courts_gardent_la_langue_precedente(monkeypatch):
    at = lancer(monkeypatch)
    at.chat_input[0].set_value("Which city has the most customers?").run()
    at.sidebar.radio[0].set_value("learn").run()
    at.chat_input[0].set_value("jointure").run()  # un mot français, mais la conversation est en anglais
    assert not at.exception
    assert sum(c.value.endswith("· en") for c in at.caption) == 2


def test_mode_apprendre(monkeypatch):
    at = lancer(monkeypatch)
    at.sidebar.radio[0].set_value("learn").run()
    at.chat_input[0].set_value("Comment faire une jointure ?").run()
    assert not at.exception
    assert any("JOIN relie" in m.value for m in at.markdown)


def test_schema_vide_ne_plante_pas(monkeypatch):
    at = lancer(monkeypatch)
    at.sidebar.radio[1].set_value("perso").run()
    assert not at.exception
    assert any("schéma" in i.value.lower() for i in at.info)


def test_exemples_similaires_affiches(monkeypatch, tmp_path):
    from core.exemples import BaseExemples
    base = BaseExemples(tmp_path / "chroma", FauxEmbedder())
    base.ajouter([
        {"id": "1", "question": "Which city has the most customers?", "schema": "CREATE TABLE c (city TEXT);",
         "sql": "SELECT city FROM c GROUP BY city ORDER BY COUNT(*) DESC LIMIT 1;", "complexite": "aggregation", "domaine": "retail"}])
    at = lancer(monkeypatch, base_exemples=base)
    at.chat_input[0].set_value("Which city has the most customers?").run()
    assert not at.exception
    assert any("Similar" in e.label or "similaires" in e.label for e in at.expander)


def test_base_exemples_vide_desactive_la_case(monkeypatch):
    at = lancer(monkeypatch)
    assert at.sidebar.checkbox[0].disabled