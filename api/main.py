"""Backend FastAPI du chatbot SQL.

Lancement : python -m uvicorn api.main:app --port 8000
Documentation interactive : http://127.0.0.1:8000/docs
"""
import os
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from core.apprentissage import Enseignant
from core.exemples import BaseExemples
from core.export import construire_blocs, en_markdown, en_pdf
from core.fiches import GenerateurFiches
from core.generator import DIALECTS, TextToSQL
from core.llm import MODELE_PAR_DEFAUT, QuotaError, get_client
from core.rag import BaseConnaissances, EmbedderTransformer, charger_cours
from core.routeur import detecter_intention
from core.schema import SchemaError, parse_schema

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_EXEMPLES = Path(os.environ.get("EXEMPLES_DIR", RACINE / "data" / "chroma"))
MAX_HISTORIQUE = 100  # nombre maximum d'entrées gardées par session

# ---------- Chargement unique des composants lourds ----------
_CACHE: dict = {}
_VERROU = threading.RLock()


def _unique(cle, fabrique):
    """Crée l'objet au premier appel, puis le garde en mémoire pour toutes les questions."""
    with _VERROU:
        if cle not in _CACHE:
            _CACHE[cle] = fabrique()
        return _CACHE[cle]


def get_embedder():
    return _unique("embedder", EmbedderTransformer)


def get_base_connaissances():
    return _unique("cours", lambda: BaseConnaissances(charger_cours(RACINE / "data" / "cours_sql.md"), get_embedder()))


def get_base_exemples():
    return _unique("exemples", lambda: BaseExemples(DOSSIER_EXEMPLES, get_embedder()))


def get_llm():
    return _unique("llm", get_client)


def _verifier_exemples() -> bool:
    """Vrai si la base vectorielle d'exemples existe et n'est pas vide (sans charger le transformer)."""
    try:
        import chromadb
        from chromadb.config import Settings
        if not DOSSIER_EXEMPLES.exists():
            return False
        client = chromadb.PersistentClient(path=str(DOSSIER_EXEMPLES), settings=Settings(anonymized_telemetry=False))
        return client.get_or_create_collection("exemples_sql").count() > 0
    except Exception:
        return False


def exemples_disponibles() -> bool:
    return _unique("exemples_dispo", _verifier_exemples)


@asynccontextmanager
async def lifespan(app):
    """Préchauffage : le transformer se charge au démarrage, pour que la première question ne soit pas ralentie."""
    if os.environ.get("PRECHAUFFAGE", "1") != "0":
        try:
            get_base_connaissances()
            if exemples_disponibles():
                get_base_exemples()
        except Exception as e:
            print(f"[API] Préchauffage impossible : {e}")
    yield


app = FastAPI(title="Assistant SQL - API", version="1.2", lifespan=lifespan)

# ---------- Historique des sessions (en mémoire) ----------
HISTORIQUE: dict = {}
_VERROU_HISTORIQUE = threading.Lock()


def _ajouter_historique(session_id: str, mode: str, question: str, reponse: dict) -> None:
    with _VERROU_HISTORIQUE:
        liste = HISTORIQUE.setdefault(session_id, [])
        liste.append({"mode": mode, "question": question, "reponse": reponse})
        del liste[:-MAX_HISTORIQUE]


# ---------- Modèles de requêtes ----------
class SchemaRequest(BaseModel):
    ddl: str = Field(min_length=1)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    ddl: str = Field(min_length=1)
    dialecte: str = "sqlite"
    mode: Literal["sql", "learn"] = "sql"
    langue: Optional[Literal["fr", "en"]] = None
    avec_exemples: bool = True
    session_id: Optional[str] = None


class FicheRequest(BaseModel):
    notion: str = Field(min_length=1, max_length=200)
    type_document: Literal["resume", "fiche"] = "fiche"
    ddl: str = Field(min_length=1)
    dialecte: str = "sqlite"
    langue: Optional[Literal["fr", "en"]] = None
    session_id: Optional[str] = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    ddl: str = Field(min_length=1)
    dialecte: str = "sqlite"
    langue: Optional[Literal["fr", "en"]] = None
    avec_exemples: bool = True
    session_id: Optional[str] = None


# ---------- Outils ----------
def _reponse_sql(rep) -> dict:
    d = asdict(rep)
    d["mode"] = "sql"
    return d


def _reponse_cours(rep) -> dict:
    return {
        "mode": "learn",
        "texte": rep.texte,
        "sources": [{"titre": s.passage.titre, "score": s.score} for s in rep.sources],
        "langue": rep.langue,
        "latency_s": rep.latency_s,
    }


def _executer_sql(llm, ddl: str, dialecte: str, question: str, langue, avec_exemples: bool) -> dict:
    base_ex = get_base_exemples() if (avec_exemples and exemples_disponibles()) else None
    rep = TextToSQL(llm, ddl, dialecte, base_exemples=base_ex).ask(question, langue)
    return _reponse_sql(rep)


def _executer_cours(llm, ddl: str, dialecte: str, question: str, langue) -> dict:
    schema = parse_schema(ddl)
    rep = Enseignant(llm, get_base_connaissances(), schema.to_prompt(), DIALECTS[dialecte]).repondre(question, langue)
    return _reponse_cours(rep)


def _executer_fiche(llm, ddl: str, dialecte: str, notion: str, type_document: str, langue) -> dict:
    data = asdict(GenerateurFiches(llm, get_base_connaissances(), ddl, dialecte).generer(notion, type_document, langue))
    data["mode"] = "fiche"
    return data


