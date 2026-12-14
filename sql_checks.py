"""Read-only DuckDB checks for SQL files backed by a folder of CSV files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import duckdb
except ImportError:  # pragma: no cover - exercised by the UI error path
    duckdb = None  # type: ignore[assignment]


@dataclass(frozen=True)
class CheckFinding:
    kind: str
    severity: str
    table: str
    column: str
    row_count: int
    examples: tuple[str, ...]
    suggested_fix: str


def _identifier(value: str) -> str:
    """Return a safe DuckDB identifier for a CSV stem/view name."""
    return re.sub(r"[^A-Za-z0-9_]", "_", value).lower()


def _sql_references(sql: str) -> tuple[dict[str, str], set[tuple[str, str]], list[tuple[str, str]]]:
    """Extract table aliases, qualified column references, and join keys.

    This deliberately handles ordinary analyst SQL (FROM/JOIN aliases and
    qualified columns) without trying to be a full SQL parser.
    """
    aliases: dict[str, str] = {}
    table_pattern = re.compile(
        r"\b(?:from|join)\s+([\w\".`-]+)(?:\s+(?:as\s+)?([A-Za-z_]\w*))?",
        re.IGNORECASE,
    )
    for match in table_pattern.finditer(sql):
        table = _identifier(match.group(1).strip('"`').split(".")[-1])
        alias = (match.group(2) or table).lower()
        if alias.lower() not in {"on", "where", "join", "left", "right", "inner", "outer", "full", "group", "order"}:
            aliases[alias] = table
            aliases[table] = table

    references: set[tuple[str, str]] = set()
    for alias, column in re.findall(r"\b([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)\b", sql):
        table = aliases.get(alias.lower(), _identifier(alias))
        references.add((table, column.lower()))

    joins: list[tuple[str, str]] = []
    for left_alias, left_col, right_alias, right_col in re.findall(
        r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)",
        sql,
        re.IGNORECASE,
    ):
        left_table = aliases.get(left_alias.lower(), _identifier(left_alias))
        right_table = aliases.get(right_alias.lower(), _identifier(right_alias))
        joins.extend([(left_table, left_col.lower()), (right_table, right_col.lower())])
        references.update(joins[-2:])
    return aliases, references, joins


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _examples(con: Any, query: str) -> tuple[str, ...]:
    rows = con.execute(query).fetchall()
    return tuple(str(row[0]) for row in rows[:3])


def analyze_sql_file(sql_path: str | Path, csv_folder: str | Path) -> list[CheckFinding]:
    """Analyze CSV-backed SQL references without writing to either input path."""
    if duckdb is None:
        raise RuntimeError("DuckDB is required. Install it with: python -m pip install duckdb")
    sql_file = Path(sql_path)
    csv_dir = Path(csv_folder)
    sql = sql_file.read_text(encoding="utf-8")
    csv_files = sorted(csv_dir.glob("*.csv"))
    if not csv_files:
        raise ValueError(f"No CSV files found in {csv_dir}")

    _, references, joins = _sql_references(sql)
    con = duckdb.connect(database=":memory:")
    findings: list[CheckFinding] = []
    try:
        views: dict[str, Path] = {}
        for csv_file in csv_files:
            view = _identifier(csv_file.stem)
            views[view] = csv_file
            # CREATE VIEW is in-memory only; source CSV files are never changed.
            con.execute(
                f"CREATE VIEW {_quote_identifier(view)} AS SELECT * FROM read_csv_auto({_quote_literal(str(csv_file))})",
            )

        # Use join columns plus qualified SQL references. If SQL is unqualified,
        # scanning all text columns is safer than silently missing a problem.
        used: set[tuple[str, str]] = {
            (table, column) for table, column in references if table in views
        }
        for table, column in joins:
            if table in views:
                used.add((table, column))
        # Also resolve ordinary unqualified references, e.g. SELECT region
        # FROM customers. A matching column name is conservative and read-only.
        for table in views:
            for column, _ in con.execute(
                "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ?",
                [table],
            ).fetchall():
                if re.search(rf"\b{re.escape(column)}\b", sql, re.IGNORECASE):
                    used.add((table, column.lower()))

        for table, column in sorted(used):
            table_sql = _quote_identifier(table)
            col_sql = _quote_identifier(column)
            exists = con.execute(
                "SELECT COUNT(*) FROM information_schema.columns WHERE table_name = ? AND lower(column_name) = ?",
                [table, column.lower()],
            ).fetchone()[0]
            if not exists:
                continue
            null_count = con.execute(
                f"SELECT COUNT(*) FROM {table_sql} WHERE {col_sql} IS NULL"
            ).fetchone()[0]
            if null_count:
                findings.append(CheckFinding(
                    "NULL values", "high" if (table, column) in joins else "medium",
                    table, column, int(null_count), ("NULL",),
                    f"Filter or impute NULLs in {table}.{column}; for joins, decide whether unmatched rows should be retained.",
                ))

        # A duplicate on either side of an equality join is worth surfacing;
        # the examples are the actual key values, capped at three.
        for table, column in joins:
            if table not in views:
                continue
            col_sql = _quote_identifier(column)
            dup_count = con.execute(
                f"SELECT COALESCE(SUM(n), 0) FROM (SELECT COUNT(*) AS n FROM {_quote_identifier(table)} WHERE {col_sql} IS NOT NULL GROUP BY {col_sql} HAVING COUNT(*) > 1)"
            ).fetchone()[0]
            if dup_count:
                examples = _examples(con, f"SELECT CAST({col_sql} AS VARCHAR) FROM {_quote_identifier(table)} WHERE {col_sql} IS NOT NULL GROUP BY {col_sql} HAVING COUNT(*) > 1 ORDER BY CAST({col_sql} AS VARCHAR) LIMIT 3")
                findings.append(CheckFinding(
                    "Duplicate join keys", "high", table, column, int(dup_count), examples,
                    f"Deduplicate {table}.{column} or aggregate to one row per key before joining to prevent row multiplication.",
                ))

        # Scan text columns referenced by SQL. A normalized value with >1 raw
        # spelling indicates casing/whitespace drift such as 'North'/'north '.
        text_targets = used or set()
        if not text_targets:
            for table in views:
                for column, dtype in con.execute(
                    "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ?",
                    [table],
                ).fetchall():
                    if "CHAR" in dtype.upper() or "TEXT" in dtype.upper():
                        text_targets.add((table, column.lower()))
        for table, column in sorted(text_targets):
            col_info = con.execute(
                "SELECT data_type FROM information_schema.columns WHERE table_name = ? AND lower(column_name) = ?",
                [table, column.lower()],
            ).fetchone()
            if not col_info or not ("CHAR" in col_info[0].upper() or "TEXT" in col_info[0].upper()):
                continue
            col_sql = _quote_identifier(column)
            inconsistent = con.execute(
                f"SELECT COUNT(*) FROM {_quote_identifier(table)} WHERE {col_sql} IS NOT NULL AND lower(trim(CAST({col_sql} AS VARCHAR))) IN (SELECT lower(trim(CAST({col_sql} AS VARCHAR))) AS norm FROM {_quote_identifier(table)} WHERE {col_sql} IS NOT NULL GROUP BY norm HAVING COUNT(DISTINCT CAST({col_sql} AS VARCHAR)) > 1)"
            ).fetchone()[0]
            if inconsistent:
                examples = _examples(con, f"SELECT CAST({col_sql} AS VARCHAR) FROM {_quote_identifier(table)} WHERE {col_sql} IS NOT NULL GROUP BY {col_sql} ORDER BY CAST({col_sql} AS VARCHAR) LIMIT 3")
                findings.append(CheckFinding(
                    "Inconsistent text", "medium", table, column, int(inconsistent), examples,
                    f"Normalize {table}.{column} with TRIM and a consistent case before joining, grouping, or filtering.",
                ))
    finally:
        con.close()
    return findings


def format_findings(findings: list[CheckFinding]) -> str:
    if not findings:
        return "SQL checks: CLEAN — no duplicate join keys, NULLs in used columns, or inconsistent text values found."
    lines = [f"SQL checks: {len(findings)} finding(s)"]
    for index, finding in enumerate(findings, 1):
        examples = ", ".join(finding.examples[:3]) or "none"
        lines.extend([
            f"{index}. [{finding.severity.upper()}] {finding.kind}: {finding.table}.{finding.column}",
            f"   Rows/keys: {finding.row_count} | Examples (up to 3): {examples}",
            f"   Suggested fix: {finding.suggested_fix}",
        ])
    return "\n".join(lines)
