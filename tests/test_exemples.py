import re
import zlib
import numpy as np
import pandas as pd
from core.exemples import BaseExemples
from core.jeu_donnees import choisir, en_exemples, nettoyer, schema_seul


class FauxEmbedder:
    """Faux transformer pour les tests : compte les mots (sans réseau ni gros modèle)."""
    def encode(self, textes):
        m = np.zeros((len(textes), 512))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 512] += 1
        return m


EXEMPLES = [
    {"id": "1", "question": "How many customers live in each city?", "schema": "CREATE TABLE c (city TEXT);",
     "sql": "SELECT city, COUNT(*) FROM c GROUP BY city;", "complexite": "aggregation", "domaine": "retail"},
    {"id": "2", "question": "List the names of employees hired after 2020", "schema": "CREATE TABLE e (name TEXT, hired INT);",
     "sql": "SELECT name FROM e WHERE hired > 2020;", "complexite": "basic SQL", "domaine": "hr"},
    {"id": "3", "question": "Delete all cancelled orders", "schema": "CREATE TABLE o (status TEXT);",
     "sql": "DELETE FROM o WHERE status = 'cancelled';", "complexite": "basic SQL", "domaine": "retail"},
]


def test_recherche_du_plus_proche(tmp_path):
    base = BaseExemples(tmp_path / "chroma", FauxEmbedder())
    base.ajouter(EXEMPLES)
    r = base.chercher("count customers in each city", k=2)
    assert r[0].question.startswith("How many customers") and "GROUP BY" in r[0].sql
    assert 0 < r[0].score <= 1.0001 and r[0].score >= r[1].score


def test_relancer_ne_cree_pas_de_doublons(tmp_path):
    base = BaseExemples(tmp_path / "chroma", FauxEmbedder())
    base.ajouter(EXEMPLES)
    base.ajouter(EXEMPLES)
    assert base.taille() == 3


def test_persistance_sur_disque(tmp_path):
    BaseExemples(tmp_path / "chroma", FauxEmbedder()).ajouter(EXEMPLES)
    rouverte = BaseExemples(tmp_path / "chroma", FauxEmbedder())  # nouvel objet, même dossier
    assert rouverte.taille() == 3
    assert rouverte.chercher("delete cancelled orders", k=1)[0].question.startswith("Delete")


def test_filtre_par_complexite(tmp_path):
    base = BaseExemples(tmp_path / "chroma", FauxEmbedder())
    base.ajouter(EXEMPLES)
    r = base.chercher("customers city", k=3, complexite="basic SQL")
    assert r and all(x.complexite == "basic SQL" for x in r)


def test_base_vide(tmp_path):
    assert BaseExemples(tmp_path / "chroma", FauxEmbedder()).chercher("anything") == []


def test_schema_seul_retire_les_insert():
    ctx = "CREATE TABLE a (x INT); INSERT INTO a VALUES (1); CREATE TABLE b (y INT);"
    assert schema_seul(ctx) == "CREATE TABLE a (x INT);\nCREATE TABLE b (y INT);"


def test_choix_equilibre_par_complexite():
    df = pd.DataFrame({
        "sql_prompt": [f"q{i}" for i in range(100)],
        "sql_context": ["CREATE TABLE t (a INT);"] * 100,
        "sql": ["SELECT 1;"] * 100,
        "sql_complexity": ["basic SQL"] * 80 + ["window functions"] * 20,
    })
    choisi = choisir(nettoyer(df), 20)
    assert len(choisi) == 20
    assert (choisi["sql_complexity"] == "window functions").sum() >= 8  # la rare complexité n'est pas écrasée


def test_colonnes_absentes_message_clair():
    import pytest
    with pytest.raises(ValueError, match="Colonnes absentes"):
        nettoyer(pd.DataFrame({"autre": [1]}))


def test_conversion_en_exemples():
    df = nettoyer(pd.DataFrame({"sql_prompt": ["Q ?"], "sql_context": ["CREATE TABLE t (a INT);"], "sql": ["SELECT a FROM t;"]}))
    ex = en_exemples(df)[0]
    assert ex["question"] == "Q ?" and ex["schema"].startswith("CREATE TABLE") and ex["explication"] == ""