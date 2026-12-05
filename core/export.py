"""Export de la session (questions, requêtes, explications, résumés et fiches) en Markdown et en PDF.

L'historique est d'abord transformé en « blocs » neutres (construire_blocs), puis rendu en Markdown (en_markdown)
ou en PDF moderne (en_pdf, voir core/pdf_moderne.py). Les deux rendus ignorent les blocs qu'ils ne connaissent pas.
"""
from __future__ import annotations
from datetime import datetime

MODES = {"sql": "Requête SQL", "learn": "Explication", "fiche": "Fiche", "resume": "Résumé"}


def _mode_affiche(h: dict) -> str:
    if h["mode"] == "fiche" and h["reponse"].get("type_document") == "resume":
        return "resume"
    return h["mode"]


def _statut(h: dict) -> str:
    """ok = requête vérifiée, att = vérifiée mais avec un avertissement (ex. DELETE), ko = requête non fiable,
    info = précision demandée, doc = explication ou fiche."""
    r = h["reponse"]
    if h["mode"] != "sql":
        return "ko" if (h["mode"] == "fiche" and not r.get("exploitable", True)) else "doc"
    if r.get("needs_clarification"):
        return "info"
    if not r.get("valid"):
        return "ko"
    return "att" if r.get("warnings") else "ok"


def _blocs_sql(i: int, h: dict, r: dict) -> list:
    blocs = [("entry", {"i": i, "question": h["question"], "mode": "sql", "statut": _statut(h),
                        "meta": _meta(r)})]
    if r.get("needs_clarification"):
        return blocs + [("kv", "Précision demandée :", r.get("clarification_question", ""))]
    blocs.append(("code", r.get("sql", "")))
    if r.get("valid"):
        blocs.append(("statut", "ok", "Requête vérifiée : les tables et colonnes existent dans le schéma."))
    else:
        blocs.append(("statut", "ko", "Requête non fiable : la vérification a échoué, ne pas l'utiliser telle quelle."))
        for e in r.get("errors", []):
            blocs.append(("note", str(e)))
    for w in r.get("warnings", []):
        blocs.append(("note", w))
    if r.get("explanation"):
        blocs += [("label", "Explication"),
                  ("table", ["Partie de la requête", "Rôle"],
                   [[e.get("part", ""), e.get("meaning", "")] for e in r["explanation"]])]
    if r.get("expected_result"):
        blocs.append(("kv", "Résultat attendu :", r["expected_result"]))
    if r.get("assumptions"):
        blocs.append(("kv", "Hypothèses :", " ; ".join(r["assumptions"])))
    return blocs


def _blocs_cours(i: int, h: dict, r: dict) -> list:
    blocs = [("entry", {"i": i, "question": h["question"], "mode": "learn", "statut": "doc", "meta": _meta(r)}),
             ("md", r.get("texte", ""))]
    if r.get("sources"):
        blocs.append(("sources", [s["titre"] for s in r["sources"]]))
    return blocs


def _blocs_fiche(i: int, h: dict, r: dict) -> list:
    mode = _mode_affiche(h)
    titre = r.get("titre") or h["question"]
    blocs = [("entry", {"i": i, "question": titre, "mode": mode, "statut": _statut(h), "meta": _meta(r)})]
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
        blocs.append(("encadre", "Erreurs courantes", r["erreurs_courantes"], "rouge"))
    if r.get("a_retenir"):
        blocs.append(("encadre", "À retenir", r["a_retenir"], "indigo"))
    if r.get("sources"):
        blocs.append(("sources", [s["titre"] for s in r["sources"]]))
    return blocs


def _meta(r: dict) -> str:
    morceaux = []
    if r.get("attempts"):
        morceaux.append(f"{r['attempts']} essai(s)")
    if r.get("latency_s"):
        morceaux.append(f"{r['latency_s']:.1f} s")
    if r.get("langue"):
        morceaux.append(str(r["langue"]).upper())
    return " · ".join(morceaux)


def _statistiques(selection: list) -> dict:
    sql = [h for h in selection if h["mode"] == "sql" and not h["reponse"].get("needs_clarification")]
    temps = [h["reponse"]["latency_s"] for h in selection if h["reponse"].get("latency_s")]
    return {
        "questions": len(selection),
        "sql": len(sql),
        "verifiees": sum(1 for h in sql if h["reponse"].get("valid")),
        "documents": sum(1 for h in selection if h["mode"] in ("learn", "fiche")),
        "temps_moyen": (sum(temps) / len(temps)) if temps else 0.0,
        "genere": datetime.now().strftime("%d/%m/%Y à %H:%M"),
    }


