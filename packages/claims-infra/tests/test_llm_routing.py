import pytest

from claims_infra.errors import LlmConfigError
from claims_infra.llm.routing import Route, RouteTable, routes_from_settings
from claims_infra.llm.types import LlmTask, ModelRef
from claims_infra.settings import Settings


def test_a_route_lists_the_primary_then_its_fallbacks() -> None:
    route = Route.parse("openai:gpt-6-luna, Gemini:gemini-3.8-flash")
    assert route.chain == (
        ModelRef("openai", "gpt-6-luna"),
        ModelRef("gemini", "gemini-3.8-flash"),
    )


@pytest.mark.parametrize("text", ["gpt-6-luna", ":gpt-6-luna", "openai:", "", " , "])
def test_a_malformed_route_is_rejected(text: str) -> None:
    with pytest.raises(LlmConfigError):
        Route.parse(text)


def test_settings_give_every_task_a_route() -> None:
    table = routes_from_settings(Settings(_env_file=None))
    assert set(table.routes) == set(LlmTask)


def test_a_task_moves_to_another_provider_by_configuration_alone() -> None:
    settings = Settings(
        _env_file=None, llm_route_extract_page="gemini:gemini-3.8-flash,openai:gpt-6-luna"
    )
    chain = routes_from_settings(settings).chain(LlmTask.EXTRACT_PAGE)
    assert [str(ref) for ref in chain] == ["gemini:gemini-3.8-flash", "openai:gpt-6-luna"]


def test_a_table_without_a_route_for_every_task_is_rejected() -> None:
    with pytest.raises(LlmConfigError, match="no route for"):
        RouteTable(routes={LlmTask.CHAT: Route.parse("openai:gpt-6.1-terra")})


def test_by_default_every_task_has_a_fallback_model() -> None:
    table = routes_from_settings(Settings(_env_file=None))
    for task in LlmTask:
        chain = table.chain(task)
        assert len(chain) >= 2, task
        assert len(set(chain)) == len(chain), task


def test_the_shared_fallback_is_tried_last_for_every_task() -> None:
    settings = Settings(
        _env_file=None,
        llm_route_extract_page="gemini:gemini-helium,gemini:gemini-4-neon",
        llm_fallback_route="anthropic:claude-sonnet-5-5,gemini:gemini-helium",
    )
    table = routes_from_settings(settings)
    assert [str(ref) for ref in table.chain(LlmTask.EXTRACT_PAGE)] == [
        "gemini:gemini-helium",
        "gemini:gemini-4-neon",
        "anthropic:claude-sonnet-5-5",  # helium is already on the route, so it is not repeated
    ]
    assert all(ModelRef("anthropic", "claude-sonnet-5-5") in table.chain(task) for task in LlmTask)
