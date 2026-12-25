"""Loads the versioned plan rulesets, the hospital wording table and the list of words in Hindi from
`rulesets/` (ADR-0006, ADR-0017).

Every file is validated when a process starts (pydantic models in claims_core), so a typo in a
ruleset stops the worker at once instead of mispricing claims later.
"""

import re
from collections.abc import Sequence
from pathlib import Path

import yaml
from pydantic import ValidationError

from claims_core.hindi.words import WordList
from claims_core.policy import RuleBook, Ruleset
from claims_core.terms import TermTable
from claims_infra.errors import RulesetError

WORDING_PREFIX = "wording-"
HINDI_PREFIX = "hindi-"


def load_rulebook(directory: Path) -> RuleBook:
    files = sorted(directory.glob("*.yaml"))
    wording, hindi = _only(files, WORDING_PREFIX, directory), _only(files, HINDI_PREFIX, directory)
    terms, words = _load(wording, TermTable), _load(hindi, WordList)
    rulesets = tuple(_load(f, Ruleset) for f in files if f not in (wording, hindi))
    if not rulesets:
        raise RulesetError(f"no plan rulesets in {directory}")
    versions = [r.version for r in rulesets]
    if len(set(versions)) != len(versions):
        raise RulesetError(f"ruleset versions repeat: {sorted(versions)}")
    starts = [(r.plan, r.effective_from) for r in rulesets]
    if len(set(starts)) != len(starts):
        raise RulesetError("two versions of one plan take effect on the same date")
    return RuleBook(rulesets, terms, words)


def _only(files: Sequence[Path], prefix: str, directory: Path) -> Path:
    named = [f for f in files if f.name.startswith(prefix)]
    if len(named) != 1:
        raise RulesetError(f"expected one {prefix}*.yaml in {directory}, found {len(named)}")
    return named[0]


def _load[T: (Ruleset, TermTable, WordList)](path: Path, model: type[T]) -> T:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return model.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError, re.error) as exc:
        raise RulesetError(f"{path.name}: {exc}") from exc
