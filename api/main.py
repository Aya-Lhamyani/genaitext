"""Backend FastAPI du chatbot SQL.

Lancement : python -m uvicorn api.main:app --port 8000
Documentation interactive : http://127.0.0.1:8000/docs
"""
import hashlib
import json
import os
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from core import stockage
from core import comptes
from core.apprentissage import Enseignant
from core.exemples import BaseExemples
from core.export import construire_blocs, en_markdown, en_pdf
from core.fiches import GenerateurFiches
from core.generator import DIALECTS, TextToSQL
from core.langue import LANGUES, detecter_langue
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


app = FastAPI(title="Assistant SQL - API", version="1.5", lifespan=lifespan)

# ---------- Historique des sessions (en mémoire + sauvegarde SQLite) ----------
HISTORIQUE: dict = {}
_VERROU_HISTORIQUE = threading.Lock()


def _session(session_id: str) -> list:
    """Liste des échanges d'une session ; relue depuis SQLite si elle n'est pas en mémoire.
    À appeler avec _VERROU_HISTORIQUE déjà pris."""
    if session_id not in HISTORIQUE:
        HISTORIQUE[session_id] = stockage.charger(session_id)
    return HISTORIQUE[session_id]


def _ajouter_historique(session_id: str, mode: str, question: str, reponse: dict) -> None:
    with _VERROU_HISTORIQUE:
        liste = _session(session_id)
        liste.append({"mode": mode, "question": question, "reponse": reponse})
        del liste[:-MAX_HISTORIQUE]
        stockage.sauver(session_id, liste[-1])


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
    avec_contexte: bool = True
    session_id: Optional[str] = None


class CompteRequest(BaseModel):
    pseudo: str = Field(min_length=1, max_length=40)
    mot_de_passe: str = Field(min_length=1, max_length=200)

class FeedbackRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    index: int = Field(ge=0)
    avis: Literal["pouce_haut", "pouce_bas"]
    commentaire: str = Field(default="", max_length=1000)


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


def _executer_sql(llm, ddl: str, dialecte: str, question: str, langue, avec_exemples: bool, contexte=None) -> dict:
    base_ex = get_base_exemples() if (avec_exemples and exemples_disponibles()) else None
    rep = TextToSQL(llm, ddl, dialecte, base_exemples=base_ex).ask(question, langue, contexte)
    return _reponse_sql(rep)


# ---------- Avis des utilisateurs (remontée des problèmes) ----------
FICHIER_AVIS = Path(os.environ.get("AVIS_FILE", RACINE / "data" / "avis.jsonl"))
_VERROU_AVIS = threading.Lock()


def _contexte_sql(session_id, empreinte: str, n: int = 3) -> list:
    """Derniers échanges SQL de la session sur le même schéma : (question, requête), pour les questions de suivi."""
    if not session_id:
        return []
    with _VERROU_HISTORIQUE:
        historique = list(_session(session_id))
    echanges = [(h["question"], h["reponse"]["sql"]) for h in historique
                if h["mode"] == "sql" and h["reponse"].get("sql")
                and not h["reponse"].get("needs_clarification")
                and h["reponse"].get("empreinte_schema") == empreinte]
    return echanges[-n:]


def _executer_cours(llm, ddl: str, dialecte: str, question: str, langue) -> dict:
    schema = parse_schema(ddl)
    rep = Enseignant(llm, get_base_connaissances(), schema.to_prompt(), DIALECTS[dialecte]).repondre(question, langue)
    return _reponse_cours(rep)


def _executer_fiche(llm, ddl: str, dialecte: str, notion: str, type_document: str, langue) -> dict:
    data = asdict(GenerateurFiches(llm, get_base_connaissances(), ddl, dialecte).generer(notion, type_document, langue))
    data["mode"] = "fiche"
    return data


MESSAGES_HORS_SUJET = {
    "fr": ("Je suis un assistant SQL : je peux écrire une requête sur votre schéma, expliquer une notion SQL "
           "ou préparer une fiche de révision. Cette demande sort de ce cadre. Essayez par exemple : "
           "« Combien de clients y a-t-il par ville ? » ou « Explique la différence entre WHERE et HAVING »."),
    "en": ("I am a SQL assistant: I can write a query on your schema, explain a SQL concept or prepare a revision sheet. "
           "This request is outside that scope. For example, try: “How many customers are there per city?” "
           "or “Explain the difference between WHERE and HAVING”."),
}


