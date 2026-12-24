"""The adjudication rules, one module per rule, in the order the policy wording implies.

First what kind of claim it is (CR-001) and whether it is covered (3.1, 3.2, 5.2); then each line
(categories, 5.1, 4.1, 4.2, rounding); then the claim total (4.3 "after other deductions", 6.1
"after all other deductions and sub-limits", the co-pay outside the network (CR-001) "on top of" it,
the 1.3 cap). The gold set's worked examples confirm this order (data-findings, section 4).
"""

from collections.abc import Callable

from claims_core.rules import (
    claim_type,
    co_pay,
    exclusions,
    initial_waiting,
    line_categories,
    non_network_co_pay,
    non_payable,
    proportionate,
    room_rent,
    rounding,
    specific_waiting,
    sub_limits,
    sum_insured,
)
from claims_core.rules.state import Working

type Rule = Callable[[Working], Working]

ELIGIBILITY: tuple[Rule, ...] = (
    claim_type.apply,
    initial_waiting.apply,
    specific_waiting.apply,
    exclusions.apply,
)
LINE_RULES: tuple[Rule, ...] = (
    line_categories.apply,
    non_payable.apply,
    room_rent.apply,
    proportionate.apply,
    rounding.lines,
)
CLAIM_RULES: tuple[Rule, ...] = (
    sub_limits.apply,
    co_pay.apply,
    non_network_co_pay.apply,
    sum_insured.apply,
    rounding.claim,
)
