"""CR-001: a hospital outside the network means a further co-pay, up to a limit on all co-pay.

Its percentage is added to that of clause 6.1, and the sum is taken from the amount before any
co-pay: INR 50,000 less 20% and 15%, limited to 30% in total, pays INR 35,000.
"""

from decimal import Decimal

from claims_core.adjudication import FindingKind
from claims_core.policy import percent_text
from claims_core.rules.state import CoPaid, Working, round_to

RULE_ID = "NON_NETWORK_CO_PAY"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.non_network_co_pay
    if rule is None or state.total is None:
        return state
    percent = percent_text(rule.percent)
    if claim.network is None:
        text = f"it is not known if the hospital is in the network, so its {percent} co-pay is open"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    if claim.network:
        note = "No further co-pay: the hospital is in the network"
        return state.claim_step(RULE_ID, rule.clause, note, state.total)
    before = state.co_paid or CoPaid(state.total, Decimal(0))
    in_total = min(before.percent + rule.percent, rule.max_percent_in_total)
    after = round_to(before.amount * (100 - in_total) / 100, claim.ruleset.rounding.unit)
    note, added = f"Non-network co-pay {percent}", in_total - before.percent
    if added < rule.percent:
        limit = percent_text(rule.max_percent_in_total)
        note += f", of which {percent_text(added)} counts: co-pay is at most {limit} in total"
    return state.claim_step(RULE_ID, rule.clause, note, after)