def _erreur_modele(e: Exception) -> HTTPException:
    if isinstance(e, QuotaError):
        return HTTPException(503, "Quota du modèle atteint : réessayez dans quelques instants ou changez de modèle (variable LLM_MODEL).")
    if isinstance(e, RuntimeError):  # par exemple : clé API absente, modèle surchargé
        return HTTPException(503, str(e))
    return HTTPException(502, f"Le service du modèle est indisponible : {e}")


def _verifier_dialecte(dialecte: str) -> None:
    if dialecte not in DIALECTS:
        raise HTTPException(422, f"Dialecte non supporté : {dialecte}. Choix : {', '.join(DIALECTS)}")


def _verifier_schema(ddl: str):
    try:
        return parse_schema(ddl)
    except SchemaError as e:
        raise HTTPException(422, str(e)) from e


# ---------- Endpoints ----------
@app.get("/health")
def health():
    return {
        "status": "ok",
        "modele": os.environ.get("LLM_MODEL", MODELE_PAR_DEFAUT),
        "cle_api_presente": bool(os.environ.get("GEMINI_API_KEY")),
        "exemples_disponibles": exemples_disponibles(),
        "dialectes": DIALECTS,
    }


@app.get("/schema/exemple")
def schema_exemple():
    return {"ddl": (RACINE / "data" / "retail_schema.sql").read_text(encoding="utf-8")}


@app.post("/schema/parse")
def schema_parse(req: SchemaRequest):
    schema = _verifier_schema(req.ddl)
    return {"n_tables": len(schema.tables), "warnings": list(schema.warnings)}


@app.post("/chat")
def chat(req: ChatRequest):
    _verifier_dialecte(req.dialecte)
    question = req.question.strip()
    if not question:
        raise HTTPException(422, "La question est vide.")
    _verifier_schema(req.ddl)

    try:
        llm = get_llm()
        if req.mode == "sql":
            data = _executer_sql(llm, req.ddl, req.dialecte, question, req.langue, req.avec_exemples)
        else:
            data = _executer_cours(llm, req.ddl, req.dialecte, question, req.langue)
    except Exception as e:  # réseau, clé absente, quota, délai dépassé...
        raise _erreur_modele(e) from e

    if req.session_id:
        _ajouter_historique(req.session_id, req.mode, question, data)
    return data


@app.post("/fiche")
def creer_fiche(req: FicheRequest):
    """Résumé ou fiche de révision sur une notion SQL (EF6)."""
    _verifier_dialecte(req.dialecte)
    notion = req.notion.strip()
    if not notion:
        raise HTTPException(422, "La notion est vide.")
    _verifier_schema(req.ddl)

    try:
        data = _executer_fiche(get_llm(), req.ddl, req.dialecte, notion, req.type_document, req.langue)
    except Exception as e:
        raise _erreur_modele(e) from e

    if req.session_id:
        _ajouter_historique(req.session_id, "fiche", notion, data)
    return data


@app.post("/ask")
def ask(req: AskRequest):
    """Mode automatique : l'assistant détecte s'il faut générer du SQL, expliquer une notion ou produire une fiche."""
    _verifier_dialecte(req.dialecte)
    question = req.question.strip()
    if not question:
        raise HTTPException(422, "La question est vide.")
    schema = _verifier_schema(req.ddl)

    try:
        llm = get_llm()
        choix = detecter_intention(llm, question, schema.to_prompt())
        if choix.intention == "fiche":
            data = _executer_fiche(llm, req.ddl, req.dialecte, choix.notion or question, choix.type_document, req.langue)
        elif choix.intention == "learn":
            data = _executer_cours(llm, req.ddl, req.dialecte, question, req.langue)
        else:
            data = _executer_sql(llm, req.ddl, req.dialecte, question, req.langue, req.avec_exemples)
    except Exception as e:
        raise _erreur_modele(e) from e

    data["auto"] = True                          # l'interface affiche « mode détecté automatiquement »
    data["intention_source"] = choix.source      # "llm" ou "regles" (utile pour l'évaluation)
    data["latency_s"] = data.get("latency_s", 0.0) + choix.latency_s
    if req.session_id:
        _ajouter_historique(req.session_id, data["mode"], question, data)
    return data


@app.get("/history/{session_id}")
def lire_historique(session_id: str):
    with _VERROU_HISTORIQUE:
        return list(HISTORIQUE.get(session_id, []))


@app.delete("/history/{session_id}")
def effacer_historique(session_id: str):
    with _VERROU_HISTORIQUE:
        n = len(HISTORIQUE.pop(session_id, []))
    return {"supprime": n}


@app.get("/export/{session_id}")
def exporter(
    session_id: str,
    fmt: Literal["md", "pdf"] = Query("md", alias="format"),
    contenu: Literal["tout", "fiches"] = "tout",
):
    """Exporte la session (contenu=tout) ou seulement les résumés et fiches (contenu=fiches), en Markdown ou en PDF."""
    with _VERROU_HISTORIQUE:
        historique = list(HISTORIQUE.get(session_id, []))
    blocs = construire_blocs(historique, contenu)
    if not blocs:
        raise HTTPException(404, "Aucun résumé ni aucune fiche dans cette session." if contenu == "fiches"
                            else "Historique vide pour cette session.")
    nom = "fiches" if contenu == "fiches" else "historique"
    if fmt == "pdf":
        try:
            pdf = en_pdf(blocs)
        except ImportError as e:
            raise HTTPException(501, "Export PDF indisponible : installez reportlab (python -m pip install reportlab).") from e
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{nom}.pdf"'})
    return PlainTextResponse(en_markdown(blocs), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="{nom}.md"'})