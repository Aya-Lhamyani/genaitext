"""Liste les questions « correctes » (comparaison des résultats) que l'analyseur officiel de Spider ne sait pas lire.

  python -m eval.spider_ecarts --rag sans
"""
import argparse
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "tools" / "spider"))
from process_sql import Schema, get_schema, get_sql  # noqa: E402  (fichiers officiels de Spider)

from eval.spider_erreurs import BASES, ECHANTILLON, RESULTATS, classer  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans")
    args = parser.parse_args()

    echantillon = json.loads(ECHANTILLON.read_text(encoding="utf-8"))
    fichier = RESULTATS / f"predictions_{args.rag}_rag.jsonl"
    preds = {r["id"]: r for r in (json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip())}

    illisibles, ecarts = 0, []
    for q in echantillon:
        sql = " ".join((preds.get(q["id"], {}).get("sql") or "").split())
        if not sql:
            continue
        schema = Schema(get_schema(str(BASES / q["db_id"] / f"{q['db_id']}.sqlite")))
        try:
            get_sql(schema, sql)
        except Exception:
            illisibles += 1
            if classer(q, preds[q["id"]]) == "correct":
                ecarts.append((q, sql))

    print(f"Requêtes que l'analyseur officiel ne sait pas lire : {illisibles}")
    print(f"Parmi elles, correctes selon la comparaison des résultats : {len(ecarts)}\n")
    for q, sql in ecarts:
        print(f"{q['id']} {q['difficulte']:<6} {sql[:110]}")


if __name__ == "__main__":
    main()