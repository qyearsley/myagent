"""Tests for the Gemini client setup.

Small, and the one that matters is the missing-key case: without it, a fresh
checkout with no `.env` finds out at the first API call rather than at startup.
"""

import pytest

import gemini


class TestCreateClient:
    def test_a_missing_api_key_fails_loudly_at_startup(self, monkeypatch):
        monkeypatch.setattr(gemini, "load_dotenv", lambda *a, **k: None)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
            gemini.create_client()

    def test_an_empty_api_key_counts_as_missing(self, monkeypatch):
        monkeypatch.setattr(gemini, "load_dotenv", lambda *a, **k: None)
        monkeypatch.setenv("GEMINI_API_KEY", "")
        with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
            gemini.create_client()


class TestMakeConfig:
    def test_registers_every_tool_with_the_model(self):
        from call_function import TOOLS

        config = gemini.make_config()
        (tool,) = config.tools
        assert len(tool.function_declarations) == len(TOOLS)

    def test_carries_the_system_prompt(self):
        import prompts

        assert gemini.make_config().system_instruction == prompts.system_prompt
