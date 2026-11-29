"""Interface web du chatbot SQL (Streamlit). Elle ne contient aucune logique métier : tout passe par l'API FastAPI.
La langue de chaque réponse est détectée automatiquement à partir de la question (français ou anglais).

1) Backend  : python -m uvicorn api.main:app --port 8000
2) Frontend : python -m streamlit run app.py
"""
import os
import uuid

import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")

TEXTES = {
    "fr": {
        "titre": "Assistant SQL", "sous_titre": "Posez une question sur vos données, apprenez SQL ou générez une fiche de révision.",
        "mode": "Mode", "mode_sql": "Générer du SQL", "mode_learn": "Apprendre SQL", "mode_fiche": "Résumés et fiches",
        "type_doc": "Type de document", "type_resume": "Résumé", "type_fiche": "Fiche de révision",
        "dialecte": "Dialecte SQL", "limite_dialecte": "Pour ce dialecte, les tables et colonnes sont vérifiées, mais pas la syntaxe complète.",
        "schema": "Schéma de la base", "ex": "Schéma d'exemple (boutique)", "perso": "Mon schéma",
        "coller": "Collez vos instructions CREATE TABLE", "vide": "Collez votre schéma dans le menu de gauche pour commencer.",
        "n_tables": "{n} table(s) détectée(s)", "effacer": "Effacer la conversation",
        "attente": "Réflexion en cours…", "erreur_service": "Le service du modèle est indisponible : {e}",
        "valide": "Requête vérifiée (tables et colonnes du schéma)", "invalide": "Requête non fiable : la vérification a échoué, ne l'utilisez pas telle quelle.",
        "clarif": "J'ai besoin d'une précision", "explication": "Explication", "resultat": "Résultat attendu",
        "hypotheses": "Hypothèses", "essais": "essai(s)", "sources": "Sources du cours", "erreurs": "Erreurs détectées",
        "non_exploitable": "Je n'ai pas obtenu de réponse exploitable. Reformulez votre question.",
        "pas_dans_cours": "Cette notion n'apparaît pas dans le cours : le contenu s'appuie sur des connaissances générales.",
        "exemple_non_verifie": "L'exemple SQL n'a pas pu être vérifié par rapport à votre schéma : relisez-le avant de l'utiliser.",
        "points_cles": "Points clés", "exemple": "Exemple", "erreurs_courantes": "Erreurs courantes", "a_retenir": "À retenir",
        "exemples_cb": "Utiliser des exemples similaires (RAG)", "exemples_vide": "Base d'exemples vide : lancez python construire_index.py",
        "exemples_titre": "Exemples similaires utilisés (autres bases de données)",
        "api_hors_ligne": "Le backend est injoignable ({url}). Lancez-le avec : python -m uvicorn api.main:app --port 8000",
        "cle_absente": "Le backend n'a pas de clé GEMINI_API_KEY : définissez-la dans le terminal du backend, puis relancez-le.",
        "modele": "Modèle", "export_titre": "Export", "export_contenu": "Contenu à exporter",
        "export_tout": "Toute la session", "export_fiches": "Résumés et fiches seulement",
        "export_md": "Télécharger en Markdown", "export_pdf": "Télécharger en PDF",
    },
    "en": {
        "titre": "SQL Assistant", "sous_titre": "Ask a question about your data, learn SQL or generate a revision sheet.",
        "mode": "Mode", "mode_sql": "Generate SQL", "mode_learn": "Learn SQL", "mode_fiche": "Summaries and sheets",
        "type_doc": "Document type", "type_resume": "Summary", "type_fiche": "Revision sheet",
        "dialecte": "SQL dialect", "limite_dialecte": "For this dialect, tables and columns are checked, but not the full syntax.",
        "schema": "Database schema", "ex": "Example schema (shop)", "perso": "My schema",
        "coller": "Paste your CREATE TABLE statements", "vide": "Paste your schema in the left menu to get started.",
        "n_tables": "{n} table(s) detected", "effacer": "Clear conversation",
        "attente": "Thinking…", "erreur_service": "The model service is unavailable: {e}",
        "valide": "Verified query (tables and columns exist in the schema)", "invalide": "Unreliable query: verification failed, do not use it as is.",
        "clarif": "I need a clarification", "explication": "Explanation", "resultat": "Expected result",
        "hypotheses": "Assumptions", "essais": "attempt(s)", "sources": "Course sources", "erreurs": "Errors found",
        "non_exploitable": "I could not get a usable answer. Please rephrase your question.",
        "pas_dans_cours": "This concept is not in the course: the content relies on general knowledge.",
        "exemple_non_verifie": "The SQL example could not be checked against your schema: review it before using it.",
        "points_cles": "Key points", "exemple": "Example", "erreurs_courantes": "Common mistakes", "a_retenir": "Remember",
        "exemples_cb": "Use similar examples (RAG)", "exemples_vide": "Example base is empty: run python construire_index.py",
        "exemples_titre": "Similar examples used (other databases)",
        "api_hors_ligne": "The backend is unreachable ({url}). Start it with: python -m uvicorn api.main:app --port 8000",
        "cle_absente": "The backend has no GEMINI_API_KEY: set it in the backend terminal, then restart it.",
        "modele": "Model", "export_titre": "Export", "export_contenu": "Content to export",
        "export_tout": "Whole session", "export_fiches": "Summaries and sheets only",
        "export_md": "Download as Markdown", "export_pdf": "Download as PDF",
    },
}

