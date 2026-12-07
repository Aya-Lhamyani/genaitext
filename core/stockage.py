"""Sauvegarde des conversations dans SQLite (une ligne par échange)."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(os.environ.get("HISTORIQUE_DB",
                         Path(__file__).resolve().parent.parent / "data" / "conversations.db"))


def _conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS messages ("
              "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, entree TEXT NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_session ON messages(session_id)")
    return c


def sauver(session_id: str, entree: dict) -> None:
    with closing(_conn()) as c, c:
        c.execute("INSERT INTO messages (session_id, entree) VALUES (?, ?)",
                  (session_id, json.dumps(entree, ensure_ascii=False, default=str)))


def charger(session_id: str) -> list:
    with closing(_conn()) as c:
        rows = c.execute("SELECT entree FROM messages WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def supprimer(session_id: str) -> None:
    with closing(_conn()) as c, c:
        c.execute("DELETE FROM messages WHERE session_id=?", (session_id,))


def lister(pseudo: str) -> list:
    pref = f"{pseudo}__"
    with closing(_conn()) as c:
        rows = c.execute(
            "SELECT session_id, MIN(id), MAX(id) FROM messages WHERE substr(session_id,1,?)=? "
            "GROUP BY session_id ORDER BY MAX(id) DESC LIMIT 50", (len(pref), pref)).fetchall()
        sortie = []
        for sid, premier, _ in rows:
            e = json.loads(c.execute("SELECT entree FROM messages WHERE id=?", (premier,)).fetchone()[0])
            sortie.append({"session_id": sid, "titre": (e.get("question") or "Conversation")[:60]})
    return sortie