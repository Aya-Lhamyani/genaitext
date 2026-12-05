"""Rendu PDF moderne des blocs produits par core/export.py (reportlab : polices standard, aucune installation de police)."""
from __future__ import annotations
import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (CondPageBreak, ListFlowable, ListItem, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

# ---------- Palette ----------
INDIGO, INDIGO_FONCE, INDIGO_CLAIR = "#7C5CFC", "#5B3FD6", "#F1EDFF"
ARDOISE, TEXTE, GRIS, TRAIT, FOND = "#0F172A", "#1E293B", "#64748B", "#E2E8F0", "#F8FAFC"
VERT, VERT_CLAIR = "#15803D", "#DCFCE7"
ROUGE, ROUGE_CLAIR = "#B91C1C", "#FEE2E2"
AMBRE, AMBRE_CLAIR = "#B45309", "#FEF3C7"
SARCELLE, VIOLET, BLEU = "#0F766E", "#7C3AED", "#0369A1"

ACCENT = {"sql": INDIGO, "learn": SARCELLE, "fiche": VIOLET, "resume": VIOLET}
LIBELLE = {"sql": "REQUÊTE SQL", "learn": "EXPLICATION", "fiche": "FICHE", "resume": "RÉSUMÉ"}
LIBELLE_COURT = {"sql": "Requête SQL", "learn": "Explication", "fiche": "Fiche", "resume": "Résumé"}
STATUT = {"ok": ("Vérifiée", VERT), "att": ("Attention", AMBRE), "ko": ("À revoir", ROUGE),
          "info": ("Précision", BLEU), "doc": ("Document", GRIS)}

LARGEUR = A4[0] - 3.6 * cm  # largeur utile (marges de 1,8 cm)


NOM = "SQLens"


def _marque(texte: str) -> str:
    """Remplace l'ancien nom de l'application par le nom actuel (ex. dans le titre venant de core/export.py)."""
    return (texte or "").replace("Assistant SQL", NOM).replace("ASSISTANT SQL", NOM.upper())

def c(code: str):
    return colors.HexColor(code)


# ---------- Styles ----------
def _style(nom, **kw):
    base = dict(fontName="Helvetica", fontSize=9.5, leading=14, textColor=c(TEXTE))
    base.update(kw)
    return ParagraphStyle(nom, **base)


S_CORPS = _style("corps", spaceAfter=5)
S_PETIT = _style("petit", fontSize=8, leading=11, textColor=c(GRIS))
S_LABEL = _style("label", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=c(INDIGO), spaceBefore=8, spaceAfter=3)
S_H3 = _style("h3", fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=c(INDIGO_FONCE), spaceBefore=8, spaceAfter=3)
S_QUESTION = _style("question", fontName="Helvetica-Bold", fontSize=11, leading=14.5, textColor=c(ARDOISE))
S_CODE = _style("code", fontName="Courier", fontSize=8.4, leading=12, textColor=c("#E2E8F0"))
S_CASE = _style("case", fontSize=8.6, leading=12)
S_CASE_CODE = _style("casecode", fontName="Courier", fontSize=8, leading=11, textColor=c(ARDOISE))
S_ENTETE = _style("entete", fontName="Helvetica-Bold", fontSize=8, leading=11, textColor=colors.white)
S_BIG = _style("big", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=c(INDIGO_FONCE))


# ---------- Texte ----------
def texte_pdf(texte) -> str:
    """Les polices PDF standard gèrent les accents mais pas les flèches ni les emojis : on les remplace."""
    t = str(texte)
    for a, b in (("→", "->"), ("←", "<-"), ("⚠️", ""), ("⚠", ""), ("✅", ""), ("❌", ""), ("≥", ">="), ("≤", "<="),
                 ("’", "'"), ("“", '"'), ("”", '"'), ("\u202f", " "), ("\u00a0", " ")):
        t = t.replace(a, b)
    return t.encode("cp1252", "replace").decode("cp1252")


def inline(texte) -> str:
    """Texte brut ou Markdown léger (gras, italique, code) -> balises reportlab, avec échappement XML."""
    t = escape(texte_pdf(texte))
    t = re.sub(r"`([^`\n]+)`", rf'<font face="Courier" color="{ROUGE}" backColor="#F1F5F9">&nbsp;\1&nbsp;</font>', t)
    t = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<i>\1</i>", t)
    return t.replace("\n", "<br/>")


def p(texte, style=S_CORPS):
    return Paragraph(inline(texte), style)


# ---------- SQL : mise en forme et coloration ----------
MOTS_SQL = set("""SELECT FROM WHERE JOIN LEFT RIGHT INNER OUTER FULL CROSS ON GROUP BY ORDER HAVING LIMIT TOP OFFSET AS AND OR NOT
NULL IS IN EXISTS BETWEEN LIKE ILIKE DISTINCT UNION ALL INTERSECT EXCEPT CASE WHEN THEN ELSE END INSERT INTO VALUES UPDATE SET
DELETE CREATE TABLE ALTER DROP ADD COLUMN PRIMARY KEY FOREIGN REFERENCES DEFAULT CHECK UNIQUE INDEX VIEW WITH OVER PARTITION ASC
DESC USING WINDOW ROWS RANGE UNBOUNDED PRECEDING FOLLOWING CURRENT ROW TRUE FALSE""".split())
FONCTIONS = set("""COUNT SUM AVG MIN MAX ROUND COALESCE NULLIF CAST UPPER LOWER LENGTH SUBSTR SUBSTRING TRIM CONCAT ABS
ROW_NUMBER RANK DENSE_RANK LAG LEAD NTILE STRFTIME DATE DATEPART DATEDIFF DATE_TRUNC EXTRACT NOW YEAR MONTH DAY""".split())
JETON = re.compile(r"(--[^\n]*)|('(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z_0-9]*)|(\s+)|(.)", re.S)


def formater_sql(sql: str) -> str:
    """Met en forme (retours à la ligne et indentation) une requête écrite sur une seule ligne. Sinon : inchangée."""
    sql = (sql or "").strip()
    if "\n" in sql or len(sql) < 70:
        return sql
    try:
        import sqlglot
        joli = ";\n\n".join(sqlglot.transpile(sql, pretty=True))
        return joli + (";" if sql.endswith(";") else "")
    except Exception:
        return sql


def sql_colore(sql: str) -> str:
    morceaux = []
    for m in JETON.finditer(texte_pdf(sql)):
        commentaire, chaine, nombre, mot, blanc, autre = m.groups()
        if commentaire:
            morceaux.append(f'<font color="#94A3B8"><i>{escape(commentaire)}</i></font>')
        elif chaine:
            morceaux.append(f'<font color="#86EFAC">{escape(chaine)}</font>')
        elif nombre:
            morceaux.append(f'<font color="#FDBA74">{nombre}</font>')
        elif mot:
            haut = mot.upper()
            if haut in MOTS_SQL:
                morceaux.append(f'<font color="#7DD3FC"><b>{escape(mot)}</b></font>')
            elif haut in FONCTIONS:
                morceaux.append(f'<font color="#FDE68A">{escape(mot)}</font>')
            else:
                morceaux.append(escape(mot))
        elif blanc:
            if "\n" in blanc:
                lignes = blanc.split("\n")
                morceaux.append("<br/>" * (len(lignes) - 1) + "&nbsp;" * len(lignes[-1]))
            else:
                morceaux.append(" ")
        else:
            morceaux.append(escape(autre))
    return "".join(morceaux)


def bloc_code(sql: str) -> list:
    """Bloc de code sombre arrondi, découpé en tranches pour pouvoir passer d'une page à l'autre."""
    lignes = formater_sql(sql).splitlines() or [""]
    elements = []
    for debut in range(0, len(lignes), 36):
        tranche = "\n".join(lignes[debut:debut + 36])
        t = Table([[Paragraph(sql_colore(tranche), S_CODE)]], colWidths=[LARGEUR])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c(ARDOISE)), ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
        elements.append(t)
    elements.append(Spacer(1, 7))
    return elements


