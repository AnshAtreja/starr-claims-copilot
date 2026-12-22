"""Loads the versioned plan rulesets and the hospital wording table from `rulesets/` (ADR-0006).

Every file is validated when a process starts (pydantic models in claims_core), so a typo in a
ruleset stops the worker at once instead of mispricing claims later.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError

from claims_core.policy import RuleBook, Ruleset
from claims_core.terms import TermTable
from claims_infra.errors import RulesetError

WORDING_PREFIX = "wording-"


def load_rulebook(directory: Path) -> RuleBook:
    files = sorted(directory.glob("*.yaml"))
    wording = [f for f in files if f.name.startswith(WORDING_PREFIX)]
    if len(wording) != 1:
        raise RulesetError(
            f"expected one {WORDING_PREFIX}*.yaml in {directory}, found {len(wording)}"
        )
    terms = _load(wording[0], TermTable)
    rulesets = tuple(_load(f, Ruleset) for f in files if f not in wording)
    if not rulesets:
        raise RulesetError(f"no plan rulesets in {directory}")
    versions = [r.version for r in rulesets]
    if len(set(versions)) != len(versions):
        raise RulesetError(f"ruleset versions repeat: {sorted(versions)}")
    starts = [(r.plan, r.effective_from) for r in rulesets]
    if len(set(starts)) != len(starts):
        raise RulesetError("two versions of one plan take effect on the same date")
    return RuleBook(rulesets, terms)


def _load[T: (Ruleset, TermTable)](path: Path, model: type[T]) -> T:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return model.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise RulesetError(f"{path.name}: {exc}") from exc