# Zone de saisie bilingue : on peut écrire dans l'une ou l'autre langue
PLACEHOLDERS = {
    "sql": "Posez votre question sur vos données… / Ask a question about your data…",
    "learn": "Quelle notion SQL voulez-vous comprendre ? / Which SQL concept do you want to understand?",
    "fiche": "Notion SQL pour un document (ex. : JOIN, GROUP BY) / SQL concept for a document (e.g. JOIN)",
}

T = TEXTES["fr"]  # interface fixe (barre latérale, boutons) ; chaque réponse s'affiche dans la langue de sa question


class ErreurAPI(Exception):
    """Erreur de communication avec le backend (message déjà prêt à afficher)."""


def appel(methode: str, chemin: str, timeout: int = 120, **kw):
    """Appelle le backend FastAPI. Renvoie la réponse, ou lève ErreurAPI avec un message lisible."""
    try:
        r = requests.request(methode, f"{API_URL}{chemin}", timeout=timeout, **kw)
    except requests.exceptions.ConnectionError:
        raise ErreurAPI(T["api_hors_ligne"].format(url=API_URL))
    except requests.exceptions.RequestException as e:
        raise ErreurAPI(str(e))
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except Exception:
            detail = None
        if not isinstance(detail, str):
            detail = f"HTTP {r.status_code}"
        raise ErreurAPI(detail)
    return r


def afficher_sql(r, T):
    if r.get("needs_clarification"):
        st.info(f"**{T['clarif']}** : {r.get('clarification_question', '')}")
        return
    if r.get("sql"):
        st.code(r["sql"], language="sql")
    if r.get("valid"):
        st.success(T["valide"])
    else:
        st.error(T["invalide"])
        for e in r.get("errors", []):
            st.write(f"- {e}")
    for w in r.get("warnings", []):
        st.warning(w)
    if r.get("explanation"):
        st.markdown(f"**{T['explication']}**")
        for e in r["explanation"]:
            st.markdown(f"- `{e.get('part', '')}` → {e.get('meaning', '')}")
    if r.get("expected_result"):
        st.markdown(f"**{T['resultat']}** : {r['expected_result']}")
    if r.get("assumptions"):
        st.markdown(f"**{T['hypotheses']}** : " + " ; ".join(r["assumptions"]))
    st.caption(f"{r.get('attempts', 0)} {T['essais']} · {r.get('latency_s', 0):.1f} s · {r.get('langue', '')}")
    if r.get("exemples"):
        with st.expander(T["exemples_titre"]):
            for e in r["exemples"]:
                st.markdown(f"**{e['question']}** (score {e['score']:.2f})")
                st.code(e["sql"], language="sql")


def afficher_cours(r, T):
    st.markdown(r.get("texte", ""))
    with st.expander(T["sources"]):
        for i, s in enumerate(r.get("sources", []), 1):
            st.markdown(f"**[{i}] {s['titre']}** (score {s['score']:.2f})")
    st.caption(f"{r.get('latency_s', 0):.1f} s · {r.get('langue', '')}")


def afficher_fiche(r, T):
    if not r.get("exploitable", True):
        st.warning(T["non_exploitable"])
        return
    st.markdown(f"#### {r.get('titre', '')}")
    if not r.get("couvert_par_cours", True):
        st.info(T["pas_dans_cours"])
    if r.get("resume"):
        st.markdown(r["resume"])
    if r.get("points_cles"):
        st.markdown(f"**{T['points_cles']}**")
        for p in r["points_cles"]:
            st.markdown(f"- {p}")
    if r.get("exemple_sql"):
        st.markdown(f"**{T['exemple']}**")
        st.code(r["exemple_sql"], language="sql")
        if not r.get("exemple_verifie", True):
            st.warning(T["exemple_non_verifie"])
        if r.get("explication_exemple"):
            st.markdown(r["explication_exemple"])
    if r.get("erreurs_courantes"):
        st.markdown(f"**{T['erreurs_courantes']}**")
        for e in r["erreurs_courantes"]:
            st.markdown(f"- {e}")
    if r.get("a_retenir"):
        st.markdown(f"**{T['a_retenir']}** : {r['a_retenir']}")
    if r.get("sources"):
        with st.expander(T["sources"]):
            for i, s in enumerate(r["sources"], 1):
                st.markdown(f"**[{i}] {s['titre']}** (score {s['score']:.2f})")
    st.caption(f"{r.get('latency_s', 0):.1f} s · {r.get('langue', '')}")


RENDU = {"sql": afficher_sql, "learn": afficher_cours, "fiche": afficher_fiche}

st.set_page_config(page_title="Assistant SQL", page_icon="🗄️", layout="wide")

