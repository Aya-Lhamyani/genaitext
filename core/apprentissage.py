"""Mode apprentissage : le modèle répond à partir des extraits de cours retrouvés par le RAG."""
from __future__ import annotations
from dataclasses import dataclass
from .langue import LANGUES, detecter_langue
from .llm import LLMClient
from .rag import BaseConnaissances, Resultat

SYSTEM_APPRENDRE = """Tu es un enseignant de SQL bienveillant (dialecte {dialect}). Réponds à la question de l'utilisateur en t'appuyant sur les EXTRAITS DE COURS ci-dessous.

RÈGLES
1. Appuie-toi surtout sur les extraits et cite ceux que tu utilises avec leur numéro, par exemple [1].
2. Si les extraits ne permettent pas de répondre, dis-le clairement avant de répondre avec prudence à partir de tes connaissances générales.
3. Quand c'est pertinent, illustre avec un exemple basé sur le SCHÉMA de l'utilisateur.
4. Rédige en {langue}. Sois concis : 200 mots maximum.

EXTRAITS DE COURS
{extraits}

SCHÉMA DE L'UTILISATEUR
{schema}"""


@dataclass
class ReponseCours:
    texte: str
    sources: list[Resultat]   # passages de cours utilisés (à afficher à l'utilisateur)
    langue: str
    latency_s: float


class Enseignant:
    def __init__(self, llm: LLMClient, base: BaseConnaissances, schema_prompt: str, dialecte: str):
        self.llm = llm
        self.base = base
        self.schema_prompt = schema_prompt
        self.dialecte = dialecte

    def repondre(self, question: str, langue: str | None = None, k: int = 3) -> ReponseCours:
        langue = langue if langue in LANGUES else detecter_langue(question)
        resultats = self.base.chercher(question, k)
        extraits = "\n\n".join(f"[{i}] {r.passage.titre}\n{r.passage.texte}" for i, r in enumerate(resultats, 1))
        system = SYSTEM_APPRENDRE.format(dialect=self.dialecte, langue=LANGUES[langue],
                                         extraits=extraits, schema=self.schema_prompt)
        resp = self.llm.complete(system, [{"role": "user", "content": question}])
        return ReponseCours(resp.text.strip(), resultats, langue, resp.latency_s)