from pathlib import Path
from core.schema import parse_schema
from core.validator import validate_sql

DDL = (Path(__file__).parent.parent / "data" / "retail_schema.sql").read_text(encoding="utf-8")
S = parse_schema(DDL)


def verifier(sql):
    return validate_sql(sql, S, schema_ddl=DDL)


def test_jointure_avec_alias():
    r = verifier("SELECT c.first_name, COUNT(o.order_id) AS n FROM customers c JOIN orders o ON o.customer_id = c.customer_id GROUP BY c.first_name ORDER BY n DESC")
    assert r.ok, r.errors


def test_table_inexistante():
    r = verifier("SELECT * FROM clients")
    assert not r.ok and "clients" in r.errors[0]


def test_colonne_inventee_avec_alias():
    r = verifier("SELECT c.phone FROM customers c")
    assert not r.ok and "phone" in r.errors[0]


def test_colonne_inventee_sans_alias():
    r = verifier("SELECT salary FROM customers")
    assert not r.ok


def test_cte_et_sous_requete():
    r = verifier("WITH t AS (SELECT customer_id, COUNT(*) n FROM orders GROUP BY customer_id) SELECT c.last_name, t.n FROM customers c JOIN t ON t.customer_id = c.customer_id")
    assert r.ok, r.errors
    r = verifier("SELECT product_name FROM products WHERE unit_price > (SELECT AVG(unit_price) FROM products)")
    assert r.ok, r.errors


def test_erreur_de_syntaxe():
    r = verifier("SELEC * FROM customers")
    assert not r.ok


def test_avertissements_destructifs():
    r = verifier("DELETE FROM orders")
    assert r.ok and len(r.warnings) == 2
    r = verifier("DROP TABLE orders")
    assert r.ok and r.warnings


def test_insert_colonne_inconnue():
    r = verifier("INSERT INTO customers (first_name, nickname) VALUES ('A','B')")
    assert not r.ok


def test_creation_de_nouvelle_table():
    r = verifier("CREATE TABLE reviews (id INTEGER PRIMARY KEY, product_id INTEGER, note INTEGER)")
    assert r.ok, r.errors