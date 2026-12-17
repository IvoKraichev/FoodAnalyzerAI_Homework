"""Тестове на конфигурационния модул и вградения Gemini API ключ."""

from app.config import AppConfig, DEFAULT_GEMINI_MODEL


def test_default_api_key_is_read_from_environment(monkeypatch):
    test_key = "TEST_ONLY_NOT_A_REAL_KEY"
    monkeypatch.setenv("GEMINI_API_KEY", test_key)

    cfg = AppConfig()
    assert cfg.gemini_api_key == test_key



def test_resolve_model_accepts_known_and_rejects_unknown():
    cfg = AppConfig()
    assert cfg.resolve_model("gemini-3.8-flash") == "gemini-3.8-flash"
    assert cfg.resolve_model("  gemini-4-hydrogen") == "gemini-4-hydrogen"
    assert cfg.resolve_model("unknown-model-xyz") == DEFAULT_GEMINI_MODEL
    assert cfg.resolve_model(None) == DEFAULT_GEMINI_MODEL
