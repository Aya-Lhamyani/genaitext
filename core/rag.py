"""RAG : retrouver les passages de cours les plus proches d'une question (recherche sémantique)."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import numpy as np


@dataclass
class Passage:
    titre: str
    texte: str


@dataclass
class Resultat:
    passage: Passage
    score: float  # similarité cosinus : plus c'est proche de 1, plus le passage est pertinent


def charger_cours(chemin) -> list[Passage]:
    """Lit un fichier Markdown : chaque section '## Titre' devient un passage."""
    contenu = Path(chemin).read_text(encoding="utf-8")
    passages = []
    for bloc in contenu.split("\n## ")[1:]:  # [0] = l'en-tête du fichier, qu'on ignore
        titre, _, texte = bloc.partition("\n")
        passages.append(Passage(titre.strip(), texte.strip()))
    return passages


class EmbedderTransformer:
    """Transformer multilingue (français/anglais) qui transforme un texte en vecteur de 384 nombres."""
    NOM = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self, nom: str = NOM):
        from sentence_transformers import SentenceTransformer  # import ici : le téléchargement ne se fait qu'au premier usage
        self.modele = SentenceTransformer(nom)

    def encode(self, textes: list[str]) -> np.ndarray:
        return np.asarray(self.modele.encode(textes, normalize_embeddings=True))


def _normaliser(m: np.ndarray) -> np.ndarray:
    normes = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(normes, 1e-12)


class BaseConnaissances:
    def __init__(self, passages: list[Passage], embedder):
        self.passages = passages
        self.embedder = embedder
        textes = [f"{p.titre}\n{p.texte}" for p in passages]
        self.vecteurs = _normaliser(np.asarray(embedder.encode(textes), dtype=float))

    def chercher(self, question: str, k: int = 3) -> list[Resultat]:
        q = _normaliser(np.asarray(self.embedder.encode([question]), dtype=float))[0]
        scores = self.vecteurs @ q  # similarité cosinus avec chaque passage
        ordre = np.argsort(-scores)[:k]
        return [Resultat(self.passages[i], float(scores[i])) for i in ordre]