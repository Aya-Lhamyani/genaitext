"""Vérifie qu'une requête SQL n'utilise que des tables et colonnes du schéma (exigence EF7)."""
from __future__ import annotations
from dataclasses import dataclass, field
import sqlite3
import sqlglot
from sqlglot import exp
from .schema import Schema

DESTRUCTIVE = (exp.Drop, exp.Delete, exp.Alter)


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    tables_used: set[str] = field(default_factory=set)


def _check_statement(stmt: exp.Expression, schema: Schema, res: ValidationResult) -> None:
    # Tables que la requête crée elle-même (CREATE TABLE) : elles sont autorisées
    created = set()
    if isinstance(stmt, exp.Create) and isinstance(stmt.this, exp.Schema):
        created.add(stmt.this.this.name.lower())

    cte_names = {c.alias.lower() for c in stmt.find_all(exp.CTE)}
    select_aliases = {a.alias.lower() for a in stmt.find_all(exp.Alias) if a.alias}
    alias_map: dict[str, str | None] = {}  # alias -> vraie table (None = table dérivée ou CTE)
    real_tables: set[str] = set()

    # 1) Vérifier les tables
    for t in stmt.find_all(exp.Table):
        name = t.name.lower()
        if not name:
            continue
        if name in cte_names or name in created:
            alias_map[(t.alias or t.name).lower()] = None
            continue
        if not schema.has_table(name):
            res.errors.append(f"Table inexistante dans le schéma : '{t.name}'")
            continue
        real_tables.add(name)
        alias_map[name] = name
        if t.alias:
            alias_map[t.alias.lower()] = name
    for sq in stmt.find_all(exp.Subquery):
        if sq.alias:
            alias_map[sq.alias.lower()] = None
    for c in cte_names:
        alias_map[c] = None

    res.tables_used |= real_tables
    in_scope_cols = set()
    for rt in real_tables:
        in_scope_cols |= schema.tables[rt].column_names()

    # 2) Vérifier les colonnes
    for col in stmt.find_all(exp.Column):
        if isinstance(col.this, exp.Star):
            continue
        cname = col.name.lower()
        qual = col.table.lower()
        if qual:  # colonne écrite sous la forme alias.colonne
            if qual not in alias_map:
                res.errors.append(f"Alias ou table inconnu : '{col.table}' (colonne '{col.name}')")
                continue
            real = alias_map[qual]
            if real is None:
                continue  # table dérivée : on ne peut pas vérifier plus finement
            if cname not in schema.tables[real].column_names():
                res.errors.append(f"Colonne inexistante : '{schema.tables[real].name}.{col.name}'")
        else:  # colonne sans préfixe
            if cname in in_scope_cols or cname in select_aliases:
                continue
            if any(v is None for v in alias_map.values()):
                continue
            res.errors.append(f"Colonne inexistante dans les tables utilisées : '{col.name}'")

    # 3) INSERT INTO table (a, b) : vérifier les colonnes listées
    if isinstance(stmt, exp.Insert) and isinstance(stmt.this, exp.Schema):
        tname = stmt.this.this.name.lower()
        if schema.has_table(tname):
            for c in stmt.this.expressions:
                if c.name.lower() not in schema.tables[tname].column_names():
                    res.errors.append(f"Colonne inexistante : '{stmt.this.this.name}.{c.name}'")

    # 4) Avertissements pour les requêtes dangereuses
    if isinstance(stmt, DESTRUCTIVE):
        res.warnings.append("⚠️ Requête destructrice (DROP / ALTER / DELETE) : à exécuter avec précaution, idéalement après une sauvegarde.")
    if isinstance(stmt, (exp.Delete, exp.Update)) and not stmt.args.get("where"):
        res.warnings.append("⚠️ Pas de clause WHERE : toutes les lignes de la table seront affectées.")


def _sqlite_syntax_check(sql: str, schema_ddl: str) -> str | None:
    """Vérification syntaxique réelle : on recrée le schéma en mémoire et on demande à SQLite d'expliquer la requête."""
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(schema_ddl)
        con.execute("EXPLAIN " + sql.rstrip().rstrip(";"))
        return None
    except sqlite3.Error as e:
        return str(e)
    finally:
        con.close()


def validate_sql(sql: str, schema: Schema, dialect: str = "sqlite", schema_ddl: str | None = None) -> ValidationResult:
    res = ValidationResult(ok=False)
    if not sql or not sql.strip():
        res.errors.append("Requête vide.")
        return res
    try:
        statements = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except sqlglot.errors.ParseError as e:
        res.errors.append(f"Erreur de syntaxe ({dialect}) : {str(e)[:200]}")
        return res
    if not statements:
        res.errors.append("Aucune instruction SQL détectée.")
        return res
    for stmt in statements:
        _check_statement(stmt, schema, res)
    if dialect == "sqlite" and schema_ddl and not res.errors:
        err = _sqlite_syntax_check(sql, schema_ddl)
        if err:
            res.errors.append(f"Erreur SQLite : {err}")
    res.ok = not res.errors
    return res