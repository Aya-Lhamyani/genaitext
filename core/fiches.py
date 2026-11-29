"""Résumés et fiches de révision SQL (EF6), générés à partir des fiches de cours retrouvées par le RAG."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from .generator import DIALECTS, extraire_json
from .langue import LANGUES, detecter_langue
from .llm import LLMClient
from .rag import BaseConnaissances
from .schema import parse_schema
from .validator import validate_sql

TYPES_DOCUMENT = ("resume", "fiche")

CONSIGNES = {
    "resume": "RÉSUMÉ : « resume » de 80 mots maximum et 3 à 5 « points_cles ». Laisse vides « exemple_sql », « explication_exemple », « erreurs_courantes » et « a_retenir ».",
    "fiche": "FICHE DE RÉVISION : « resume » de 2 à 3 phrases, 4 à 6 « points_cles », un « exemple_sql » sur le schéma de l'utilisateur avec son « explication_exemple », 2 à 3 « erreurs_courantes » et « a_retenir » en une phrase.",
}

SYSTEM_FICHE = """Tu es un enseignant de SQL (dialecte {dialect}). Tu produis un document pédagogique sur la notion demandée, en t'appuyant sur les EXTRAITS DE COURS ci-dessous.

TYPE DE DOCUMENT
{consigne}

RÈGLES
1. Appuie-toi surtout sur les extraits. S'ils ne couvrent pas la notion, mets « couvert_par_cours » à false et reste prudent.
2. L'exemple SQL doit utiliser UNIQUEMENT les tables et colonnes du SCHÉMA de l'utilisateur : n'invente rien. Si le schéma ne s'y prête pas, laisse « exemple_sql » vide.
3. Rédige en {langue}. Sois concis.
4. Réponds UNIQUEMENT avec un objet JSON, sans texte autour ni ``` :
{{"titre": "...", "resume": "...", "points_cles": ["..."], "exemple_sql": "...", "explication_exemple": "...", "erreurs_courantes": ["..."], "a_retenir": "...", "couvert_par_cours": true}}

EXTRAITS DE COURS
{extraits}

SCHÉMA DE L'UTILISATEUR
{schema}"""


@dataclass
class Fiche:
    notion: str = ""
    type_document: str = "fiche"
    titre: str = ""
    resume: str = ""
    points_cles: list[str] = field(default_factory=list)
    exemple_sql: str = ""
    explication_exemple: str = ""
    erreurs_courantes: list[str] = field(default_factory=list)
    a_retenir: str = ""
    couvert_par_cours: bool = True          # False si la notion n'est pas dans le cours
    exemple_verifie: bool = True            # False si l'exemple SQL échoue à la vérification du schéma
    erreurs_exemple: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)   # fiches de cours utilisées : titre + score
    langue: str = "fr"
    latency_s: float = 0.0
    exploitable: bool = True                # False si le modèle n'a pas donné de réponse lisible


def _liste(valeur) -> list[str]:
    return [str(x) for x in valeur] if isinstance(valeur, list) else []


class GenerateurFiches:
    def __init__(self, llm: LLMClient, base: BaseConnaissances, schema_ddl: str, dialect: str = "sqlite"):
        if dialect not in DIALECTS:
            raise ValueError(f"Dialecte non supporté : {dialect}. Choix : {', '.join(DIALECTS)}")
        self.llm = llm
        self.base = base
        self.dialect = dialect
        self.schema_ddl = schema_ddl
        self.schema = parse_schema(schema_ddl)

    def generer(self, notion: str, type_document: str = "fiche", langue: str | None = None, k: int = 3) -> Fiche:
        if type_document not in TYPES_DOCUMENT:
            raise ValueError(f"Type de document inconnu : {type_document}. Choix : {', '.join(TYPES_DOCUMENT)}")
        langue = langue if langue in LANGUES else detecter_langue(notion)
        resultats = self.base.chercher(notion, k)
        extraits = "\n\n".join(f"[{i}] {r.passage.titre}\n{r.passage.texte}" for i, r in enumerate(resultats, 1))
        system = SYSTEM_FICHE.format(dialect=DIALECTS[self.dialect], consigne=CONSIGNES[type_document],
                                     langue=LANGUES[langue], extraits=extraits, schema=self.schema.to_prompt())
        fiche = Fiche(notion=notion, type_document=type_document, langue=langue,
                      sources=[{"titre": r.passage.titre, "score": r.score} for r in resultats])
        messages = [{"role": "user", "content": f"Notion : {notion}"}]

        for _ in range(2):  # un deuxième essai si le JSON est illisible
            resp = self.llm.complete(system, messages)
            fiche.latency_s += resp.latency_s
            try:
                data = extraire_json(resp.text)
            except (json.JSONDecodeError, ValueError):
                data = None
            if not isinstance(data, dict):
                messages += [{"role": "assistant", "content": resp.text},
                             {"role": "user", "content": "Réponds uniquement avec l'objet JSON demandé."}]
                continue
            fiche.titre = str(data.get("titre") or notion)
            fiche.resume = str(data.get("resume") or "")
            fiche.points_cles = _liste(data.get("points_cles"))
            fiche.exemple_sql = str(data.get("exemple_sql") or "").strip()
            fiche.explication_exemple = str(data.get("explication_exemple") or "")
            fiche.erreurs_courantes = _liste(data.get("erreurs_courantes"))
            fiche.a_retenir = str(data.get("a_retenir") or "")
            fiche.couvert_par_cours = data.get("couvert_par_cours", True) is not False
            self._verifier_exemple(fiche)
            return fiche

        fiche.exploitable = False
        return fiche

    def _verifier_exemple(self, fiche: Fiche) -> None:
        """L'exemple SQL est contrôlé comme n'importe quelle requête : jamais présenté comme fiable s'il échoue."""
        if not fiche.exemple_sql:
            return
        try:
            ddl = self.schema_ddl if self.dialect == "sqlite" else None
            v = validate_sql(fiche.exemple_sql, self.schema, self.dialect, ddl)
            fiche.exemple_verifie = bool(v.ok)
            fiche.erreurs_exemple = list(v.errors)
        except Exception as e:
            fiche.exemple_verifie = False
            fiche.erreurs_exemple = [str(e)]