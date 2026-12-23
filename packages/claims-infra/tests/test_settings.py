from pathlib import Path

from claims_infra.settings import Settings


def test_safe_defaults_keep_eval_hook_off_and_use_the_mock_core() -> None:
    settings = Settings(_env_file=None)
    assert settings.eval_hook_enabled is False
    assert settings.core_use_mock is True


def test_allowed_regions_are_parsed_from_a_comma_separated_list() -> None:
    settings = Settings(_env_file=None, llm_allowed_regions="in, global ,")
    assert settings.allowed_regions == frozenset({"in", "global"})


def test_a_secret_is_read_from_its_file_and_never_shown(tmp_path: Path) -> None:
    (tmp_path / "gemini_api_key").write_text("made-up-key\n")
    settings = Settings(_env_file=None, _secrets_dir=tmp_path, gemini_paid_tier=True)
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "made-up-key"
    assert "made-up-key" not in repr(settings)
