"""Détection de la langue de la question (français ou anglais)."""
from langdetect import detect, DetectorFactory, LangDetectException

DetectorFactory.seed = 0  # résultat identique à chaque exécution

LANGUES = {"fr": "français", "en": "English"}


def detecter_langue(texte: str, defaut: str = "fr") -> str:
    """Renvoie 'fr' ou 'en'. En cas de doute (texte trop court, autre langue), renvoie la langue par défaut."""
    try:
        code = detect(texte)
    except LangDetectException:
        return defaut
    return code if code in LANGUES else defaut