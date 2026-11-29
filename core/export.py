"""Export de la session (questions, requêtes, cours, résumés et fiches) en Markdown et en PDF."""
from __future__ import annotations
import io
import textwrap
from xml.sax.saxutils import escape


def _blocs_sql(i: int, h: dict, r: dict) -> list:
    blocs = [("h2", f"{i}. {h['question']}")]
    if r.get("needs_clarification"):
        return blocs + [("kv", "Précision demandée :", r.get("clarification_question", ""))]
    blocs.append(("code", r.get("sql", "")))
    if not r.get("valid"):
        blocs.append(("note", "Requête non fiable : la vérification a échoué."))
    for w in r.get("warnings", []):
        blocs.append(("note", w))
    if r.get("explanation"):
        blocs.append(("ul", [f"{e.get('part', '')} → {e.get('meaning', '')}" for e in r["explanation"]]))
    if r.get("expected_result"):
        blocs.append(("kv", "Résultat attendu :", r["expected_result"]))
    if r.get("assumptions"):
        blocs.append(("kv", "Hypothèses :", " ; ".join(r["assumptions"])))
    return blocs


def _blocs_cours(i: int, h: dict, r: dict) -> list:
    blocs = [("h2", f"{i}. {h['question']}"), ("p", r.get("texte", ""))]
    if r.get("sources"):
        blocs.append(("kv", "Sources du cours :", " ; ".join(s["titre"] for s in r["sources"])))
    return blocs


def _blocs_fiche(i: int, h: dict, r: dict) -> list:
    label = "Résumé" if r.get("type_document") == "resume" else "Fiche de révision"
    blocs = [("h2", f"{i}. {label} : {r.get('titre') or h['question']}")]
    if not r.get("exploitable", True):
        return blocs + [("note", "Document non exploitable : reformulez la notion.")]
    if not r.get("couvert_par_cours", True):
        blocs.append(("note", "Notion absente du cours : contenu issu de connaissances générales."))
    if r.get("resume"):
        blocs.append(("p", r["resume"]))
    if r.get("points_cles"):
        blocs += [("h3", "Points clés"), ("ul", r["points_cles"])]
    if r.get("exemple_sql"):
        blocs += [("h3", "Exemple"), ("code", r["exemple_sql"])]
        if not r.get("exemple_verifie", True):
            blocs.append(("note", "Exemple non vérifié par rapport au schéma : à relire avant utilisation."))
        if r.get("explication_exemple"):
            blocs.append(("p", r["explication_exemple"]))
    if r.get("erreurs_courantes"):
        blocs += [("h3", "Erreurs courantes"), ("ul", r["erreurs_courantes"])]
    if r.get("a_retenir"):
        blocs.append(("kv", "À retenir :", r["a_retenir"]))
    if r.get("sources"):
        blocs.append(("kv", "Sources du cours :", " ; ".join(s["titre"] for s in r["sources"])))
    return blocs


def construire_blocs(historique: list, contenu: str = "tout") -> list:
    """Transforme l'historique en blocs neutres, utilisés ensuite par le rendu Markdown et le rendu PDF.
    contenu = "fiches" : seulement les résumés et fiches. Renvoie une liste vide s'il n'y a rien à exporter."""
    selection = [h for h in historique if contenu != "fiches" or h["mode"] == "fiche"]
    if not selection:
        return []
    titre = "Résumés et fiches - Assistant SQL" if contenu == "fiches" else "Historique de la session - Assistant SQL"
    blocs = [("h1", titre)]
    for i, h in enumerate(selection, 1):
        r = h["reponse"]
        if h["mode"] == "fiche":
            blocs += _blocs_fiche(i, h, r)
        elif h["mode"] == "learn":
            blocs += _blocs_cours(i, h, r)
        else:
            blocs += _blocs_sql(i, h, r)
    return blocs


def en_markdown(blocs: list) -> str:
    sortie = []
    for b in blocs:
        k = b[0]
        if k == "h1":
            sortie += [f"# {b[1]}", ""]
        elif k == "h2":
            sortie += [f"## {b[1]}", ""]
        elif k == "h3":
            sortie += [f"### {b[1]}", ""]
        elif k == "p":
            sortie += [b[1], ""]
        elif k == "kv":
            sortie += [f"**{b[1]}** {b[2]}", ""]
        elif k == "ul":
            sortie += [f"- {x}" for x in b[1]] + [""]
        elif k == "code":
            sortie += ["```sql", b[1], "```", ""]
        elif k == "note":
            sortie += [f"> ⚠️ {b[1]}", ""]
    return "\n".join(sortie)


def _pdf_texte(texte) -> str:
    """Les polices PDF standard gèrent les accents mais pas les flèches ni les emojis : on les remplace."""
    t = str(texte).replace("→", "->").replace("⚠️", "").replace("⚠", "")
    return t.encode("cp1252", "replace").decode("cp1252")


def _code_pdf(texte: str) -> str:
    lignes = []
    for ligne in _pdf_texte(texte).splitlines() or [""]:
        lignes += textwrap.wrap(ligne, 90, subsequent_indent="    ", drop_whitespace=False) or [""]
    return "\n".join(lignes)


def en_pdf(blocs: list) -> bytes:
    """Génère le PDF avec reportlab (import ici : l'API démarre même si la bibliothèque est absente)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    corps = styles["BodyText"]
    st_h1 = ParagraphStyle("h1x", parent=styles["Title"], fontSize=18, spaceAfter=10)
    st_h2 = ParagraphStyle("h2x", parent=styles["Heading2"], spaceBefore=14)
    st_h3 = ParagraphStyle("h3x", parent=styles["Heading3"])
    st_code = ParagraphStyle("codex", parent=styles["Code"], fontSize=8.5, leading=11,
                             backColor=colors.whitesmoke, borderPadding=4, spaceBefore=4, spaceAfter=8)
    st_note = ParagraphStyle("notex", parent=corps, textColor=colors.HexColor("#9a3412"))

    def para(texte, style):
        return Paragraph(escape(_pdf_texte(texte)).replace("\n", "<br/>"), style)

    histoire = []
    for b in blocs:
        k = b[0]
        if k == "h1":
            histoire.append(para(b[1], st_h1))
        elif k == "h2":
            histoire.append(para(b[1], st_h2))
        elif k == "h3":
            histoire.append(para(b[1], st_h3))
        elif k == "p":
            histoire.append(para(b[1], corps))
        elif k == "kv":
            histoire.append(Paragraph(f"<b>{escape(_pdf_texte(b[1]))}</b> {escape(_pdf_texte(b[2]))}", corps))
        elif k == "ul":
            histoire.append(ListFlowable([ListItem(para(x, corps)) for x in b[1]], bulletType="bullet", leftIndent=14))
            histoire.append(Spacer(1, 6))
        elif k == "code":
            histoire.append(Preformatted(_code_pdf(b[1]), st_code))
        elif k == "note":
            histoire.append(para("Attention : " + b[1], st_note))

    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title="Assistant SQL")
    doc.build(histoire)
    return tampon.getvalue()