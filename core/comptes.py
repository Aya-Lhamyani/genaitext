"""Comptes utilisateurs : mots de passe hachés (PBKDF2) dans SQLite, jetons de connexion en mémoire."""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(os.environ.get("HISTORIQUE_DB",
                         Path(__file__).resolve().parent.parent / "data" / "conversations.db"))
MOTIF_PSEUDO = re.compile(r"[a-z0-9-]{2,20}")
ITERATIONS = 200_000
_TOKENS: dict = {}


def _conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS comptes ("
              "pseudo TEXT PRIMARY KEY, sel BLOB NOT NULL, empreinte BLOB NOT NULL)")
    return c


def _hacher(mdp: str, sel: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), sel, ITERATIONS)


def creer(pseudo: str, mdp: str) -> str:
    """Crée le compte et renvoie le pseudo normalisé. Lève ValueError avec un message lisible."""
    pseudo = (pseudo or "").strip().lower()
    if not MOTIF_PSEUDO.fullmatch(pseudo):
        raise ValueError("Pseudo invalide : 2 à 20 caractères (lettres, chiffres, tiret).")
    if len(mdp or "") < 8:
        raise ValueError("Le mot de passe doit contenir au moins 8 caractères.")
    sel = os.urandom(16)
    try:
        with closing(_conn()) as c, c:
            c.execute("INSERT INTO comptes (pseudo, sel, empreinte) VALUES (?, ?, ?)",
                      (pseudo, sel, _hacher(mdp, sel)))
    except sqlite3.IntegrityError:
        raise ValueError("Ce pseudo est déjà utilisé.")
    return pseudo


def verifier(pseudo: str, mdp: str) -> bool:
    pseudo = (pseudo or "").strip().lower()
    with closing(_conn()) as c:
        ligne = c.execute("SELECT sel, empreinte FROM comptes WHERE pseudo=?", (pseudo,)).fetchone()
    if not ligne:
        _hacher(mdp or "", b"0" * 16)   # même durée de calcul, pour ne pas révéler si le pseudo existe
        return False
    return hmac.compare_digest(_hacher(mdp or "", ligne[0]), ligne[1])


def ouvrir_session(pseudo: str) -> str:
    token = secrets.token_urlsafe(32)
    _TOKENS[token] = pseudo
    return token


def pseudo_du_token(token) -> str:
    return _TOKENS.get(token or "", "")


def fermer_session(token) -> None:
    _TOKENS.pop(token or "", None)