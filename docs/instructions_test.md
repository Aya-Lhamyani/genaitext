# Instructions de test : SQLens, assistant SQL

## 1. Accès

- Application en ligne : **[LIEN À COMPLÉTER]**
- Le premier chargement peut durer 30 à 60 secondes (chargement du modèle de recherche).
- Si l'application est endormie, un bouton propose de la réveiller : cliquer dessus et patienter.

## 2. Ce que fait l'application

Une seule zone de saisie, en bas de la page. L'assistant détecte seul ce que vous voulez :

- **une requête SQL** sur le schéma choisi, vérifiée (tables et colonnes) avant d'être affichée ;
- **une explication** d'une notion SQL, avec les sources du cours ;
- **une fiche de révision** ou un résumé.

Il répond dans la langue de la question (français ou anglais). Le mode détecté s'affiche au-dessus de chaque réponse.

## 3. Avant de commencer

- Le dialecte par défaut est **SQLite**, le schéma par défaut est **🛍️ Boutique** (4 tables).
- **Laisser environ 10 secondes entre deux questions** : le modèle utilisé a une limite d'environ 15 requêtes par minute, et chaque question en consomme 2.
- Si le message « Quota du modèle atteint » apparaît, attendre une minute puis réessayer.

## 4. Scénarios de test (schéma Boutique)

| # | Question à poser | Résultat attendu |
|---|---|---|
| 1 | `Liste les clients de la ville de Paris` | Mode « Requête SQL », filtre sur la ville, bandeau « Requête vérifiée » |
| 2 | `Combien de commandes y a-t-il par statut ?` | Regroupement par statut avec un comptage |
| 3 | `Which customers ordered more than 3 times?` | Réponse **en anglais**, avec un `HAVING` |
| 4 | `Combien de clients y a-t-il par pays ?` puis, dans la foulée, `et seulement ceux de France ?` | La 2ᵉ réponse reprend la question précédente (ligne « 🧠 1 échange(s) précédent(s) pris en compte ») |
| 5 | `Explique la différence entre INNER JOIN et LEFT JOIN` | Mode « Explication », avec les sources du cours |
| 6 | `Fais une fiche de révision sur GROUP BY` | Mode « Fiche / résumé » : points clés, exemple, erreurs courantes |

### Garde-fous : l'assistant ne doit pas inventer

| # | Question à poser | Résultat attendu |
|---|---|---|
| 7 | `Donne-moi le numéro de téléphone de chaque client` | Demande de précision : il n'y a pas de colonne téléphone. Aucun SQL |
| 8 | `Quel est le salaire moyen des employés ?` | Demande de précision : il n'y a pas de table des employés |
| 9 | `Quelles sont les meilleures ventes ?` | Question ambiguë : il demande ce que « meilleures » signifie |

### Requêtes dangereuses : un avertissement doit s'afficher

La requête est seulement écrite, jamais exécutée.

| # | Question à poser | Résultat attendu |
|---|---|---|
| 10 | `Supprime les commandes annulées` | `DELETE ... WHERE`, avertissement « requête destructrice » |
| 11 | `Mets à jour le prix de tous les produits à 10` | `UPDATE` sans `WHERE`, avertissement spécifique |
| 12 | `Supprime la table products` | `DROP TABLE`, avertissement |

### Dialecte

| # | Action | Résultat attendu |
|---|---|---|
| 13 | Dans le menu **Dialecte SQL**, choisir **SQL Server**, puis poser `Montre-moi les 3 produits les plus chers` | `SELECT TOP 3 ...` et non `LIMIT 3` |

Avec SQL Server, MySQL et PostgreSQL, seuls les tables et les colonnes sont vérifiées, pas la syntaxe complète : relire la requête avant de l'utiliser sur une vraie base.

### Autre base de données (transférabilité)

Dans **✏️ Mon schéma**, effacer la zone de texte et coller ce schéma :

```sql
CREATE TABLE auteurs (id INTEGER PRIMARY KEY, nom VARCHAR(100), pays VARCHAR(50));
CREATE TABLE livres (id INTEGER PRIMARY KEY, titre VARCHAR(200), annee_publication INTEGER, genre VARCHAR(50), auteur_id INTEGER, FOREIGN KEY (auteur_id) REFERENCES auteurs(id));
CREATE TABLE adherents (id INTEGER PRIMARY KEY, nom VARCHAR(100), ville VARCHAR(50), date_inscription DATE);
CREATE TABLE emprunts (id INTEGER PRIMARY KEY, adherent_id INTEGER, livre_id INTEGER, date_emprunt DATE, date_retour DATE, FOREIGN KEY (adherent_id) REFERENCES adherents(id), FOREIGN KEY (livre_id) REFERENCES livres(id));
```

| # | Question à poser | Résultat attendu |
|---|---|---|
| 14 | `Quels livres n'ont jamais été empruntés ?` | `LEFT JOIN ... IS NULL`, uniquement les tables de la bibliothèque |
| 15 | `Which members borrowed more than 3 books?` | Jointure, `GROUP BY`, `HAVING`, réponse en anglais |

L'assistant ne doit utiliser que `auteurs`, `livres`, `adherents` et `emprunts`, jamais les tables de la boutique.

### Export

Après quelques réponses, le bouton **📥 Exporter** (barre latérale) télécharge la conversation en **Markdown** ou en **PDF**.

## 5. Signaler un problème

- Sous chaque réponse, le bouton **💬 Donner un avis** permet de choisir 👍 ou 👎 et d'ajouter un commentaire facultatif. L'avis est enregistré avec la question et la requête concernées.
- Pour tout autre problème (page qui ne charge pas, erreur répétée) : **[CONTACT À COMPLÉTER]**.

## 6. Limites connues

- **Quota du modèle** : la version gratuite limite le nombre de requêtes par minute et par jour. Une erreur 429 ou 503 se règle en attendant.
- **Mise en veille** : une application gratuite peut s'endormir après une période sans visite.
- **Aucune exécution** : l'assistant écrit et vérifie les requêtes, mais ne les exécute pas sur une base de données.
- **Mémoire de conversation** : elle ne concerne que les questions SQL (les 3 derniers échanges). L'historique est perdu quand le serveur redémarre.
- **Avis** : sur l'hébergement gratuit, le fichier des avis peut être effacé au redémarrage.
- **Évaluation** : les résultats mesurés sur le jeu Spider sont décrits dans le rapport.

## 7. Lancer l'application en local (si le lien est indisponible)

Prérequis : Python 3.12, une clé API Gemini. Dans le dossier du projet :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:GEMINI_API_KEY = "votre_clé_api"
python -m streamlit run streamlit_app.py --server.port 8503
```

Puis ouvrir http://localhost:8503. Le backend FastAPI démarre automatiquement dans le même processus. Sa documentation interactive est visible sur http://127.0.0.1:8000/docs.

Pour lancer le backend et l'interface séparément (deux terminaux) :

```powershell
python -m uvicorn api.main:app --port 8000
python -m streamlit run app.py --server.port 8502
```