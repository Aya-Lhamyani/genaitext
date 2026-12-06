"""Transforme une question en langage naturel en requête SQL, puis la vérifie."""
from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from .langue import LANGUES, detecter_langue
from .llm import LLMClient
from .prompts import BLOC_EXEMPLES, CORRECTION, SYSTEM_SQL
from .schema import parse_schema
from .validator import validate_sql

MAX_CORRECTIONS = 2  # nombre maximum de corrections automatiques (3 essais au total)
DIALECTS = {"sqlite": "SQLite", "mysql": "MySQL", "postgres": "PostgreSQL", "tsql": "SQL Server"}


def formater_exemples(exemples) -> str:
    """Met en forme les exemples retrouvés par le RAG pour le prompt (chaîne vide s'il n'y en a pas)."""
    if not exemples:
        return ""
    liste = "\n\n".join(
        f"Exemple {i}\nQuestion : {e.question}\nSchéma :\n{e.schema}\nSQL : {e.sql}" for i, e in enumerate(exemples, 1)
    )
    return BLOC_EXEMPLES.format(liste=liste)


@dataclass
class SQLAnswer:
    sql: str = ""
    explanation: list[dict] = field(default_factory=list)
    expected_result: str = ""
    assumptions: list[str] = field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: str = ""
    warnings: list[str] = field(default_factory=list)
    valid: bool = False
    errors: list[str] = field(default_factory=list)
    latency_s: float = 0.0
    exemples: list = field(default_factory=list)               # exemples similaires retrouvés par le RAG
    langue: str = "fr"                                         # langue utilisée pour la réponse (fr ou en)
    attempts: int = 0                                          # nombre d'essais utilisés
    corrections: list[str] = field(default_factory=list)       # erreurs corrigées en route (utile pour le rapport)


def extraire_json(text: str) -> dict:
    """Le modèle entoure parfois le JSON de ```json ... ``` : on nettoie avant de lire."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)  # dernier recours : prendre de { à }
        if m:
            return json.loads(m.group(0))
        raise


class TextToSQL:
    def __init__(self, llm: LLMClient, schema_ddl: str, dialect: str = "sqlite", base_exemples=None, k_exemples: int = 3):
        if dialect not in DIALECTS:
            raise ValueError(f"Dialecte non supporté : {dialect}. Choix : {', '.join(DIALECTS)}")
        self.llm = llm
        self.dialect = dialect
        self.schema_ddl = schema_ddl
        self.schema = parse_schema(schema_ddl)
        self.schema_prompt = self.schema.to_prompt()
        self.base_exemples = base_exemples  # base vectorielle d'exemples (facultative)
        self.k_exemples = k_exemples

    def ask(self, question: str, langue: str | None = None, contexte: list | None = None) -> SQLAnswer:
        """langue : 'fr' ou 'en'. Si absente, elle est détectée à partir de la question.
        contexte : derniers échanges SQL de la conversation, liste de (question, requête), pour les questions de suivi."""
        ans = SQLAnswer()
        ans.langue = langue if langue in LANGUES else detecter_langue(question)
        nom_langue = LANGUES[ans.langue]
        ans.exemples = self.base_exemples.chercher(question, self.k_exemples) if self.base_exemples else []
        system = SYSTEM_SQL.format(dialect=DIALECTS[self.dialect], schema=self.schema_prompt, langue=nom_langue,
                                   exemples=formater_exemples(ans.exemples))
        contenu = question
        if contexte:  # questions de suivi : on joint les derniers échanges SQL de la conversation
            echanges = "\n".join(f"- Question : {q}\n  SQL : {s}" for q, s in contexte)
            contenu = ("CONTEXTE DE LA CONVERSATION (échanges précédents, du plus ancien au plus récent) :\n"
                       f"{echanges}\n\nNOUVELLE QUESTION : {question}\n\n"
                       "Si la nouvelle question complète ou modifie une question précédente (par exemple « et seulement… », "
                       "« pareil mais par… », « les mêmes avec… »), pars de la requête précédente concernée. "
                       "Sinon, ignore le contexte.")
        messages = [{"role": "user", "content": contenu}]

        for essai in range(1, MAX_CORRECTIONS + 2):
            ans.attempts = essai
            resp = self.llm.complete(system, messages)
            ans.latency_s += resp.latency_s

            try:
                data = extraire_json(resp.text)
            except (json.JSONDecodeError, ValueError):
                ans.errors = ["Réponse du modèle non exploitable (JSON invalide)."]
                messages += [{"role": "assistant", "content": resp.text},
                             {"role": "user", "content": "Réponds uniquement avec l'objet JSON demandé."}]
                continue

            ans.needs_clarification = bool(data.get("needs_clarification"))
            ans.clarification_question = data.get("clarification_question", "")
            if ans.needs_clarification:
                ans.valid, ans.errors = True, []
                return ans

            ans.sql = (data.get("sql") or "").strip()
            ans.explanation = data.get("explanation") or []
            ans.expected_result = data.get("expected_result", "")
            ans.assumptions = data.get("assumptions") or []

            # Garde-fou : on vérifie la requête avant de la montrer comme fiable
            ddl = self.schema_ddl if self.dialect == "sqlite" else None
            v = validate_sql(ans.sql, self.schema, self.dialect, ddl)
            ans.warnings = v.warnings
            if v.ok:
                ans.valid, ans.errors = True, []
                return ans

            # Requête invalide : on renvoie les erreurs au modèle pour qu'il se corrige
            ans.errors = v.errors
            ans.corrections += v.errors
            messages += [{"role": "assistant", "content": resp.text},
                         {"role": "user", "content": CORRECTION.format(erreurs="\n".join(f"- {e}" for e in v.errors), langue=nom_langue)}]

        ans.valid = False  # échec après correction : jamais présentée comme fiable
        return ans