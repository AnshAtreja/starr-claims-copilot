"""Send claims of the pack to a running copy, as the client's tests do, and score its answers.

    python -m claims_evals.live https://claims.example [--claims gold]        (`make eval-live`)

The claims go one after another through the test hook, so everything counts: the network, the
server, the queue, the models and the core system. The answers are scored as `make eval` scores
them: the brief's five fields, the decision and the amount on the client's 20 gold claims, the
fraud flags on every claim sent. A copy that asks models spends about ₹0.45 on a claim.
"""

import argparse
import base64
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx2

from claims_core.contract import FraudFlag
from claims_evals.dataset import PackClaim, load_pack, verify_pack
from claims_evals.run import pick_claims
from claims_evals.score import (
    DecisionOutcome,
    FieldOutcome,
    FlagOutcome,
    decision_score,
    f1,
    flag_score,
    score_claim,
)

POLL_S = 1.0
LIMIT_S = 600.0


@dataclass(frozen=True)
class Answer:
    claim: PackClaim
    seconds: float
    result: Mapping[str, Any] | None  # None: it failed, or took longer than the limit

    @property
    def fields(self) -> list[FieldOutcome]:
        if self.claim.gold is None:
            return []
        read = self.result["fields"] if self.result else {}
        values = {name: None if value is None else str(value) for name, value in read.items()}
        return score_claim(self.claim.claim_id, values, self.claim.gold.fields)

    @property
    def decision(self) -> DecisionOutcome | None:
        """Without the clauses and the reason: the hook does not give them."""
        gold = self.claim.gold
        if gold is None:
            return None
        return DecisionOutcome(
            claim_id=self.claim.claim_id,
            decision=self.result["decision"] if self.result else None,
            payable=Decimal(str(self.result["payable_amount"])) if self.result else None,
            clauses=(),
            reason="",
            expected_decision=gold.decision,
            expected_payable=Decimal(gold.payable_amount),
            expected_clauses=gold.policy_clauses,
            expected_reason=gold.reason,
        )

    @property
    def flags(self) -> FlagOutcome:
        raised = self.result["fraud_flags"] if self.result else ()
        found = frozenset(FraudFlag(code) for code in raised)
        return FlagOutcome(self.claim.claim_id, found, self.claim.flags)


def ask(
    client: httpx2.Client,
    claim: PackClaim,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Answer:
    files = [
        {"name": path.name, "content": base64.b64encode(path.read_bytes()).decode()}
        for path in claim.files
    ]
    body = {"claim_id": claim.claim_id, "policy_number": claim.policy_number, "files": files,
            "network": True}  # fmt: skip
    started = clock()
    accepted = client.post("/api/eval/claims", json=body).raise_for_status().json()
    while (seconds := clock() - started) < LIMIT_S:
        status = client.get(accepted["status_url"]).raise_for_status().json()
        if status["status"] in ("ready", "failed"):
            return Answer(claim, clock() - started, status["result"])
        sleep(POLL_S)
    return Answer(claim, seconds, None)


def line(answer: Answer) -> str:
    """One claim's outcome, for the person who waits."""
    start = f"{answer.claim.claim_id}  {answer.seconds:5.1f} s"
    if answer.result is None:
        return f"{start}  no result"
    parts = [f"{answer.result['decision']} {answer.result['payable_amount']}"]
    if answer.decision is not None:
        right = answer.decision.decision_correct and answer.decision.payable_exact
        gold = f"{answer.decision.expected_decision} {answer.decision.expected_payable}"
        parts.append("as expected" if right else f"EXPECTED {gold}")
        parts.append(f"{sum(o.status == 'correct' for o in answer.fields)}/5 fields")
    flags = answer.flags
    parts += [f"found {flag.value}" for flag in sorted(flags.raised & flags.expected)]
    parts += [f"MISSED {flag.value}" for flag in sorted(flags.expected - flags.raised)]
    parts += [f"FALSE ALARM {flag.value}" for flag in sorted(flags.raised - flags.expected)]
    return f"{start}  {', '.join(parts)}"


def summary(answers: list[Answer]) -> str:
    slowest = max(answers, key=lambda a: a.seconds)
    mean = sum(a.seconds for a in answers) / len(answers)
    flags = flag_score([a.flags for a in answers])
    said = [
        f"{len(answers)} claims, {mean:.1f} s each on average, the slowest {slowest.seconds:.1f} s"
        f" ({slowest.claim.claim_id}), {sum(a.result is None for a in answers)} without a result",
        f"fraud flags: {flags.correct} of {flags.expected} found,"
        f" {flags.raised - flags.correct} false alarms",
    ]
    if decisions := [a.decision for a in answers if a.decision is not None]:
        score, fields = decision_score(decisions), f1([f for a in answers for f in a.fields])
        said.insert(
            1,
            f"gold claims: decisions {score.decisions}/{score.total}, amounts"
            f" {score.payable_exact}/{score.total}, field F1 {fields.f1:.3f}",
        )
    return "\n".join(said)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("url", help="the address of the workbench, for example https://...")
    parser.add_argument("--claims", default="pack", help="pack (all 60), gold (20) or ids")
    args = parser.parse_args()
    if problems := verify_pack():
        print("\n".join(["the claims pack is not the one we pinned:", *problems]), file=sys.stderr)
        return 2
    answers: list[Answer] = []
    with httpx2.Client(base_url=args.url, timeout=60, trust_env=False) as client:
        for claim in pick_claims(load_pack(), args.claims):
            answers.append(ask(client, claim))
            print(line(answers[-1]), flush=True)
    print(summary(answers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
