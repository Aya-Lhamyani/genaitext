"""Interface web du chatbot SQL (Streamlit). Elle ne contient aucune logique métier : tout passe par l'API FastAPI.
L'utilisateur n'a aucun mode à choisir : l'assistant détecte d'après la question s'il faut produire une requête SQL,
une explication ou une fiche de révision, et il répond dans la langue de la question (français ou anglais).
Les jeux de données « Boutique » et « Spider » restent fonctionnels mais sont cachés dans l'interface :
- sans schéma collé, le schéma Boutique est utilisé en arrière-plan ;
- en ajoutant ?dev=1 à l'adresse, les onglets Boutique / Mon schéma / Spider réapparaissent (mode test).

1) Backend  : python -m uvicorn api.main:app --port 8000
2) Frontend : python -m streamlit run app.py
"""
import json
import os
import re
import sqlite3
import sys
import uuid
from datetime import datetime
from html import escape
from pathlib import Path

import requests
import streamlit as st

RACINE = Path(__file__).resolve().parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")

# >>> Pour changer le nom de l'application, modifiez uniquement cette ligne <<<
NOM = "SQLens"

# Mode test : ajouter ?dev=1 à l'adresse pour afficher les onglets Boutique / Mon schéma / Spider
DEV = st.query_params.get("dev") == "1"

# ---------- Test Spider (facultatif : absent si les données ne sont pas sur la machine) ----------
SPIDER_ECHANTILLON = RACINE / "eval" / "spider" / "echantillon.json"
SPIDER_BASES = RACINE / "data" / "spider" / "database"
LIMITE_LIGNES = 5000
try:
    from eval.spider_executer import schema_depuis_sqlite
    SPIDER_OK = SPIDER_ECHANTILLON.exists() and SPIDER_BASES.exists()
except Exception:
    SPIDER_OK = False

TEXTES = {
    "fr": {
        "titre": NOM,
        "sous_titre": "Dites-moi ce que vous cherchez : j'écris la requête SQL, j'explique la notion ou je prépare votre fiche de révision.",
        "mode_sql": "Requête SQL", "mode_learn": "Explication", "mode_fiche": "Fiche / résumé",
        "detecte": "Détecté automatiquement",
        "dialecte": "Dialecte SQL", "limite_dialecte": "Pour ce dialecte, les tables et colonnes sont vérifiées, mais pas la syntaxe complète.",
        "schema": "Schéma de la base", "ex_court": "🛍️ Boutique", "perso_court": "✏️ Mon schéma", "spider_court": "🕷️ Spider",
        "coller": "Collez vos instructions CREATE TABLE", "vide": "Collez votre schéma dans le menu de gauche pour commencer.",
        "schema_defaut": "Aucun schéma collé : un schéma d'exemple est utilisé.",
        "tuile_tables": "Tables", "tuile_colonnes": "Colonnes", "tuile_relations": "Relations",
        "effacer": "Effacer la conversation",
        "attente": "Réflexion en cours…", "erreur_service": "Le service du modèle est indisponible : {e}",
        "valide": "Requête vérifiée (tables et colonnes du schéma)", "invalide": "Requête non fiable : la vérification a échoué, ne l'utilisez pas telle quelle.",
        "clarif": "J'ai besoin d'une précision", "explication": "Explication", "resultat": "Résultat attendu",
        "hypotheses": "Hypothèses", "essais": "essai(s)", "sources": "Sources du cours",
        "non_exploitable": "Je n'ai pas obtenu de réponse exploitable. Reformulez votre question.",
        "pas_dans_cours": "Cette notion n'apparaît pas dans le cours : le contenu s'appuie sur des connaissances générales.",
        "exemple_non_verifie": "L'exemple SQL n'a pas pu être vérifié par rapport à votre schéma : relisez-le avant de l'utiliser.",
        "points_cles": "Points clés", "exemple": "Exemple", "erreurs_courantes": "Erreurs courantes", "a_retenir": "À retenir",
        "exemples_cb": "Enrichissement contextuel", "exemples_vide": "Base d'exemples vide : lancez python construire_index.py",
        "exemples_titre": "Exemples similaires utilisés (autres bases de données)",
        "api_hors_ligne": "Le backend est injoignable ({url}). Lancez-le avec : python -m uvicorn api.main:app --port 8000",
        "cle_absente": "Le backend n'a pas de clé GEMINI_API_KEY : définissez-la dans le terminal du backend, puis relancez-le.",
        "export_titre": "Exporter", "export_contenu": "Contenu à exporter",
        "export_tout": "Toute la session", "export_fiches": "Résumés et fiches seulement",
        "export_md": "Télécharger en Markdown", "export_pdf": "Télécharger en PDF",
        "parametres": "Paramètres", "voir_schema": "Voir le code SQL",
        "suggestions": [
            ("🔍", "Liste les clients de la ville de Paris"),
            ("📖", "Explique la différence entre INNER JOIN et LEFT JOIN"),
            ("📝", "Fais une fiche de révision sur GROUP BY"),
        ],
    },
    "en": {
        "titre": NOM,
        "sous_titre": "Tell me what you are looking for: I write the SQL query, explain the concept or prepare your revision sheet.",
        "mode_sql": "SQL query", "mode_learn": "Explanation", "mode_fiche": "Sheet / summary",
        "detecte": "Detected automatically",
        "dialecte": "SQL dialect", "limite_dialecte": "For this dialect, tables and columns are checked, but not the full syntax.",
        "schema": "Database schema", "ex_court": "🛍️ Shop", "perso_court": "✏️ My schema", "spider_court": "🕷️ Spider",
        "coller": "Paste your CREATE TABLE statements", "vide": "Paste your schema in the left menu to get started.",
        "schema_defaut": "No schema pasted: a sample schema is used.",
        "tuile_tables": "Tables", "tuile_colonnes": "Columns", "tuile_relations": "Relations",
        "effacer": "Clear conversation",
        "attente": "Thinking…", "erreur_service": "The model service is unavailable: {e}",
        "valide": "Verified query (tables and columns exist in the schema)", "invalide": "Unreliable query: verification failed, do not use it as is.",
        "clarif": "I need a clarification", "explication": "Explanation", "resultat": "Expected result",
        "hypotheses": "Assumptions", "essais": "attempt(s)", "sources": "Course sources",
        "non_exploitable": "I could not get a usable answer. Please rephrase your question.",
        "pas_dans_cours": "This concept is not in the course: the content relies on general knowledge.",
        "exemple_non_verifie": "The SQL example could not be checked against your schema: review it before using it.",
        "points_cles": "Key points", "exemple": "Example", "erreurs_courantes": "Common mistakes", "a_retenir": "Remember",
        "exemples_cb": "Contextual enrichment", "exemples_vide": "Example base is empty: run python construire_index.py",
        "exemples_titre": "Similar examples used (other databases)",
        "api_hors_ligne": "The backend is unreachable ({url}). Start it with: python -m uvicorn api.main:app --port 8000",
        "cle_absente": "The backend has no GEMINI_API_KEY: set it in the backend terminal, then restart it.",
        "export_titre": "Export", "export_contenu": "Content to export",
        "export_tout": "Whole session", "export_fiches": "Summaries and sheets only",
        "export_md": "Download as Markdown", "export_pdf": "Download as PDF",
        "parametres": "Settings", "voir_schema": "View SQL code",
        "suggestions": [
            ("🔍", "List the customers from Paris"),
            ("📖", "Explain the difference between INNER JOIN and LEFT JOIN"),
            ("📝", "Make a revision sheet about GROUP BY"),
        ],
    },
}

