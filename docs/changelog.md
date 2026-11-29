## Prompt v1 -> v2
Problèmes observés lors des premiers tests : explications en français pour une question en anglais ;
« résultat attendu » avec des valeurs d'exemple inventées.
Changements : langue détectée dans le code puis imposée explicitement au modèle ; interdiction d'inventer
des valeurs d'exemple ; affichage des hypothèses.
## Prompt v2 -> v3 (RAG d'exemples)
Ajout d'une base vectorielle ChromaDB de 3 000 exemples (gretelai/synthetic_text_to_sql, Apache 2.0).
Les 3 exemples les plus proches de la question sont ajoutés au prompt, avec la consigne de ne pas
utiliser leurs tables. Une case à cocher permet de comparer avec et sans exemples (test A/B, étape 11).