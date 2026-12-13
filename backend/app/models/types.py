"""Cross-dialect SQLAlchemy column types supporting PostgreSQL 16 and SQLite."""

from __future__ import annotations

from typing import Any

from sqlalchemy import BigInteger, Integer, JSON, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.types import TypeDecorator

# SQLite only auto-increments INTEGER PRIMARY KEY, never BIGINT PRIMARY KEY.
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class StringArray(TypeDecorator):
    """PostgreSQL TEXT[] mapped to JSON list on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):  # type: ignore[override]
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(Text))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[str] | None, dialect) -> list[str]:
        return list(value) if value is not None else []

    def process_result_value(self, value: Any, dialect) -> list[str]:
        return list(value) if value is not None else []


class BigIntArray(TypeDecorator):
    """PostgreSQL BIGINT[] mapped to JSON list on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):  # type: ignore[override]
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(BigInteger))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[int] | None, dialect) -> list[int]:
        return [int(x) for x in value] if value is not None else []

    def process_result_value(self, value: Any, dialect) -> list[int]:
        return [int(x) for x in value] if value is not None else []


class JSONBType(TypeDecorator):
    """PostgreSQL JSONB mapped to generic JSON on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):  # type: ignore[override]
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())
