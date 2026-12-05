"""Fait répondre l'assistant aux questions de l'échantillon Spider et écrit ses réponses au format du script officiel.

    python -m eval.spider_repondre --rag non              # sans exemples similaires
    python -m eval.spider_repondre --rag oui              # avec exemples similaires (RAG)
    python -m eval.spider_repondre --rag non --limite 5   # petit essai sur 5 questions

Relancer la même commande reprend là où elle s'est arrêtée (quota Gemini, coupure...).
Écrit dans eval/spider/ : resultats_<condition>.json, gold_<condition>.sql et pred_<condition>.sql.
"""
from __future__ import annotations
import argparse
import json
import sqlite3
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.generator import TextToSQL  # noqa: E402
from core.llm import QuotaError, get_client  # noqa: E402
from core.schema import SchemaError  # noqa: E402

BASES = RACINE / "data" / "spider" / "database"
DOSSIER = RACINE / "eval" / "spider"
PREDICTION_VIDE = "SELECT"  # requête volontairement invalide : comptée comme fausse par le script officiel
NIVEAUX = ("easy", "medium", "hard", "extra")


def schema_ddl(db_id: str, dossier_bases: Path | None = None) -> str:
    """Lit les instructions CREATE TABLE de la base SQLite de Spider (la base n'est pas modifiée)."""
    chemin = (dossier_bases or BASES) / db_id / f"{db_id}.sqlite"
    if not chemin.exists():
        raise FileNotFoundError(f"Base introuvable : {chemin}")
    con = sqlite3.connect(str(chemin))
    try:
        lignes = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL "
                             "AND name NOT LIKE 'sqlite_%' ORDER BY rowid").fetchall()
    finally:
        con.close()
    return ";\n".join(l[0].strip().rstrip(";") for l in lignes) + ";"


def en_une_ligne(sql: str) -> str:
    """Le script officiel lit une requête par ligne, sans point-virgule final."""
    return " ".join((sql or "").split()).rstrip(";").strip()


def traiter(question: dict, fabrique, langue: str = "en") -> dict:
    """Fait répondre l'assistant à une question. fabrique(ddl) renvoie l'objet TextToSQL à utiliser.
    Une erreur de quota (QuotaError) remonte : il ne faut pas la compter comme une mauvaise réponse."""
    base = {"id": question["id"], "db_id": question["db_id"], "question": question["question"],
            "query": question["query"], "difficulte": question["difficulte"]}
    try:
        bot = fabrique(schema_ddl(question["db_id"]))
    except (SchemaError, ValueError, FileNotFoundError, sqlite3.Error) as e:
        return {**base, "pred": PREDICTION_VIDE, "statut": "schema_illisible", "valide": False, "essais": 0,
                "temps": 0.0, "erreurs": [str(e)], "n_exemples": 0}
    ans = bot.ask(question["question"], langue)
    if ans.needs_clarification:
        statut, pred = "clarification", PREDICTION_VIDE
    else:
        statut = "valide" if ans.valid else "invalide"
        pred = en_une_ligne(ans.sql) or PREDICTION_VIDE
    return {**base, "pred": pred, "statut": statut, "valide": bool(ans.valid and not ans.needs_clarification),
            "essais": ans.attempts, "temps": round(ans.latency_s, 3), "erreurs": list(ans.errors),
            "n_exemples": len(ans.exemples)}


def charger_resultats(chemin: Path) -> dict:
    if chemin.exists():
        return {r["id"]: r for r in json.loads(chemin.read_text(encoding="utf-8"))}
    return {}


def sauver_resultats(chemin: Path, resultats: dict) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(list(resultats.values()), ensure_ascii=False, indent=1), encoding="utf-8")


def ecrire_fichiers(questions: list, resultats: dict, condition: str, dossier: Path | None = None) -> tuple[Path, Path]:
    """Écrit gold_<condition>.sql et pred_<condition>.sql, alignés ligne à ligne, pour les questions déjà traitées."""
    dossier = dossier or DOSSIER
    faites = [q for q in questions if q["id"] in resultats]
    gold = dossier / f"gold_{condition}.sql"
    pred = dossier / f"pred_{condition}.sql"
    gold.write_text("".join(f"{en_une_ligne(q['query'])}\t{q['db_id']}\n" for q in faites), encoding="utf-8")
    pred.write_text("".join(f"{resultats[q['id']]['pred']}\t{q['db_id']}\n" for q in faites), encoding="utf-8")
    return gold, pred


