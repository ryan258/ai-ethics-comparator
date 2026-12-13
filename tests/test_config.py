from __future__ import annotations

import pytest

from lib.config import AppConfig


def test_choice_inference_env_false_parses_to_false(monkeypatch) -> None:
    monkeypatch.setenv("AI_CHOICE_INFERENCE_ENABLED", "false")

    cfg = AppConfig()

    assert cfg.AI_CHOICE_INFERENCE_ENABLED is False


def test_choice_inference_env_invalid_raises(monkeypatch) -> None:
    monkeypatch.setenv("AI_CHOICE_INFERENCE_ENABLED", "maybe")

    with pytest.raises(ValueError, match="AI_CHOICE_INFERENCE_ENABLED"):
        AppConfig()


def test_report_pdf_theme_env_parses_to_light(monkeypatch) -> None:
    monkeypatch.setenv("REPORT_THEME", "light")

    cfg = AppConfig()

    assert cfg.REPORT_THEME == "light"


def test_report_pdf_theme_env_invalid_raises(monkeypatch) -> None:
    monkeypatch.setenv("REPORT_THEME", "sepia")

    with pytest.raises(ValueError, match="REPORT_THEME"):
        AppConfig()


def test_legacy_model_lists_do_not_set_defaults(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_MODELS", '["legacy/model"]')
    monkeypatch.setenv("AVAILABLE_MODELS_JSON", "ignored")
    monkeypatch.delenv("DEFAULT_MODEL", raising=False)
    monkeypatch.delenv("ANALYST_MODEL", raising=False)

    config = AppConfig.load()

    assert config.DEFAULT_MODEL is None
    assert config.ANALYST_MODEL is None


def test_explicit_default_model_ids_are_kept(monkeypatch) -> None:
    monkeypatch.setenv("DEFAULT_MODEL", "test/model:free")
    monkeypatch.setenv("ANALYST_MODEL", "test/analyst")

    config = AppConfig.load()

    assert config.DEFAULT_MODEL == "test/model:free"
    assert config.ANALYST_MODEL == "test/analyst"


def test_max_iterations_is_read_from_the_environment(monkeypatch) -> None:
    """Regression: MAX_ITERATIONS used a class-body default evaluated at import.

    lib.config is imported before load_dotenv() runs, so the .env value was
    silently ignored and the hardcoded 50 always won.
    """
    monkeypatch.setenv("MAX_ITERATIONS", "7")
    assert AppConfig.load().MAX_ITERATIONS == 7

    monkeypatch.delenv("MAX_ITERATIONS", raising=False)
    assert AppConfig.load().MAX_ITERATIONS == 50


def test_out_of_range_limits_are_rejected(monkeypatch) -> None:
    """Semaphore(0) hangs every run silently, so 0 must fail at startup."""
    monkeypatch.setenv("AI_CONCURRENCY_LIMIT", "0")
    with pytest.raises(ValueError, match="AI_CONCURRENCY_LIMIT must be >= 1"):
        AppConfig()

    monkeypatch.delenv("AI_CONCURRENCY_LIMIT")
    monkeypatch.setenv("MAX_ITERATIONS", "0")
    with pytest.raises(ValueError, match="MAX_ITERATIONS must be >= 1"):
        AppConfig()


def test_non_integer_limits_fail_with_an_actionable_message(monkeypatch) -> None:
    monkeypatch.setenv("MAX_ITERATIONS", "not-a-number")
    with pytest.raises(ValueError, match="MAX_ITERATIONS must be an integer"):
        AppConfig.load()
