"""Construit la base vectorielle d'exemples à partir du jeu de données gretelai/synthetic_text_to_sql.
À lancer une seule fois : python construire_index.py"""
import json
from pathlib import Path
from datasets import load_dataset
from core.exemples import BaseExemples
from core.jeu_donnees import choisir, en_exemples, nettoyer
from core.rag import EmbedderTransformer

NOM_JEU = "gretelai/synthetic_text_to_sql"
N_INDEX = 3000   # exemples indexés dans ChromaDB
N_EVAL = 100     # exemples gardés à part pour l'évaluation (jamais indexés)
DOSSIER_INDEX = Path("data/chroma")
FICHIER_EVAL = Path("data/eval_exemples.json")

print("Téléchargement du jeu de données (la première fois seulement)...")
jeu = load_dataset(NOM_JEU)
print("Parties disponibles :", list(jeu.keys()))

train = nettoyer(jeu["train"].to_pandas())
print(f"Colonnes : {list(train.columns)}")
print(f"{len(train)} exemples utilisables dans 'train'")

index_df = choisir(train, N_INDEX)

# Exemples d'évaluation : jamais indexés, sinon le test serait faussé
if "test" in jeu:
    candidats = nettoyer(jeu["test"].to_pandas())
else:
    candidats = train.drop(index_df.index)
candidats = candidats[~candidats["sql_prompt"].isin(index_df["sql_prompt"])]  # aucune question en commun
eval_df = choisir(candidats, N_EVAL)

FICHIER_EVAL.parent.mkdir(parents=True, exist_ok=True)
FICHIER_EVAL.write_text(json.dumps(en_exemples(eval_df), ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(eval_df)} exemples d'évaluation enregistrés dans {FICHIER_EVAL}")

print("Chargement du transformer...")
base = BaseExemples(DOSSIER_INDEX, EmbedderTransformer())
print(f"Indexation de {len(index_df)} exemples (quelques minutes)...")
base.ajouter(en_exemples(index_df), suivi=lambda fait, total: print(f"  {fait}/{total}", end="\r"))
print(f"\nTerminé : {base.taille()} exemples dans la base ({DOSSIER_INDEX}).")