# ---------- Éléments de mise en page ----------
def encadre_colore(contenu, fond, trait, texte_couleur=TEXTE, titre=None):
    """Boîte à fond clair et barre colorée à gauche."""
    elements = []
    if titre:
        elements.append(Paragraph(escape(texte_pdf(titre)).upper(), _style("t_enc", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=c(trait))))
        elements.append(Spacer(1, 2))
    style = _style("enc", fontSize=9, leading=13, textColor=c(texte_couleur), spaceAfter=0)
    if isinstance(contenu, list):
        elements.append(ListFlowable([ListItem(Paragraph(inline(x), style)) for x in contenu], bulletType="bullet",
                                     bulletColor=c(trait), leftIndent=11, bulletFontSize=7))
    else:
        elements.append(Paragraph(inline(contenu), style))
    t = Table([[elements]], colWidths=[LARGEUR])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c(fond)), ("LINEBEFORE", (0, 0), (0, -1), 3, c(trait)),
        ("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return [t, Spacer(1, 6)]


def bandeau(titre: str, stats: dict | None):
    sous = f"Session du {stats['genere']}" if stats else ""
    t = Table([[Paragraph(f'<font color="#C7D2FE" size="8"><b>{escape(NOM.upper())}  ·  RAPPORT DE SESSION</b></font>', _style("b0", leading=11))],
               [Paragraph(f'<font color="white"><b>{escape(texte_pdf(_marque(titre)))}</b></font>', _style("b1", fontSize=19, leading=23))],
               [Paragraph(f'<font color="#C7D2FE">{escape(texte_pdf(sous))}</font>', _style("b2", fontSize=9, leading=12))]],
              colWidths=[LARGEUR])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c(INDIGO_FONCE)), ("ROUNDEDCORNERS", [9, 9, 9, 9]),
        ("LEFTPADDING", (0, 0), (-1, -1), 18), ("RIGHTPADDING", (0, 0), (-1, -1), 18),
        ("TOPPADDING", (0, 0), (0, 0), 16), ("BOTTOMPADDING", (0, 0), (0, 0), 0),
        ("TOPPADDING", (0, 1), (-1, 1), 3), ("BOTTOMPADDING", (0, 1), (-1, 1), 2),
        ("TOPPADDING", (0, 2), (-1, 2), 0), ("BOTTOMPADDING", (0, 2), (-1, 2), 16)]))
    return [t, Spacer(1, 12)]