# Zone de saisie bilingue : on peut écrire dans l'une ou l'autre langue
PLACEHOLDER = "Posez votre question… / Ask your question..."

T = TEXTES["fr"]  # interface fixe (barre latérale, boutons) ; chaque réponse s'affiche dans la langue de sa question

# Icône « base de données » (SVG) utilisée pour le logo
ICONE_BD = ('<svg width="{t}" height="{t}" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="8" ry="3"/>'
            '<path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/>'
            '<path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/></svg>')


def salutation() -> str:
    return "Bonjour" if datetime.now().hour < 18 else "Bonsoir"


# ---------- Explorateur de schéma : lecture locale du DDL (affichage uniquement) ----------
def _separer(corps: str) -> list:
    """Découpe le corps d'un CREATE TABLE sur les virgules de premier niveau (ignore DECIMAL(10,2))."""
    parts, profondeur, cur = [], 0, ""
    for ch in corps:
        if ch == "(":
            profondeur += 1
        elif ch == ")":
            profondeur -= 1
        if ch == "," and profondeur == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def analyser_ddl(ddl: str) -> list:
    """Extrait tables et colonnes (nom, type, PK, FK) d'un script CREATE TABLE. Renvoie [] en cas d'échec."""
    try:
        propre = re.sub(r"--[^\n]*", "", ddl or "")
        tables = []
        motif = r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s*\((.*?)\)\s*(?:;|$)"
        for m in re.finditer(motif, propre, re.I | re.S):
            colonnes, pks, fks = [], set(), set()
            for part in _separer(m.group(2)):
                haut = part.upper()
                if re.match(r"(PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CONSTRAINT|CHECK|KEY|INDEX)\b", haut):
                    cible = re.search(r"\(([^)]*)\)", part)
                    noms = [x.strip(" `\"[]").lower() for x in cible.group(1).split(",")] if cible else []
                    if "FOREIGN KEY" in haut:
                        fks.update(noms)
                    elif "PRIMARY KEY" in haut:
                        pks.update(noms)
                    continue
                mm = re.match(r"[`\"\[]?(\w+)[`\"\]]?\s+(\w+(?:\s*\([^)]*\))?)", part, re.S)
                if not mm:
                    continue
                colonnes.append({"nom": mm.group(1), "type": re.sub(r"\s+", "", mm.group(2)).upper(),
                                 "pk": "PRIMARY KEY" in haut, "fk": "REFERENCES" in haut})
            for c in colonnes:
                if c["nom"].lower() in pks:
                    c["pk"] = True
                if c["nom"].lower() in fks:
                    c["fk"] = True
            tables.append({"nom": m.group(1), "colonnes": colonnes})
        return tables
    except Exception:
        return []


def html_tuiles(n_tables: int, n_colonnes: int, n_relations: int) -> str:
    items = [(n_tables, T["tuile_tables"])]
    if n_colonnes:
        items.append((n_colonnes, T["tuile_colonnes"]))
    if n_relations:
        items.append((n_relations, T["tuile_relations"]))
    return '<div class="tiles">' + "".join(f'<div class="tile"><b>{n}</b><span>{escape(lib)}</span></div>'
                                           for n, lib in items) + "</div>"


def html_schema(tables: list) -> str:
    blocs = []
    for t in tables:
        lignes = "".join(
            f'<div class="col"><span class="col-name">{escape(c["nom"])}</span>'
            + ('<span class="tag tag-pk">PK</span>' if c["pk"] else "")
            + ('<span class="tag tag-fk">FK</span>' if c["fk"] else "")
            + f'<span class="col-type">{escape(c["type"])}</span></div>'
            for c in t["colonnes"]
        )
        blocs.append(
            f'<details class="tbl"><summary><span class="tbl-ico">▤</span>'
            f'<span class="tbl-name">{escape(t["nom"])}</span>'
            f'<span class="tbl-n">{len(t["colonnes"])}</span></summary>'
            f'<div class="cols">{lignes}</div></details>'
        )
    return '<div class="tbls">' + "".join(blocs) + "</div>"


CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [class*="css"], .stApp { font-family: 'Inter', sans-serif; }
code, pre { font-family: 'JetBrains Mono', monospace !important; }
::selection { background: rgba(124,92,252,.45); color: #fff; }
* { scrollbar-width: thin; scrollbar-color: rgba(255,255,255,.14) transparent; }

/* Fond aurore */
.stApp {
    background:
        radial-gradient(900px 520px at 12% -8%, rgba(124,92,252,.25), transparent 60%),
        radial-gradient(800px 480px at 92% 2%, rgba(79,209,197,.15), transparent 60%),
        radial-gradient(700px 500px at 50% 110%, rgba(236,72,153,.10), transparent 60%),
        #0A0D14;
    background-attachment: fixed;
}
.block-container { max-width: 960px; padding-top: 2rem; padding-bottom: 8rem; }
header[data-testid="stHeader"] { background: transparent; }
footer { visibility: hidden; }
[data-testid="stAppDeployButton"], .stDeployButton { display: none; }

/* Barre latérale en verre dépoli */
[data-testid="stSidebar"] {
    background: rgba(18,23,34,.72); backdrop-filter: blur(14px);
    border-right: 1px solid rgba(255,255,255,.06);
}
[data-testid="stSidebar"] pre, [data-testid="stSidebar"] code {
    white-space: pre-wrap !important; word-break: break-word !important; font-size: .78rem;
}
[data-testid="stSidebar"] h3 {
    font-size: .7rem !important; font-weight: 700; letter-spacing: .14em;
    text-transform: uppercase; color: #6E7690; padding-bottom: .2rem;
}
.side-brand { display: flex; align-items: center; gap: .65rem; margin: .2rem 0 1.1rem; }
.logo-sm {
    width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center;
    background: linear-gradient(135deg, #7C5CFC, #4FD1C5); box-shadow: 0 6px 18px rgba(124,92,252,.4);
}
.side-brand span { font-weight: 700; font-size: 1.05rem; color: #EEF0F6; letter-spacing: -.01em; }

/* Sélecteur de source du schéma (pleine largeur) */
[data-testid="stSidebar"] [data-testid="stButtonGroup"] { width: 100%; }
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button { flex: 1; }

/* Tuiles de statistiques du schéma */
.tiles { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: .45rem; margin: .8rem 0 .6rem; }
.tile {
    text-align: center; padding: .55rem .3rem; border-radius: 12px;
    background: linear-gradient(135deg, rgba(124,92,252,.18), rgba(79,209,197,.08));
    border: 1px solid rgba(124,92,252,.28);
}
.tile b { display: block; font-size: 1.2rem; font-weight: 800; color: #EEF0F6; line-height: 1.2; }
.tile span { font-size: .6rem; letter-spacing: .1em; text-transform: uppercase; color: #8B93A7; }

/* Explorateur de tables */
.tbls { display: flex; flex-direction: column; gap: .4rem; margin: .4rem 0 .6rem; }
.tbl {
    border-radius: 12px; background: rgba(255,255,255,.035);
    border: 1px solid rgba(255,255,255,.08); overflow: hidden; transition: border-color .15s ease;
}
.tbl:hover, .tbl[open] { border-color: rgba(124,92,252,.5); }
.tbl summary {
    list-style: none; cursor: pointer; display: flex; align-items: center; gap: .55rem; padding: .55rem .7rem;
}
.tbl summary::-webkit-details-marker { display: none; }
.tbl summary::after { content: "›"; color: #6E7690; font-size: 1rem; transition: transform .15s ease; }
.tbl[open] summary::after { transform: rotate(90deg); }
.tbl[open] summary { border-bottom: 1px solid rgba(255,255,255,.06); }
.tbl-ico {
    width: 24px; height: 24px; border-radius: 8px; display: grid; place-items: center;
    font-size: .8rem; color: #B9A8FF; background: rgba(124,92,252,.18);
}
.tbl-name { font-weight: 600; color: #E6E8EE; font-size: .85rem; flex: 1; word-break: break-all; }
.tbl-n { font-size: .66rem; color: #8B93A7; background: rgba(255,255,255,.06); padding: .1rem .5rem; border-radius: 999px; }
.cols { padding: .35rem .7rem .55rem; }
.col { display: flex; align-items: center; gap: .4rem; padding: .2rem 0; font-size: .76rem; }
.col-name { color: #D5D9E5; font-family: 'JetBrains Mono', monospace; word-break: break-all; }
.col-type { color: #6E7690; margin-left: auto; font-size: .66rem; white-space: nowrap; }
.tag { font-size: .58rem; font-weight: 700; padding: .05rem .35rem; border-radius: 6px; letter-spacing: .04em; }
.tag-pk { color: #FDE68A; background: rgba(245,158,11,.18); }
.tag-fk { color: #7FE5DA; background: rgba(20,184,166,.18); }

/* En-tête */
.pill {
    display: inline-block; font-size: .72rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase;
    padding: .25rem .7rem; border-radius: 999px; margin-bottom: .9rem;
    color: #B9A8FF; background: rgba(124,92,252,.14); border: 1px solid rgba(124,92,252,.35);
}
.brand { display: flex; align-items: center; gap: .95rem; margin-bottom: 1.1rem; }
.logo {
    width: 56px; height: 56px; border-radius: 18px; display: grid; place-items: center;
    background: linear-gradient(135deg, #7C5CFC, #4FD1C5); box-shadow: 0 8px 30px rgba(124,92,252,.45);
}
.brand-title {
    font-size: 2.6rem; font-weight: 800; letter-spacing: -.035em; line-height: 1.1;
    background: linear-gradient(90deg, #FFFFFF 0%, #B9A8FF 40%, #7FE5DA 70%, #FFFFFF 100%);
    background-size: 200% auto; -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    animation: shine 9s linear infinite;
}
@keyframes shine { to { background-position: 200% center; } }
@keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
.hello { font-size: 1.45rem; font-weight: 700; color: #EEF0F6; letter-spacing: -.01em; margin-bottom: .25rem; }
.chips { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: 1.7rem; }
.chips span {
    font-size: .78rem; color: #AEB5C7; padding: .3rem .75rem; border-radius: 999px;
    background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.08);
}

/* Zone d'accroche bien visible */
.hero-card {
    position: relative; overflow: hidden;
    padding: 1.4rem 1.6rem 1.4rem 1.9rem; margin: .3rem 0 1.1rem; border-radius: 20px;
    background: linear-gradient(135deg, rgba(124,92,252,.18), rgba(79,209,197,.08));
    border: 1px solid rgba(124,92,252,.38);
    box-shadow: 0 20px 55px -26px rgba(124,92,252,.65);
    animation: rise .5s ease both;
}
.hero-card::before {
    content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 5px;
    background: linear-gradient(180deg, #7C5CFC, #4FD1C5);
}
.hero-card .hello { font-size: 1.6rem; margin-bottom: .45rem; }
.hero-text { color: #DCE0EB; font-size: 1.12rem; line-height: 1.65; font-weight: 500; }

/* Cartes des 3 modes */
.modes { display: grid; grid-template-columns: repeat(3, 1fr); gap: .9rem; margin: .3rem 0 1.7rem; }
.mode {
    padding: 1.1rem 1.1rem 1.2rem; border-radius: 18px;
    background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08);
    backdrop-filter: blur(8px); animation: rise .5s ease both;
    transition: transform .2s ease, border-color .2s ease, box-shadow .2s ease;
}
.mode:hover { transform: translateY(-4px); border-color: var(--c); box-shadow: 0 14px 40px -14px var(--c); }
.mode .ico {
    width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center;
    font-size: 1.15rem; margin-bottom: .7rem; background: color-mix(in srgb, var(--c) 20%, transparent);
}
.mode b { display: block; color: #EEF0F6; font-size: .98rem; margin-bottom: .25rem; }
.mode span { color: #8B93A7; font-size: .85rem; line-height: 1.45; }
.section-label {
    color: #6E7690; font-size: .74rem; font-weight: 600; letter-spacing: .12em;
    text-transform: uppercase; margin: .2rem 0 .6rem;
}
@media (max-width: 760px) { .modes { grid-template-columns: 1fr; } }

/* Suggestions : même largeur, même hauteur, texte jamais coupé */
.st-key-suggestions [data-testid="stButton"], .st-key-suggestions .stButton { width: 100%; }
.st-key-suggestions [data-testid="stColumn"] { min-width: 0; }
.st-key-suggestions .stButton > button {
    width: 100%; height: 4.8rem; padding: .8rem 1rem;
    justify-content: flex-start; align-items: center; text-align: left;
    background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 14px;
}
.st-key-suggestions .stButton > button p {
    white-space: normal; overflow: visible; text-overflow: clip; text-align: left;
    font-size: .9rem; line-height: 1.4;
}
.st-key-suggestions .stButton > button:hover { background: rgba(124,92,252,.14); border-color: #7C5CFC; }

/* Messages */
[data-testid="stChatMessage"] {
    background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07);
    border-radius: 18px; padding: 1.05rem 1.25rem; margin-bottom: .9rem;
    backdrop-filter: blur(8px); animation: rise .35s ease both;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    flex-direction: row-reverse; width: fit-content; max-width: 85%; margin-left: auto;
    background: linear-gradient(135deg, rgba(124,92,252,.26), rgba(79,209,197,.12));
    border-color: rgba(124,92,252,.4);
}
.badge { display: inline-block; font-size: .72rem; font-weight: 700; padding: .2rem .65rem; border-radius: 999px; margin-right: .55rem; }
.badge-sql { color: #A5B4FC; background: rgba(99,102,241,.18); }
.badge-learn { color: #5EEAD4; background: rgba(20,184,166,.16); }
.badge-fiche { color: #D8B4FE; background: rgba(168,85,247,.18); }
.auto { color: #6E7690; font-size: .78rem; }

/* Code, expanders, alertes, listes */
[data-testid="stCode"] { border-radius: 14px; border: 1px solid rgba(124,92,252,.28); }
[data-testid="stExpander"] { border-radius: 14px; border: 1px solid rgba(255,255,255,.08); background: rgba(255,255,255,.02); }
[data-testid="stAlert"] { border-radius: 14px; }
[data-baseweb="select"] > div { border-radius: 12px; }

/* Zone de saisie */
[data-testid="stBottom"] > div { background: transparent; }
[data-testid="stChatInput"] {
    border-radius: 18px; background: rgba(22,27,38,.85); border: 1px solid rgba(255,255,255,.1);
    backdrop-filter: blur(12px);
}
[data-testid="stChatInput"]:focus-within {
    border-color: #7C5CFC; box-shadow: 0 0 0 3px rgba(124,92,252,.25), 0 10px 40px -10px rgba(124,92,252,.5);
}

/* Boutons */
.stButton > button, .stDownloadButton > button {
    border-radius: 12px; border: 1px solid rgba(255,255,255,.1);
    background: rgba(255,255,255,.04); transition: all .15s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    border-color: #7C5CFC; color: #FFFFFF; transform: translateY(-1px);
}
[data-testid="stSidebar"] .stButton > button,
[data-testid="stSidebar"] .stDownloadButton > button,
[data-testid="stSidebar"] [data-testid="stPopover"] > button,
[data-testid="stPopover"] .stDownloadButton > button { width: 100%; }
"""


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


# ---------- Test Spider : données, exécution et comparaison ----------
@st.cache_data
def charger_echantillon_spider():
    return json.loads(SPIDER_ECHANTILLON.read_text(encoding="utf-8"))


@st.cache_data
def schema_spider(db_id: str) -> str:
    return schema_depuis_sqlite(SPIDER_BASES / db_id / f"{db_id}.sqlite")


def executer_spider(db_id: str, sql: str):
    """Exécute une lecture sur la base Spider (ouverte en lecture seule). Renvoie (colonnes, lignes, erreur)."""
    if not re.match(r"\s*(SELECT|WITH)\b", sql or "", re.IGNORECASE):
        return [], [], "Requête vide ou qui n'est pas une lecture : non exécutée."
    chemin = SPIDER_BASES / db_id / f"{db_id}.sqlite"
    conn = sqlite3.connect(f"{chemin.resolve().as_uri()}?mode=ro", uri=True)
    conn.text_factory = lambda b: b.decode("utf-8", errors="ignore")
    try:
        cur = conn.execute(sql)
        colonnes = [d[0] for d in (cur.description or [])]
        return colonnes, cur.fetchmany(LIMITE_LIGNES), None
    except sqlite3.Error as e:
        return [], [], str(e)
    finally:
        conn.close()


def memes_resultats(gold_sql: str, lignes_gold: list, lignes_pred: list) -> bool:
    """Résultats identiques ; l'ordre ne compte que si la requête de référence a un ORDER BY."""
    if re.search(r"\border\s+by\b", gold_sql, re.IGNORECASE):
        return lignes_gold == lignes_pred
    return sorted(map(repr, lignes_gold)) == sorted(map(repr, lignes_pred))


def comparer_spider(q: dict, rep: dict) -> dict:
    """Compare le résultat de la requête de l'assistant à celui de la requête de référence."""
    c = {"id": q["id"], "db_id": q["db_id"], "difficulte": q["difficulte"], "gold": q["query"],
         "mode": rep.get("mode", "sql"), "clarif": bool(rep.get("needs_clarification")),
         "sql": " ".join((rep.get("sql") or "").split()), "correct": False}
    if c["mode"] == "sql" and not c["clarif"]:
        c["cols_g"], c["rows_g"], c["err_g"] = executer_spider(q["db_id"], q["query"])
        c["cols_p"], c["rows_p"], c["err_p"] = executer_spider(q["db_id"], c["sql"])
        c["correct"] = (bool(c["sql"]) and c["err_g"] is None and c["err_p"] is None
                        and memes_resultats(q["query"], c["rows_g"], c["rows_p"]))
    return c


def _tableau(colonnes: list, lignes: list):
    """Données prêtes pour st.dataframe : colonnes uniques, valeurs en texte (évite les erreurs de types mélangés)."""
    vus, noms = {}, []
    for nom in colonnes or []:
        vus[nom] = vus.get(nom, 0) + 1
        noms.append(nom if vus[nom] == 1 else f"{nom}_{vus[nom]}")
    return [dict(zip(noms, ["" if v is None else str(v) for v in ligne])) for ligne in lignes[:50]]


def executer_libre(db_id: str, rep: dict) -> dict:
    """Question libre sur une base Spider : pas de référence, on exécute seulement la requête de l'assistant."""
    c = {"libre": True, "db_id": db_id, "mode": rep.get("mode", "sql"),
         "clarif": bool(rep.get("needs_clarification")), "sql": " ".join((rep.get("sql") or "").split())}
    if c["mode"] == "sql" and not c["clarif"] and c["sql"]:
        c["cols"], c["rows"], c["err"] = executer_spider(db_id, c["sql"])
    return c


def afficher_comparaison(c: dict):
    if c.get("libre"):
        st.markdown(f"**🕷️ Exécution sur la base Spider** · `{c['db_id']}`")
        if c["mode"] != "sql" or c["clarif"] or not c["sql"]:
            st.caption("Pas de requête à exécuter pour cette réponse.")
        elif c["err"]:
            st.warning(c["err"])
        else:
            st.caption(f"{len(c['rows'])} ligne(s)")
            st.dataframe(_tableau(c["cols"], c["rows"]), use_container_width=True)
        return
    st.markdown(f"**🕷️ Comparaison Spider** · {c['id']} · base `{c['db_id']}` · difficulté {c['difficulte']}")
    if c["clarif"]:
        st.info("L'assistant a demandé une précision au lieu de répondre : compté comme faux.")
    elif c["mode"] != "sql":
        st.warning("La question a été détectée comme une explication ou une fiche, pas comme une requête : compté comme faux.")
    elif c["correct"]:
        st.success("Résultat identique à la requête de référence.", icon="✅")
    else:
        st.error("Résultat différent de la requête de référence.", icon="❌")
    if c["clarif"] or c["mode"] != "sql":
        return
    gauche, droite = st.columns(2)
    with gauche:
        st.markdown("**Assistant**")
        if c["err_p"]:
            st.warning(c["err_p"])
        else:
            st.caption(f"{len(c['rows_p'])} ligne(s)")
            st.dataframe(_tableau(c["cols_p"], c["rows_p"]), use_container_width=True)
    with droite:
        st.markdown("**Référence (Spider)**")
        st.code(c["gold"], language="sql")
        if c["err_g"]:
            st.warning(c["err_g"])
        else:
            st.caption(f"{len(c['rows_g'])} ligne(s)")
            st.dataframe(_tableau(c["cols_g"], c["rows_g"]), use_container_width=True)


def pied(r, T, essais=None):
    """Ligne de métadonnées sous chaque réponse : durée, langue, nombre d'essais."""
    morceaux = [f"⏱️ {r.get('latency_s', 0):.1f} s", f"🌐 {r.get('langue', '')}"]
    if essais is not None:
        morceaux.append(f"🔁 {essais} {T['essais']}")
    st.caption("  ·  ".join(morceaux))


def afficher_sql(r, T):
    if r.get("needs_clarification"):
        st.info(f"**{T['clarif']}** : {r.get('clarification_question', '')}")
        return
    if r.get("sql"):
        st.code(r["sql"], language="sql")
    if r.get("valid"):
        st.success(T["valide"], icon="✅")
    else:
        st.error(T["invalide"], icon="⚠️")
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
    pied(r, T, essais=r.get("attempts", 0))
    if r.get("exemples"):
        with st.expander(f"📎 {T['exemples_titre']}"):
            for e in r["exemples"]:
                st.markdown(f"**{e['question']}** (score {e['score']:.2f})")
                st.code(e["sql"], language="sql")


def afficher_cours(r, T):
    st.markdown(r.get("texte", ""))
    if r.get("sources"):
        with st.expander(f"📚 {T['sources']}"):
            for i, s in enumerate(r["sources"], 1):
                st.markdown(f"**[{i}] {s['titre']}** (score {s['score']:.2f})")
    if not r.get("hors_sujet"):
        pied(r, T)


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
        st.info(f"**{T['a_retenir']}** : {r['a_retenir']}", icon="💡")
    if r.get("sources"):
        with st.expander(f"📚 {T['sources']}"):
            for i, s in enumerate(r["sources"], 1):
                st.markdown(f"**[{i}] {s['titre']}** (score {s['score']:.2f})")
    pied(r, T)


def bloc_avis(i: int):
    """Sous chaque réponse : un avis 👍 / 👎 avec un commentaire facultatif, enregistré par l'API."""
    donnes = st.session_state.setdefault("avis_donnes", {})
    if i in donnes:
        st.caption("🙏 Merci pour votre retour.")
        return
    with st.popover("💬 Donner un avis"):
        choix = st.radio("Cette réponse était…", ["👍 utile", "👎 à améliorer"], index=None, key=f"avis_choix_{i}")
        commentaire = st.text_area("Commentaire (facultatif)", key=f"avis_texte_{i}", max_chars=500)
        if st.button("Envoyer", key=f"avis_envoi_{i}", disabled=choix is None):
            try:
                appel("POST", "/feedback", timeout=10, json={
                    "session_id": SID, "index": i, "commentaire": commentaire,
                    "avis": "pouce_haut" if choix.startswith("👍") else "pouce_bas"})
                donnes[i] = choix
                st.rerun()
            except ErreurAPI as e:
                st.error(str(e))


RENDU = {"sql": afficher_sql, "learn": afficher_cours, "fiche": afficher_fiche}

st.set_page_config(page_title=NOM, page_icon="🗄️", layout="centered",
                   initial_sidebar_state="expanded")
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

# ---------- Connexion / création de compte ----------
AUTH_CSS = """
.stApp {
    background:
        radial-gradient(700px 500px at 15% 10%, rgba(181,140,255,.45), transparent 60%),
        radial-gradient(700px 500px at 90% 90%, rgba(79,209,197,.28), transparent 60%),
        linear-gradient(160deg, #1B1147 0%, #3D2A9B 45%, #7C5CFC 100%);
    background-attachment: fixed;
}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none; }
.block-container { max-width: 900px; padding-top: 2.5rem; }

/* En-tête : ligne - avatar - ligne */
.auth-head { display: flex; align-items: center; gap: 0; margin: 0 0 2.2rem; }
.auth-head .ligne { flex: 1; height: 2px; background: #fff; }
.auth-head .avatar {
    width: 78px; height: 78px; border-radius: 50%; display: grid; place-items: center;
    border: 2px solid #fff; background: rgba(255,255,255,.06);
}

/* Les deux cartes : même hauteur exacte */
.st-key-carte_login, .st-key-carte_inscr {
    height: 400px; box-sizing: border-box; overflow: hidden;
    background: rgba(255,255,255,.20); border: 1px solid rgba(255,255,255,.35);
    border-radius: 6px; padding: 1.6rem 1.5rem 1.2rem; backdrop-filter: blur(14px);
    box-shadow: 0 25px 60px -25px rgba(15,8,60,.8);
}
.carte-titre { display: flex; align-items: center; gap: .7rem; margin-bottom: 1.3rem; }
.carte-titre svg { flex: none; }
.carte-titre small { display: block; color: rgba(255,255,255,.9); font-size: .74rem; line-height: 1.2; }
.carte-titre b { display: block; color: #fff; font-size: 1.05rem; letter-spacing: .02em; line-height: 1.3; }

/* Rond « OR » centré verticalement entre les deux cartes */
.ou { width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center;
      margin: 177px auto 0; color: #fff; font-weight: 800; font-size: .78rem;
      border: 2px solid #fff; background: rgba(61,42,155,.9); }

/* Champs */
.st-key-carte_login [data-baseweb="input"], .st-key-carte_inscr [data-baseweb="input"] {
    background-color: rgba(40,24,115,.85); border: none; border-radius: 8px;
}
.st-key-carte_login input, .st-key-carte_inscr input {
    background-color: transparent; color: #fff; padding-left: 42px !important;
    background-repeat: no-repeat; background-position: 13px center; background-size: 18px;
}
.st-key-carte_login input::placeholder, .st-key-carte_inscr input::placeholder { color: rgba(255,255,255,.85); }
.st-key-carte_login input[placeholder="Username"], .st-key-carte_inscr input[placeholder="Username"] {
    background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='white'><circle cx='12' cy='8' r='4'/><path d='M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z'/></svg>");
}
.st-key-carte_login input[placeholder="Password"], .st-key-carte_inscr input[placeholder="Password"],
.st-key-carte_inscr input[placeholder="Confirm Password"] {
    background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><rect x='5' y='11' width='14' height='10' rx='2' fill='white'/><path d='M8 11V8a4 4 0 0 1 8 0v3' fill='none' stroke='white' stroke-width='2'/></svg>");
}
.st-key-carte_login button[kind="icon"], .st-key-carte_inscr button[kind="icon"] { color: #fff; }
.st-key-carte_login [data-testid="stForm"], .st-key-carte_inscr [data-testid="stForm"] { border: none; padding: 0; }
.st-key-carte_login [data-testid="stCheckbox"] p { color: #fff; font-size: .78rem; }

/* Bouton */
.st-key-carte_login [data-testid="stFormSubmitButton"] button,
.st-key-carte_inscr [data-testid="stFormSubmitButton"] button {
    width: 100%; border: none; color: #fff; font-weight: 800; letter-spacing: .04em;
    border-radius: 8px; padding: .65rem 0;
    background: linear-gradient(90deg, #7C5CFC, #B58CFF); box-shadow: 0 10px 28px -10px rgba(124,92,252,.9);
}
.st-key-carte_login [data-testid="stFormSubmitButton"] button:hover,
.st-key-carte_inscr [data-testid="stFormSubmitButton"] button:hover { filter: brightness(1.12); color: #fff; }
.oubli { text-align: right; color: #fff; font-size: .7rem; margin-top: .6rem; }
@media (max-width: 760px) { .ou { margin: .5rem auto; } .st-key-carte_login, .st-key-carte_inscr { height: auto; } }
"""

if "pseudo" not in st.session_state:
    st.markdown(f"<style>{AUTH_CSS}</style>", unsafe_allow_html=True)
    icone_user = ('<svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.5" '
                  'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/>'
                  '<path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/></svg>')
    fleche = ('<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" '
              'stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg>')
    plus = ('<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" '
            'stroke-linecap="round"><path d="M12 4v16M4 12h16"/></svg>')
    st.markdown(f'<div class="auth-head"><div class="ligne"></div><div class="avatar">{icone_user}</div>'
                f'<div class="ligne"></div></div>', unsafe_allow_html=True)

    col_a, col_ou, col_b = st.columns([10, 2, 10])

    with col_a:
        with st.container(key="carte_login"):
            st.markdown(f'<div class="carte-titre">{fleche}<div><small>Already have an account?</small>'
                        f'<b>LOG IN HERE</b></div></div>', unsafe_allow_html=True)
            with st.form("form_login", border=False):
                p1 = st.text_input("Username", placeholder="Username", label_visibility="collapsed", key="l_user")
                m1 = st.text_input("Password", placeholder="Password", type="password",
                                   label_visibility="collapsed", key="l_pass")
                st.checkbox("Keep me logged in", value=True, key="l_keep")
                ok1 = st.form_submit_button("LOG IN")
            st.markdown('<div class="oubli">Forgot your password?</div>', unsafe_allow_html=True)
            if ok1:
                try:
                    r = appel("POST", "/auth/login", timeout=15,
                              json={"pseudo": p1, "mot_de_passe": m1}).json()
                    st.session_state.pseudo, st.session_state.token = r["pseudo"], r["token"]
                    st.rerun()
                except ErreurAPI as e:
                    st.error(str(e))

    with col_ou:
        st.markdown('<div class="ou">OR</div>', unsafe_allow_html=True)

    with col_b:
        with st.container(key="carte_inscr"):
            st.markdown(f'<div class="carte-titre">{plus}<div><small>Don\'t have an account?</small>'
                        f'<b>REGISTER NOW</b></div></div>', unsafe_allow_html=True)
            with st.form("form_inscr", border=False):
                p2 = st.text_input("Username", placeholder="Username", label_visibility="collapsed", key="r_user")
                m2 = st.text_input("Password", placeholder="Password", type="password",
                                   label_visibility="collapsed", key="r_pass")
                m3 = st.text_input("Confirm Password", placeholder="Confirm Password", type="password",
                                   label_visibility="collapsed", key="r_pass2")
                ok2 = st.form_submit_button("REGISTER")
            if ok2:
                if m2 != m3:
                    st.error("Passwords do not match.")
                else:
                    try:
                        r = appel("POST", "/auth/register", timeout=15,
                                  json={"pseudo": p2, "mot_de_passe": m2}).json()
                        st.session_state.pseudo, st.session_state.token = r["pseudo"], r["token"]
                        st.rerun()
                    except ErreurAPI as e:
                        st.error(str(e))
    st.stop()

PSEUDO = st.session_state.pseudo
TOKEN = st.session_state.token
if "session_id" not in st.session_state:
    st.session_state.session_id = f"{PSEUDO}__{uuid.uuid4().hex}"
SID = st.session_state.session_id

try:
    sante = appel("GET", "/health", timeout=10).json()
except ErreurAPI as e:
    st.error(str(e))
    st.stop()


def changer_conversation(nouveau_sid: str):
    st.session_state.session_id = nouveau_sid
    st.session_state.pop("derniere_langue", None)
    st.session_state["spider_cmp"] = {}
    st.session_state["avis_donnes"] = {}
    st.session_state.pop("spider_nouveau", None)
    st.rerun()


# ---------- Menu de gauche ----------
spider_q = None        # question Spider choisie dans le menu (mode test)
declencher = False     # vrai si on a cliqué sur « Poser cette question »
zone_score = None      # emplacement du compteur « corrects / testés »
with st.sidebar:
    # 1. Logo, puis la personne connectée
    st.markdown(f'<div class="side-brand"><div class="logo-sm">{ICONE_BD.format(t=18)}</div>'
                f'<span>{NOM}</span></div>', unsafe_allow_html=True)
    st.caption(f"👤 {PSEUDO}")

    # 2. Nouvelle conversation, recherche, puis les anciennes conversations
    if st.button("➕ Nouvelle conversation", use_container_width=True):
        changer_conversation(f"{PSEUDO}__{uuid.uuid4().hex}")
    try:
        convs = appel("GET", f"/conversations/{PSEUDO}", timeout=10,
                      headers={"X-Token": TOKEN}).json()
    except ErreurAPI:
        convs = []
    recherche = st.text_input("Rechercher", placeholder="🔍 Rechercher une conversation",
                              label_visibility="collapsed")
    with st.container(height=260, border=False):
        for c in convs:
            if recherche and recherche.lower() not in c["titre"].lower():
                continue
            actif = c["session_id"] == SID
            col_t, col_x = st.columns([5, 1])
            if col_t.button(("▶ " if actif else "💬 ") + c["titre"], key=f"conv_{c['session_id']}",
                            use_container_width=True, disabled=actif):
                changer_conversation(c["session_id"])
            if col_x.button("✕", key=f"del_{c['session_id']}", help="Supprimer cette conversation"):
                try:
                    appel("DELETE", f"/history/{c['session_id']}", timeout=10)
                except ErreurAPI as e:
                    st.error(str(e))
                if actif:
                    changer_conversation(f"{PSEUDO}__{uuid.uuid4().hex}")
                st.rerun()

    st.divider()

    # 3. Paramètres
    st.markdown(f"### {T['parametres']}")
    dialectes = sante["dialectes"]
    dialecte = st.selectbox(T["dialecte"], list(dialectes), format_func=lambda d: dialectes[d])
    if dialecte != "sqlite":
        st.caption(T["limite_dialecte"])
    avec_exemples_possible = bool(sante.get("exemples_disponibles"))
    avec_exemples = st.toggle(T["exemples_cb"], value=avec_exemples_possible, disabled=not avec_exemples_possible)
    if not avec_exemples_possible:
        st.caption(T["exemples_vide"])

    st.divider()

    # 4. Schéma : zone de collage seule ; Boutique sert de schéma par défaut (caché).
    #    Avec ?dev=1 dans l'adresse, les onglets Boutique / Mon schéma / Spider réapparaissent.
    st.markdown(f"### {T['schema']}")
    if DEV:
        sources = ["ex", "perso"] + (["spider"] if SPIDER_OK else [])
        if hasattr(st, "segmented_control"):
            source = st.segmented_control(T["schema"], sources, default="ex",
                                          format_func=lambda s: T[s + "_court"],
                                          label_visibility="collapsed") or "ex"
        else:
            source = st.radio(T["schema"], sources, format_func=lambda s: T[s + "_court"],
                              horizontal=True, label_visibility="collapsed")
    else:
        source = "perso"
        schema_colle = True
    if source == "ex":
        ddl = appel("GET", "/schema/exemple", timeout=10).json()["ddl"]
    elif source == "spider":
        echantillon = charger_echantillon_spider()
        type_q = st.radio("Type de question", ["echantillon", "libre"], horizontal=True,
                          format_func=lambda v: "Question de l'échantillon" if v == "echantillon" else "Ma propre question")
        if type_q == "echantillon":
            niveau = st.selectbox("Difficulté", ["tous", "easy", "medium", "hard", "extra"])
            questions = [x for x in echantillon if niveau == "tous" or x["difficulte"] == niveau]
            db_id = st.selectbox("Base Spider", sorted({x["db_id"] for x in questions}))
            questions = [x for x in questions if x["db_id"] == db_id]
            spider_q = st.selectbox("Question", questions,
                                    format_func=lambda x: f"{x['id']} · {x['difficulte']} · {x['question'][:50]}")
            declencher = st.button("▶ Poser cette question", type="primary")
        else:
            toutes = sorted(p.name for p in SPIDER_BASES.iterdir() if (p / f"{p.name}.sqlite").exists())
            db_id = st.selectbox("Base Spider", toutes)
            st.caption("Écris ta question dans la zone de saisie en bas de la page.")
        ddl = schema_spider(db_id)
        zone_score = st.empty()
        if st.button("Remettre le compteur à zéro"):
            st.session_state["spider_res"] = {}
    else:
        ddl = st.text_area(T["coller"], height=220)
        schema_colle = bool(ddl.strip())
        if not schema_colle:
            # Aucun schéma collé : le schéma Boutique est utilisé en arrière-plan (invisible)
            ddl = appel("GET", "/schema/exemple", timeout=10).json()["ddl"]
    if not sante.get("cle_api_presente"):
        st.warning(T["cle_absente"])

    # Zone remplie plus bas (tuiles, tables, effacer, exporter) : placée AVANT la déconnexion
    zone_schema = st.container()

    # 5. Déconnexion : toujours en bas du menu
    st.divider()
    if st.button("🚪 Se déconnecter", use_container_width=True):
        for k in ("pseudo", "token", "session_id", "derniere_langue", "spider_cmp", "avis_donnes"):
            st.session_state.pop(k, None)
        st.rerun()

# ---------- En-tête et suggestions (remplies plus bas, une fois l'historique connu) ----------
st.markdown(
    '<div class="pill">✨ Votre copilote SQL</div>'
    f'<div class="brand"><div class="logo">{ICONE_BD.format(t=28)}</div>'
    f'<div class="brand-title">{T["titre"]}</div></div>'
    '<div class="hero-card">'
    f'<div class="hello">{salutation()} 👋</div>'
    f'<div class="hero-text">{T["sous_titre"]}</div>'
    '</div>'
    '<div class="chips"><span>✅ Requêtes vérifiées</span><span>📚 Basé sur le cours</span>'
    '<span>🌐 Français &amp; English</span></div>',
    unsafe_allow_html=True,
)
zone_suggestions = st.container(key="suggestions")

if not ddl.strip():
    st.info(T["vide"])
    st.stop()
try:
    info_schema = appel("POST", "/schema/parse", timeout=10, json={"ddl": ddl}).json()
except ErreurAPI as e:
    st.error(str(e))
    st.stop()

with zone_schema:
    if schema_colle or DEV:
        tables = analyser_ddl(ddl)
        n_colonnes = sum(len(t["colonnes"]) for t in tables)
        n_relations = sum(1 for t in tables for c in t["colonnes"] if c["fk"])
        st.markdown(html_tuiles(info_schema["n_tables"], n_colonnes, n_relations), unsafe_allow_html=True)
        if tables:
            st.markdown(html_schema(tables), unsafe_allow_html=True)
        if source in ("ex", "spider") or not tables:
            with st.expander(T["voir_schema"]):
                st.code(ddl, language="sql")
        for w in info_schema["warnings"]:
            st.warning(w)
    st.divider()
    if st.button(f"🗑️ {T['effacer']}"):
        try:
            appel("DELETE", f"/history/{SID}", timeout=10)
            st.session_state.pop("derniere_langue", None)
            st.session_state["spider_cmp"] = {}
            st.session_state["avis_donnes"] = {}
            st.session_state.pop("spider_nouveau", None)
        except ErreurAPI as e:
            st.error(str(e))

# ---------- Nouvelle question : le backend détecte l'intention et la langue ----------
question = st.chat_input(PLACEHOLDER, max_chars=2000) or st.session_state.pop("pending", None)
spider_actif = False
if declencher and spider_q is not None:   # le bouton Spider prime sur le reste
    question = spider_q["question"]
    spider_actif = True
nouvelle_erreur = None
if question:
    # Une entrée très courte (moins de 3 mots) est trop ambiguë pour détecter la langue :
    # on garde alors celle de la dernière réponse.
    langue = st.session_state.get("derniere_langue") if len(question.split()) < 3 else None
    if spider_actif:
        langue = "en"   # les questions de l'échantillon Spider sont en anglais
    charge = {"question": question, "ddl": ddl, "dialecte": "sqlite" if source == "spider" else dialecte,
              "langue": langue, "avec_exemples": bool(avec_exemples), "session_id": SID,
              "avec_contexte": not spider_actif}
    try:
        with st.spinner(T["attente"]):
            reponse = appel("POST", "/ask", json=charge).json()
        if spider_actif:
            cmp = comparer_spider(spider_q, reponse)
            st.session_state["spider_nouveau"] = cmp
            st.session_state.setdefault("spider_res", {})[cmp["id"]] = cmp["correct"]
        elif source == "spider":
            st.session_state["spider_nouveau"] = executer_libre(db_id, reponse)
    except ErreurAPI as e:
        nouvelle_erreur = str(e)

if zone_score is not None:
    res = st.session_state.get("spider_res", {})
    if res:
        zone_score.metric("Corrects / testés", f"{sum(res.values())} / {len(res)}")

# ---------- Conversation (lue depuis le backend) ----------
try:
    historique = appel("GET", f"/history/{SID}", timeout=10).json()
except ErreurAPI as e:
    st.error(str(e))
    historique = []

# La comparaison Spider est rattachée à la dernière réponse de la conversation
comparaisons = st.session_state.setdefault("spider_cmp", {})
if "spider_nouveau" in st.session_state and historique:
    comparaisons[len(historique) - 1] = st.session_state.pop("spider_nouveau")

# Écran d'accueil : cartes des modes + suggestions tant que la conversation est vide
if not historique and not nouvelle_erreur:
    with zone_suggestions:
        st.markdown(
            '<div class="modes">'
            '<div class="mode" style="--c:#818CF8"><div class="ico">⚡</div><b>Requête SQL</b>'
            '<span>Générée puis vérifiée sur les tables et colonnes de votre schéma.</span></div>'
            '<div class="mode" style="--c:#2DD4BF"><div class="ico">📖</div><b>Explication</b>'
            '<span>Les notions du cours expliquées simplement, avec leurs sources.</span></div>'
            '<div class="mode" style="--c:#C084FC"><div class="ico">📝</div><b>Fiche de révision</b>'
            '<span>Résumé, points clés, exemple et erreurs courantes.</span></div>'
            '</div>'
            '<div class="section-label">Essayez par exemple</div>',
            unsafe_allow_html=True,
        )
        colonnes = st.columns(len(T["suggestions"]))
        for i, (col, (icone, texte)) in enumerate(zip(colonnes, T["suggestions"])):
            if col.button(f"{icone}  {texte}", key=f"sug_{i}"):
                st.session_state["pending"] = texte
                st.rerun()

for i, h in enumerate(historique):
    with st.chat_message("user", avatar="🧑‍🎓"):
        st.write(h["question"])
    with st.chat_message("assistant", avatar="🤖"):
        # chaque réponse s'affiche dans la langue détectée pour SA question
        TH = TEXTES.get(h["reponse"].get("langue"), T)
        if h["reponse"].get("auto"):
            mode = h["mode"]
            if h["reponse"].get("hors_sujet"):
                etiquette = "Off-topic" if h["reponse"].get("langue") == "en" else "Hors sujet"
            else:
                etiquette = TH["mode_" + mode]
            st.markdown(
                f'<span class="badge badge-{mode}">{etiquette}</span>'
                f'<span class="auto">{TH["detecte"]}</span>',
                unsafe_allow_html=True,
            )
        RENDU[h["mode"]](h["reponse"], TH)
        if i in comparaisons:
            st.divider()
            afficher_comparaison(comparaisons[i])
        if h["reponse"].get("contexte_utilise"):
            st.caption(f"🧠 Contexte disponible : {h['reponse']['contexte_utilise']} échange(s) précédent(s), "
                       "utilisé si la question en est la suite")
        bloc_avis(i)

if historique:
    st.session_state.derniere_langue = historique[-1]["reponse"].get("langue")

if nouvelle_erreur:
    with st.chat_message("user", avatar="🧑‍🎓"):
        st.write(question)
    with st.chat_message("assistant", avatar="🤖"):
        st.error(T["erreur_service"].format(e=nouvelle_erreur))

# ---------- Export (Markdown et PDF) ----------
if historique:
    with zone_schema:
        with st.popover(f"📥 {T['export_titre']}"):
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