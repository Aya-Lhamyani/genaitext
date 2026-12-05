"""Note les prédictions de l'assistant avec le script officiel de Spider (exactitude à l'exécution).

Exemples (depuis la racine du projet) :
  python -m eval.spider_noter --rag sans
  python -m eval.spider_noter --rag avec
Écrit eval/spider/resultats/pred_<config>_rag.sql (une requête par ligne) et score_<config>_rag.txt.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ECHANTILLON = RACINE / "eval" / "spider" / "echantillon.json"
GOLD = RACINE / "eval" / "spider" / "gold_echantillon.sql"
RESULTATS = RACINE / "eval" / "spider" / "resultats"
OFFICIEL = RACINE / "tools" / "spider" / "evaluation.py"


def ecrire_predictions(config: str):
    """Une requête par ligne, dans l'ordre de l'échantillon. Une réponse absente ou vide devient « SELECT » (comptée fausse)."""
    echantillon = json.loads(ECHANTILLON.read_text(encoding="utf-8"))
    fichier = RESULTATS / f"predictions_{config}_rag.jsonl"
    if not fichier.exists():
        sys.exit(f"Fichier introuvable : {fichier}. Lance d'abord : python -m eval.spider_executer --rag {config}")
    preds = {}
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        if ligne.strip():
            r = json.loads(ligne)
            preds[r["id"]] = r
    lignes, vides = [], 0
    for q in echantillon:
        sql = " ".join((preds.get(q["id"], {}).get("sql") or "").split())
        if not sql:
            vides += 1
            sql = "SELECT"
        lignes.append(sql)
    sortie = RESULTATS / f"pred_{config}_rag.sql"
    sortie.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return sortie, vides, len(echantillon)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans")
    args = parser.parse_args()

    sortie, vides, total = ecrire_predictions(args.rag)
    print(f"{total} questions, dont {vides} sans requête (comptées fausses). Notation officielle en cours...\n")
    cmd = [sys.executable, "-X", "utf8", str(OFFICIEL), "--gold", str(GOLD), "--pred", str(sortie),
           "--db", str(RACINE / "data" / "spider" / "database"),
           "--table", str(RACINE / "data" / "spider" / "tables.json"), "--etype", "exec"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(RACINE))
    texte = res.stdout + (("\n" + res.stderr) if res.returncode else "")
    print(texte)
    score = RESULTATS / f"score_{args.rag}_rag.txt"
    score.write_text(texte, encoding="utf-8")
    print(f"Résultat enregistré dans {score}")


if __name__ == "__main__":
    main()