# Contribution notes

## Project scope

DataCode Co-Pilot is a Windows desktop app written in Python. The UI is Tkinter-based. `datacode_copilot.py` owns the floating lion, chat, screenshot flow, and Codex subprocess. `sql_checks.py` owns read-only DuckDB analysis.

## Setup and verification

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python run_sql_checks.py sample_data\problems.sql sample_data\problems
```

Run the UI with:

```powershell
python datacode_copilot.py
```

## Safety requirements

- SQL checks must remain read-only: use an in-memory DuckDB connection and never write to the selected SQL, CSV, or containing folders.
- Screen capture must happen only after the user clicks **Check my screen**. Delete the temporary screenshot by default.
- Codex must run with `--skip-git-repo-check`, `-s read-only`, UTF-8 subprocess I/O, and the configured low reasoning effort.
- Keep the Tkinter event loop responsive by running Codex and DuckDB work off the UI thread.
- Preserve clear error messages for missing Codex, timeouts, usage limits, missing CSVs, and bad CSVs.

## Change boundaries

Keep SQL-analysis behavior and its tests stable when making UI-only changes. Add or update tests when changing parsing or finding semantics. Do not add bundled artwork that copies an existing character; the current app draws its lion in code.
