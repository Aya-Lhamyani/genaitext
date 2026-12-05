"""Tests du script qui fait répondre l'assistant aux questions Spider (sans modèle ni réseau)."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from eval.spider_executer import executer, lire_resultats, resume, schema_depuis_sqlite


@pytest.fixture
def base_spider(tmp_path):
    chemin = tmp_path / "demo.sqlite"
    conn = sqlite3.connect(chemin)
    conn.executescript("""
        CREATE TABLE "singer" ("Singer_ID" int PRIMARY KEY, "Name" text, "Song Name" text);
        CREATE TABLE "order" (id integer, singer_id int, note number, PRIMARY KEY (id, singer_id),
            FOREIGN KEY (singer_id) REFERENCES singer(Singer_ID));
    """)
    conn.commit()
    conn.close()
    return chemin


def test_schema_depuis_sqlite(base_spider):
    ddl = schema_depuis_sqlite(base_spider)
    bas = ddl.lower()                                       # SQLite peut changer la casse des types
    assert "create table singer (" in bas and "singer_id int primary key" in bas
    assert '"song name" text' in bas                        # nom avec espace : entre guillemets
    assert 'create table "order" (' in bas                  # mot réservé : entre guillemets
    assert "primary key (id, singer_id)" in bas             # clé primaire composée
    assert "foreign key (singer_id) references singer (singer_id)" in bas
    sqlite3.connect(":memory:").executescript(ddl)          # le schéma reconstruit est du SQL valide


class FauxGenerateur:
    def __init__(self, panne=False):
        self.panne = panne
        self.appels = 0

    def ask(self, question, langue):
        self.appels += 1
        if self.panne:
            raise RuntimeError("quota")
        return SimpleNamespace(sql="SELECT\n  count(*) FROM singer", valid=True, needs_clarification=False,
                               attempts=1, latency_s=1.5, warnings=[])


ECH = [{"id": f"S{i}", "db_id": "demo", "question": f"q{i}", "query": "SELECT 1", "difficulte": "easy"} for i in range(4)]


def test_executer_enregistre_et_met_sur_une_ligne(tmp_path):
    fichier = tmp_path / "p.jsonl"
    res = executer(ECH, lambda db: FauxGenerateur(), fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert len(res) == 4 and all(r["statut"] == "ok" for r in res.values())
    assert res["S0"]["sql"] == "SELECT count(*) FROM singer"
    assert len(lire_resultats(fichier)) == 4


def test_limite_et_reprise(tmp_path):
    fichier = tmp_path / "p.jsonl"
    gen = FauxGenerateur()
    executer(ECH, lambda db: gen, fichier, limite=2, dormir=lambda s: None, afficher=lambda *a: None)
    assert gen.appels == 2
    executer(ECH, lambda db: gen, fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert gen.appels == 4                                  # les deux premières ne sont pas refaites


def test_schema_illisible_est_definitif(tmp_path):
    def ouvrir(db):
        raise ValueError("schéma non lu")
    fichier = tmp_path / "p.jsonl"
    res = executer(ECH[:1], ouvrir, fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert res["S0"]["statut"] == "schema_illisible"
    gen = FauxGenerateur()
    executer(ECH[:1], lambda db: gen, fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert gen.appels == 0


def test_panne_arrete_apres_trois_echecs_puis_reprise(tmp_path):
    fichier = tmp_path / "p.jsonl"
    panne = FauxGenerateur(panne=True)
    res = executer(ECH, lambda db: panne, fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert panne.appels == 3 and all(r["statut"] == "service" for r in res.values())
    ok = FauxGenerateur()
    res = executer(ECH, lambda db: ok, fichier, dormir=lambda s: None, afficher=lambda *a: None)
    assert ok.appels == 4 and all(r["statut"] == "ok" for r in res.values())   # les erreurs du service sont refaites
    assert "4 réponses" in resume(res)