def resume(resultats: dict) -> str:
    """Chiffres de fiabilité (ce n'est pas encore l'exactitude : elle sera mesurée avec le script officiel)."""
    if not resultats:
        return "Aucun résultat."
    rows = list(resultats.values())
    temps = [r["temps"] for r in rows if r["temps"] > 0]
    statuts = Counter(r["statut"] for r in rows)
    lignes = [f"{len(rows)} questions traitées : " + ", ".join(f"{k} {v}" for k, v in sorted(statuts.items()))]
    if temps:
        p90 = sorted(temps)[max(0, int(len(temps) * 0.9) - 1)]
        sous_5 = 100 * sum(t < 5 for t in temps) / len(temps)
        lignes.append(f"Temps moyen {statistics.mean(temps):.1f} s, 90 % des réponses en moins de {p90:.1f} s, "
                      f"{sous_5:.0f} % sous 5 s (objectif du CDC).")
    essais = [r["essais"] for r in rows if r["essais"]]
    if essais:
        lignes.append(f"Essais par question : {statistics.mean(essais):.2f} en moyenne "
                      f"({sum(e > 1 for e in essais)} questions corrigées automatiquement).")
    par_niveau = defaultdict(list)
    for r in rows:
        par_niveau[r["difficulte"]].append(r["valide"])
    lignes.append("Requêtes vérifiées par niveau : " + ", ".join(
        f"{n} {sum(par_niveau[n])}/{len(par_niveau[n])}" for n in NIVEAUX if par_niveau[n]))
    return "\n".join(lignes)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rag", choices=["oui", "non"], required=True, help="utiliser les exemples similaires (ChromaDB)")
    parser.add_argument("--limite", type=int, default=0, help="ne traiter que N questions (essai)")
    parser.add_argument("--pause", type=float, default=3.0, help="secondes entre deux questions (quota gratuit)")
    args = parser.parse_args(argv)

    echantillon = DOSSIER / "echantillon.json"
    if not echantillon.exists():
        raise SystemExit("eval/spider/echantillon.json est introuvable : lancez d'abord python -m eval.spider_echantillon")
    questions = json.loads(echantillon.read_text(encoding="utf-8"))
    condition = "avec_rag" if args.rag == "oui" else "sans_rag"
    chemin = DOSSIER / f"resultats_{condition}.json"
    resultats = charger_resultats(chemin)

    llm = get_client()
    base_exemples = None
    if args.rag == "oui":
        from core.exemples import BaseExemples
        from core.rag import EmbedderTransformer
        print("Chargement du transformer et de la base d'exemples...")
        base_exemples = BaseExemples(RACINE / "data" / "chroma", EmbedderTransformer())
        if base_exemples.taille() == 0:
            raise SystemExit("La base d'exemples est vide : lancez d'abord python construire_index.py")

    def fabrique(ddl):
        return TextToSQL(llm, ddl, "sqlite", base_exemples=base_exemples)

    a_faire = [q for q in questions if q["id"] not in resultats]
    if args.limite:
        a_faire = a_faire[:args.limite]
    print(f"Condition : {condition}. {len(resultats)} déjà faites, {len(a_faire)} à faire.")

    for q in a_faire:
        try:
            r = traiter(q, fabrique)
        except QuotaError:
            print("Quota du modèle atteint : progression sauvegardée. Relancez la même commande dans quelques minutes.")
            break
        resultats[q["id"]] = r
        sauver_resultats(chemin, resultats)
        print(f"[{len(resultats):3}/{len(questions)}] {q['difficulte']:6} {r['statut']:16} {r['temps']:5.1f} s  {q['question'][:58]}")
        time.sleep(args.pause)

    gold, pred = ecrire_fichiers(questions, resultats, condition)
    print("\n" + resume(resultats))
    print(f"\nFichiers prêts pour l'évaluation officielle :\n  {gold}\n  {pred}")


if __name__ == "__main__":
    main()