def cartes(stats: dict):
    donnees = [(str(stats["questions"]), "Questions posées"),
               (f"{stats['verifiees']}/{stats['sql']}", "Requêtes vérifiées"),
               (str(stats["documents"]), "Explications et fiches"),
               (f"{stats['temps_moyen']:.1f} s", "Temps moyen")]
    largeur_carte = (LARGEUR - 3 * 0.25 * cm) / 4
    cellules = []
    for valeur, libelle in donnees:
        carte = Table([[Paragraph(valeur, S_BIG)], [Paragraph(libelle.upper(), _style("lc", fontName="Helvetica-Bold", fontSize=6.8, leading=9, textColor=c(GRIS)))]],
                      colWidths=[largeur_carte])
        carte.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c(INDIGO_CLAIR)), ("ROUNDEDCORNERS", [7, 7, 7, 7]),
            ("LEFTPADDING", (0, 0), (-1, -1), 11), ("TOPPADDING", (0, 0), (0, 0), 9),
            ("BOTTOMPADDING", (0, 0), (0, 0), 1), ("TOPPADDING", (0, 1), (0, 1), 0), ("BOTTOMPADDING", (0, 1), (0, 1), 9)]))
        cellules.append(carte)
    cadre = Table([cellules], colWidths=[largeur_carte + 0.25 * cm] * 3 + [largeur_carte])
    cadre.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [cadre, Spacer(1, 14)]


