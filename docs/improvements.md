# Improvements

> **Status: audited 2026-09-18 against `main` @ `25f2df2`.** Migrated from the
> unversioned `~/hobby/IMPROVEMENTS.md`, which covered seven repos at once and
> had drifted; every claim below was re-checked on this date.

This file is the maintenance backlog: defects, debt, test gaps and doc drift.

## At a glance

1. The four root `test_*.py` files are not tests — S · open
2. There is no type checker — S · open
3. `google-genai` is pinned to a release from about April 2025 — S · blocked

## Working on these

- Run: `uv run main.py "<prompt>"` · Tests: `uv run pytest` (the real suite is
  `tests/`, nine files)
- CI: `.github/workflows/ci.yml`
- Public repo. Never commit a work hostname, address, tool name or ticket ID.

## 1. The four root `test_*.py` files are not tests

**S · open**

`test_get_file_content.py`, `test_get_files_info.py`, `test_run_python_file.py`
and `test_write_file.py` at the repo root are boot.dev print-drivers: they run a
function and print the result, with no assertions. They share a name pattern —
and three of them share a filename — with the real suite in `tests/`.

They are already excluded from pytest collection (`testpaths = ["tests"]`) and
from ruff, but the name still misleads. Renaming them `demo_*.py` ends it. Their
fixtures (`calculator/lorem.txt`, `calculator/pkg/morelorem.txt`) are live —
deleting those breaks the scripts.

_Checked 2026-09-18: the four files are at the repo root; `testpaths = ["tests"]`
is at `pyproject.toml:22`; `tests/` holds nine test files._

## 2. There is no type checker

**S · open, attempted 2026-09-18**

`pyrightconfig.json` was deleted because it configured a tool that was not a
dependency and that nothing ran. Nothing replaced it. Adding mypy properly is
`uv add --dev mypy`, a `[tool.mypy]` block, and one workflow line.

Attempted 2026-09-18 and stopped: PyPI was unreachable, so mypy could not be
installed and the config could not be run. Adding an unrunnable gate is the
exact failure this repo has already had once — `extend-exclude` silently
swallowing the whole test suite — so the config was not written blind. Do this
with network, and expect to spend the time on the errors rather than the setup.

_Checked 2026-09-18: no `mypy` or `pyright` in `pyproject.toml` or
`.github/workflows/`. `uv sync` fails with a tunnel error reaching
`files.pythonhosted.org`._

## 3. `google-genai` is pinned to a release from about April 2025

**S · blocked on network**

`pyproject.toml:8` pins `google-genai==1.12.1`, which is many releases behind.
`python-dotenv==1.1.0` is pinned beside it. The 2026-09 pass could not reach
PyPI from the sandbox it ran in, so neither was checked.

Run `uv lock --upgrade` and let CI say what breaks. Worth doing before trusting
the two `gemini.py` tests: they were last verified against a stand-in for
`google.genai.types` on `PYTHONPATH`, not the real SDK.

_Version currency not verified. The pins were read from `pyproject.toml` on
2026-09-18; the SDK-versus-stand-in caveat is carried from 2026-09-05._

## Settled

- The lint config excluded the real test suite — landed `25f2df2`.
  `extend-exclude = ["test_*.py"]` matches every path segment, so it swallowed
  the whole `tests/` directory and four test files landed somewhere nothing
  checked, hiding thirteen findings. The entries are now anchored with `./`, and
  a comment at `pyproject.toml:37-40` records why.
- No tests — landed 2026-09-05: 117 tests, up from 52, plus CI.
- The tool set was four parallel structures — landed 2026-09-05: it is one table.
- A listing of `pkg` told the model it was the working directory — landed
  2026-09-05.
- Non-interactive stdin killed the agent at the first mutating tool — landed
  2026-09-05.
- An empty `.venv`, left behind by a `uv sync --python 3.14` that failed on the
  download — **still broken, correcting an earlier note in this file.**
  `.venv/bin` holds the activate scripts and no interpreter, so `uv run` cannot
  run anything here. The 2026-09-18 migration recorded this as resolved on the
  evidence that `.venv/lib` exists; that was the wrong thing to look at. One
  `uv sync` with network fixes it.
- Python floor stays at `>=3.13` — the pinned dependencies could not be resolved
  against 3.14 offline. Revisit with item 3.

## Not looked at

The agent's behaviour against the real Gemini API. Everything here is from
reading the code; **the test suite has not been run**, because the virtualenv
has no interpreter and PyPI is unreachable from here.

---

**Conventions**

- Size: `S` under an hour · `M` half a day · `L` more, or needs a design
  decision.
- State: `open` · `decision owed` · `blocked on <thing>`.
- `## At a glance` is the only place an item is restated. Renumber it in the same
  edit that renumbers a section.
- Every claim carries a `_Checked:_` line. If you change a claim, change its
  evidence. Say when something was not verified.
