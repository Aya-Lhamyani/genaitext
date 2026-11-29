from pathlib import Path
import pytest
from core.schema import parse_schema, SchemaError

DDL = (Path(__file__).parent.parent / "data" / "retail_schema.sql").read_text(encoding="utf-8")


def test_lecture_du_schema():
    s = parse_schema(DDL)
    assert set(s.tables) == {"customers", "products", "orders", "order_items"}
    assert s.tables["order_items"].columns[0].primary_key
    assert ("customer_id", "customers", "customer_id") in s.tables["orders"].foreign_keys
    assert not s.warnings


def test_schema_invalide():
    with pytest.raises(SchemaError):
        parse_schema("   ")
    with pytest.raises(SchemaError):
        parse_schema("SELECT 1")