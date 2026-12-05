"""Fait répondre l'assistant aux questions de l'échantillon Spider et enregistre ses requêtes.

Étape 3 : ce script ne note rien, il produit eval/spider/resultats/predictions_<config>.jsonl.
La note est calculée à l'étape suivante par le script officiel de Spider.

Exemples (depuis la racine du projet, clé dans le terminal : $env:GEMINI_API_KEY = "...") :
  python -m eval.spider_executer --rag sans --limite 5      essai sur 5 questions
  python -m eval.spider_executer --rag sans                 les 100 questions, sans exemples (RAG)
  python -m eval.spider_executer --rag avec                 les 100 questions, avec exemples similaires (RAG)
Le script reprend là où il s'est arrêté : on peut le relancer après une panne ou un quota atteint.
"""
from __future__ import annotations
import argparse
import json
import re
import sqlite3
import time
from collections import defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ECHANTILLON = RACINE / "eval" / "spider" / "echantillon.json"
BASES = RACINE / "data" / "spider" / "database"
DOSSIER_RESULTATS = RACINE / "eval" / "spider" / "resultats"
MAX_PANNES_DE_SUITE = 3  # on s'arrête si le fournisseur du modèle est en panne ou en quota plusieurs fois de suite

_RESERVES = set("""abort action add after all alter analyze and as asc attach autoincrement before begin between by cascade case cast
check collate column commit conflict constraint create cross current_date current_time current_timestamp database default deferrable
deferred delete desc detach distinct drop each else end escape except exclusive exists explain fail for foreign from full glob group
having if ignore immediate in index indexed initially inner insert instead intersect into is isnull join key left like limit match
natural no not notnull null of offset on or order outer plan pragma primary query raise recursive references regexp reindex release
rename replace restrict right rollback row rows savepoint select set table temp temporary then to transaction trigger union unique
update using vacuum values view virtual when where window with without""".split())


def _ident(nom: str) -> str:
    """Nom de table ou de colonne : entre guillemets seulement s'il contient des caractères spéciaux ou si c'est un mot réservé."""
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nom) and nom.lower() not in _RESERVES:
        return nom
    return '"' + nom.replace('"', '""') + '"'


