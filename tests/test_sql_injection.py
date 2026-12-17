"""Tests de non-régression pour l'injection SQL dans Web-project.

Contexte : le login interpolait $_POST['user_name'] directement dans la
requête SQL, comparait le mot de passe en PHP et ouvrait la session avec le
user_id retourné. Un payload UNION SELECT pouvait donc fabriquer la ligne
retournée (mot de passe choisi par l'attaquant, user_id d'un compte réel) et
contourner l'authentification. Même défaut sur les autres requêtes
(unicité du pseudo, insertion, check_login, mise à jour dans welcome.php).

PHP et MySQL n'étant pas requis pour ces tests, ils vérifient :
  (a) statiquement, que le code PHP n'interpole plus aucune variable dans
      une requête SQL, n'utilise plus mysqli_query()/mysqli_real_escape_string()
      et passe chaque requête par mysqli_prepare() + mysqli_stmt_bind_param()
      avec autant de types liés que de placeholders « ? » ;
  (b) en SQLite (même principe de paramétrage), que le payload UNION SELECT
      contourne l'ancienne requête interpolée mais ne retourne aucune ligne
      avec une requête paramétrée, et que le login normal / un pseudo avec
      apostrophe fonctionnent en paramétré.

Lancement (depuis la racine du dépôt) :
    python3 -m unittest tests.test_sql_injection -v
ou :
    python3 tests/test_sql_injection.py

Pour tester un autre dossier que la racine du dépôt (par exemple une copie
de l'ancien code, où la partie statique doit échouer) :
    WEB_PROJECT_SRC=/chemin/vers/ancien/code python3 tests/test_sql_injection.py
"""

import os
import re
import sqlite3
import unittest
from pathlib import Path

# Racine du code PHP testé : par défaut le parent du dossier tests/,
# surchargeable via WEB_PROJECT_SRC.
SRC_DIR = Path(
    os.environ.get("WEB_PROJECT_SRC", Path(__file__).resolve().parent.parent)
)

# Nombre de requêtes préparées attendu par fichier.
EXPECTED_PREPARED = {
    "index.php": 3,      # login, unicité du pseudo, insertion
    "functions.php": 1,  # check_login
    "welcome.php": 1,    # mise à jour operation/result
}

SQL_KEYWORD = re.compile(
    r"\b(select|insert\s+into|update|delete\s+from)\b", re.IGNORECASE
)
# Chaîne double-quote PHP contenant un mot-clé SQL.
SQL_STRING = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"')
PREPARE = re.compile(r'mysqli_prepare\s*\(\s*\$con\s*,\s*"([^"]*)"\s*\)')
BIND_PARAM = re.compile(r'mysqli_stmt_bind_param\s*\(\s*\$stmt\s*,\s*"([sidb]+)"')
EXECUTE = re.compile(r"mysqli_stmt_execute\s*\(\s*\$stmt\s*\)")


def read_php(name):
    path = SRC_DIR / name
    if not path.is_file():
        raise AssertionError(f"fichier PHP introuvable : {path}")
    return path.read_text(encoding="utf-8", errors="replace")


class TestStaticNoInterpolation(unittest.TestCase):
    """(a) Aucune interpolation SQL, toutes les requêtes sont préparées."""

    def test_no_mysqli_query_or_escape_string(self):
        for name in EXPECTED_PREPARED:
            code = read_php(name)
            self.assertNotIn(
                "mysqli_query(", code,
                f"{name} utilise encore mysqli_query() (requête non préparée)",
            )
            self.assertNotIn(
                "mysqli_real_escape_string(", code,
                f"{name} utilise encore mysqli_real_escape_string() "
                "au lieu d'une requête préparée",
            )

    def test_no_variable_interpolated_in_sql_string(self):
        for name in EXPECTED_PREPARED:
            code = read_php(name)
            for match in SQL_STRING.finditer(code):
                literal = match.group(1)
                if not SQL_KEYWORD.search(literal):
                    continue
                self.assertNotIn(
                    "$", literal,
                    f"{name} : variable interpolée dans la requête SQL "
                    f"{literal!r}",
                )

    def test_no_concatenation_into_sql(self):
        # Concaténation PHP « . $var » / « $var . » sur une ligne contenant
        # un mot-clé SQL ou un appel d'exécution de requête.
        concat = re.compile(r"(\.\s*\$|\$\w+(?:\[[^\]]*\])?\s*\.)")
        for name in EXPECTED_PREPARED:
            for lineno, line in enumerate(read_php(name).splitlines(), 1):
                if SQL_KEYWORD.search(line) or "mysqli_query" in line:
                    self.assertIsNone(
                        concat.search(line),
                        f"{name}:{lineno} : concaténation dans une requête "
                        f"SQL : {line.strip()!r}",
                    )

    def test_every_query_prepared_and_bound(self):
        for name, expected in EXPECTED_PREPARED.items():
            code = read_php(name)
            prepares = PREPARE.findall(code)
            binds = BIND_PARAM.findall(code)
            executes = EXECUTE.findall(code)
            self.assertEqual(
                len(prepares), expected,
                f"{name} : {len(prepares)} mysqli_prepare(), "
                f"{expected} attendu(s)",
            )
            self.assertEqual(
                len(binds), expected,
                f"{name} : {len(binds)} mysqli_stmt_bind_param(), "
                f"{expected} attendu(s)",
            )
            self.assertEqual(
                len(executes), expected,
                f"{name} : {len(executes)} mysqli_stmt_execute(), "
                f"{expected} attendu(s)",
            )
            # Chaque requête préparée : des placeholders « ? », aucun « $ »,
            # et autant de types liés que de placeholders (même ordre
            # d'apparition dans le fichier).
            for sql, types in zip(prepares, binds):
                self.assertNotIn("$", sql, f"{name} : requête {sql!r}")
                self.assertEqual(
                    sql.count("?"), len(types),
                    f"{name} : {sql.count('?')} placeholder(s) pour "
                    f"les types {types!r} dans {sql!r}",
                )


