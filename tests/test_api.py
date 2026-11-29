"""Tests du backend FastAPI avec un faux modèle et un faux transformer (aucun réseau)."""
import json
import re
import zlib
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.main as main
from core.llm import LLMClient, LLMResponse, QuotaError
from core.rag import BaseConnaissances, charger_cours

RACINE = Path(__file__).parent.parent
DDL = (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")


class FauxLLM(LLMClient):
    def complete(self, system, messages, max_tokens=4096):
        if "EXTRAITS DE COURS" in system:
            return LLMResponse("Un JOIN relie deux tables [1].", 0.01, "faux")
        d = {"needs_clarification": False, "clarification_question": "",
             "sql": "SELECT city FROM customers GROUP BY city ORDER BY COUNT(*) DESC LIMIT 1",
             "explanation": [{"part": "GROUP BY city", "meaning": "regroupe par ville"}],
             "expected_result": "une ville", "assumptions": []}
        return LLMResponse(json.dumps(d), 0.01, "faux")


class ModeleSature(LLMClient):
    def complete(self, system, messages, max_tokens=4096):
        raise QuotaError("quota atteint")


class FauxEmbedder:
    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


@pytest.fixture
def client(monkeypatch):
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: FauxLLM())
    monkeypatch.setattr(main, "get_embedder", lambda: FauxEmbedder())
    monkeypatch.setattr(main, "get_base_connaissances",
                        lambda: BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), FauxEmbedder()))
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    return TestClient(main.app)


def corps(**extra):
    d = {"question": "Which city has the most customers?", "ddl": DDL, "dialecte": "sqlite",
         "mode": "sql", "avec_exemples": False}
    d.update(extra)
    return d


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "ok"
    assert "tsql" in d["dialectes"]
    assert d["exemples_disponibles"] is False


def test_schema_exemple(client):
    assert "CREATE TABLE" in client.get("/schema/exemple").json()["ddl"]


def test_schema_parse(client):
    r = client.post("/schema/parse", json={"ddl": DDL})
    assert r.status_code == 200
    assert r.json()["n_tables"] > 0


def test_schema_vide_refuse(client):
    assert client.post("/schema/parse", json={"ddl": ""}).status_code == 422


def test_chat_sql(client):
    r = client.post("/chat", json=corps())
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "sql"
    assert d["valid"] is True
    assert "GROUP BY city" in d["sql"]


def test_chat_apprendre(client):
    r = client.post("/chat", json=corps(mode="learn", question="Comment faire une jointure ?"))
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "learn"
    assert "JOIN relie" in d["texte"]
    assert len(d["sources"]) > 0


def test_dialecte_inconnu(client):
    assert client.post("/chat", json=corps(dialecte="oracle")).status_code == 422


def test_question_vide(client):
    assert client.post("/chat", json=corps(question="   ")).status_code == 422


def test_historique_export_et_effacement(client):
    client.post("/chat", json=corps(session_id="s1"))
    h = client.get("/history/s1").json()
    assert len(h) == 1 and h[0]["question"].startswith("Which city")
    export = client.get("/export/s1")
    assert export.status_code == 200
    assert "SELECT" in export.text and "Which city" in export.text
    assert client.delete("/history/s1").json() == {"supprime": 1}
    assert client.get("/history/s1").json() == []
    assert client.get("/export/s1").status_code == 404


def test_quota_donne_503(client, monkeypatch):
    monkeypatch.setattr(main, "get_llm", lambda: ModeleSature())
    r = client.post("/chat", json=corps())
    assert r.status_code == 503
    assert "Quota" in r.json()["detail"]


def test_cle_absente_donne_503(client, monkeypatch):
    def sans_cle():
        raise RuntimeError("La variable GEMINI_API_KEY est absente")
    monkeypatch.setattr(main, "get_llm", sans_cle)
    r = client.post("/chat", json=corps())
    assert r.status_code == 503
    assert "GEMINI_API_KEY" in r.json()["detail"]