def sommaire(lignes: list):
    entete = [Paragraph(x, S_ENTETE) for x in ("N°", "QUESTION", "TYPE", "STATUT", "TEMPS")]
    rows = [entete]
    for e in lignes:
        libelle, couleur = STATUT[e["statut"]]
        q = e["question"] if len(e["question"]) <= 62 else e["question"][:60].rstrip() + "..."
        rows.append([Paragraph(str(e["i"]), S_CASE), Paragraph(inline(q), S_CASE),
                     Paragraph(f'<font color="{ACCENT[e["mode"]]}"><b>{LIBELLE_COURT[e["mode"]]}</b></font>', S_CASE),
                     Paragraph(f'<font color="{couleur}"><b>{libelle}</b></font>', S_CASE),
                     Paragraph(f'{e["temps"]:.1f} s' if e["temps"] else "-", S_CASE)])
    t = Table(rows, colWidths=[1.0 * cm, LARGEUR - 1.0 * cm - 2.6 * cm - 2.4 * cm - 1.7 * cm, 2.6 * cm, 2.4 * cm, 1.7 * cm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c(INDIGO)), ("ROUNDEDCORNERS", [5, 5, 5, 5]),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c(FOND)]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, c(TRAIT)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return [Paragraph("SOMMAIRE", S_LABEL), t, Spacer(1, 6)]


