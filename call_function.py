from collections.abc import Callable
from dataclasses import dataclass
import os

from google.genai import types
from google.genai.types import Content, Part

import config
from functions.edit_file import edit_file, schema_edit_file
from functions.get_file_content import get_file_content, schema_get_file_content
from functions.get_files_info import get_files_info, schema_get_files_info
from functions.run_bash_command import run_bash_command, schema_run_bash_command
from functions.run_python_file import run_python_file, schema_run_python_file
from functions.search_files import schema_search_files, search_files
from functions.write_file import schema_write_file, write_file


def _truncate(s, max_len=60):
    """Truncate a string for display, adding ellipsis if needed.

    Multi-line strings show only the first line with a count of remaining lines,
    which is more readable than showing literal \\n characters.
    """
    lines = s.split("\n")
    first_line = lines[0]
    if len(lines) > 1:
        first_line += f" (+{len(lines) - 1} lines)"
    if len(first_line) > max_len:
        return first_line[:max_len] + "..."
    return first_line


def describe_call(name, args):
    """Return a short, human-readable summary of a tool call.

    Real agents always show the user what they're doing — not the raw
    function signature, but a concise description like "Reading main.py".
    Each tool has a different "interesting" argument to surface.
    """
    match name:
        case "get_file_content":
            return f"Reading {args.get('file_path', '?')}"
        case "get_files_info":
            directory = args.get("directory", ".")
            abs_path = os.path.abspath(os.path.join(config.WORKING_DIRECTORY, directory))
            return f"Listing files in {abs_path}"
        case "write_file":
            content = args.get("content", "")
            return f"Writing {args.get('file_path', '?')} ({len(content)} chars)"
        case "edit_file":
            old = _truncate(args.get("old_string", ""))
            new = _truncate(args.get("new_string", ""))
            return f"Editing {args.get('file_path', '?')}: '{old}' -> '{new}'"
        case "run_python_file":
            parts = [f"Running {args.get('file_path', '?')}"]
            if args.get("args"):
                parts.append(f"with args {args['args']}")
            return " ".join(parts)
        case "run_bash_command":
            return f"Running: {args.get('command', '?')}"
        case "search_files":
            path = args.get("path", ".")
            return f"Searching for '{args.get('pattern', '?')}' in {path}"
        case _:
            return f"Calling {name}"


def confirm() -> tuple[bool, str | None]:
    """Prompt the user to approve a mutating action. Default is yes.

    On denial, asks what the user wants instead so the model can adjust
    rather than blindly retrying or moving on.

    With no one to ask -- piped stdin, a cron job, anything non-interactive --
    the action is refused rather than allowed, and the refusal explains itself
    to the model. Both of the alternatives are worse: raising `EOFError` killed
    the agent mid-task at the first mutating tool, and defaulting to yes would
    make a confirmation prompt something a pipe can silently remove. `--yes` is
    the way to say you meant it.

    Returns:
        `(allowed, feedback)`. `feedback` is None when allowed, or when the user
        offers no alternative.
    """
    try:
        answer = input("  Allow? [Y/n] ").strip().lower()
    except EOFError:
        print("  (no input available -- refused; pass --yes to allow without asking)")
        return False, "No one was available to confirm. Re-run with --yes to allow this."
    if answer in ("", "y", "yes"):
        return True, None
    try:
        feedback = input("  What should I do instead? (Enter to skip) ").strip()
    except EOFError:
        return False, None
    return False, feedback if feedback else None


def summarize_result(name, result):
    """Return a brief one-line summary of a tool call's result."""
    if not isinstance(result, str):
        result = str(result)
    first_line = result.split("\n")[0]
    total_lines = result.count("\n") + 1
    if first_line.startswith("Error"):
        return first_line
    match name:
        case "get_file_content":
            return f"{total_lines} lines"
        case "get_files_info":
            return f"{total_lines} items"
        case "search_files":
            return f"{total_lines} matches" if total_lines > 1 else first_line
        case "edit_file" | "write_file":
            return first_line
        case "run_bash_command" | "run_python_file":
            if total_lines > 1:
                return f"{first_line} (+{total_lines - 1} lines)"
            return first_line
        case _:
            return _truncate(result)


