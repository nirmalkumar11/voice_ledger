"""Global pytest configuration: ensure LLM keys are always cleared before tests."""

import os
import pytest


def pytest_configure(config: pytest.Config) -> None:
    """Clear LLM API keys so tests always run against the rule parser (no network calls)."""
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("GEMINI_API_KEY", None)
