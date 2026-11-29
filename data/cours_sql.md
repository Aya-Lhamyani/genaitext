# Cours SQL — base de connaissances du chatbot

## SELECT et WHERE : lire et filtrer des lignes
SELECT choisit les colonnes à afficher, FROM indique la table, WHERE garde seulement les lignes qui respectent une condition.
Exemple : SELECT nom, ville FROM clients WHERE pays = 'Maroc';
Les opérateurs de comparaison sont =, <>, <, >, <=, >=. On combine les conditions avec AND, OR et NOT. Piège fréquent : écrire = NULL au lieu de IS NULL.

## ORDER BY et LIMIT : trier et limiter les résultats
ORDER BY trie le résultat : ASC (croissant, par défaut) ou DESC (décroissant). LIMIT n garde les n premières lignes après le tri.
Exemple : SELECT nom, prix FROM produits ORDER BY prix DESC LIMIT 5; donne les 5 produits les plus chers.
Selon le dialecte : LIMIT (MySQL, PostgreSQL, SQLite) ou TOP n (SQL Server).

## DISTINCT : supprimer les doublons
DISTINCT retire les lignes identiques du résultat. Exemple : SELECT DISTINCT ville FROM clients; liste chaque ville une seule fois. Pour compter les valeurs différentes : COUNT(DISTINCT colonne).

## JOIN : relier plusieurs tables avec une jointure
Une jointure (JOIN) relie deux tables grâce à une colonne commune, en général une clé étrangère qui référence une clé primaire.
Exemple : SELECT c.nom, o.date FROM clients c JOIN commandes o ON o.client_id = c.id;
INNER JOIN garde les lignes qui ont une correspondance dans les deux tables. Piège fréquent : oublier la condition ON, ce qui produit un produit cartésien.

## LEFT JOIN, RIGHT JOIN et FULL JOIN : garder les lignes sans correspondance
LEFT JOIN garde toutes les lignes de la table de gauche, même sans correspondance (les colonnes de droite valent NULL). Exemple : les clients sans aucune commande : SELECT c.nom FROM clients c LEFT JOIN commandes o ON o.client_id = c.id WHERE o.id IS NULL;
RIGHT JOIN fait l'inverse. FULL JOIN garde tout des deux côtés (absent de MySQL et SQLite selon les versions).

## GROUP BY et fonctions d'agrégation : compter, sommer, faire une moyenne par groupe
Les fonctions d'agrégation COUNT, SUM, AVG, MIN et MAX calculent une valeur sur un ensemble de lignes. GROUP BY forme des groupes : le calcul est fait pour chaque groupe.
Exemple : SELECT categorie, COUNT(*) AS nb FROM produits GROUP BY categorie;
Règle : toute colonne du SELECT qui n'est pas dans une fonction d'agrégation doit figurer dans le GROUP BY.

## HAVING : filtrer après un regroupement
WHERE filtre les lignes avant le regroupement, HAVING filtre les groupes après. Exemple : les clients avec plus de 3 commandes : SELECT client_id, COUNT(*) FROM commandes GROUP BY client_id HAVING COUNT(*) > 3; On ne peut pas utiliser une fonction d'agrégation dans WHERE.

## Sous-requêtes : une requête dans une autre requête
Une sous-requête est une requête placée entre parenthèses dans WHERE, FROM ou SELECT.
Exemple : produits plus chers que la moyenne : SELECT nom FROM produits WHERE prix > (SELECT AVG(prix) FROM produits);
IN teste l'appartenance à une liste de valeurs, EXISTS teste si la sous-requête renvoie au moins une ligne.

## CTE avec WITH : des requêtes plus lisibles
Une CTE (Common Table Expression) donne un nom à un résultat intermédiaire avec WITH, ce qui évite les sous-requêtes imbriquées.
Exemple : WITH totaux AS (SELECT client_id, COUNT(*) AS n FROM commandes GROUP BY client_id) SELECT * FROM totaux WHERE n > 3;

## Fonctions de fenêtre : classement et cumul sans regrouper
Une fonction de fenêtre calcule sur un ensemble de lignes sans les fusionner, grâce à OVER (PARTITION BY ... ORDER BY ...).
Exemple : ROW_NUMBER() OVER (PARTITION BY categorie ORDER BY prix DESC) classe les produits dans chaque catégorie. Autres : RANK, DENSE_RANK, SUM(...) OVER (...) pour un cumul.

## CASE : conditions dans une requête
CASE WHEN condition THEN valeur ELSE autre END crée une colonne conditionnelle.
Exemple : SELECT nom, CASE WHEN prix > 100 THEN 'cher' ELSE 'abordable' END AS gamme FROM produits;

## LIKE et valeurs NULL : recherche de texte et valeurs manquantes
LIKE cherche un motif : % remplace plusieurs caractères et _ en remplace un. Exemple : WHERE nom LIKE 'A%'. NULL signifie valeur inconnue : on utilise IS NULL et IS NOT NULL, jamais = NULL. COALESCE(a, b) remplace NULL par une valeur par défaut.

## INSERT, UPDATE et DELETE : modifier les données
INSERT INTO table (col1, col2) VALUES (v1, v2); ajoute une ligne. UPDATE table SET col = valeur WHERE condition; modifie des lignes. DELETE FROM table WHERE condition; en supprime.
Danger : UPDATE ou DELETE sans WHERE affecte toutes les lignes. Teste d'abord avec un SELECT et utilise une transaction.

## CREATE, ALTER et DROP : définir la structure de la base
CREATE TABLE crée une table avec ses colonnes, leurs types et leurs contraintes. ALTER TABLE modifie une table (ajouter une colonne, par exemple). DROP TABLE la supprime définitivement avec ses données : opération destructrice.

## Clés primaires, clés étrangères et contraintes
Une clé primaire (PRIMARY KEY) identifie chaque ligne de façon unique. Une clé étrangère (FOREIGN KEY) référence la clé primaire d'une autre table et garantit la cohérence entre les tables. Autres contraintes : NOT NULL, UNIQUE, DEFAULT, CHECK.

## Index : accélérer les recherches
Un index accélère la recherche et le tri sur une colonne, au prix d'un peu de place et d'écritures plus lentes. CREATE INDEX idx_nom ON clients(nom); Utile sur les colonnes souvent présentes dans WHERE, JOIN et ORDER BY.

## Différences entre dialectes : MySQL, PostgreSQL, SQLite, SQL Server
Limiter les lignes : LIMIT (MySQL, PostgreSQL, SQLite) ou TOP (SQL Server). Concaténer du texte : CONCAT() ou || selon le dialecte (SQL Server utilise + ou CONCAT). Recherche insensible à la casse : ILIKE existe seulement dans PostgreSQL. Fonctions de date et auto-incrément (AUTO_INCREMENT, SERIAL, IDENTITY) varient aussi.