"""Tests de la préparation des réponses pour l'évaluation Spider (base SQLite factice au format de Spider, sans réseau)."""
import json
import sqlite3

import pytest

import eval.spider_repondre as sr
from core.generator import TextToSQL
from core.llm import LLMClient, LLMResponse, QuotaError
from core.schema import parse_schema

# DDL tel que Spider l'écrit dans ses bases SQLite : identifiants entre guillemets, clés composées, clés étrangères
DDL_SPIDER = [
    'CREATE TABLE "stadium" (\n"Stadium_ID" int,\n"Location" text,\n"Name" text,\n"Capacity" int,\nPRIMARY KEY ("Stadium_ID")\n)',
    'CREATE TABLE "singer" (\n"Singer_ID" int,\n"Name" text,\n"Country" text,\n"Age" int,\nPRIMARY KEY ("Singer_ID")\n)',
    'CREATE TABLE "concert" (\n"concert_ID" int,\n"concert_Name" text,\n"Stadium_ID" text,\n"Year" text,\nPRIMARY KEY ("concert_ID"),\nFOREIGN KEY ("Stadium_ID") REFERENCES "stadium"("Stadium_ID")\n)',
    'CREATE TABLE "singer_in_concert" (\n"concert_ID" int,\n"Singer_ID" text,\nPRIMARY KEY ("concert_ID","Singer_ID"),\nFOREIGN KEY ("concert_ID") REFERENCES "concert"("concert_ID"),\nFOREIGN KEY ("Singer_ID") REFERENCES "singer"("Singer_ID")\n)',
]


@pytest.fixture
def spider(tmp_path, monkeypatch):
    base = tmp_path / "database" / "concert_singer"
    base.mkdir(parents=True)
    con = sqlite3.connect(base / "concert_singer.sqlite")
    for ddl in DDL_SPIDER:
        con.execute(ddl)
    con.execute("INSERT INTO singer VALUES (1, 'Joe', 'France', 52)")
    con.commit()
    con.close()
    monkeypatch.setattr(sr, "BASES", tmp_path / "database")
    monkeypatch.setattr(sr, "DOSSIER", tmp_path / "sortie")
    (tmp_path / "sortie").mkdir()
    return tmp_path


class FauxLLM(LLMClient):
    def __init__(self, sql=None, clarifier=False, quota=False):
        self.sql, self.clarifier, self.quota = sql, clarifier, quota

    def complete(self, system, messages, max_tokens=4096):
        if self.quota:
            raise QuotaError("quota")
        d = {"needs_clarification": self.clarifier, "clarification_question": "Quoi ?" if self.clarifier else "",
             "sql": self.sql or "", "explanation": [], "expected_result": "", "assumptions": []}
        return LLMResponse(json.dumps(d), 0.2, "faux")


def Q(**extra):
    q = {"id": "S0001", "db_id": "concert_singer", "question": "How many singers are there?",
         "query": "SELECT count(*) FROM singer", "difficulte": "easy"}
    q.update(extra)
    return q


def fabrique_avec(llm):
    return lambda ddl: TextToSQL(llm, ddl, "sqlite")


def test_schema_lu_depuis_la_base_sqlite_et_compris_par_le_chatbot(spider):
    ddl = sr.schema_ddl("concert_singer")
    schema = parse_schema(ddl)
    assert set(schema.tables) == {"stadium", "singer", "concert", "singer_in_concert"}
    assert schema.tables["singer_in_concert"].columns[0].primary_key
    assert ("Stadium_ID", "stadium", "Stadium_ID") in schema.tables["concert"].foreign_keys


def test_question_valide(spider):
    r = sr.traiter(Q(), fabrique_avec(FauxLLM("SELECT count(*) FROM singer;")))
    assert r["statut"] == "valide" and r["valide"] is True
    assert r["pred"] == "SELECT count(*) FROM singer"  # une ligne, sans point-virgule final


