"""Mesure sur 100 questions Spider NEUVES (jamais utilisées pour analyser les erreurs ni régler le prompt).

  python -m eval.spider_mesure --tirer                 tire les 100 nouvelles questions (une seule fois)
  python -m eval.spider_mesure --rag sans              pose les questions et note (version du prompt lue dans core/prompts.py)
  python -m eval.spider_mesure --rag avec
  python -m eval.spider_mesure --rag sans --limite 3   essai rapide
Résultats dans eval/spider/neuf/, fichiers nommés avec la version du prompt (v3, v4...).
"""
from __future__ import annotations
import argparse
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "tools" / "spider"))
from evaluation import Evaluator  # noqa: E402  (script officiel de Spider : sert à calculer la difficulté)

from core.prompts import PROMPT_VERSION  # noqa: E402
from eval.spider_erreurs import classer  # noqa: E402
from eval.spider_executer import BASES, executer, lire_resultats, resume, schema_depuis_sqlite  # noqa: E402

DEV = RACINE / "data" / "spider" / "dev.json"
ANCIEN = RACINE / "eval" / "spider" / "echantillon.json"
DOSSIER = RACINE / "eval" / "spider" / "neuf"
NIVEAUX = ("easy", "medium", "hard", "extra")
PAR_NIVEAU = 25
GRAINE = 7


def une_ligne(sql: str) -> str:
    return " ".join((sql or "").split())


def tirer() -> None:
    dev = json.loads(DEV.read_text(encoding="utf-8"))
    anciens = {q["id"] for q in json.loads(ANCIEN.read_text(encoding="utf-8"))}
    evaluateur = Evaluator()
    pool = {n: [] for n in NIVEAUX}
    for i, q in enumerate(dev):
        identifiant = f"S{i:04d}"
        if identifiant in anciens:
            continue
        pool[evaluateur.eval_hardness(q["sql"])].append(
            {"id": identifiant, "db_id": q["db_id"], "question": q["question"],
             "query": une_ligne(q["query"]), "difficulte": evaluateur.eval_hardness(q["sql"])})
    rng = random.Random(GRAINE)
    choisis = []
    for n in NIVEAUX:
        choisis += rng.sample(pool[n], min(PAR_NIVEAU, len(pool[n])))
    choisis.sort(key=lambda x: x["id"])
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / "echantillon.json").write_text(json.dumps(choisis, ensure_ascii=False, indent=1), encoding="utf-8")
    (DOSSIER / "gold.sql").write_text("".join(f"{q['query']}\t{q['db_id']}\n" for q in choisis), encoding="utf-8")
    print(f"{len(choisis)} nouvelles questions. Par difficulté : {dict(Counter(q['difficulte'] for q in choisis))}")
    print(f"{len({q['db_id'] for q in choisis})} bases. Écrit dans {DOSSIER}")


def analyser(echantillon: list, preds: dict) -> str:
    """Comparaison des résultats exécutés (même méthode que eval.spider_erreurs)."""
    par_niveau, types = defaultdict(lambda: [0, 0]), Counter()
    for q in echantillon:
        cat = classer(q, preds.get(q["id"], {}))
        types[cat] += 1
        par_niveau[q["difficulte"]][1] += 1
        if cat == "correct":
            par_niveau[q["difficulte"]][0] += 1
    lignes = [f"Correctes (résultats exécutés) : {types['correct']}/{len(echantillon)}"]
    lignes += [f"  {n:<7} {par_niveau[n][0]}/{par_niveau[n][1]}" for n in NIVEAUX]
    lignes.append("Types d'erreurs :")
    lignes += [f"  {n:>3}  {c}" for c, n in types.most_common() if c != "correct"]
    return "\n".join(lignes)


def noter_officiel(echantillon: list, preds: dict, version: str, rag: str) -> str:
    lignes = [une_ligne(preds.get(q["id"], {}).get("sql") or "") or "SELECT" for q in echantillon]
    sortie = DOSSIER / f"pred_{version}_{rag}_rag.sql"
    sortie.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    cmd = [sys.executable, "-X", "utf8", str(RACINE / "tools" / "spider" / "evaluation.py"),
           "--gold", str(DOSSIER / "gold.sql"), "--pred", str(sortie), "--db", str(BASES),
           "--table", str(RACINE / "data" / "spider" / "tables.json"), "--etype", "exec"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(RACINE))
    texte = "\n".join(l for l in (res.stdout + "\n" + res.stderr).splitlines() if not l.startswith("eval_err_num"))
    return "Script officiel de Spider :\n" + texte.strip()


def mesurer(rag: str, limite: int | None, pause: float) -> None:
    from core.exemples import BaseExemples
    from core.generator import TextToSQL
    from core.llm import get_client
    from core.rag import EmbedderTransformer

    if not (DOSSIER / "echantillon.json").exists():
        sys.exit("Les questions neuves n'existent pas encore : lance d'abord python -m eval.spider_mesure --tirer")
    echantillon = json.loads((DOSSIER / "echantillon.json").read_text(encoding="utf-8"))
    llm = get_client()
    base = BaseExemples(RACINE / "data" / "chroma", EmbedderTransformer()) if rag == "avec" else None

    def ouvrir(db_id: str):
        return TextToSQL(llm, schema_depuis_sqlite(BASES / db_id / f"{db_id}.sqlite"), "sqlite", base_exemples=base)

    fichier = DOSSIER / f"predictions_{PROMPT_VERSION}_{rag}_rag.jsonl"
    print(f"Prompt {PROMPT_VERSION}, {rag} RAG. Résultats dans {fichier}")
    preds = executer(echantillon, ouvrir, fichier, limite, pause)
    print("\n" + resume(preds))
    if limite is not None:
        return
    preds = lire_resultats(fichier)
    rapport = f"Prompt {PROMPT_VERSION}, {rag} RAG\n\n{analyser(echantillon, preds)}\n\n{noter_officiel(echantillon, preds, PROMPT_VERSION, rag)}\n"
    print("\n" + rapport)
    (DOSSIER / f"score_{PROMPT_VERSION}_{rag}_rag.txt").write_text(rapport, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tirer", action="store_true", help="tire les 100 nouvelles questions")
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans")
    parser.add_argument("--limite", type=int, default=None, help="traiter seulement N questions (essai)")
    parser.add_argument("--pause", type=float, default=4.0, help="secondes entre deux questions (quota gratuit)")
    args = parser.parse_args()
    if args.tirer:
        tirer()
    else:
        mesurer(args.rag, args.limite, args.pause)


if __name__ == "__main__":
    main()