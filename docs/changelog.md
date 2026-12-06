## Prompt v1 -> v2
Problèmes observés lors des premiers tests : explications en français pour une question en anglais ;
« résultat attendu » avec des valeurs d'exemple inventées.
Changements : langue détectée dans le code puis imposée explicitement au modèle ; interdiction d'inventer
des valeurs d'exemple ; affichage des hypothèses.
## Prompt v2 -> v3 (RAG d'exemples)
Ajout d'une base vectorielle ChromaDB de 3 000 exemples (gretelai/synthetic_text_to_sql, Apache 2.0).
Les 3 exemples les plus proches de la question sont ajoutés au prompt, avec la consigne de ne pas
utiliser leurs tables. Une case à cocher permet de comparer avec et sans exemples (test A/B, étape 11).
## Prompt v3 -> v4
- Cause : analyse des erreurs sur 100 questions Spider (15 échecs avec RAG, dont 4 vraies fautes de l'assistant).
- Ajouts : joindre uniquement les tables nécessaires et n'ajouter aucune condition non demandée ;
  un total ne donne qu'une ligne, GROUP BY seulement pour « par » / « pour chaque » ; comparaison de texte insensible à la casse.
- Mesure : sur 100 nouvelles questions Spider jamais vues, v3 contre v4 (voir eval/spider/resultats).
- Mesure : 100 questions Spider jamais utilisées pour régler le prompt, sans RAG. Comparaison des résultats exécutés : v3 73/100, v4 77/100.
  Script officiel : v3 60 %, v4 66 %. Écart modeste, gain surtout sur les niveaux medium et hard, aucun gain sur extra.

  - Mesure : 100 questions Spider jamais utilisées pour régler le prompt. Résultats exécutés : v3 73/100, v4 77/100, v4 avec RAG 78/100.
  Script officiel : 60 %, 66 %, 57 %. Le RAG n'a pas d'effet mesurable.