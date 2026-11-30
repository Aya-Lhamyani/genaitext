"""Démarre le backend FastAPI dans le même processus que l'interface (utilisé sur Streamlit Community Cloud)."""
import os
import threading
import time

import requests
import uvicorn

HOTE = "127.0.0.1"
PORT = int(os.environ.get("API_PORT", "8000"))

_verrou = threading.Lock()
_serveur = None  # un module Python reste en mémoire entre deux interactions Streamlit : l'API n'est lancée qu'une fois

_session = requests.Session()
_session.trust_env = False  # on parle à 127.0.0.1 : on ignore les proxys éventuels


def _repond() -> bool:
    try:
        return _session.get(f"http://{HOTE}:{PORT}/health", timeout=2).status_code == 200
    except requests.exceptions.RequestException:
        return False


def demarrer(attente_max_s: int = 240) -> bool:
    """Lance l'API si elle ne tourne pas déjà, puis attend qu'elle réponde. Renvoie True si elle est prête."""
    global _serveur
    with _verrou:
        if _serveur is None and not _repond():
            from api.main import app  # import tardif : charge les composants du projet
            config = uvicorn.Config(app, host=HOTE, port=PORT, log_level="warning")
            _serveur = uvicorn.Server(config)
            threading.Thread(target=_serveur.run, name="api-fastapi", daemon=True).start()
    debut = time.time()
    while time.time() - debut < attente_max_s:
        if _repond():
            return True
        time.sleep(1)
    return False