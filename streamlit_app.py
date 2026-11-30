"""Point d'entrée pour Streamlit Community Cloud.

Le cloud ne lance qu'une application Streamlit : on démarre donc le backend FastAPI dans le même conteneur.
L'interface (app.py) continue de lui parler par HTTP sur 127.0.0.1:8000, comme en local.
"""
import os
import runpy
from pathlib import Path

import streamlit as st

# 1) Secrets Streamlit -> variables d'environnement (le backend les lit avec os.environ)
try:
    for cle in ("GEMINI_API_KEY", "LLM_MODEL", "LLM_MODEL_SECOURS"):
        if cle in st.secrets and not os.environ.get(cle):
            os.environ[cle] = str(st.secrets[cle])
except Exception:
    pass  # pas de fichier de secrets (exécution locale) : on garde les variables d'environnement

# 2) Backend FastAPI en tâche de fond (une seule fois par processus)
from api_embarquee import demarrer  # noqa: E402

demarrer()

# 3) Interface
runpy.run_path(str(Path(__file__).parent / "app.py"), run_name="__main__")