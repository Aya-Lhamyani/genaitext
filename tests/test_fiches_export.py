"""Tests des résumés/fiches (EF6) et de l'export Markdown/PDF, sans réseau."""
import json
import re
import zlib
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.main as main
from core.export import construire_blocs, en_markdown, en_pdf
from core.fiches import GenerateurFiches
from core.llm import LLMClient, LLMResponse
from core.rag import BaseConnaissances, charger_cours

RACINE = Path(__file__).parent.parent
DDL = (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")

FICHE = {"titre": "La jointure INNER JOIN", "resume": "Une jointure relie deux tables.",
         "points_cles": ["INNER JOIN garde les correspondances"],
         "exemple_sql": "SELECT city FROM customers", "explication_exemple": "Liste les villes des clients.",
         "erreurs_courantes": ["Oublier la condition ON"], "a_retenir": "Toujours écrire ON.",
         "couvert_par_cours": True}


class FauxLLM(LLMClient):
    def __init__(self, data=None, texte=None):
        self.data = FICHE if data is None else data
        self.texte = texte
        self.systemes = []

    def complete(self, system, messages, max_tokens=4096):
        self.systemes.append(system)
        return LLMResponse(self.texte if self.texte is not None else json.dumps(self.data), 0.01, "faux")


class FauxEmbedder:
    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


def base():
    return BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), FauxEmbedder())


def generateur(llm):
    return GenerateurFiches(llm, base(), DDL, "sqlite")


# ---------- Génération ----------
def test_fiche_complete():
    f = generateur(FauxLLM()).generer("JOIN", "fiche", "fr")
    assert f.exploitable and f.titre == FICHE["titre"]
    assert f.exemple_verifie is True
    assert len(f.sources) > 0


def test_resume_consigne_dans_le_prompt():
    llm = FauxLLM()
    generateur(llm).generer("JOIN", "resume", "fr")
    assert "RÉSUMÉ" in llm.systemes[0]


def test_exemple_invalide_signale():
    f = generateur(FauxLLM(dict(FICHE, exemple_sql="SELECT salaire FROM employes"))).generer("JOIN", "fiche", "fr")
    assert f.exemple_verifie is False
    assert f.erreurs_exemple


def test_notion_hors_cours_signalee():
    f = generateur(FauxLLM(dict(FICHE, couvert_par_cours=False))).generer("ACID", "fiche", "fr")
    assert f.couvert_par_cours is False


def test_reponse_non_exploitable():
    llm = FauxLLM(texte="pas du json")
    f = generateur(llm).generer("JOIN", "fiche", "fr")
    assert f.exploitable is False
    assert len(llm.systemes) == 2  # un deuxième essai a bien été tenté


def test_type_inconnu():
    with pytest.raises(ValueError):
        generateur(FauxLLM()).generer("JOIN", "poster", "fr")


# ---------- Export ----------
def historique():
    fiche = dict(FICHE, mode="fiche", type_document="fiche", exploitable=True, exemple_verifie=True,
                 sources=[{"titre": "JOIN", "score": 0.9}])
    sql = {"mode": "sql", "sql": "SELECT 1", "valid": True, "warnings": ["Requête destructrice"],
           "explanation": [{"part": "SELECT 1", "meaning": "renvoie 1"}], "expected_result": "une ligne"}
    return [{"mode": "sql", "question": "Donne 1", "reponse": sql},
            {"mode": "fiche", "question": "JOIN", "reponse": fiche}]


def test_markdown_tout():
    md = en_markdown(construire_blocs(historique()))
    assert "Donne 1" in md and "Points clés" in md and "```sql" in md


def test_markdown_fiches_seulement():
    md = en_markdown(construire_blocs(historique(), "fiches"))
    assert "Points clés" in md and "Donne 1" not in md


def test_rien_a_exporter():
    assert construire_blocs(historique()[:1], "fiches") == []
    assert construire_blocs([]) == []


def test_pdf_valide_avec_accents_et_fleches():
    pytest.importorskip("reportlab")
    h = historique()
    h[0]["reponse"]["explanation"][0]["meaning"] = "résultat → très élevé ⚠️"
    pdf = en_pdf(construire_blocs(h))
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000


# ---------- API ----------
@pytest.fixture
def client(monkeypatch):
    main.HISTORIQUE.clear()
    monkeypatch.setattr(main, "get_llm", lambda: FauxLLM())
    monkeypatch.setattr(main, "get_embedder", lambda: FauxEmbedder())
    monkeypatch.setattr(main, "get_base_connaissances", base)
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    return TestClient(main.app)


def corps(**extra):
    d = {"notion": "JOIN", "type_document": "fiche", "ddl": DDL, "dialecte": "sqlite", "langue": "fr", "session_id": "s1"}
    d.update(extra)
    return d


def test_api_fiche(client):
    r = client.post("/fiche", json=corps())
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "fiche" and d["titre"] == FICHE["titre"]
    assert len(client.get("/history/s1").json()) == 1


def test_api_type_invalide(client):
    assert client.post("/fiche", json=corps(type_document="poster")).status_code == 422


def test_api_dialecte_inconnu(client):
    assert client.post("/fiche", json=corps(dialecte="oracle")).status_code == 422


def test_api_export_fiches_markdown(client):
    client.post("/fiche", json=corps())
    r = client.get("/export/s1", params={"format": "md", "contenu": "fiches"})
    assert r.status_code == 200 and "Points clés" in r.text


def test_api_export_fiches_pdf(client):
    pytest.importorskip("reportlab")
    client.post("/fiche", json=corps())
    r = client.get("/export/s1", params={"format": "pdf", "contenu": "fiches"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_api_export_fiches_sans_fiche(client):
    assert client.get("/export/inconnue", params={"contenu": "fiches"}).status_code == 404