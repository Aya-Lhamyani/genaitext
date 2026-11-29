"""Lecture du schéma fourni par l'utilisateur (instructions CREATE TABLE)."""
from __future__ import annotations
from dataclasses import dataclass, field
import sqlglot
from sqlglot import exp


@dataclass
class Column:
    name: str
    type: str = ""
    primary_key: bool = False


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    foreign_keys: list[tuple[str, str, str]] = field(default_factory=list)  # (colonne, table cible, colonne cible)

    def column_names(self) -> set[str]:
        return {c.name.lower() for c in self.columns}


@dataclass
class Schema:
    tables: dict[str, Table] = field(default_factory=dict)  # clé = nom de table en minuscules
    warnings: list[str] = field(default_factory=list)

    def has_table(self, name: str) -> bool:
        return name.lower() in self.tables

    def to_prompt(self) -> str:
        """Version compacte du schéma, qu'on donnera au modèle."""
        lines = []
        for t in self.tables.values():
            cols = ", ".join(f"{c.name} {c.type}{' PK' if c.primary_key else ''}".strip() for c in t.columns)
            lines.append(f"{t.name}({cols})")
            for col, table_ref, col_ref in t.foreign_keys:
                lines.append(f"  FK: {t.name}.{col} -> {table_ref}.{col_ref}")
        return "\n".join(lines)


class SchemaError(ValueError):
    """Erreur claire à afficher à l'utilisateur quand le schéma est inutilisable."""


def parse_schema(ddl: str, dialect: str | None = None) -> Schema:
    if not ddl or not ddl.strip():
        raise SchemaError("Le schéma est vide : collez vos instructions CREATE TABLE.")
    try:
        statements = sqlglot.parse(ddl, read=dialect)
    except sqlglot.errors.ParseError as e:
        raise SchemaError(f"Schéma illisible : {str(e)[:200]}") from e

    schema = Schema()
    for stmt in statements:
        # On ne garde que les instructions CREATE TABLE
        if not isinstance(stmt, exp.Create) or (stmt.args.get("kind") or "").upper() != "TABLE":
            continue
        target = stmt.this
        if not isinstance(target, exp.Schema):
            continue

        table = Table(name=target.this.name)
        table_pk: list[str] = []

        for item in target.expressions:
            if isinstance(item, exp.ColumnDef):  # une colonne
                col = Column(name=item.name,
                             type=item.args["kind"].sql(dialect=dialect) if item.args.get("kind") else "")
                for cons in item.args.get("constraints") or []:
                    kind = cons.args.get("kind")
                    if isinstance(kind, exp.PrimaryKeyColumnConstraint):
                        col.primary_key = True
                    elif isinstance(kind, exp.Reference):  # clé étrangère écrite sur la colonne
                        ref = kind.this
                        if isinstance(ref, exp.Schema):
                            table.foreign_keys.append((col.name, ref.this.name, ref.expressions[0].name))
                table.columns.append(col)
            elif isinstance(item, exp.PrimaryKey):  # PRIMARY KEY (a, b) en fin de table
                table_pk = [e.name for e in item.expressions]
            elif isinstance(item, exp.ForeignKey):  # FOREIGN KEY (...) REFERENCES ...
                ref = item.args.get("reference")
                if ref is not None and isinstance(ref.this, exp.Schema):
                    for c, rc in zip(item.expressions, ref.this.expressions):
                        table.foreign_keys.append((c.name, ref.this.this.name, rc.name))

        for c in table.columns:
            if c.name in table_pk:
                c.primary_key = True
        schema.tables[table.name.lower()] = table

    if not schema.tables:
        raise SchemaError("Aucune table détectée : le schéma doit contenir des instructions CREATE TABLE.")

    # Avertissements (schéma incomplet)
    for t in schema.tables.values():
        if not any(c.primary_key for c in t.columns):
            schema.warnings.append(f"La table '{t.name}' n'a pas de clé primaire déclarée.")
        for col, table_ref, _ in t.foreign_keys:
            if table_ref.lower() not in schema.tables:
                schema.warnings.append(f"La clé étrangère {t.name}.{col} référence une table absente : '{table_ref}'.")
    return schema