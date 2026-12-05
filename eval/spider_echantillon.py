"""Tire un échantillon de Spider (partie dev), équilibré par niveau de difficulté.

Écrit :
  eval/spider/echantillon.json       les questions (id, base, question, requête de référence, difficulté)
  eval/spider/gold_echantillon.sql   les requêtes de référence, au format attendu par le script officiel de Spider
À lancer depuis la racine du projet : python -m eval.spider_echantillon
"""
from __future__ import annotations
import json
import random
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "tools" / "spider"))
from evaluation import Evaluator  # noqa: E402  (script officiel de Spider : sert à calculer la difficulté)

DEV = RACINE / "data" / "spider" / "dev.json"
DOSSIER_SORTIE = RACINE / "eval" / "spider"
NIVEAUX = ("easy", "medium", "hard", "extra")
PAR_NIVEAU = 25
GRAINE = 42


def une_ligne(sql: str) -> str:
    """Le script officiel lit une requête par ligne."""
    return " ".join(sql.split())


def niveau_de(question: dict, evaluateur: Evaluator) -> str:
    return evaluateur.eval_hardness(question["sql"])


def echantillonner(dev: list[dict], par_niveau: int = PAR_NIVEAU, graine: int = GRAINE) -> list[dict]:
    evaluateur = Evaluator()
    par_difficulte: dict[str, list[dict]] = {n: [] for n in NIVEAUX}
    for i, q in enumerate(dev):
        niveau = niveau_de(q, evaluateur)
        par_difficulte[niveau].append({"id": f"S{i:04d}", "db_id": q["db_id"], "question": q["question"],
                                       "query": une_ligne(q["query"]), "difficulte": niveau})
    rng = random.Random(graine)
    choisis = []
    for niveau in NIVEAUX:
        liste = par_difficulte[niveau]
        choisis += rng.sample(liste, min(par_niveau, len(liste)))
    return sorted(choisis, key=lambda x: x["id"])  # ordre stable, indépendant du niveau


def main() -> None:
    dev = json.loads(DEV.read_text(encoding="utf-8"))
    echantillon = echantillonner(dev)
    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    (DOSSIER_SORTIE / "echantillon.json").write_text(json.dumps(echantillon, ensure_ascii=False, indent=1), encoding="utf-8")
    (DOSSIER_SORTIE / "gold_echantillon.sql").write_text(
        "".join(f"{q['query']}\t{q['db_id']}\n" for q in echantillon), encoding="utf-8")

    print(f"{len(dev)} questions dans dev.json, {len(echantillon)} gardées.")
    print("Par difficulté :", dict(Counter(q["difficulte"] for q in echantillon)))
    bases = Counter(q["db_id"] for q in echantillon)
    print(f"{len(bases)} bases différentes. Les plus fréquentes :", bases.most_common(5))
    print(f"Fichiers écrits dans {DOSSIER_SORTIE}")


if __name__ == "__main__":
    main()