"""Analyse des erreurs sur l'échantillon Spider : classe chaque question ratée par type d'erreur.

  python -m eval.spider_erreurs --rag sans
  python -m eval.spider_erreurs --rag avec
Écrit eval/spider/resultats/erreurs_<config>_rag.md (une fiche par question ratée).
La comparaison est une approximation du script officiel : les totaux peuvent différer de quelques questions.
"""
import argparse
import json
import re
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ECHANTILLON = RACINE / "eval" / "spider" / "echantillon.json"
RESULTATS = RACINE / "eval" / "spider" / "resultats"
BASES = RACINE / "data" / "spider" / "database"
DELAI_S = 20


def executer(db_id: str, sql: str):
    chemin = BASES / db_id / f"{db_id}.sqlite"
    conn = sqlite3.connect(f"{chemin.resolve().as_uri()}?mode=ro", uri=True)
    conn.text_factory = lambda b: b.decode("utf-8", errors="ignore")
    debut = time.time()
    conn.set_progress_handler(lambda: 1 if time.time() - debut > DELAI_S else 0, 100000)
    try:
        return conn.execute(sql).fetchall(), None
    except sqlite3.Error as e:
        return None, str(e)
    finally:
        conn.close()


def lignes_norm(lignes, ordre: bool):
    """Insensible à l'ordre des colonnes ; insensible à l'ordre des lignes sauf si la référence a un ORDER BY."""
    l = [tuple(sorted(repr(v) for v in r)) for r in lignes]
    return l if ordre else sorted(l)


def classer(q: dict, pred: dict) -> str:
    sql = " ".join((pred.get("sql") or "").split())
    if pred.get("clarification") or not sql:
        return "aucune requête (précision demandée ou vide)"
    lg, eg = executer(q["db_id"], q["query"])
    lp, ep = executer(q["db_id"], sql)
    if eg:
        return "référence non exécutable"
    if ep:
        return "erreur d'exécution"
    ordre = bool(re.search(r"\border\s+by\b", q["query"], re.IGNORECASE))
    if lignes_norm(lg, ordre) == lignes_norm(lp, ordre):
        return "correct"
    if lignes_norm(lg, False) == lignes_norm(lp, False):
        return "bon résultat, mauvais ordre"
    if lg and lp and len(lg[0]) != len(lp[0]):
        return "nombre de colonnes différent"
    if len(lg) != len(lp):
        return "nombre de lignes différent"
    return "valeurs différentes"


def apercu(db_id: str, sql: str) -> str:
    lignes, err = executer(db_id, sql) if sql.strip() else (None, "requête vide")
    if err:
        return f"erreur : {err}"
    return f"{len(lignes)} ligne(s) ; début : " + "; ".join(repr(r)[:80] for r in lignes[:3])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans")
    args = parser.parse_args()

    echantillon = json.loads(ECHANTILLON.read_text(encoding="utf-8"))
    fichier = RESULTATS / f"predictions_{args.rag}_rag.jsonl"
    preds = {r["id"]: r for r in (json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip())}

    par_categorie, par_niveau = Counter(), defaultdict(Counter)
    fiches = []
    for q in echantillon:
        p = preds.get(q["id"], {})
        cat = classer(q, p)
        par_categorie[cat] += 1
        par_niveau[q["difficulte"]][cat == "correct"] += 1
        if cat != "correct":
            sql = " ".join((p.get("sql") or "").split())
            fiches.append(f"## {q['id']} · {q['difficulte']} · {q['db_id']} · {cat}\n\n"
                          f"**Question** : {q['question']}\n\n"
                          f"**Référence** : `{q['query']}`\n\n{apercu(q['db_id'], q['query'])}\n\n"
                          f"**Assistant** : `{sql or '(vide)'}`\n\n{apercu(q['db_id'], sql)}\n")

    total_ok = par_categorie["correct"]
    print(f"\nConfiguration : {args.rag} RAG. Correctes selon cette analyse : {total_ok}/{len(echantillon)}")
    for niveau in ("easy", "medium", "hard", "extra"):
        c = par_niveau[niveau]
        print(f"  {niveau:<7} {c[True]}/{c[True] + c[False]}")
    print("\nTypes d'erreurs :")
    for cat, n in par_categorie.most_common():
        if cat != "correct":
            print(f"  {n:>3}  {cat}")
    sortie = RESULTATS / f"erreurs_{args.rag}_rag.md"
    sortie.write_text(f"# Erreurs ({args.rag} RAG)\n\n" + "\n".join(fiches), encoding="utf-8")
    print(f"\nDétail de chaque erreur : {sortie}")


if __name__ == "__main__":
    main()