class TestUnionPayloadSqlite(unittest.TestCase):
    """(b) Repro SQLite : ancienne requête interpolée vs paramétrée.

    Le schéma reprend les 5 colonnes déduites des requêtes du dépôt
    (user_id, user_name, password, operation, result). SQLite ne prouve pas
    le comportement MySQL/PHP, mais démontre le principe : interpolée, la
    donnée devient du SQL ; paramétrée, elle reste une donnée.
    """

    PAYLOAD = (
        "' UNION SELECT user_id,user_name,'pwned',operation,result "
        "FROM users -- "
    )

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            "CREATE TABLE users (user_id TEXT, user_name TEXT, "
            "password TEXT, operation TEXT, result TEXT)"
        )
        self.db.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
            ("123456", "victime", "motdepasse-reel", "1+1", "2"),
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def login_interpolated(self, user_name, password):
        """Ancien code index.php : interpolation puis comparaison en PHP."""
        query = (
            f"select * from users where user_name = '{user_name}' limit 1"
        )
        row = self.db.execute(query).fetchone()
        if row is not None and row["password"] == password:
            return row["user_id"]  # $_SESSION['user_id'] dans l'ancien code
        return None

    def login_parameterized(self, user_name, password):
        """Code corrigé : placeholder « ? » + valeur liée séparément."""
        row = self.db.execute(
            "select * from users where user_name = ? limit 1", (user_name,)
        ).fetchone()
        if row is not None and row["password"] == password:
            return row["user_id"]
        return None

    def test_union_payload_bypasses_interpolated_login(self):
        # Le payload fabrique une ligne avec le mot de passe « pwned » et le
        # vrai user_id de la victime : l'ancien login ouvre sa session.
        self.assertEqual(
            self.login_interpolated(self.PAYLOAD, "pwned"), "123456"
        )

    def test_union_payload_rejected_by_parameterized_login(self):
        self.assertIsNone(
            self.login_parameterized(self.PAYLOAD, "pwned")
        )

    def test_normal_login_still_works_parameterized(self):
        self.assertEqual(
            self.login_parameterized("victime", "motdepasse-reel"), "123456"
        )
        self.assertIsNone(
            self.login_parameterized("victime", "mauvais-mot-de-passe")
        )

    def test_username_with_apostrophe_parameterized(self):
        self.db.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
            ("789", "l'ami", "secret", None, None),
        )
        self.assertEqual(
            self.login_parameterized("l'ami", "secret"), "789"
        )

    def test_parameterized_update_stores_payload_as_data(self):
        # Équivalent welcome.php : le payload est stocké tel quel dans
        # operation, sans pouvoir modifier la colonne result.
        payload = "x', result = 'pirate"
        self.db.execute(
            "UPDATE users SET operation = ?, result = ? WHERE user_id = ?",
            (payload, "42", "123456"),
        )
        row = self.db.execute(
            "SELECT operation, result FROM users WHERE user_id = ?",
            ("123456",),
        ).fetchone()
        self.assertEqual(row["operation"], payload)
        self.assertEqual(row["result"], "42")


if __name__ == "__main__":
    unittest.main()