def schema_depuis_sqlite(chemin: Path) -> str:
    """Reconstruit un CREATE TABLE propre (colonnes, clés primaires, clés étrangères) à partir d'une base SQLite."""
    conn = sqlite3.connect(f"{Path(chemin).resolve().as_uri()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
        blocs = []
        for t in tables:
            colonnes = conn.execute(f"PRAGMA table_info({_ident(t)})").fetchall()  # cid, nom, type, notnull, défaut, pk
            cles = sorted((c for c in colonnes if c[5] > 0), key=lambda c: c[5])
            lignes = []
            for c in colonnes:
                lignes.append(f"  {_ident(c[1])} {(c[2] or 'TEXT').strip() or 'TEXT'}" + (" PRIMARY KEY" if len(cles) == 1 and c[5] > 0 else ""))
            if len(cles) > 1:
                lignes.append("  PRIMARY KEY (" + ", ".join(_ident(c[1]) for c in cles) + ")")
            etrangeres = defaultdict(list)
            for fk in conn.execute(f"PRAGMA foreign_key_list({_ident(t)})").fetchall():  # id, seq, table, from, to, ...
                etrangeres[fk[0]].append(fk)
            for groupe in etrangeres.values():
                locales = ", ".join(_ident(f[3]) for f in groupe)
                cible = ", ".join(_ident(f[4]) for f in groupe if f[4])
                lignes.append(f"  FOREIGN KEY ({locales}) REFERENCES {_ident(groupe[0][2])}" + (f" ({cible})" if cible else ""))
            blocs.append(f"CREATE TABLE {_ident(t)} (\n" + ",\n".join(lignes) + "\n);")
        return "\n\n".join(blocs)
    finally:
        conn.close()


def _une_ligne(sql: str) -> str:
    return " ".join((sql or "").split())


def lire_resultats(fichier: Path) -> dict:
    if not fichier.exists():
        return {}
    return {r["id"]: r for r in (json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip())}


def executer(echantillon: list[dict], ouvrir_generateur, fichier: Path, limite: int | None = None,
             pause_s: float = 4.0, dormir=time.sleep, afficher=print) -> dict:
    """Pour chaque question non encore traitée : l'assistant répond, le résultat est enregistré tout de suite.
    ouvrir_generateur(db_id) doit renvoyer un objet avec ask(question, langue) (voir core.generator.TextToSQL)."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    existants = lire_resultats(fichier)
    a_faire = [q for q in echantillon if existants.get(q["id"], {}).get("statut") in (None, "service")]
    if limite is not None:
        a_faire = a_faire[:limite]
    generateurs: dict = {}
    pannes_de_suite = 0
    afficher(f"{len(existants)} déjà traitées, {len(a_faire)} à traiter.")
    for n, q in enumerate(a_faire, 1):
        rec = {"id": q["id"], "db_id": q["db_id"], "question": q["question"], "difficulte": q["difficulte"],
               "gold": q["query"], "sql": "", "statut": "ok"}
        try:
            if q["db_id"] not in generateurs:
                try:
                    generateurs[q["db_id"]] = ouvrir_generateur(q["db_id"])
                except Exception as e:  # schéma illisible : résultat définitif, inutile de réessayer
                    generateurs[q["db_id"]] = e
            gen = generateurs[q["db_id"]]
            if isinstance(gen, Exception):
                rec.update(statut="schema_illisible", erreur=str(gen))
            else:
                rep = gen.ask(q["question"], "en")
                rec.update(sql=_une_ligne(rep.sql), valide=bool(rep.valid), clarification=bool(rep.needs_clarification),
                           tentatives=rep.attempts, temps_s=round(rep.latency_s, 2), avertissements=list(rep.warnings))
            pannes_de_suite = 0
        except Exception as e:  # modèle indisponible, quota... : on pourra réessayer plus tard
            rec.update(statut="service", erreur=f"{type(e).__name__} : {e}")
            pannes_de_suite += 1
        existants[q["id"]] = rec
        fichier.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in existants.values()), encoding="utf-8")
        afficher(f"[{n}/{len(a_faire)}] {q['id']} {q['difficulte']:<6} {rec['statut']:<16} {rec['sql'][:70]}")
        if pannes_de_suite >= MAX_PANNES_DE_SUITE:
            afficher("Le modèle ne répond plus (quota ou panne). Arrêt : relance le script plus tard, il reprendra ici.")
            break
        if n < len(a_faire):
            dormir(pause_s)
    return existants


def resume(resultats: dict) -> str:
    lignes = list(resultats.values())
    ok = [r for r in lignes if r["statut"] == "ok"]
    temps = [r["temps_s"] for r in ok if "temps_s" in r]
    return (f"{len(lignes)} questions enregistrées : {len(ok)} réponses, "
            f"{sum(r['statut'] == 'schema_illisible' for r in lignes)} schémas illisibles, "
            f"{sum(r['statut'] == 'service' for r in lignes)} erreurs du service (à relancer)\n"
            f"Requêtes valides selon l'assistant : {sum(bool(r.get('valide')) for r in ok)} | "
            f"précisions demandées : {sum(bool(r.get('clarification')) for r in ok)} | "
            f"temps moyen : {sum(temps) / len(temps):.1f} s" if temps else
            f"{len(lignes)} questions enregistrées, aucune réponse pour l'instant.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rag", choices=["avec", "sans"], default="sans", help="utiliser ou non les exemples similaires de Chroma")
    parser.add_argument("--limite", type=int, default=None, help="traiter seulement N questions (pour un essai)")
    parser.add_argument("--pause", type=float, default=4.0, help="secondes d'attente entre deux questions (quota gratuit)")
    args = parser.parse_args()

    from core.exemples import BaseExemples
    from core.generator import TextToSQL
    from core.llm import get_client
    from core.rag import EmbedderTransformer

    echantillon = json.loads(ECHANTILLON.read_text(encoding="utf-8"))
    llm = get_client()
    base = BaseExemples(RACINE / "data" / "chroma", EmbedderTransformer()) if args.rag == "avec" else None

    def ouvrir(db_id: str):
        return TextToSQL(llm, schema_depuis_sqlite(BASES / db_id / f"{db_id}.sqlite"), "sqlite", base_exemples=base)

    fichier = DOSSIER_RESULTATS / f"predictions_{args.rag}_rag.jsonl"
    print(f"Configuration : {args.rag} RAG. Résultats dans {fichier}")
    resultats = executer(echantillon, ouvrir, fichier, args.limite, args.pause)
    print("\n" + resume(resultats))


if __name__ == "__main__":
    main()