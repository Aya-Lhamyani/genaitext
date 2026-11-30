"""Test du démarrage du backend dans le même processus (sans modèle ni réseau)."""
import requests

import api.main as main
import api_embarquee


def test_api_embarquee_demarre_et_repond(monkeypatch):
    monkeypatch.setenv("PRECHAUFFAGE", "0")                      # pas de chargement du transformer dans ce test
    monkeypatch.setattr(api_embarquee, "PORT", 8765)
    monkeypatch.setattr(api_embarquee, "_serveur", None)
    monkeypatch.setattr(main, "exemples_disponibles", lambda: False)
    assert api_embarquee.demarrer(attente_max_s=30) is True
    r = requests.get("http://127.0.0.1:8765/health", timeout=5)
    assert r.json()["status"] == "ok"
    api_embarquee._serveur.should_exit = True                    # arrête le serveur de test