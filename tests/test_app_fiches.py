"""Test du mode « Résumés et fiches » de l'interface, branchée sur l'API en mémoire."""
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

FICHE = {"titre": "La jointure INNER JOIN", "resume": "Une jointure relie deux tables.",
         "points_cles": ["INNER JOIN garde les correspondances"],
         "exemple_sql": "SELECT city FROM customers", "explication_exemple": "Liste les villes.",
         "erreurs_courantes": ["Oublier la condition ON"], "a_retenir": "Toujours écrire ON.",
         "couvert_par_cours": True}


class FauxLLM(LLMClient):
    def complete(self, system, messages, max_tokens=4096):
        return LLMResponse(json.dumps(FICHE), 0.01, "faux")


class FauxEmbedder:
    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


def lancer(monkeypatch):
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: FauxLLM())
    monkeypatch.setattr(main, "get_embedder", lambda: FauxEmbedder())
    monkeypatch.setattr(main, "get_base_connaissances",
                        lambda: BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), FauxEmbedder()))
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    client = TestClient(main.app)

    def requete_vers_api(methode, url, **kw):
        kw.pop("timeout", None)
        return client.request(methode, re.sub(r"^https?://[^/]+", "", url), **kw)

    monkeypatch.setattr(requests, "request", requete_vers_api)
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def test_mode_fiche(monkeypatch):
    at = lancer(monkeypatch)
    at.sidebar.radio[0].set_value("fiche").run()
    at.chat_input[0].set_value("JOIN").run()
    assert not at.exception
    assert any("Une jointure relie" in m.value for m in at.markdown)
    assert any("SELECT city FROM customers" in c.value for c in at.code)


def test_mode_resume(monkeypatch):
    at = lancer(monkeypatch)
    at.sidebar.radio[0].set_value("fiche").run()
    at.sidebar.radio[1].set_value("resume").run()
    at.chat_input[0].set_value("JOIN").run()
    assert not at.exception