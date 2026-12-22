"""Every line needs a policy category and a readable amount before it can be priced.

A line without one is paid as billed for now, and the claim goes to an officer to decide it.
"""

from claims_core.adjudication import FindingKind
from claims_core.rules.state import Working

RULE_ID = "LINE_CATEGORIES"


def apply(state: Working) -> Working:
    for result in state.lines:
        line = result.line
        name = f"line {line.line.position + 1} on page {line.line.page_id}"
        if line.line.amount is None:
            state = state.found(FindingKind.OFFICER, RULE_ID, None, f"{name}: amount unreadable")
        if line.category is None:
            reason = f" ({line.note})" if line.note else ""
            text = f"{name} could not be placed in a policy category{reason}"
            state = state.found(FindingKind.OFFICER, RULE_ID, None, text)
    return state
