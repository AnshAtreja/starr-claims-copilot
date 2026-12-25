"""Eval configurations: which readers run and which model each task is routed to.

ocr-only                     no model at all: keyword rules classify, OCR reads, the wording
                             table places bill lines, officers settle the rest (free baseline)
default                      the routes in settings / .env
extract=<route>[+task=...]   default, with tasks re-routed, e.g.
                             extract=gemini:gemini-helium+reread=gemini:gemini-helium
"""

from dataclasses import dataclass, field
from pathlib import Path

from claims_core.ports import PolicyDirectory
from claims_evals.dataset import ROOT, today
from claims_infra.adjudication.categoriser import LlmLineCategoriser
from claims_infra.adjudication.interpreter import LlmClauseInterpreter
from claims_infra.bills import InMemoryBillRegister
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.extraction.hindi import LlmHindiReader
from claims_infra.extraction.reader import LlmPageReader
from claims_infra.llm.cache import FileReplyCache
from claims_infra.llm.factory import build_gateway
from claims_infra.llm.gateway import LlmCall, LlmGateway
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import LlmCacheMode, Settings
from claims_worker.context import Deps

CACHE_DIR = ROOT / "data" / "work" / "llm-cache"
RULESETS = ROOT / "rulesets"
OCR_ONLY = "ocr-only"
TASKS = {
    "classify": "classify_page", "extract": "extract_page", "reread": "reread_page",
    "hindi": "read_hindi", "categorise": "categorise_lines", "interpret": "interpret_clause",
    "chat": "chat",
}  # fmt: skip


@dataclass
class CallCollector:
    """Receives every model call the gateway makes (implements its CallSink)."""

    calls: list[LlmCall] = field(default_factory=list)

    def record(self, call: LlmCall) -> None:
        self.calls.append(call)


def route_updates(config: str) -> dict[str, str]:
    """'extract=gemini:x+reread=gemini:y' -> settings fields to override."""
    if config == "default":
        return {}
    updates: dict[str, str] = {}
    for part in config.split("+"):
        task, sep, route = part.partition("=")
        if not sep or task not in TASKS or not route:
            raise ValueError(
                f"bad configuration {config!r}: use task=provider:model, task in {list(TASKS)}"
            )
        updates[f"llm_route_{TASKS[task]}"] = route
    return updates


def gateway_for(
    config: str,
    settings: Settings,
    collector: CallCollector,
    *,
    allow_spend: bool,
    cache: Path = CACHE_DIR,
) -> LlmGateway:
    updates: dict[str, object] = dict(route_updates(config))
    if not allow_spend:  # replay only: a miss is reported, not paid
        updates["llm_cache_mode"] = LlmCacheMode.READ_ONLY
    configured = settings.model_copy(update=updates)
    return build_gateway(configured, cache=FileReplyCache(cache), today=today(), sink=collector)


def build_deps(
    config: str,
    settings: Settings,
    collector: CallCollector,
    *,
    allow_spend: bool,
    policies: PolicyDirectory | None = None,
    cache: Path = CACHE_DIR,
) -> Deps:
    ocr = TesseractOcr()
    rulebook = load_rulebook(RULESETS)
    bills = InMemoryBillRegister()  # empty at the start of each configuration
    if config == OCR_ONLY:
        return Deps(ocr, None, rulebook, bills, policies=policies)
    gateway = gateway_for(config, settings, collector, allow_spend=allow_spend, cache=cache)
    return Deps(
        ocr,
        LlmPageReader(gateway),
        rulebook,
        bills,
        categoriser=LlmLineCategoriser(gateway),
        interpreter=LlmClauseInterpreter(gateway),
        policies=policies,
        hindi=LlmHindiReader(gateway),
    )
