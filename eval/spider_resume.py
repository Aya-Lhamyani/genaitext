"""Affiche un tableau de toutes les mesures faites sur les 100 questions Spider neuves.

  python -m eval.spider_resume
"""
import re
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent / "spider" / "neuf"


def lire(fichier: Path):
    texte = fichier.read_text(encoding="utf-8")
    m = re.search(r"Correctes \(résultats exécutés\) : (\d+)/(\d+)", texte)
    niveaux = dict(re.findall(r"^\s+(easy|medium|hard|extra)\s+(\d+/\d+)", texte, re.MULTILINE))
    officiel = re.search(r"^execution\s+(.+)$", texte, re.MULTILINE)
    valeurs = officiel.group(1).split() if officiel else []
    return (f"{int(m.group(1)) * 100 // int(m.group(2))}%" if m else "?",
            niveaux, f"{round(float(valeurs[-1]) * 100)}%" if valeurs else "?")


def main() -> None:
    fichiers = sorted(DOSSIER.glob("score_*.txt"))
    if not fichiers:
        print("Aucun fichier de score trouvé dans", DOSSIER)
        return
    print(f"{'Configuration':<18}{'Résultats exécutés':<20}{'Script officiel':<17}easy  medium  hard  extra")
    for f in fichiers:
        nom = f.stem.replace("score_", "").replace("_rag", " RAG").replace("_", " ")
        exec_pct, niv, officiel = lire(f)
        print(f"{nom:<18}{exec_pct:<20}{officiel:<17}"
              f"{niv.get('easy', '-'):<6}{niv.get('medium', '-'):<8}{niv.get('hard', '-'):<6}{niv.get('extra', '-')}")


if __name__ == "__main__":
    main()