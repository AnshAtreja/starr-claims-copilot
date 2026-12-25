"""Eval configurations: which readers run and which model each task is routed to.

ocr-only                     no model at all: keyword rules classify, OCR reads, the wording
                             table places bill lines, officers settle the rest (free baseline)
default                      the routes in settings / .env
extract=<route>[+task=...]   default, with tasks re-routed, e.g.
                             extract=gemini:gemini-helium+reread=gemini:gemini-helium
"""

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pydantic import SecretStr

from claims_core.ports import PolicyDirectory
from claims_evals.dataset import ROOT, today
from claims_infra.adjudication.categoriser import LlmLineCategoriser
from claims_infra.adjudication.interpreter import LlmClauseInterpreter
from claims_infra.bills import InMemoryBillRegister
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.errors import LlmConfigError
from claims_infra.extraction.hindi import LlmHindiReader
from claims_infra.extraction.reader import LlmPageReader
from claims_infra.llm.cache import FileReplyCache
from claims_infra.llm.factory import build_gateway
from claims_infra.llm.gateway import LlmCall, LlmGateway
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import LlmCacheMode, Settings
from claims_worker.context import Deps

# What the models answered earlier, so that an eval can be repeated for nothing. Answers about the
# claims pack repeat what stands in its documents, so they stay on this computer (git ignores
# data/work/). Answers about made-up claims come with the repo.
PACK_ANSWERS = ROOT / "data" / "work" / "llm-cache"
MADE_UP_ANSWERS = ROOT / "evals" / "recorded"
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
    answers: Path = PACK_ANSWERS,
    on: date | None = None,
) -> LlmGateway:
    """`on` is the day whose prices count, if not today."""
    updates: dict[str, object] = dict(route_updates(config))
    if not allow_spend:  # replay only: a miss is reported, not paid, so no key is needed either
        updates |= {"llm_cache_mode": LlmCacheMode.READ_ONLY, "gemini_paid_tier": True,
                    "gemini_api_key": SecretStr("replay")}  # fmt: skip
    configured = settings.model_copy(update=updates)
    recorded = FileReplyCache(answers)
    try:
        return build_gateway(configured, cache=recorded, today=on or today(), sink=collector)
    except LlmConfigError as exc:  # an eval is a command: it ends with what to set, not a traceback
        raise SystemExit(f"LLM set-up problem: {exc}") from None


def build_deps(
    config: str,
    settings: Settings,
    collector: CallCollector,
    *,
    allow_spend: bool,
    policies: PolicyDirectory | None = None,
    answers: Path = PACK_ANSWERS,
    on: date | None = None,
) -> Deps:
    ocr = TesseractOcr()
    rulebook = load_rulebook(RULESETS)
    bills = InMemoryBillRegister()  # empty at the start of each configuration
    if config == OCR_ONLY:
        return Deps(ocr, None, rulebook, bills, policies=policies)
    gateway = gateway_for(
        config, settings, collector, allow_spend=allow_spend, answers=answers, on=on
    )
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
