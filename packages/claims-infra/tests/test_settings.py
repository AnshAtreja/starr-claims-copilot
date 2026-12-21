from claims_infra.settings import Settings


def test_safe_defaults_keep_eval_hook_off_and_use_the_mock_core() -> None:
    settings = Settings(_env_file=None)
    assert settings.eval_hook_enabled is False
    assert settings.core_use_mock is True


def test_allowed_regions_are_parsed_from_a_comma_separated_list() -> None:
    settings = Settings(_env_file=None, llm_allowed_regions="in, global ,")
    assert settings.allowed_regions == frozenset({"in", "global"})