def entete_entree(e: dict):
    accent = ACCENT[e["mode"]]
    pastille = Paragraph(f'<font color="white"><b>{e["i"]}</b></font>', _style("pas", fontSize=12, leading=14, alignment=1))
    droite = Paragraph(f'<font color="{accent}"><b>{LIBELLE[e["mode"]]}</b></font><br/><font size="7" color="{GRIS}">{escape(texte_pdf(e["meta"]))}</font>',
                       _style("dr", fontSize=7.5, leading=10, alignment=TA_RIGHT))
    t = Table([[pastille, Paragraph(inline(e["question"]), S_QUESTION), droite]],
              colWidths=[1.0 * cm, LARGEUR - 1.0 * cm - 3.6 * cm, 3.6 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c(FOND)), ("BACKGROUND", (0, 0), (0, 0), c(accent)),
        ("ROUNDEDCORNERS", [7, 7, 7, 7]), ("BOX", (0, 0), (-1, -1), 0.5, c(TRAIT)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (1, 0), (1, 0), 11), ("RIGHTPADDING", (-1, 0), (-1, 0), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
    return [CondPageBreak(5.5 * cm), Spacer(1, 6), t, Spacer(1, 8)]


def tableau_explication(entetes, lignes):
    rows = [[Paragraph(entetes[0].upper(), S_ENTETE), Paragraph(entetes[1].upper(), S_ENTETE)]]
    for part, role in lignes:
        rows.append([Paragraph(escape(texte_pdf(part)).replace("\n", "<br/>"), S_CASE_CODE), Paragraph(inline(role), S_CASE)])
    t = Table(rows, colWidths=[LARGEUR * 0.42, LARGEUR * 0.58], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c(INDIGO)), ("ROUNDEDCORNERS", [5, 5, 5, 5]),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c(FOND)]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, c(TRAIT)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return [t, Spacer(1, 6)]


def liste_a_puces(items, numerotee=False):
    return ListFlowable([ListItem(p(x)) for x in items], bulletType="1" if numerotee else "bullet",
                        bulletColor=c(INDIGO), leftIndent=14, bulletFontSize=8 if not numerotee else 9)


def markdown_vers_flowables(texte: str) -> list:
    """Rend le texte d'une explication (Markdown léger produit par le modèle) : titres, listes, code, gras, code en ligne."""
    elements, paragraphe, puces, numeros, code, dans_code = [], [], [], [], [], False

    def vider():
        if paragraphe:
            elements.append(p(" ".join(paragraphe)))
            paragraphe.clear()
        if puces:
            elements.extend([liste_a_puces(puces[:]), Spacer(1, 4)])
            puces.clear()
        if numeros:
            elements.extend([liste_a_puces(numeros[:], True), Spacer(1, 4)])
            numeros.clear()

    for ligne in (texte or "").replace("\r", "").split("\n"):
        if ligne.strip().startswith("```"):
            if dans_code:
                elements.extend(bloc_code("\n".join(code)))
                code.clear()
            else:
                vider()
            dans_code = not dans_code
            continue
        if dans_code:
            code.append(ligne)
            continue
        brut = ligne.strip()
        if not brut:
            vider()
        elif re.match(r"^#{1,4}\s+", brut):
            vider()
            elements.append(Paragraph(inline(re.sub(r"^#{1,4}\s+", "", brut)), S_H3))
        elif re.match(r"^[-*•]\s+", brut):
            if paragraphe or numeros:
                vider()
            puces.append(re.sub(r"^[-*•]\s+", "", brut))
        elif re.match(r"^\d+[.)]\s+", brut):
            if paragraphe or puces:
                vider()
            numeros.append(re.sub(r"^\d+[.)]\s+", "", brut))
        else:
            if puces or numeros:
                vider()
            paragraphe.append(brut)
    if dans_code and code:
        elements += bloc_code("\n".join(code))
    vider()
    return elements


# ---------- En-tête et pied de page ----------
def _decor(canvas, doc):
    canvas.saveState()
    largeur, hauteur = A4
    canvas.setStrokeColor(c(TRAIT))
    canvas.setLineWidth(0.6)
    canvas.line(1.8 * cm, 1.45 * cm, largeur - 1.8 * cm, 1.45 * cm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(c(GRIS))
    canvas.drawString(1.8 * cm, 0.95 * cm, f"{NOM}  |  Rapport de session")
    canvas.drawRightString(largeur - 1.8 * cm, 0.95 * cm, f"Page {doc.page}")
    canvas.setFillColor(c(INDIGO))
    canvas.rect(0, hauteur - 0.35 * cm, largeur, 0.35 * cm, stroke=0, fill=1)
    canvas.restoreState()


# ---------- Assemblage ----------
def generer_pdf(blocs: list) -> bytes:
    histoire, stats, titre_doc = [], None, "Assistant SQL"
    for b in blocs:
        if b[0] == "stats":
            stats = b[1]
        if b[0] == "h1":
            titre_doc = b[1]

    for b in blocs:
        k = b[0]
        if k == "h1":
            histoire += bandeau(b[1], stats)
        elif k == "stats":
            histoire += cartes(b[1])
        elif k == "sommaire":
            histoire += sommaire(b[1])
        elif k == "entry":
            histoire += entete_entree(b[1])
        elif k == "fin_entree":
            histoire.append(Spacer(1, 4))
        elif k == "h3":
            histoire.append(Paragraph(inline(b[1]), S_H3))
        elif k == "label":
            histoire.append(CondPageBreak(3.6 * cm))  # évite un titre seul en bas de page
            histoire.append(Paragraph(escape(texte_pdf(b[1])).upper(), S_LABEL))
        elif k == "p":
            histoire.append(p(b[1]))
        elif k == "md":
            histoire += markdown_vers_flowables(b[1])
        elif k == "kv":
            histoire.append(Paragraph(f'<font color="{INDIGO_FONCE}"><b>{escape(texte_pdf(b[1]))}</b></font> {inline(b[2])}', S_CORPS))
        elif k == "ul":
            histoire += [liste_a_puces(b[1]), Spacer(1, 4)]
        elif k == "table":
            histoire += tableau_explication(b[1], b[2])
        elif k == "code":
            histoire += bloc_code(b[1])
        elif k == "statut":
            if b[1] == "ok":
                histoire += encadre_colore(b[2], VERT_CLAIR, VERT, VERT)
            else:
                histoire += encadre_colore(b[2], ROUGE_CLAIR, ROUGE, ROUGE)
        elif k == "note":
            histoire += encadre_colore(b[1], AMBRE_CLAIR, AMBRE, AMBRE, titre="Attention")
        elif k == "encadre":
            fond, trait = (ROUGE_CLAIR, ROUGE) if b[3] == "rouge" else (INDIGO_CLAIR, INDIGO)
            histoire += encadre_colore(b[2], fond, trait, TEXTE, titre=b[1])
        elif k == "sources":
            histoire.append(Paragraph("Sources du cours : " + escape(texte_pdf(" ; ".join(b[1]))), S_PETIT))
            histoire.append(Spacer(1, 4))

    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                                                        bottomMargin=2.0 * cm, title=texte_pdf(_marque(titre_doc)), author=NOM)
    doc.build(histoire, onFirstPage=_decor, onLaterPages=_decor)
    return tampon.getvalue()