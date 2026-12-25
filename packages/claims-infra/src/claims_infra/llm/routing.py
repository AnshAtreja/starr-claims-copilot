"""Per-task routes: which `provider:model` answers each task, then its fallbacks, in order."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Self

from claims_infra.errors import LlmConfigError
from claims_infra.llm.types import LlmTask, ModelRef
from claims_infra.settings import Settings


def parse_model_ref(text: str) -> ModelRef:
    """Parse `provider:model`, for example `openai:gpt-6-luna`."""
    provider, separator, model = text.partition(":")
    if not separator or not provider.strip() or not model.strip():
        raise LlmConfigError(f"expected provider:model, got {text.strip()!r}")
    return ModelRef(provider=provider.strip().lower(), model=model.strip())


@dataclass(frozen=True)
class Route:
    """The models to try for one task: the primary first, then each fallback."""

    chain: tuple[ModelRef, ...]

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parse a comma-separated list such as `openai:gpt-6-luna,gemini:gemini-3.8-flash`."""
        refs = tuple(parse_model_ref(item) for item in text.split(",") if item.strip())
        if not refs:
            raise LlmConfigError("a route needs at least one provider:model")
        return cls(chain=refs)

    def then(self, fallbacks: Iterable[ModelRef]) -> Self:
        """This route followed by `fallbacks`, skipping any model already on it."""
        chain = list(self.chain)
        for ref in fallbacks:
            if ref not in chain:
                chain.append(ref)
        return replace(self, chain=tuple(chain))


@dataclass(frozen=True)
class RouteTable:
    """One route for every task. A missing task is a configuration error, never a silent default."""

    routes: Mapping[LlmTask, Route]

    def __post_init__(self) -> None:
        missing = [task.value for task in LlmTask if task not in self.routes]
        if missing:
            raise LlmConfigError(f"no route for: {', '.join(missing)}")

    def chain(self, task: LlmTask) -> tuple[ModelRef, ...]:
        return self.routes[task].chain

    def all_refs(self) -> frozenset[ModelRef]:
        """Every model any task can reach, fallbacks included."""
        return frozenset(ref for route in self.routes.values() for ref in route.chain)


def routes_from_settings(settings: Settings) -> RouteTable:
    """Build the table from the LLM_ROUTE_<TASK> settings, each followed by LLM_FALLBACK_ROUTE.

    A task's own fallbacks keep it on a suitable tier; the shared fallback is the last resort for
    every task, typically a model at a second provider so one provider's outage stops nothing.
    """
    per_task = {
        LlmTask.CLASSIFY_PAGE: settings.llm_route_classify_page,
        LlmTask.EXTRACT_PAGE: settings.llm_route_extract_page,
        LlmTask.REREAD_PAGE: settings.llm_route_reread_page,
        LlmTask.READ_HINDI: settings.llm_route_read_hindi,
        LlmTask.CATEGORISE_LINES: settings.llm_route_categorise_lines,
        LlmTask.INTERPRET_CLAUSE: settings.llm_route_interpret_clause,
        LlmTask.CHAT: settings.llm_route_chat,
    }
    shared = settings.llm_fallback_route
    last_resort = Route.parse(shared).chain if shared.strip() else ()
    return RouteTable(
        routes={task: Route.parse(text).then(last_resort) for task, text in per_task.items()}
    )
