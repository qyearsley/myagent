"""Tests for the most dangerous tool in the set, which had none.

`run_bash_command` is the one tool that does not go through `validate_path`:
it takes a command string rather than a file path, so the sandbox is a working
directory and nothing more. That is documented on the function itself and in
the README, and it is exactly the sort of thing worth pinning -- both that it
works, and that it is in the set of tools that require confirmation.
"""

import pytest

from call_function import TOOLS_BY_NAME
from functions.run_bash_command import run_bash_command, schema_run_bash_command


class TestItRuns:
    def test_returns_stdout(self, tmp_path):
        assert "hello" in run_bash_command(str(tmp_path), "echo hello")

    def test_runs_in_the_working_directory(self, tmp_path):
        (tmp_path / "marker.txt").write_text("x")
        assert "marker.txt" in run_bash_command(str(tmp_path), "ls")

    def test_returns_stderr_too(self, tmp_path):
        # A tool that swallowed stderr would hand the model a silent failure.
        output = run_bash_command(str(tmp_path), "echo oops >&2")
        assert "oops" in output

    def test_a_failing_command_comes_back_as_text_rather_than_an_exception(self, tmp_path):
        assert isinstance(run_bash_command(str(tmp_path), "exit 3"), str)

    def test_a_nonsense_command_does_not_raise(self, tmp_path):
        assert isinstance(run_bash_command(str(tmp_path), "definitely-not-a-command"), str)


class TestItIsRegisteredSafely:
    def test_it_requires_confirmation(self):
        # The single most important assertion about this tool. Losing this is
        # how it would come to run unasked -- which is what the old parallel
        # `NEEDS_CONFIRMATION` set made possible by omission.
        assert TOOLS_BY_NAME["run_bash_command"].mutating is True

    def test_the_schema_asks_for_a_command(self):
        assert schema_run_bash_command.parameters.required == ["command"]

    def test_the_schema_name_matches_the_table(self):
        assert schema_run_bash_command.name == "run_bash_command"


class TestTheSandboxIsOnlyACwd:
    """Documented, and worth a test so it stays a known limitation rather than
    becoming a surprise. The file tools reject a path outside the sandbox; this
    one cannot, because it takes a command."""

    def test_it_can_read_outside_the_working_directory(self, tmp_path):
        outside = tmp_path.parent / "outside.txt"
        outside.write_text("visible")
        try:
            output = run_bash_command(str(tmp_path), f"cat {outside}")
            assert "visible" in output
        finally:
            outside.unlink()

    @pytest.mark.parametrize("path_tool", ["get_file_content", "get_files_info", "search_files"])
    def test_the_file_tools_are_the_ones_that_do_check(self, path_tool):
        # The contrast is the point: those three are read-only *and* bounded,
        # which is why they run without asking.
        assert TOOLS_BY_NAME[path_tool].mutating is False
