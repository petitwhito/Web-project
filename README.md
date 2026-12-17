# Web-project — Maths mania

Petit site PHP/MySQL : inscription et connexion (session PHP), puis page
`welcome.php` avec une calculatrice ; la dernière opération et son résultat
sont enregistrés sur le compte de l'utilisateur connecté.

## Fichiers

- `index.php` — formulaires d'inscription / connexion et traitement POST
- `welcome.php` — page après connexion, calculatrice, sauvegarde de
  l'opération et du résultat
- `functions.php` — `check_login()` (utilisateur de la session) et
  `rand_num()` (génération du `user_id`)
- `connection.php` — connexion MySQL (`login_sample_db`, utilisateur `root`
  sans mot de passe : configuration de développement local)
- `logout.php` — fermeture de session
- `Layout.css`, `Welcome.css`, `script.js`, `welcome.js` — interface

## Base de données

Le schéma n'était pas versionné dans ce dépôt. Les requêtes du code
utilisent une table `users` avec 5 colonnes, déduites des requêtes
(`user_id`, `user_name`, `password`, `operation`, `result`). Exemple de
création cohérent avec le code — à adapter à la base réelle, ce n'est pas
le schéma d'origine :

```sql
CREATE DATABASE login_sample_db;
USE login_sample_db;
CREATE TABLE users (
  user_id   VARCHAR(32)  NOT NULL PRIMARY KEY,
  user_name VARCHAR(255) NOT NULL,
  password  VARCHAR(255) NOT NULL,
  operation TEXT NULL,
  result    TEXT NULL
);
```

## Sécurité

Toutes les requêtes SQL passent par des requêtes préparées mysqli
(`mysqli_prepare` / `mysqli_stmt_bind_param` / `mysqli_stmt_execute`) :
aucune donnée utilisateur n'est interpolée dans le SQL. Des tests de
non-régression (statiques + reproduction du payload d'injection en SQLite,
sans PHP ni MySQL) sont dans `tests/test_sql_injection.py` :

```bash
python3 tests/test_sql_injection.py -v
```

Limite connue, hors périmètre du correctif d'injection : les mots de passe
sont encore stockés et comparés en clair. Le passage à `password_hash()` /
`password_verify()` reste à faire.
