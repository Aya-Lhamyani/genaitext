"""Compare v3 sans RAG, v4 sans RAG et v4 avec RAG uniquement sur les questions réellement traitées dans les trois séries.

  python -m eval.spider_comparer
"""
import json
from pathlib import Path

from eval.spider_erreurs import classer

DOSSIER = Path(__file__).resolve().parent / "spider" / "neuf"
SERIES = {"v3 sans RAG": "predictions_v3_sans_rag.jsonl",
          "v4 sans RAG": "predictions_v4_sans_rag.jsonl",
          "v4 avec RAG": "predictions_v4_avec_rag.jsonl"}


def lire(nom: str) -> dict:
    f = DOSSIER / nom
    return {r["id"]: r for r in (json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip())}


def main() -> None:
    echantillon = json.loads((DOSSIER / "echantillon.json").read_text(encoding="utf-8"))
    preds = {nom: lire(fichier) for nom, fichier in SERIES.items()}
    communes = [q for q in echantillon
                if all(preds[n].get(q["id"], {}).get("statut") == "ok" for n in SERIES)]
    print(f"{len(communes)} questions traitées dans les trois séries (sur {len(echantillon)}).\n")
    for nom in SERIES:
        ok = sum(classer(q, preds[nom][q["id"]]) == "correct" for q in communes)
        print(f"  {nom:<13} {ok}/{len(communes)}  ({ok * 100 // len(communes)} %)")


if __name__ == "__main__":
    main()