def construire_blocs(historique: list, contenu: str = "tout") -> list:
    """Transforme l'historique en blocs neutres, utilisés ensuite par le rendu Markdown et le rendu PDF.
    contenu = "fiches" : seulement les résumés et fiches. Renvoie une liste vide s'il n'y a rien à exporter."""
    selection = [h for h in historique if contenu != "fiches" or h["mode"] == "fiche"]
    if not selection:
        return []
    titre = "Résumés et fiches - Assistant SQL" if contenu == "fiches" else "Historique de la session - Assistant SQL"
    blocs = [("h1", titre), ("stats", _statistiques(selection)),
             ("sommaire", [{"i": i, "question": h["question"], "mode": _mode_affiche(h), "statut": _statut(h),
                            "temps": h["reponse"].get("latency_s") or 0.0} for i, h in enumerate(selection, 1)])]
    for i, h in enumerate(selection, 1):
        r = h["reponse"]
        if h["mode"] == "fiche":
            blocs += _blocs_fiche(i, h, r)
        elif h["mode"] == "learn":
            blocs += _blocs_cours(i, h, r)
        else:
            blocs += _blocs_sql(i, h, r)
        blocs.append(("fin_entree",))
    return blocs


# ---------------------------------------------------------------------------------------------- Markdown
_STATUTS_MD = {"ok": "vérifiée", "att": "vérifiée, avec avertissement", "ko": "à revoir", "info": "précision demandée", "doc": "document"}


def en_markdown(blocs: list) -> str:
    sortie = []
    for b in blocs:
        k = b[0]
        if k == "h1":
            sortie += [f"# {b[1]}", ""]
        elif k == "stats":
            s = b[1]
            sortie += [f"*Généré le {s['genere']}*", "",
                       f"**Questions :** {s['questions']} · **Requêtes vérifiées :** {s['verifiees']}/{s['sql']} · "
                       f"**Temps moyen :** {s['temps_moyen']:.1f} s", ""]
        elif k == "sommaire":
            sortie += ["## Sommaire", "", "| # | Question | Type | Statut |", "|---|---|---|---|"]
            for e in b[1]:
                q = e["question"].replace("|", "/")
                sortie.append(f"| {e['i']} | {q} | {MODES[e['mode']]} | {_STATUTS_MD[e['statut']]} |")
            sortie.append("")
        elif k == "entry":
            e = b[1]
            sortie += [f"## {e['i']}. {e['question']}", f"*{MODES[e['mode']]}" + (f" · {e['meta']}" if e["meta"] else "") + "*", ""]
        elif k == "h3":
            sortie += [f"### {b[1]}", ""]
        elif k == "label":
            sortie += [f"**{b[1]}**", ""]
        elif k in ("p", "md"):
            sortie += [b[1], ""]
        elif k == "kv":
            sortie += [f"**{b[1]}** {b[2]}", ""]
        elif k == "ul":
            sortie += [f"- {x}" for x in b[1]] + [""]
        elif k == "table":
            sortie += [f"| {b[1][0]} | {b[1][1]} |", "|---|---|"]
            sortie += [f"| `{r[0]}` | {r[1]} |" for r in b[2]] + [""]
        elif k == "encadre":
            sortie.append(f"**{b[1]}**")
            sortie += [f"- {x}" for x in b[2]] if isinstance(b[2], list) else [b[2]]
            sortie.append("")
        elif k == "code":
            sortie += ["```sql", b[1], "```", ""]
        elif k == "statut":
            sortie += [f"> {'✅' if b[1] == 'ok' else '❌'} {b[2]}", ""]
        elif k == "note":
            sortie += [f"> ⚠️ {b[1]}", ""]
        elif k == "sources":
            sortie += ["*Sources du cours : " + " ; ".join(b[1]) + "*", ""]
        elif k == "fin_entree":
            sortie += ["---", ""]
    return "\n".join(sortie)


def en_pdf(blocs: list) -> bytes:
    """PDF moderne (reportlab). L'import est ici : l'API démarre même si la bibliothèque est absente."""
    from .pdf_moderne import generer_pdf
    return generer_pdf(blocs)