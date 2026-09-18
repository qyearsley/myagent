# Improvements

> **Status: audited 2026-09-18 against `main` @ `25f2df2`.** Migrated from the
> unversioned `~/hobby/IMPROVEMENTS.md`, which covered seven repos at once and
> had drifted; every claim below was re-checked on this date.

This file is the maintenance backlog: defects, debt, test gaps and doc drift.

## At a glance

1. There is no type checker — S · open
2. `google-genai` is pinned to a release from about April 2025 — S · blocked

## Working on these

- Run: `uv run main.py "<prompt>"` · Tests: `uv run pytest` (the real suite is
  `tests/`, nine files)
- CI: `.github/workflows/ci.yml`
- Public repo. Never commit a work hostname, address, tool name or ticket ID.

## 1. There is no type checker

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

## 2. `google-genai` is pinned to a release from about April 2025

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

- Renaming the four root `test_*.py` files to `demo_*.py` — declined 2026-09-18.
  They are boot.dev course files and the course names them that way; keeping the
  course's names is the point. They contain no assertions and are print-drivers,
  which is why `testpaths = ["tests"]` excludes them from collection and
  `pyproject.toml:37-40` excludes them from ruff with `./`-anchored entries. Do
  not re-propose; the name collision with three files in `tests/` is known and
  accepted.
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
  against 3.14 offline. Revisit with item 2.

## Not looked at

The agent's behaviour against the real Gemini API. Everything here is from
reading the code; **the test suite has not been run**, because the virtualenv
has no interpreter and PyPI is unreachable from here.

---

`S` under an hour · `M` half a day · `L` more, or needs a decision. State is
`open`, `decision owed`, or `blocked on <thing>`. Every claim carries its
evidence and a date; say so when something was not verified.
