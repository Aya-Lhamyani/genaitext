from pathlib import Path
from core.apprentissage import Enseignant
from core.llm import LLMClient, LLMResponse
from core.rag import BaseConnaissances, charger_cours

import re
import zlib
import numpy as np

COURS = Path(__file__).parent.parent / "data" / "cours_sql.md"


class FauxEmbedder:
    """Faux transformer pour les tests : compte les mots (sans réseau ni gros modèle)."""
    def encode(self, textes):
        m = np.zeros((len(textes), 1024))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % 1024] += 1
        return m


class EspionLLM(LLMClient):
    def __init__(self):
        self.system = ""

    def complete(self, system, messages, max_tokens=4096):
        self.system = system
        return LLMResponse("Un JOIN relie deux tables [1].", 0.01, "espion")


def creer(espion):
    base = BaseConnaissances(charger_cours(COURS), FauxEmbedder())
    return Enseignant(espion, base, "customers(customer_id INT PK)", "SQLite")


def test_les_extraits_du_cours_sont_donnes_au_modele():
    espion = EspionLLM()
    r = creer(espion).repondre("comment faire une jointure entre deux tables", langue="fr")
    assert "EXTRAITS DE COURS" in espion.system and "JOIN" in espion.system
    assert len(r.sources) == 3 and r.texte.startswith("Un JOIN")


def test_langue_detectee_pour_les_explications():
    espion = EspionLLM()
    r = creer(espion).repondre("Which products were ordered more than ten times?")
    assert r.langue == "en" and "English" in espion.system