def _reponse_hors_sujet(question: str, langue) -> dict:
    """Réponse courte à une demande sans rapport avec SQL, sans appeler le modèle une seconde fois."""
    code = langue if langue in LANGUES else detecter_langue(question)
    if code not in MESSAGES_HORS_SUJET:
        code = "fr"
    return {"mode": "learn", "texte": MESSAGES_HORS_SUJET[code], "sources": [], "langue": code,
            "latency_s": 0.0, "hors_sujet": True}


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
    """Mode automatique : l'assistant détecte s'il faut générer du SQL, expliquer une notion, produire une fiche
    ou répondre poliment qu'une demande est hors sujet.
    Pour le SQL, les derniers échanges de la conversation servent de contexte aux questions de suivi."""
    _verifier_dialecte(req.dialecte)
    question = req.question.strip()
    if not question:
        raise HTTPException(422, "La question est vide.")
    schema = _verifier_schema(req.ddl)
    empreinte = hashlib.sha1(req.ddl.encode("utf-8")).hexdigest()[:10]
    contexte = _contexte_sql(req.session_id, empreinte) if req.avec_contexte else []

    try:
        llm = get_llm()
        choix = detecter_intention(llm, question, schema.to_prompt())
        if choix.intention == "hors_sujet":
            data = _reponse_hors_sujet(question, req.langue)
        elif choix.intention == "fiche":
            data = _executer_fiche(llm, req.ddl, req.dialecte, choix.notion or question, choix.type_document, req.langue)
        elif choix.intention == "learn":
            data = _executer_cours(llm, req.ddl, req.dialecte, question, req.langue)
        else:
            data = _executer_sql(llm, req.ddl, req.dialecte, question, req.langue, req.avec_exemples, contexte)
    except Exception as e:
        raise _erreur_modele(e) from e

    data["auto"] = True                          # l'interface affiche « mode détecté automatiquement »
    data["intention_source"] = choix.source      # "llm" ou "regles" (utile pour l'évaluation)
    data["latency_s"] = data.get("latency_s", 0.0) + choix.latency_s
    data["empreinte_schema"] = empreinte
    data["contexte_utilise"] = len(contexte) if choix.intention == "sql" else 0
    if req.session_id:
        _ajouter_historique(req.session_id, data["mode"], question, data)
    return data


@app.post("/feedback")
def enregistrer_avis(req: FeedbackRequest):
    """Enregistre le 👍 / 👎 (et un commentaire facultatif) donné sur une réponse de la session."""
    with _VERROU_HISTORIQUE:
        historique = list(_session(req.session_id))
    if req.index >= len(historique):
        raise HTTPException(404, "Réponse introuvable dans cette session.")
    h = historique[req.index]
    ligne = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "session_id": req.session_id,
             "mode": h["mode"], "question": h["question"], "sql": h["reponse"].get("sql", ""),
             "valide": h["reponse"].get("valid"), "langue": h["reponse"].get("langue"),
             "avis": req.avis, "commentaire": req.commentaire.strip()}
    with _VERROU_AVIS:
        FICHIER_AVIS.parent.mkdir(parents=True, exist_ok=True)
        with open(FICHIER_AVIS, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    return {"enregistre": True}


@app.get("/history/{session_id}")
def lire_historique(session_id: str):
    with _VERROU_HISTORIQUE:
        return list(_session(session_id))


@app.delete("/history/{session_id}")
def effacer_historique(session_id: str):
    with _VERROU_HISTORIQUE:
        n = len(_session(session_id))
        HISTORIQUE.pop(session_id, None)
        stockage.supprimer(session_id)
    return {"supprime": n}


@app.post("/auth/register")
def creer_compte(req: CompteRequest):
    try:
        pseudo = comptes.creer(req.pseudo, req.mot_de_passe)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"pseudo": pseudo, "token": comptes.ouvrir_session(pseudo)}


@app.post("/auth/login")
def connexion(req: CompteRequest):
    if not comptes.verifier(req.pseudo, req.mot_de_passe):
        raise HTTPException(401, "Pseudo ou mot de passe incorrect.")
    pseudo = req.pseudo.strip().lower()
    return {"pseudo": pseudo, "token": comptes.ouvrir_session(pseudo)}


@app.get("/conversations/{pseudo}")
def lister_conversations(pseudo: str, x_token: Optional[str] = Header(None)):
    """Liste des conversations d'un compte : réservée à son propriétaire connecté."""
    if comptes.pseudo_du_token(x_token) != pseudo.lower():
        raise HTTPException(401, "Connexion requise.")
    return stockage.lister(pseudo.lower())

@app.get("/export/{session_id}")
def exporter(
    session_id: str,
    fmt: Literal["md", "pdf"] = Query("md", alias="format"),
    contenu: Literal["tout", "fiches"] = "tout",
):
    """Exporte la session (contenu=tout) ou seulement les résumés et fiches (contenu=fiches), en Markdown ou en PDF."""
    with _VERROU_HISTORIQUE:
        historique = list(_session(session_id))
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