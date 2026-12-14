# Evidence record

This file records verified project work. Unknown items are marked TODO rather than inferred.

## Stages

1. Built the initial Tkinter floating-lion app with chat, screenshot review, read-only Codex execution, recent context, and clear failure messages.
2. Verified the installed Codex CLI as `codex-cli 0.177.1`; `codex exec --help` exposed `-i/--image <FILE>...`.
3. Fixed subprocess argument handling by sending the prompt through UTF-8 stdin, resolving Codex with `shutil.which("codex")`, adding `--skip-git-repo-check`, and using read-only execution.
4. Fixed screen-capture flow to hide the lion before capture, restore it afterward, delete the temporary screenshot by default, and provide `--keep-screenshot` for debugging.
5. Measured a visible SQL screenshot request before and after low reasoning effort.
6. Added read-only DuckDB SQL checks, planted-problem and clean fixtures, a headless command, and automated tests.
7. Implemented a Tkinter interface redesign, then rolled it back to the prior single-window Canvas-lion/chat/SQL-controls layout at the user's request.

## Bugs fixed

- `--image` could consume a positional prompt; prompts now use stdin.
- Windows Codex lookup needed `shutil.which("codex")` so `codex.cmd` is found.
- Codex calls needed UTF-8 input/output and read-only repo-check bypass.
- The lion could appear in the screenshot; the window is hidden during capture.
- A diagnostic screenshot showed an empty Notepad editor alongside the non-empty SQL editor; the prompt now tells Codex to inspect all visible panes and ignore empty editors.
- Slow replies were addressed with `-c model_reasoning_effort="low"`.
- Greetings such as `hi` and `hey` now return locally without Codex.
- The UI reports elapsed thinking seconds.
- DuckDB 2.x rejected a prepared parameter inside `CREATE VIEW`; CSV paths are now safely quoted as SQL literals.

## Reply-time evidence

The same visible SQL screenshot/query was measured with two real Codex image-analysis calls:

- Before low reasoning effort: **11.4 seconds**.
- After `model_reasoning_effort="low"`: **11.1 seconds**.

The observed improvement was 0.3 seconds in that run; service/network latency was not separately measured.

## Model and execution settings

Verified from the Codex test output:

- Model: `gpt-5.6-luna`.
- Provider: `openai`.
- Before comparison: reasoning was `medium`.
- Current app setting: `-c model_reasoning_effort="low"`.
- Current execution flags: `--ephemeral`, `--skip-git-repo-check`, `-s read-only`, `--color never`.
- Prompts use UTF-8 subprocess input/output.

## Test evidence

The SQL test suite covers:

- duplicate join keys;
- NULLs in used columns;
- inconsistent text values;
- a clean dataset;
- a missing/empty CSV folder;
- malformed CSV input.

Latest verified result after the test expansion: **7 passed**.

## TODO / unknowns

- TODO: package into an installer or signed Windows executable.
- TODO: verify behavior across multiple Windows display-scaling settings and multi-monitor arrangements.
- TODO: record an authenticated Codex usage-limit response from a real account.
