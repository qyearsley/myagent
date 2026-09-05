# myagent

A minimal AI coding agent that demonstrates the **agentic loop** pattern: the LLM can call tools (read files, edit code, run commands), see the results, and iterate until the task is done.

Built with Python and the Gemini API as a course project for [boot.dev](https://www.boot.dev/). Small enough to read end-to-end, complete enough to actually use.

## How It Works

```
User prompt
    ↓
┌─→ LLM generates response
│       ├─ Text only → print and done
│       └─ Tool calls → execute tools, feed results back
└───────────────────────────────────────────────────────┘
```

The loop runs until the model produces a final text response or hits the iteration limit (20).

## Tools

| Tool               | Description                              |
| ------------------ | ---------------------------------------- |
| `get_files_info`   | List files in a directory                |
| `get_file_content` | Read a file                              |
| `search_files`     | Find files containing a literal substring |
| `edit_file`        | Replace a specific string in a file      |
| `write_file`       | Create or overwrite a file               |
| `run_python_file`  | Execute a Python script                  |
| `run_bash_command` | Run a shell command                      |

Four tools change something and ask first unless `--yes` is passed:
`edit_file`, `write_file`, `run_python_file`, `run_bash_command`. The other
three are read-only and run without asking. Which is which is one column of the
`TOOLS` table in [`call_function.py`](call_function.py) — one row per tool,
carrying its name, its function, its schema and whether it mutates, so a tool
cannot be half-registered.

**`--yes` is effectively required for non-interactive use.** With no stdin to
read — a pipe, a cron job — the confirmation prompt has no one to ask, so it
refuses and tells the model why. That is better than the two alternatives:
raising `EOFError` used to kill the agent at the first mutating tool, and
defaulting to yes would make a confirmation prompt something a pipe silently
removes.

All file tools are sandboxed to the working directory.

`run_bash_command` is the exception: it takes a command string rather than a path, so sandboxing is limited to setting the subprocess `cwd`. The command itself can still reach outside the working directory, which is why confirmation matters for it.

## Setup

Requires Python 3.13+ and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
uv sync                          # install dependencies
echo "GEMINI_API_KEY=..." > .env # add your API key
```

## Usage

```bash
uv run main.py                            # interactive REPL
uv run main.py "find and fix the bug"     # single-shot
uv run main.py -d ./myproject "run tests" # point at a directory
uv run main.py -m gemini-2.5-pro "..."    # use a different model
uv run main.py -vy "..."                  # verbose + auto-confirm
echo "..." | uv run main.py -y "task"     # non-interactive: -y is required
```

## Project Structure

```
main.py           – Entry point and agentic loop
gemini.py         – Gemini API client setup
call_function.py  – Tool dispatch and confirmation flow
prompts.py        – System prompt
config.py         – Defaults (max iterations, max file chars)
pyproject.toml    – Project metadata and dependencies
functions/        – Tool implementations
  helpers.py      – Path validation, subprocess runner, error handling
  search_files.py, get_file_content.py, edit_file.py, ...
tests/            – Unit tests (see Development below)
calculator/       – Sample project the agent can work on
```

## Development

```bash
uv run pytest        # Run tests
uv run ruff check .  # Lint
uv run ruff format . # Format
```

All of these run on every push and every pull request; see
[`.github/workflows/ci.yml`](.github/workflows/ci.yml). No API key is needed —
nothing in the suite calls Gemini.

[`tests/`](tests/) covers the sandbox boundary in
[`test_sandbox.py`](tests/test_sandbox.py) — path traversal, absolute paths,
symlinks out of the working directory, and name-prefix collisions, both directly
against `validate_path` and through each tool — plus the file tools' contracts
(`edit_file`'s exactly-one-occurrence rule, `get_file_content` truncation,
`search_files` pruning and result cap).

[`test_call_function.py`](tests/test_call_function.py) covers the dispatcher:
the confirmation flow including a denial with feedback, the sandbox being
injected over anything the model sent, and the `TOOLS` table's own consistency —
that every tool is reachable by the name its schema declares, and that the
mutating set is the one we mean. That last block is the check the old
arrangement could not have: the tool set lived in four parallel structures with
nothing keeping them in step, and every way of getting it wrong failed silently.
[`test_run_bash_command.py`](tests/test_run_bash_command.py) pins the most
dangerous tool, including that its sandbox really is only a `cwd`.

There is no type checker. There used to be a `pyrightconfig.json`, but pyright
was not a dev dependency and nothing ran it, so it only took effect if a
contributor happened to have a pyright-backed editor. Adding one properly —
`uv add --dev mypy`, a `[tool.mypy]` block, and a line in the workflow — is the
obvious next step; a config file for a tool nobody runs was not.

The `test_*.py` scripts at the repo root and in `calculator/` are boot.dev
exercise drivers that print output rather than assert. They're kept as they were
written and excluded from collection via `testpaths` in `pyproject.toml`.
