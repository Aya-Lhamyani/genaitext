"""Tests du rendu PDF moderne et de l'export Markdown enrichi (sans réseau)."""
import pytest

from core.export import construire_blocs, en_markdown, en_pdf
from core.pdf_moderne import formater_sql, inline, markdown_vers_flowables, sql_colore, texte_pdf

SQL = {"mode": "sql", "sql": "SELECT c.country, SUM(oi.quantity * p.unit_price) AS total FROM customers c JOIN orders o ON c.customer_id = o.customer_id JOIN order_items oi ON o.order_id = oi.order_id JOIN products p ON oi.product_id = p.product_id GROUP BY c.country ORDER BY total DESC;",
       "valid": True, "warnings": [], "errors": [], "attempts": 1, "latency_s": 3.9, "langue": "fr",
       "explanation": [{"part": "GROUP BY c.country", "meaning": "Regroupe par pays -> un total par pays"}],
       "expected_result": "Une liste de pays", "assumptions": ["quantité x prix"]}
DELETE = dict(SQL, sql="DELETE FROM orders", warnings=["Requête destructrice", "Pas de clause WHERE"])
INVALIDE = dict(SQL, valid=False, errors=["Colonne inexistante : 'customers.phone'"])
CLARIF = {"mode": "sql", "needs_clarification": True, "clarification_question": "Quelle période ?", "latency_s": 1.0, "langue": "fr"}
LEARN = {"mode": "learn", "texte": "La différence est **le moment** :\n\n- `WHERE` filtre les lignes\n- `HAVING` filtre les groupes\n\n```sql\nSELECT 1;\n```\nFin.",
         "sources": [{"titre": "HAVING", "score": 0.7}], "latency_s": 2.0, "langue": "fr"}
FICHE = {"mode": "fiche", "type_document": "fiche", "titre": "GROUP BY", "resume": "Regroupe.", "points_cles": ["a", "b"],
         "exemple_sql": "SELECT city FROM customers GROUP BY city", "explication_exemple": "Compte.", "erreurs_courantes": ["x"],
         "a_retenir": "y", "exploitable": True, "exemple_verifie": False, "couvert_par_cours": False,
         "sources": [{"titre": "GROUP BY", "score": 0.9}], "latency_s": 3.0, "langue": "fr"}
RESUME = dict(FICHE, type_document="resume", titre="Résumé de JOIN")
ILLISIBLE = {"mode": "fiche", "type_document": "fiche", "exploitable": False, "latency_s": 1.0, "langue": "fr"}


def historique():
    return [{"mode": "sql", "question": "Revenu par pays ?", "reponse": SQL},
            {"mode": "sql", "question": "Supprime tout", "reponse": DELETE},
            {"mode": "sql", "question": "Numéro de téléphone", "reponse": INVALIDE},
            {"mode": "sql", "question": "Meilleures ventes ?", "reponse": CLARIF},
            {"mode": "learn", "question": "WHERE ou HAVING ?", "reponse": LEARN},
            {"mode": "fiche", "question": "Fiche GROUP BY", "reponse": FICHE},
            {"mode": "fiche", "question": "Résumé JOIN", "reponse": RESUME},
            {"mode": "fiche", "question": "???", "reponse": ILLISIBLE}]


def test_pdf_tous_les_cas():
    pdf = en_pdf(construire_blocs(historique()))
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000


def test_pdf_fiches_seulement():
    assert en_pdf(construire_blocs(historique(), "fiches")).startswith(b"%PDF")


def test_pdf_session_longue_plusieurs_pages():
    pypdf = pytest.importorskip("pypdf")
    import io
    pdf = en_pdf(construire_blocs(historique() * 6))
    assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages) >= 4


def test_pdf_contient_les_textes_et_pas_de_balises_markdown():
    pypdf = pytest.importorskip("pypdf")
    import io
    texte = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(en_pdf(construire_blocs(historique())))).pages)
    assert "SOMMAIRE" in texte and "Revenu par pays" in texte and "GROUP BY" in texte
    assert "**" not in texte and "```" not in texte


def test_pdf_requete_tres_longue():
    longue = "SELECT a" + ",\n  col" * 120 + "\nFROM t"
    h = [{"mode": "sql", "question": "Longue", "reponse": dict(SQL, sql=longue)}]
    assert en_pdf(construire_blocs(h)).startswith(b"%PDF")


def test_pdf_caracteres_speciaux():
    meaning = "résultat → très élevé ⚠️ <b>&</b> ≥ 5 “ok”"
    h = [{"mode": "sql", "question": "Accents é è à <script> & \"x\"", "reponse": dict(SQL, explanation=[{"part": "a < b", "meaning": meaning}])}]
    assert en_pdf(construire_blocs(h)).startswith(b"%PDF")


def test_statuts_dans_le_sommaire():
    blocs = construire_blocs(historique())
    statuts = [e["statut"] for e in next(b for b in blocs if b[0] == "sommaire")[1]]
    assert statuts == ["ok", "att", "ko", "info", "doc", "doc", "doc", "ko"]


def test_statistiques():
    stats = next(b for b in construire_blocs(historique()) if b[0] == "stats")[1]
    assert stats["questions"] == 8 and stats["sql"] == 3 and stats["verifiees"] == 2 and stats["documents"] == 4


def test_texte_pdf_remplace_ce_que_les_polices_standard_ne_savent_pas_ecrire():
    assert texte_pdf("a → b ⚠️ ≥ 3") == "a -> b  >= 3"
    assert texte_pdf("é à ç") == "é à ç"


def test_inline_echappe_et_met_en_forme():
    html = inline("**gras** `code` <b>&")
    assert "<b>gras</b>" in html and "Courier" in html and "&lt;b&gt;&amp;" in html


def test_formater_sql():
    joli = formater_sql("SELECT a, b FROM t1 JOIN t2 ON t1.id = t2.id WHERE a > 3 GROUP BY a, b ORDER BY a DESC")
    assert "\n" in joli and joli.count("\n") >= 4
    court = "SELECT 1"
    assert formater_sql(court) == court
    deja = "SELECT a\nFROM t"
    assert formater_sql(deja) == deja
    assert formater_sql("ceci n'est pas du SQL " * 6).startswith("ceci")  # illisible : renvoyé tel quel


def test_sql_colore():
    html = sql_colore("SELECT COUNT(*) FROM t WHERE x < 5 AND n = 'a<b' -- note")
    assert "&lt;" in html and "<b>SELECT</b>" in html and "COUNT" in html and "<i>" in html


def test_markdown_vers_flowables():
    elements = markdown_vers_flowables("# Titre\n\nUn **texte**.\n\n- a\n- b\n\n1. un\n2. deux\n\n```sql\nSELECT 1\n```\n")
    assert len(elements) >= 5


def test_markdown_bloc_de_code_non_ferme():
    assert markdown_vers_flowables("Début\n```sql\nSELECT 1")


def test_export_markdown_enrichi():
    md = en_markdown(construire_blocs(historique()))
    assert "## Sommaire" in md and "| 1 |" in md and "```sql" in md
    assert "Points clés" in md and "Erreurs courantes" in md and "Sources du cours" in md