"""Parse PostgreSQL schema.sql and views.sql → db_table, db_view, db_column nodes."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ── Regex patterns ────────────────────────────────────────────────────────────

_RE_CREATE_TABLE = re.compile(
    r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(\w+)\s*\(", re.IGNORECASE
)
_RE_CREATE_VIEW = re.compile(
    r"CREATE\s+(?:OR REPLACE\s+)?VIEW\s+(\w+)\s+AS", re.IGNORECASE
)
_RE_CREATE_MATVIEW = re.compile(
    r"CREATE MATERIALIZED VIEW\s+(?:IF NOT EXISTS\s+)?(\w+)\s+AS", re.IGNORECASE
)
# Matches a column definition line: leading whitespace, identifier, data type
_RE_COLUMN = re.compile(
    r"^\s{2,8}([a-z_]\w*)\s+"
    r"((?:DOUBLE PRECISION|TIMESTAMP WITH TIME ZONE|TIMESTAMPTZ|CHARACTER VARYING"
    r"|TEXT|UUID|INTEGER|INT|BIGINT|BOOLEAN|BOOL|JSONB|JSON|FLOAT|REAL|SERIAL"
    r"|SMALLINT|NUMERIC|DATE|TIME|BYTEA)[\w\s()]*?)"
    r"(?:\s+(?:NOT NULL|DEFAULT|REFERENCES|PRIMARY KEY|UNIQUE|CHECK|\-\-).*)?$",
    re.IGNORECASE,
)
# Lines that are structural, not column definitions
_RE_SKIP_LINE = re.compile(
    r"^\s*(?:CONSTRAINT|PRIMARY KEY|UNIQUE|FOREIGN KEY|CHECK|--|/\*|\*|COMMENT)",
    re.IGNORECASE,
)
# Extract table references from view body
_RE_TABLE_REF = re.compile(
    r"(?:FROM|JOIN)\s+(\w+)", re.IGNORECASE
)


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class ColumnInfo:
    name: str
    data_type: str
    nullable: bool = True


@dataclass
class TableInfo:
    name: str
    columns: list[ColumnInfo] = field(default_factory=list)


@dataclass
class ViewInfo:
    name: str
    is_materialized: bool
    source_tables: list[str] = field(default_factory=list)  # tables referenced in SELECT


@dataclass
class SchemaResult:
    tables: list[TableInfo] = field(default_factory=list)
    views: list[ViewInfo] = field(default_factory=list)


# ── Parser ────────────────────────────────────────────────────────────────────

def parse_schema_sql(sql_text: str) -> list[TableInfo]:
    """Parse CREATE TABLE statements, returning table name + columns."""
    tables: list[TableInfo] = []
    lines = sql_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _RE_CREATE_TABLE.search(line)
        if m:
            table_name = m.group(1).lower()
            table = TableInfo(name=table_name)
            i += 1
            # Collect column lines until closing ");"
            while i < len(lines):
                col_line = lines[i]
                if col_line.strip().startswith(");"):
                    break
                if not _RE_SKIP_LINE.match(col_line):
                    col_match = _RE_COLUMN.match(col_line)
                    if col_match:
                        col_name = col_match.group(1).lower()
                        col_type = col_match.group(2).strip().upper()
                        nullable = "NOT NULL" not in col_line.upper()
                        table.columns.append(
                            ColumnInfo(name=col_name, data_type=col_type, nullable=nullable)
                        )
                i += 1
            if table.columns:
                tables.append(table)
                logger.debug("Parsed table %r with %d columns", table_name, len(table.columns))
        i += 1
    return tables


def parse_views_sql(sql_text: str) -> list[ViewInfo]:
    """Parse CREATE VIEW and CREATE MATERIALIZED VIEW statements."""
    views: list[ViewInfo] = []
    lines = sql_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]

        mat_match = _RE_CREATE_MATVIEW.search(line)
        view_match = _RE_CREATE_VIEW.search(line) if not mat_match else None

        if mat_match or view_match:
            match = mat_match or view_match
            assert match is not None
            view_name = match.group(1).lower()
            is_mat = mat_match is not None
            view = ViewInfo(name=view_name, is_materialized=is_mat)

            # Collect lines until we hit the next CREATE statement or semicolon on its own
            body_lines: list[str] = [line]
            i += 1
            while i < len(lines):
                next_line = lines[i]
                # End of view definition
                if (
                    re.match(r"^\s*;\s*$", next_line)
                    or re.match(r"^\s*CREATE\s+", next_line, re.IGNORECASE)
                    or re.match(r"^\s*COMMENT\s+ON", next_line, re.IGNORECASE)
                ):
                    break
                body_lines.append(next_line)
                i += 1

            body = "\n".join(body_lines)
            source_tables = list(
                {m.lower() for m in _RE_TABLE_REF.findall(body)}
            )
            # Filter out SQL keywords that look like table names
            _SQL_KEYWORDS = {"select", "where", "set", "as", "on", "and", "or", "not", "null"}
            view.source_tables = [t for t in source_tables if t not in _SQL_KEYWORDS]
            views.append(view)
            logger.debug(
                "Parsed %sview %r referencing %s",
                "materialized " if is_mat else "",
                view_name,
                view.source_tables,
            )
            continue  # don't increment i again below
        i += 1
    return views


def parse_full_schema(schema_sql: str, views_sql: str) -> SchemaResult:
    """Parse both schema.sql and views.sql into a unified SchemaResult."""
    tables = parse_schema_sql(schema_sql)
    views = parse_views_sql(views_sql)
    return SchemaResult(tables=tables, views=views)
