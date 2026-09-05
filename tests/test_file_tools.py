"""Tests for reading, writing, and listing files inside the sandbox."""

import pytest

from functions.get_file_content import get_file_content
from functions.get_files_info import get_files_info
from functions.write_file import write_file


class TestGetFileContent:
    def test_returns_the_whole_file_when_it_fits(self, sandbox):
        assert get_file_content(str(sandbox), "main.py") == "print('hello')\n"

    def test_truncates_a_long_file_and_says_so(self, sandbox, monkeypatch):
        # MAX_CHARS is imported by value at module scope, so patch it there
        # rather than on config.
        monkeypatch.setattr("functions.get_file_content.MAX_CHARS", 10)
        (sandbox / "long.txt").write_text("a" * 50)

        result = get_file_content(str(sandbox), "long.txt")

        assert result.startswith("a" * 10)
        assert "truncated at 10 characters" in result

    def test_leaves_a_file_exactly_at_the_limit_untruncated(self, sandbox, monkeypatch):
        monkeypatch.setattr("functions.get_file_content.MAX_CHARS", 10)
        (sandbox / "exact.txt").write_text("a" * 10)
        assert get_file_content(str(sandbox), "exact.txt") == "a" * 10

    def test_reports_a_missing_file(self, sandbox):
        assert "File not found" in get_file_content(str(sandbox), "nope.txt")

    def test_reports_a_directory(self, sandbox):
        assert "not a regular file" in get_file_content(str(sandbox), "pkg")


class TestWriteFile:
    def test_creates_a_new_file(self, sandbox):
        result = write_file(str(sandbox), "new.txt", "content")
        assert "Successfully wrote" in result
        assert (sandbox / "new.txt").read_text() == "content"

    def test_overwrites_an_existing_file(self, sandbox):
        write_file(str(sandbox), "main.py", "replaced")
        assert (sandbox / "main.py").read_text() == "replaced"

    def test_creates_missing_parent_directories(self, sandbox):
        write_file(str(sandbox), "a/b/c.txt", "deep")
        assert (sandbox / "a" / "b" / "c.txt").read_text() == "deep"

    def test_refuses_to_overwrite_a_directory(self, sandbox):
        assert "is a directory" in write_file(str(sandbox), "pkg", "content")
        assert (sandbox / "pkg").is_dir()


class TestGetFilesInfo:
    def test_lists_entries_with_size_and_directory_flag(self, sandbox):
        result = get_files_info(str(sandbox), ".")
        size = (sandbox / "main.py").stat().st_size
        assert f"main.py: file_size={size} bytes, is_dir=False" in result
        assert "pkg: " in result
        assert "is_dir=True" in result

    def test_lists_a_subdirectory(self, sandbox):
        assert "util.py" in get_files_info(str(sandbox), "pkg")

    def test_reports_a_file_as_not_a_directory(self, sandbox):
        assert "is not a directory" in get_files_info(str(sandbox), "main.py")

    @pytest.mark.parametrize("directory", [".", "pkg"])
    def test_never_reports_absolute_paths_to_the_model(self, sandbox, directory):
        # Leaking the host layout is both noise and information the model
        # does not need.
        assert str(sandbox) not in get_files_info(str(sandbox), directory)


class TestListingHeading:
    """The heading is the only label the model gets on a listing.

    It used to read "Result for current directory:" whatever was asked for, so
    a listing of `pkg` arrived in the model's context claiming to be something
    else. Nothing caught it: the one test on this tool asserted only that a
    filename appeared somewhere in the output.
    """

    def test_the_working_directory_says_so(self, sandbox):
        assert get_files_info(sandbox, ".").startswith("Result for the working directory:")

    def test_an_empty_directory_argument_is_the_working_directory(self, sandbox):
        assert get_files_info(sandbox, "").startswith("Result for the working directory:")

    def test_a_subdirectory_is_named(self, sandbox):
        assert get_files_info(sandbox, "pkg").startswith('Result for "pkg":')

    def test_the_heading_follows_the_argument(self, sandbox):
        assert "pkg" not in get_files_info(sandbox, ".").split("\n")[0]


class TestListingOrder:
    """`os.listdir` order is arbitrary, and the model reads this output. Two
    identical calls should not produce two different contexts."""

    def test_entries_come_back_sorted(self, sandbox):
        entries = [
            line.split(":")[0].removeprefix(" - ")
            for line in get_files_info(sandbox, ".").split("\n")[1:]
            if line.strip()
        ]
        assert entries == sorted(entries)


class TestUnreadableEntries:
    def test_a_broken_symlink_is_listed_rather_than_failing_the_call(self, sandbox):
        # `os.path.getsize` raises on a dangling symlink, and one entry should
        # not take the whole listing down with it.
        (sandbox / "dangling").symlink_to(sandbox / "nowhere-at-all")

        output = get_files_info(sandbox, ".")

        assert "dangling" in output
        assert "unreadable" in output
        # Everything else is still there.
        assert "main.py" in output
