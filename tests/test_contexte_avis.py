"""Tests de la mémoire de conversation (questions de suivi) et des avis 👍 / 👎, sans réseau."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

import api.main as main
from core.generator import TextToSQL
from core.llm import LLMClient, LLMResponse

RACINE = Path(__file__).parent.parent
DDL = (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")
AUTRE_DDL = "CREATE TABLE t (a INTEGER PRIMARY KEY, b TEXT);"

SQL = {"needs_clarification": False, "clarification_question": "",
       "sql": "SELECT city FROM customers GROUP BY city ORDER BY COUNT(*) DESC LIMIT 1",
       "explanation": [{"part": "GROUP BY city", "meaning": "regroupe par ville"}],
       "expected_result": "une ville", "assumptions": []}


class LLMEspion(LLMClient):
    """Détecte toujours « sql » et garde le premier message envoyé pour chaque génération de requête."""
    def __init__(self):
        self.messages_sql = []

    def complete(self, system, messages, max_tokens=4096):
        if "Tu classes la demande" in system:
            return LLMResponse(json.dumps({"intention": "sql"}), 0.01, "faux")
        self.messages_sql.append(messages[0]["content"])
        return LLMResponse(json.dumps(SQL), 0.01, "faux")


def brancher(monkeypatch):
    llm = LLMEspion()
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    return TestClient(main.app), llm


def corps(question, **extra):
    d = {"question": question, "ddl": DDL, "dialecte": "sqlite", "avec_exemples": False, "session_id": "s1"}
    d.update(extra)
    return d


# ---------- Mémoire de conversation ----------
def test_generateur_ajoute_le_contexte():
    llm = LLMEspion()
    TextToSQL(llm, DDL, "sqlite").ask("et en France ?", "fr", [("Combien de clients ?", "SELECT COUNT(*) FROM customers")])
    assert "CONTEXTE" in llm.messages_sql[0] and "SELECT COUNT(*) FROM customers" in llm.messages_sql[0]


def test_generateur_sans_contexte_inchange():
    llm = LLMEspion()
    TextToSQL(llm, DDL, "sqlite").ask("Combien de clients ?", "fr")
    assert llm.messages_sql[0] == "Combien de clients ?"


def test_question_de_suivi_recoit_le_contexte(monkeypatch):
    client, llm = brancher(monkeypatch)
    client.post("/ask", json=corps("Quelle ville a le plus de clients ?"))
    d = client.post("/ask", json=corps("et seulement en France ?")).json()
    assert "CONTEXTE" not in llm.messages_sql[0]
    assert "CONTEXTE" in llm.messages_sql[1] and "Quelle ville a le plus de clients ?" in llm.messages_sql[1]
    assert d["contexte_utilise"] == 1


def test_contexte_ignore_si_le_schema_change(monkeypatch):
    client, llm = brancher(monkeypatch)
    client.post("/ask", json=corps("Quelle ville a le plus de clients ?"))
    d = client.post("/ask", json=corps("et seulement en France ?", ddl=AUTRE_DDL)).json()
    assert d["contexte_utilise"] == 0
    assert "CONTEXTE" not in llm.messages_sql[1]


def test_contexte_desactivable(monkeypatch):
    client, llm = brancher(monkeypatch)
    client.post("/ask", json=corps("Quelle ville a le plus de clients ?"))
    d = client.post("/ask", json=corps("et seulement en France ?", avec_contexte=False)).json()
    assert d["contexte_utilise"] == 0 and "CONTEXTE" not in llm.messages_sql[1]


def test_contexte_limite_a_trois_echanges(monkeypatch):
    client, _ = brancher(monkeypatch)
    for i in range(5):
        client.post("/ask", json=corps(f"Question numéro {i} ?"))
    d = client.post("/ask", json=corps("et la suite ?")).json()
    assert d["contexte_utilise"] == 3


# ---------- Avis des utilisateurs ----------
def test_avis_enregistre(monkeypatch, tmp_path):
    client, _ = brancher(monkeypatch)
    monkeypatch.setattr(main, "FICHIER_AVIS", tmp_path / "avis.jsonl")
    client.post("/ask", json=corps("Quelle ville a le plus de clients ?"))
    r = client.post("/feedback", json={"session_id": "s1", "index": 0, "avis": "pouce_bas",
                                       "commentaire": "mauvaise ville"})
    assert r.status_code == 200
    ligne = json.loads((tmp_path / "avis.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert ligne["avis"] == "pouce_bas" and ligne["commentaire"] == "mauvaise ville"
    assert "customers" in ligne["sql"] and ligne["question"] == "Quelle ville a le plus de clients ?"


def test_avis_reponse_introuvable(monkeypatch, tmp_path):
    client, _ = brancher(monkeypatch)
    monkeypatch.setattr(main, "FICHIER_AVIS", tmp_path / "avis.jsonl")
    r = client.post("/feedback", json={"session_id": "inconnue", "index": 0, "avis": "pouce_haut"})
    assert r.status_code == 404


def test_avis_invalide_refuse(monkeypatch, tmp_path):
    client, _ = brancher(monkeypatch)
    monkeypatch.setattr(main, "FICHIER_AVIS", tmp_path / "avis.jsonl")
    r = client.post("/feedback", json={"session_id": "s1", "index": 0, "avis": "bof"})
    assert r.status_code == 422