import json
from pathlib import Path
from core.llm import LLMClient, LLMResponse
from core.generator import TextToSQL

DDL = (Path(__file__).parent.parent / "data" / "retail_schema.sql").read_text(encoding="utf-8")


class FauxLLM(LLMClient):
    """Faux modèle : renvoie ses réponses dans l'ordre (la dernière est répétée). Pas d'appel réseau."""
    def __init__(self, *textes):
        self.textes = list(textes)
        self.appels = 0

    def complete(self, system, messages, max_tokens=4096):
        t = self.textes[min(self.appels, len(self.textes) - 1)]
        self.appels += 1
        return LLMResponse(t, 0.01, "faux")


def reponse(sql, **extra):
    d = {"needs_clarification": False, "clarification_question": "", "sql": sql,
         "explanation": [{"part": "SELECT", "meaning": "x"}], "expected_result": "r", "assumptions": []}
    d.update(extra)
    return json.dumps(d)


def test_requete_valide_du_premier_coup():
    a = TextToSQL(FauxLLM(reponse("SELECT first_name FROM customers")), DDL).ask("liste des prénoms")
    assert a.valid and a.attempts == 1


def test_autocorrection():
    faux = FauxLLM(reponse("SELECT phone FROM customers"), reponse("SELECT email FROM customers"))
    a = TextToSQL(faux, DDL).ask("emails")
    assert a.valid and a.attempts == 2 and a.sql == "SELECT email FROM customers"
    assert a.corrections  # on garde la trace de l'erreur corrigée


def test_echec_apres_corrections_jamais_fiable():
    a = TextToSQL(FauxLLM(reponse("SELECT phone FROM customers")), DDL).ask("téléphones")
    assert not a.valid and a.attempts == 3 and a.errors


def test_question_ambigue():
    faux = FauxLLM(reponse("", needs_clarification=True, clarification_question="Quelle période ?"))
    a = TextToSQL(faux, DDL).ask("les meilleures ventes")
    assert a.needs_clarification and a.clarification_question == "Quelle période ?"


def test_json_entoure_de_markdown():
    faux = FauxLLM("```json\n" + reponse("SELECT city FROM customers") + "\n```")
    assert TextToSQL(faux, DDL).ask("villes").valid


def test_json_invalide_puis_correct():
    faux = FauxLLM("désolé, je ne sais pas", reponse("SELECT city FROM customers"))
    a = TextToSQL(faux, DDL).ask("villes")
    assert a.valid and a.attempts == 2



class EspionLLM(LLMClient):
    """Mémorise le prompt système reçu, pour vérifier la langue demandée au modèle."""
    def __init__(self, texte):
        self.texte, self.system = texte, ""

    def complete(self, system, messages, max_tokens=4096):
        self.system = system
        return LLMResponse(self.texte, 0.01, "espion")


def test_langue_anglaise_detectee():
    espion = EspionLLM(reponse("SELECT city FROM customers"))
    a = TextToSQL(espion, DDL).ask("Which city has the most customers?")
    assert a.langue == "en" and "English" in espion.system


def test_langue_francaise_detectee():
    espion = EspionLLM(reponse("SELECT city FROM customers"))
    a = TextToSQL(espion, DDL).ask("Quelle ville a le plus de clients ?")
    assert a.langue == "fr" and "français" in espion.system


def test_langue_imposee_par_l_interface():
    espion = EspionLLM(reponse("SELECT city FROM customers"))
    a = TextToSQL(espion, DDL).ask("clients ville", langue="en")
    assert a.langue == "en"


class FausseBaseExemples:
    """Fausse base d'exemples : renvoie toujours le même exemple (autre schéma que celui de l'utilisateur)."""
    def chercher(self, question, k=3):
        from core.exemples import Exemple
        return [Exemple("How many drivers per team?", "CREATE TABLE drivers (team TEXT);",
                        "SELECT team, COUNT(*) FROM drivers GROUP BY team;", "", "sport", "aggregation", 0.8)]


def test_exemples_ajoutes_au_prompt():
    espion = EspionLLM(reponse("SELECT city FROM customers"))
    a = TextToSQL(espion, DDL, base_exemples=FausseBaseExemples()).ask("clients par ville")
    assert "EXEMPLES SIMILAIRES" in espion.system and "drivers" in espion.system
    assert len(a.exemples) == 1 and a.valid


def test_sans_base_pas_de_bloc_exemples():
    espion = EspionLLM(reponse("SELECT city FROM customers"))
    a = TextToSQL(espion, DDL).ask("clients par ville")
    assert "EXEMPLES SIMILAIRES (issus" not in espion.system and a.exemples == []    