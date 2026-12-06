"""Résume les retours utilisateurs enregistrés dans data/avis.jsonl.

  python -m eval.resume_avis
"""
import json
from collections import Counter
from pathlib import Path

FICHIER = Path(__file__).resolve().parent.parent / "data" / "avis.jsonl"


def main() -> None:
    if not FICHIER.exists():
        print("Aucun avis enregistré pour l'instant.")
        return
    avis = [json.loads(l) for l in FICHIER.read_text(encoding="utf-8").splitlines() if l.strip()]
    c = Counter(a["avis"] for a in avis)
    print(f"{len(avis)} avis : 👍 {c['pouce_haut']} | 👎 {c['pouce_bas']}")
    for a in avis:
        if a["avis"] == "pouce_bas":
            print(f"\n[{a['mode']}] {a['question']}\n   SQL : {a.get('sql') or '(aucun)'}\n"
                  f"   Commentaire : {a.get('commentaire') or '(aucun)'}")


if __name__ == "__main__":
    main()