@dataclass(frozen=True)
class Tool:
    """One tool the model can call.

    Attributes:
        name: What the model calls it. Must match the schema's own name.
        run: The Python function behind it.
        schema: The declaration the model reads to decide when to call it.
        mutating: Whether it changes anything, and so needs confirmation.
    """

    name: str
    run: Callable[..., str]
    schema: types.FunctionDeclaration
    mutating: bool


# Every tool, in the order the model sees them: read-only first, then the ones
# that change something.
#
# One table rather than four parallel structures. There used to be a
# `function_map()` dict, a `list_functions()` list, a `NEEDS_CONFIRMATION` set
# and the import block above, with nothing keeping them in step -- and the two
# lists were even in different orders, so a missing entry was hard to spot by
# eye. Each omission failed differently and silently: a tool missing from the
# schema list was invisible to the model, and one missing from the
# confirmation set lost its prompt and ran unasked. Adding a tool is now one
# import and one row.
TOOLS: tuple[Tool, ...] = (
    Tool("get_files_info", get_files_info, schema_get_files_info, mutating=False),
    Tool("get_file_content", get_file_content, schema_get_file_content, mutating=False),
    Tool("search_files", search_files, schema_search_files, mutating=False),
    Tool("edit_file", edit_file, schema_edit_file, mutating=True),
    Tool("run_bash_command", run_bash_command, schema_run_bash_command, mutating=True),
    Tool("run_python_file", run_python_file, schema_run_python_file, mutating=True),
    Tool("write_file", write_file, schema_write_file, mutating=True),
)

# Built once at import rather than rebuilt on every dispatch.
TOOLS_BY_NAME: dict[str, Tool] = {tool.name: tool for tool in TOOLS}


def list_functions() -> list[types.FunctionDeclaration]:
    """The schema declarations that tell the model what tools exist."""
    return [tool.schema for tool in TOOLS]


def _tool_response(name: str, payload: dict) -> Content:
    """Wrap a payload as the "tool" message the Gemini API expects.

    Every exit from `call_function` returns one of these -- an unknown tool, a
    refusal, or a result -- and building it by hand three times was three
    chances to get the role or the nesting wrong.
    """
    return Content(role="tool", parts=[Part.from_function_response(name=name, response=payload)])


def call_function(function_call, verbose=False, auto_confirm=False) -> Content:
    """Dispatch a model-requested function call to the actual Python implementation.

    This is the bridge between the LLM and real code execution. The model
    returns a function name + arguments; we look up the matching Python
    function and invoke it, then wrap the result back into a format the
    model can consume in the next turn.

    Args:
        function_call: The call the model asked for.
        verbose: Unused here; kept because `main.py` passes it positionally.
        auto_confirm: Skip the confirmation prompt for mutating tools. Required
            for non-interactive use -- see `confirm`.

    Returns:
        A "tool" message carrying the result, or an error, or a refusal.
    """
    function_name = function_call.name or ""
    tool = TOOLS_BY_NAME.get(function_name)
    if tool is None:
        return _tool_response(function_name, {"error": f"Unknown function: {function_name}"})

    args = dict(function_call.args) if function_call.args else {}
    # Always print a human-readable summary of what the tool is doing.
    print(f"  {describe_call(function_name, args)}")

    # Ask for confirmation before mutating actions.
    if tool.mutating and not auto_confirm:
        allowed, feedback = confirm()
        if not allowed:
            denial = "User denied this action."
            if feedback:
                denial += f" User feedback: {feedback}"
            return _tool_response(function_name, {"result": denial})

    # Sandbox: every tool operates within a fixed working directory so the
    # model can't access files outside the permitted area.
    args["working_directory"] = config.WORKING_DIRECTORY

    function_result = tool.run(**args)

    # Always show a brief summary of what the tool returned.
    print(f"    -> {summarize_result(function_name, function_result)}")

    return _tool_response(function_name, {"result": function_result})
