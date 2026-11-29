from core.langue import detecter_langue


def test_francais():
    assert detecter_langue("Quels sont les clients qui ont passé le plus de commandes ?") == "fr"


def test_anglais():
    assert detecter_langue("Which products were ordered more than ten times?") == "en"


def test_texte_vide_donne_la_langue_par_defaut():
    assert detecter_langue("") == "fr"
    assert detecter_langue("", defaut="en") == "en"