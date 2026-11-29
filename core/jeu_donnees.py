"""Préparation du jeu de données d'exemples (question, schéma, requête SQL)."""
from __future__ import annotations
import re
import pandas as pd

COLONNES_OBLIGATOIRES = ("sql_prompt", "sql_context", "sql")


def schema_seul(contexte: str) -> str:
    """Garde seulement les CREATE TABLE/VIEW du contexte (on enlève les INSERT, inutiles dans un prompt)."""
    instructions = [s.strip() for s in re.split(r";\s*", contexte) if s.strip()]
    creations = [s + ";" for s in instructions if s.upper().startswith("CREATE")]
    return "\n".join(creations)


def nettoyer(df: pd.DataFrame, longueur_max_schema: int = 1500) -> pd.DataFrame:
    """Retire les lignes incomplètes ou dont le schéma est trop long pour un prompt."""
    manquantes = [c for c in COLONNES_OBLIGATOIRES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes absentes du jeu de données : {manquantes}. Colonnes trouvées : {list(df.columns)}")
    df = df.dropna(subset=list(COLONNES_OBLIGATOIRES)).copy()
    df["schema"] = df["sql_context"].map(schema_seul)
    df = df[(df["schema"].str.len() > 0) & (df["schema"].str.len() <= longueur_max_schema)]
    df = df[df["sql_prompt"].str.strip().str.len() > 0]
    return df


def choisir(df: pd.DataFrame, n: int, graine: int = 42) -> pd.DataFrame:
    """Tire n lignes en équilibrant les niveaux de complexité (si la colonne existe)."""
    n = min(n, len(df))
    if "sql_complexity" in df.columns and df["sql_complexity"].nunique() > 1:
        groupes = [g for _, g in df.groupby("sql_complexity")]
        part = max(1, n // len(groupes))
        choisi = pd.concat([g.sample(min(len(g), part), random_state=graine) for g in groupes])
        reste = n - len(choisi)
        if reste > 0:
            choisi = pd.concat([choisi, df.drop(choisi.index).sample(reste, random_state=graine)])
        return choisi.head(n)
    return df.sample(n, random_state=graine)


def en_exemples(df: pd.DataFrame) -> list[dict]:
    """Transforme les lignes en dictionnaires prêts à être indexés."""
    def txt(row, col):
        v = row.get(col, "")
        return "" if pd.isna(v) else str(v)

    return [{
        "id": txt(r, "id") or str(i),
        "question": txt(r, "sql_prompt").strip(),
        "schema": r["schema"],
        "sql": txt(r, "sql").strip(),
        "explication": txt(r, "sql_explanation"),
        "domaine": txt(r, "domain"),
        "complexite": txt(r, "sql_complexity"),
    } for i, (_, r) in enumerate(df.iterrows())]