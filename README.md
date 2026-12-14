# DataCode Co-Pilot

DataCode Co-Pilot is a Windows Python/Tkinter desktop companion with a draggable, always-on-top cartoon lion. Clicking the lion opens the single-window chat and local SQL-check controls.

## Setup

Use Python 3.12 or newer, then install the project dependencies:

```powershell
python -m pip install -r requirements.txt
```

The app also expects the Codex CLI on `PATH` for chat and screen review:

```powershell
codex --version
codex exec --help
```

## Run the app

```powershell
python datacode_copilot.py
```

The lion is drawn with Tkinter Canvas primitives. Click it to open the chat panel. **Ask** sends a read-only request to Codex; **Check my screen** captures one screenshot only after clicking, attaches it to Codex, and deletes the temporary image afterward. Use `--keep-screenshot` only for debugging; it prints and retains the temporary path.

```powershell
python datacode_copilot.py --keep-screenshot
```

Simple greetings such as `hi` and `hey` are answered locally without Codex. Recent chat turns are included in follow-ups. The app runs Codex in a worker thread, uses UTF-8 subprocess I/O, `--ephemeral`, `--skip-git-repo-check`, `-s read-only`, and `-c model_reasoning_effort="low"`.

## Run SQL checks without the UI

The headless command reads a SQL file and the CSVs in a folder using an in-memory DuckDB database. It never modifies the inputs and does not call Codex:

```powershell
python run_sql_checks.py sample_data\problems.sql sample_data\problems
```

It reports duplicate equality-join keys, NULLs in referenced columns, and inconsistent text values, including severity, affected row/key counts, up to three examples, and suggested fixes.

## Tests

```powershell
python -m pytest -q
```

The planted-problem and clean fixtures are under `sample_data/`. Tests cover each finding type and missing/malformed CSV input.

## Files

- `datacode_copilot.py` — Tkinter app and Codex integration.
- `sql_checks.py` — read-only DuckDB analysis.
- `run_sql_checks.py` — headless SQL-check command.
- `tests/` — automated SQL-check tests.
- `EVIDENCE.md` — verified development and test record.
