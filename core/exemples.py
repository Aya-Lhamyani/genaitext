"""Base vectorielle (ChromaDB) d'exemples question -> SQL, retrouvés par similarité (RAG)."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import chromadb
from chromadb.config import Settings

NOM_COLLECTION = "exemples_sql"


@dataclass
class Exemple:
    question: str
    schema: str
    sql: str
    explication: str
    domaine: str
    complexite: str
    score: float  # similarité cosinus (1 = identique)


class BaseExemples:
    def __init__(self, dossier, embedder):
        Path(dossier).mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(dossier), settings=Settings(anonymized_telemetry=False))
        # distance cosinus : la même mesure que pour les fiches de cours
        self.collection = self.client.get_or_create_collection(NOM_COLLECTION, metadata={"hnsw:space": "cosine"})
        self.embedder = embedder

    def taille(self) -> int:
        return self.collection.count()

    def ajouter(self, exemples: list[dict], taille_lot: int = 128, suivi=None) -> None:
        """Calcule les vecteurs des questions et les range avec leurs métadonnées. Relancer ne crée pas de doublons."""
        for debut in range(0, len(exemples), taille_lot):
            lot = exemples[debut:debut + taille_lot]
            vecteurs = self.embedder.encode([e["question"] for e in lot])
            self.collection.upsert(
                ids=[str(e["id"]) for e in lot],
                embeddings=[list(map(float, v)) for v in vecteurs],
                documents=[e["question"] for e in lot],
                metadatas=[{"schema": e["schema"], "sql": e["sql"], "explication": e.get("explication", ""),
                            "domaine": e.get("domaine", ""), "complexite": e.get("complexite", "")} for e in lot],
            )
            if suivi:
                suivi(min(debut + taille_lot, len(exemples)), len(exemples))

    def chercher(self, question: str, k: int = 3, complexite: str | None = None) -> list[Exemple]:
        if self.taille() == 0:
            return []
        vecteur = [float(x) for x in self.embedder.encode([question])[0]]
        filtre = {"complexite": complexite} if complexite else None
        r = self.collection.query(query_embeddings=[vecteur], n_results=min(k, self.taille()), where=filtre)
        exemples = []
        for doc, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
            exemples.append(Exemple(doc, meta["schema"], meta["sql"], meta.get("explication", ""),
                                    meta.get("domaine", ""), meta.get("complexite", ""),
                                    score=1.0 - float(dist)))  # Chroma renvoie une distance : on la convertit en similarité
        return exemples