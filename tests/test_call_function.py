"""Tests for the dispatcher: the bridge between the model and real code.

`call_function.py` had no tests at all, which is where the four-parallel-lists
problem came from -- nothing checked that a tool present in one structure was
present in the others, and each omission failed differently and silently. The
first block below is the check that would have caught any of them.

The whole file monkeypatches `input`, because `confirm` reads it and pytest
gives a test no stdin.
"""

import dataclasses

import pytest

import call_function
from call_function import (
    TOOLS,
    TOOLS_BY_NAME,
    Tool,
    _tool_response,
    describe_call,
    list_functions,
    summarize_result,
)
from call_function import (
    call_function as dispatch,
)
import config


class FakeCall:
    """The shape `call_function` reads off a model's function call."""

    def __init__(self, name, args=None):
        self.name = name
        self.args = args or {}


@pytest.fixture(autouse=True)
def sandbox_cwd(tmp_path, monkeypatch):
    """Point the tools at a throwaway directory, never the real repo.

    `config.WORKING_DIRECTORY` is module-level mutable state that `main.py` sets
    once at startup, so a test that forgot this would let a mutating tool write
    into the checkout.
    """
    (tmp_path / "hello.txt").write_text("hello\n")
    monkeypatch.setattr(config, "WORKING_DIRECTORY", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def no_stdin(monkeypatch):
    """Refuse to let a test reach the real `input`. Each test opts in below."""

    def explode(prompt=""):
        raise AssertionError(f"unexpected prompt: {prompt!r}")

    monkeypatch.setattr("builtins.input", explode)


def answer(monkeypatch, *responses):
    """Queue replies for successive `input` calls."""
    queue = list(responses)
    monkeypatch.setattr("builtins.input", lambda prompt="": queue.pop(0))


def payload(content):
    """The response dict out of a tool message."""
    return content.parts[0].function_response.response


class TestTheToolTable:
    """One table, so a tool cannot be half-registered.

    Every failure this block catches used to be silent: a tool missing from the
    schema list was invisible to the model, and one missing from the
    confirmation set ran without asking.
    """

    def test_every_tool_is_reachable_by_the_name_the_model_uses(self):
        assert set(TOOLS_BY_NAME) == {tool.name for tool in TOOLS}
        assert len(TOOLS_BY_NAME) == len(TOOLS)

    def test_every_tool_declares_a_schema_under_its_own_name(self):
        # A schema whose name disagrees with the table's is the exact bug the
        # two out-of-order lists made easy: the model calls what the schema
        # says, and the dispatcher looks up what the table says.
        for tool in TOOLS:
            assert tool.schema.name == tool.name

    def test_every_tool_is_callable(self):
        for tool in TOOLS:
            assert callable(tool.run)

    def test_list_functions_offers_every_tool_exactly_once(self):
        names = [schema.name for schema in list_functions()]
        assert sorted(names) == sorted(tool.name for tool in TOOLS)

    def test_the_tools_that_change_things_are_the_ones_we_mean(self):
        # The deliberate pin. Adding a tool has to touch this line, which is
        # the point: whether it is mutating is the one decision that cannot be
        # inferred from the code.
        mutating = {tool.name for tool in TOOLS if tool.mutating}
        assert mutating == {"write_file", "edit_file", "run_python_file", "run_bash_command"}

    def test_read_only_tools_are_the_rest(self):
        read_only = {tool.name for tool in TOOLS if not tool.mutating}
        assert read_only == {"get_files_info", "get_file_content", "search_files"}

    def test_the_table_cannot_be_edited_by_accident(self):
        assert isinstance(TOOLS, tuple)
        # `frozen=True` on the dataclass, so this is the exception it raises.
        with pytest.raises(dataclasses.FrozenInstanceError):
            TOOLS[0].name = "something else"


class TestDispatch:
    def test_an_unknown_tool_comes_back_as_an_error_rather_than_a_crash(self):
        result = dispatch(FakeCall("no_such_tool"))
        assert "Unknown function" in payload(result)["error"]

    def test_a_call_with_no_name_at_all_is_handled(self):
        assert "error" in payload(dispatch(FakeCall(None)))

    def test_a_read_only_tool_runs_without_asking(self, sandbox_cwd):
        # `no_stdin` makes any prompt an immediate failure, so this asserts the
        # absence of a prompt as well as the result.
        result = dispatch(FakeCall("get_files_info", {"directory": "."}))
        assert "hello.txt" in payload(result)["result"]

    def test_a_mutating_tool_asks_first(self, monkeypatch, sandbox_cwd):
        answer(monkeypatch, "y")
        dispatch(FakeCall("write_file", {"file_path": "new.txt", "content": "x"}))
        assert (sandbox_cwd / "new.txt").read_text() == "x"

    def test_auto_confirm_skips_the_prompt(self, sandbox_cwd):
        dispatch(
            FakeCall("write_file", {"file_path": "new.txt", "content": "x"}),
            auto_confirm=True,
        )
        assert (sandbox_cwd / "new.txt").read_text() == "x"

    def test_a_refusal_does_not_run_the_tool(self, monkeypatch, sandbox_cwd):
        answer(monkeypatch, "n", "")
        result = dispatch(FakeCall("write_file", {"file_path": "new.txt", "content": "x"}))
        assert not (sandbox_cwd / "new.txt").exists()
        assert payload(result)["result"] == "User denied this action."

    def test_a_refusal_passes_the_user_s_alternative_back_to_the_model(
        self, monkeypatch, sandbox_cwd
    ):
        # The whole reason the second prompt exists: the model should adjust
        # rather than retry the same thing.
        answer(monkeypatch, "n", "write it to other.txt instead")
        result = dispatch(FakeCall("write_file", {"file_path": "new.txt", "content": "x"}))
        assert "write it to other.txt instead" in payload(result)["result"]

    def test_the_tool_never_sees_a_working_directory_the_model_chose(
        self, monkeypatch, sandbox_cwd
    ):
        # The sandbox is injected over anything the model sent. A model that
        # passed its own `working_directory` would otherwise pick the sandbox.
        seen = {}
        monkeypatch.setitem(
            TOOLS_BY_NAME,
            "get_files_info",
            Tool(
                "get_files_info",
                lambda **kwargs: seen.update(kwargs) or "ok",
                TOOLS_BY_NAME["get_files_info"].schema,
                mutating=False,
            ),
        )
        dispatch(FakeCall("get_files_info", {"working_directory": "/etc"}))
        assert seen["working_directory"] == str(sandbox_cwd)

    def test_every_return_is_a_tool_message_with_one_part(self, monkeypatch, sandbox_cwd):
        answer(monkeypatch, "n", "")
        for call in (
            FakeCall("no_such_tool"),
            FakeCall("get_files_info", {"directory": "."}),
            FakeCall("write_file", {"file_path": "a.txt", "content": "x"}),
        ):
            result = dispatch(call)
            assert result.role == "tool"
            assert len(result.parts) == 1


class TestConfirm:
    """Non-interactive stdin used to kill the agent at the first mutating tool."""

    @pytest.mark.parametrize("reply", ["", "y", "Y", "yes", "  YES  "])
    def test_an_affirmative_allows_it(self, monkeypatch, reply):
        answer(monkeypatch, reply)
        assert call_function.confirm() == (True, None)

    def test_anything_else_denies_it(self, monkeypatch):
        answer(monkeypatch, "n", "")
        assert call_function.confirm() == (False, None)

    def test_a_denial_carries_the_feedback(self, monkeypatch):
        answer(monkeypatch, "no", "do X instead")
        assert call_function.confirm() == (False, "do X instead")

    def test_no_stdin_at_all_refuses_rather_than_raising(self, monkeypatch):
        def eof(prompt=""):
            raise EOFError

        monkeypatch.setattr("builtins.input", eof)
        allowed, feedback = call_function.confirm()
        assert allowed is False
        assert "--yes" in feedback

    def test_stdin_ending_mid_denial_still_denies(self, monkeypatch):
        replies = iter(["n"])

        def maybe(prompt=""):
            try:
                return next(replies)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", maybe)
        assert call_function.confirm() == (False, None)


class TestToolResponse:
    def test_wraps_a_payload_as_a_tool_message(self):
        content = _tool_response("thing", {"result": "ok"})
        assert content.role == "tool"
        assert content.parts[0].function_response.name == "thing"
        assert content.parts[0].function_response.response == {"result": "ok"}


class TestDescribeCall:
    """What the user sees before a tool runs. The only window into the agent."""

    @pytest.mark.parametrize(
        "name,args,expected",
        [
            ("get_file_content", {"file_path": "a.py"}, "Reading a.py"),
            ("write_file", {"file_path": "a.py", "content": "xy"}, "Writing a.py (2 chars)"),
            ("run_bash_command", {"command": "ls -l"}, "Running: ls -l"),
            ("run_python_file", {"file_path": "a.py"}, "Running a.py"),
            ("search_files", {"pattern": "TODO", "path": "src"}, "Searching for 'TODO' in src"),
            ("mystery_tool", {}, "Calling mystery_tool"),
        ],
    )
    def test_summarises_the_interesting_argument(self, name, args, expected):
        assert describe_call(name, args) == expected

    def test_a_run_with_arguments_says_so(self):
        described = describe_call("run_python_file", {"file_path": "a.py", "args": ["-v"]})
        assert described == "Running a.py with args ['-v']"

    def test_an_edit_shows_both_sides_truncated(self):
        described = describe_call(
            "edit_file", {"file_path": "a.py", "old_string": "x" * 200, "new_string": "y"}
        )
        assert described.startswith("Editing a.py:")
        assert "..." in described

    def test_a_multi_line_edit_counts_the_lines_rather_than_printing_them(self):
        described = describe_call(
            "edit_file", {"file_path": "a.py", "old_string": "a\nb\nc", "new_string": "z"}
        )
        assert "(+2 lines)" in described
        assert "\n" not in described

    def test_every_tool_in_the_table_has_something_to_say(self):
        # The `_` fallback exists, but a real tool falling through to it means
        # the user is shown "Calling write_file" instead of what it will write.
        for tool in TOOLS:
            assert describe_call(tool.name, {}) != f"Calling {tool.name}"


class TestSummarizeResult:
    """What the user sees after a tool runs."""

    def test_an_error_is_shown_as_it_came_back(self):
        assert summarize_result("get_file_content", "Error: nope\nmore") == "Error: nope"

    def test_a_file_read_reports_its_size_in_lines(self):
        assert summarize_result("get_file_content", "a\nb\nc") == "3 lines"

    def test_a_listing_reports_its_size_in_items(self):
        assert summarize_result("get_files_info", "a\nb") == "2 items"

    def test_a_search_with_several_hits_counts_them(self):
        assert summarize_result("search_files", "a\nb\nc") == "3 matches"

    def test_a_search_with_one_hit_shows_it(self):
        assert summarize_result("search_files", "only hit") == "only hit"

    def test_a_command_shows_its_first_line_and_how_much_more(self):
        assert summarize_result("run_bash_command", "out\nmore\nmore") == "out (+2 lines)"

    def test_a_non_string_result_does_not_raise(self):
        assert summarize_result("get_file_content", 42) == "1 lines"