def test_requete_multiligne_mise_sur_une_ligne(spider):
    r = sr.traiter(Q(), fabrique_avec(FauxLLM("SELECT count(*)\n  FROM singer\n WHERE Age > 20")))
    assert "\n" not in r["pred"] and r["pred"] == "SELECT count(*) FROM singer WHERE Age > 20"


def test_colonne_inventee_est_invalide(spider):
    r = sr.traiter(Q(), fabrique_avec(FauxLLM("SELECT salaire FROM singer")))
    assert r["statut"] == "invalide" and r["valide"] is False and r["essais"] == 3


def test_clarification_donne_une_prediction_vide(spider):
    r = sr.traiter(Q(), fabrique_avec(FauxLLM(clarifier=True)))
    assert r["statut"] == "clarification" and r["pred"] == sr.PREDICTION_VIDE and r["valide"] is False


def test_base_absente_est_signalee_sans_planter(spider):
    r = sr.traiter(Q(db_id="inconnue"), fabrique_avec(FauxLLM("SELECT 1")))
    assert r["statut"] == "schema_illisible" and r["pred"] == sr.PREDICTION_VIDE


def test_le_quota_remonte(spider):
    with pytest.raises(QuotaError):
        sr.traiter(Q(), fabrique_avec(FauxLLM(quota=True)))


def test_fichiers_gold_et_pred_alignes(spider):
    questions = [Q(id="S0001"), Q(id="S0002", query="SELECT name FROM singer"), Q(id="S0003")]
    resultats = {"S0001": {"pred": "SELECT 1"}, "S0003": {"pred": "SELECT 3"}}  # S0002 pas encore traitée
    gold, pred = sr.ecrire_fichiers(questions, resultats, "sans_rag")
    g = gold.read_text(encoding="utf-8").splitlines()
    p = pred.read_text(encoding="utf-8").splitlines()
    assert len(g) == len(p) == 2
    assert g[0].startswith("SELECT count(*) FROM singer\tconcert_singer") and p[1] == "SELECT 3\tconcert_singer"


def test_resume(spider):
    rows = {f"S{i}": {"statut": "valide" if i % 2 else "invalide", "valide": bool(i % 2), "temps": 1.0 + i,
                      "essais": 1 + (i % 3 == 0), "difficulte": ("easy", "hard")[i % 2]} for i in range(10)}
    texte = sr.resume(rows)
    assert "10 questions traitées" in texte and "sous 5 s" in texte and "corrigées automatiquement" in texte


def test_main_reprend_la_ou_il_s_est_arrete(spider, monkeypatch):
    questions = [Q(id=f"S000{i}") for i in range(4)]
    (spider / "sortie" / "echantillon.json").write_text(json.dumps(questions), encoding="utf-8")
    monkeypatch.setattr(sr, "get_client", lambda: FauxLLM("SELECT count(*) FROM singer"))
    monkeypatch.setattr(sr.time, "sleep", lambda s: None)
    sr.main(["--rag", "non", "--limite", "2"])
    fait = json.loads((spider / "sortie" / "resultats_sans_rag.json").read_text(encoding="utf-8"))
    assert len(fait) == 2
    sr.main(["--rag", "non"])  # la suite : 2 questions restantes
    fait = json.loads((spider / "sortie" / "resultats_sans_rag.json").read_text(encoding="utf-8"))
    assert len(fait) == 4
    assert len((spider / "sortie" / "pred_sans_rag.sql").read_text(encoding="utf-8").splitlines()) == 4


def test_main_s_arrete_proprement_sur_quota(spider, monkeypatch):
    (spider / "sortie" / "echantillon.json").write_text(json.dumps([Q(id="S0001"), Q(id="S0002")]), encoding="utf-8")
    monkeypatch.setattr(sr, "get_client", lambda: FauxLLM(quota=True))
    monkeypatch.setattr(sr.time, "sleep", lambda s: None)
    sr.main(["--rag", "non"])
    assert not (spider / "sortie" / "resultats_sans_rag.json").exists()
    assert (spider / "sortie" / "pred_sans_rag.sql").read_text(encoding="utf-8") == ""