if "session_id" not in st.session_state:
    st.session_state.session_id = uuid.uuid4().hex
SID = st.session_state.session_id

try:
    sante = appel("GET", "/health", timeout=10).json()
except ErreurAPI as e:
    st.error(str(e))
    st.stop()

# ---------- Menu de gauche ----------
with st.sidebar:
    mode = st.radio(T["mode"], ["sql", "learn", "fiche"], format_func=lambda m: T["mode_" + m])
    type_doc = "fiche"
    if mode == "fiche":
        type_doc = st.radio(T["type_doc"], ["fiche", "resume"], format_func=lambda t: T["type_" + t], horizontal=True)
    dialectes = sante["dialectes"]
    dialecte = st.selectbox(T["dialecte"], list(dialectes), format_func=lambda d: dialectes[d])
    if dialecte != "sqlite":
        st.caption(T["limite_dialecte"])
    avec_exemples_possible = bool(sante.get("exemples_disponibles"))
    avec_exemples = st.checkbox(T["exemples_cb"], value=avec_exemples_possible, disabled=not avec_exemples_possible)
    if not avec_exemples_possible:
        st.caption(T["exemples_vide"])
    st.subheader(T["schema"])
    source = st.radio(T["schema"], ["ex", "perso"], format_func=lambda s: T[s], label_visibility="collapsed")
    if source == "ex":
        ddl = appel("GET", "/schema/exemple", timeout=10).json()["ddl"]
        st.code(ddl, language="sql")
    else:
        ddl = st.text_area(T["coller"], height=250)
    st.caption(f"{T['modele']} : {sante.get('modele', '?')}")
    if not sante.get("cle_api_presente"):
        st.warning(T["cle_absente"])

st.title(f"🗄️ {T['titre']}")
st.caption(T["sous_titre"])

if not ddl.strip():
    st.info(T["vide"])
    st.stop()
try:
    info_schema = appel("POST", "/schema/parse", timeout=10, json={"ddl": ddl}).json()
except ErreurAPI as e:
    st.error(str(e))
    st.stop()

with st.sidebar:
    st.success(T["n_tables"].format(n=info_schema["n_tables"]))
    for w in info_schema["warnings"]:
        st.warning(w)
    if st.button(T["effacer"]):
        try:
            appel("DELETE", f"/history/{SID}", timeout=10)
            st.session_state.pop("derniere_langue", None)
        except ErreurAPI as e:
            st.error(str(e))

# ---------- Nouvelle question ----------
question = st.chat_input(PLACEHOLDERS[mode])
nouvelle_erreur = None
if question:
    # La langue est détectée par le backend. Exception : une entrée très courte (moins de 3 mots) est trop
    # ambiguë pour être détectée, on garde alors la langue de la dernière réponse.
    langue = st.session_state.get("derniere_langue") if len(question.split()) < 3 else None
    if mode == "fiche":
        chemin = "/fiche"
        charge = {"notion": question, "type_document": type_doc, "ddl": ddl, "dialecte": dialecte,
                  "langue": langue, "session_id": SID}
    else:
        chemin = "/chat"
        charge = {"question": question, "ddl": ddl, "dialecte": dialecte, "mode": mode,
                  "langue": langue, "avec_exemples": bool(avec_exemples), "session_id": SID}
    try:
        with st.spinner(T["attente"]):
            appel("POST", chemin, json=charge)
    except ErreurAPI as e:
        nouvelle_erreur = str(e)

# ---------- Conversation (lue depuis le backend) ----------
try:
    historique = appel("GET", f"/history/{SID}", timeout=10).json()
except ErreurAPI as e:
    st.error(str(e))
    historique = []

for h in historique:
    with st.chat_message("user"):
        st.write(h["question"])
    with st.chat_message("assistant"):
        # chaque réponse s'affiche dans la langue détectée pour SA question
        RENDU[h["mode"]](h["reponse"], TEXTES.get(h["reponse"].get("langue"), T))

if historique:
    st.session_state.derniere_langue = historique[-1]["reponse"].get("langue")

if nouvelle_erreur:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        st.error(T["erreur_service"].format(e=nouvelle_erreur))

# ---------- Export (Markdown et PDF) ----------
if historique:
    with st.sidebar:
        st.subheader(T["export_titre"])
        contenu = "tout"
        if any(h["mode"] == "fiche" for h in historique):
            contenu = st.selectbox(T["export_contenu"], ["tout", "fiches"],
                                   format_func=lambda c: T["export_tout"] if c == "tout" else T["export_fiches"])
        nom = "fiches" if contenu == "fiches" else "historique"
        for fmt, mime, cle in (("md", "text/markdown", "export_md"), ("pdf", "application/pdf", "export_pdf")):
            try:
                donnees = appel("GET", f"/export/{SID}", timeout=30, params={"format": fmt, "contenu": contenu}).content
                st.download_button(T[cle], data=donnees, file_name=f"{nom}.{fmt}", mime=mime, key=f"dl_{fmt}")
            except ErreurAPI as e:
                st.caption(str(e))