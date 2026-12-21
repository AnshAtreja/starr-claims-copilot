"""Page type from OCR text by keyword rules: free, instant and explainable (ARCHITECTURE section 5).

Each document type has phrases with weights. A page is classified when its best type scores at
least `MIN_SCORE` and beats the runner-up by `MIN_MARGIN`; otherwise the caller asks a model.
The matched phrases are kept as evidence, so an officer can see why a page got its type.
"""

import re
from dataclasses import dataclass

from claims_core.contract import DocType

MIN_SCORE = 3
MIN_MARGIN = 2

# (pattern, weight). Patterns match the upper-cased OCR text on word boundaries.
_RULES: dict[DocType, tuple[tuple[str, int], ...]] = {
    DocType.BILL: (
        (r"FINAL BILL", 3),
        (r"INVOICE", 2),
        (r"BILL NO", 2),
        (r"PARTICULARS", 2),
        (r"GSTIN", 1),
        (r"ROOM RENT", 1),
    ),
    DocType.DISCHARGE_SUMMARY: (
        (r"DISCHARGE SUMMARY", 3),
        (r"DATE OF ADMISSION", 2),
        (r"DATE OF DISCHARGE", 2),
        (r"COURSE IN HOSPITAL", 2),
        (r"DIAGNOSIS", 1),
    ),
    DocType.PRESCRIPTION: (
        (r"RX", 2),
        (r"MBBS", 1),
        (r"TAB", 1),
        (r"SOS", 1),
        (r"[01]-[01]-[01]", 1),
    ),
    DocType.ID_CARD: (
        (r"HEALTH INSURANCE", 3),
        (r"MEMBER", 2),
        (r"SUM INSURED", 2),
        (r"PLAN", 1),
        (r"DOB", 1),
    ),
    DocType.LAB_REPORT: (
        (r"COLLECTED", 2),
        (r"LAB", 1),
        (r"G/DL", 1),
        (r"/CUMM", 1),
        (r"MG/DL", 1),
        (r"REFERENCE RANGE", 1),
    ),
}

_PATTERNS = {
    doc_type: tuple((re.compile(rf"(?<![A-Z0-9]){p}(?![A-Z0-9])"), p, w) for p, w in rules)
    for doc_type, rules in _RULES.items()
}


@dataclass(frozen=True)
class Classification:
    doc_type: DocType
    score: int
    runner_up_score: int
    evidence: tuple[str, ...]  # the phrases that matched for the chosen type

    @property
    def confident(self) -> bool:
        """True when the rules decide alone; False means a model should look at the page."""
        return self.score >= MIN_SCORE and self.score - self.runner_up_score >= MIN_MARGIN


def classify_text(text: str) -> Classification:
    """Score every document type against the page's OCR text and pick the best."""
    upper = text.upper()
    scored: list[tuple[int, DocType, tuple[str, ...]]] = []
    for doc_type, patterns in _PATTERNS.items():
        hits = tuple(phrase for regex, phrase, _ in patterns if regex.search(upper))
        score = sum(weight for regex, _, weight in patterns if regex.search(upper))
        scored.append((score, doc_type, hits))
    scored.sort(key=lambda item: item[0], reverse=True)
    (best, doc_type, hits), (second, _, _) = scored[0], scored[1]
    if best == 0:
        return Classification(DocType.OTHER, 0, 0, ())
    return Classification(doc_type, best, second, hits)
