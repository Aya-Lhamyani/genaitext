import re
import zlib
from pathlib import Path
import numpy as np
from core.rag import charger_cours, BaseConnaissances

COURS = Path(__file__).parent.parent / "data" / "cours_sql.md"


class FauxEmbedder:
    """Faux transformer pour les tests : compte les mots (sans réseau ni gros modèle)."""
    DIM = 1024

    def encode(self, textes):
        m = np.zeros((len(textes), self.DIM))
        for i, t in enumerate(textes):
            for mot in re.findall(r"\w+", t.lower()):
                m[i, zlib.crc32(mot.encode()) % self.DIM] += 1
        return m


def test_chargement_du_cours():
    passages = charger_cours(COURS)
    assert len(passages) >= 15
    assert all(p.titre and p.texte for p in passages)
    assert any("JOIN" in p.titre for p in passages)


def test_les_passages_restent_courts():
    # le transformer multilingue ne lit que ~128 mots-pièces : un passage trop long serait tronqué
    assert all(len(p.texte.split()) < 110 for p in charger_cours(COURS))


def test_recherche_jointure():
    base = BaseConnaissances(charger_cours(COURS), FauxEmbedder())
    r = base.chercher("comment relier deux tables avec une jointure", k=3)
    assert any("JOIN" in x.passage.titre for x in r)


def test_recherche_regroupement():
    base = BaseConnaissances(charger_cours(COURS), FauxEmbedder())
    r = base.chercher("compter le nombre de lignes par groupe avec GROUP BY", k=3)
    assert "GROUP BY" in r[0].passage.titre


def test_scores_tries_et_k_respecte():
    base = BaseConnaissances(charger_cours(COURS), FauxEmbedder())
    r = base.chercher("supprimer des lignes", k=2)
    assert len(r) == 2 and r[0].score >= r[1].score