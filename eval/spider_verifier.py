"""Vérifie le score de deux façons (indulgente et stricte) et montre à l'oeil les requêtes
que l'analyseur officiel de Spider ne sait pas lire.

  python -m eval.spider_verifier --rag sans
  python -m eval.spider_verifier --rag avec
"""
import argparse
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "tools" / "spider"))
from process_sql import Schema, get_schema, get_sql  # noqa: E402  (fichiers officiels de Spider)

from eval.spider_erreurs import BASES, ECHANTILLON, RESULTATS, classer, executer  # noqa: E402


def correct_strict(q: dict, sql: str) -> bool:
    """Mêmes valeurs ET mêmes colonnes dans le même ordre ; l'ordre des lignes compte si la référence a un ORDER BY."""
    lg, eg = executer(q["db_id"], q["query"])
    lp, ep = executer(q["db_id"], sql)
    if eg or ep or lg is None or lp is None:
        return False
    if re.search(r"\border\s+by\b", q["query"], re.IGNORECASE):
        return lg == lp
    return sorted(map(repr, lg)) == sorted(map(repr, lp))


def lisible_par_spider(q: dict, sql: str) -> bool:
    schema = Schema(get_schema(str(BASES / q["db_id"] / f"{q['db_id']}.sqlite")))
    try:
        get_sql(schema, sql)
        return True
    except Exception:
        return False


def apercu(db_id: str, sql: str) -> str:
    lignes, err = executer(db_id, sql)
    return f"erreur : {err}" if err else f"{len(lignes)} ligne(s) : " + " | ".join(repr(r)[:70] for r in lignes[:2])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans")
    args = parser.parse_args()

    echantillon = json.loads(ECHANTILLON.read_text(encoding="utf-8"))
    fichier = RESULTATS / f"predictions_{args.rag}_rag.jsonl"
    preds = {r["id"]: r for r in (json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip())}

    indulgent = strict = 0
    seulement_colonnes, a_verifier = [], []
    for q in echantillon:
        p = preds.get(q["id"], {})
        sql = " ".join((p.get("sql") or "").split())
        ok_indulgent = classer(q, p) == "correct"
        ok_strict = bool(sql) and correct_strict(q, sql)
        indulgent += ok_indulgent
        strict += ok_strict
        if ok_indulgent and not ok_strict:
            seulement_colonnes.append(q["id"])
        if ok_indulgent and sql and not lisible_par_spider(q, sql):
            a_verifier.append((q, sql))

    n = len(echantillon)
    print(f"Configuration : {args.rag} RAG, {n} questions")
    print(f"  Indulgente (colonnes dans n'importe quel ordre) : {indulgent}/{n}")
    print(f"  Stricte (mêmes colonnes, même ordre)            : {strict}/{n}")
    print(f"  Juste d'un cas à l'autre (ordre ou nombre de colonnes) : {seulement_colonnes}")
    print(f"\n{len(a_verifier)} requêtes jugées correctes mais illisibles pour l'analyseur officiel.")
    print("Regarde si les résultats se ressemblent vraiment :\n")
    for q, sql in a_verifier:
        print(f"{q['id']} · {q['question'][:90]}")
        print(f"   référence : {apercu(q['db_id'], q['query'])}")
        print(f"   assistant : {apercu(q['db_id'], sql)}\n")


if __name__ == "__main__":
    main()