"""Run DataCode's read-only SQL checks without starting the Tkinter UI."""

from __future__ import annotations

import argparse
from pathlib import Path

from sql_checks import analyze_sql_file, format_findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DataCode Co-Pilot SQL checks without the UI")
    parser.add_argument("sql_file", type=Path, help="SQL file to inspect")
    parser.add_argument("csv_folder", type=Path, help="folder containing the referenced CSV files")
    args = parser.parse_args()
    try:
        print(format_findings(analyze_sql_file(args.sql_file, args.csv_folder)))
    except Exception as exc:
        parser.exit(1, f"SQL checks failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
