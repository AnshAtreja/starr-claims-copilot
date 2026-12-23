"""Check the insurer's core system with our own client, and show what its replies look like.

    uv run python scripts/core_check.py [--submit]        (`make core-check`, `SUBMIT=1`)

CORE_USE_MOCK chooses the core: false is the insurer's, with the login in .env. Without --submit
it only reads: a policy of the claims pack, a policy that does not exist, a claim the core has
never seen, and a second session beside the first. With --submit it also submits one made-up claim
(a query for Rs 0) twice under one request id and reads it back.

In the replies printed here letters are shown as a and digits as 9, so formats can be seen and
people cannot. Exit code 0 means that everything was as our client expects.
"""

import argparse
import asyncio
import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx2

from claims_core.contract import Decision
from claims_core.policy import RuleBook
from claims_core.submission import Submission
from claims_infra.core_system.client import Credentials, SoapCore
from claims_infra.core_system.factory import endpoint
from claims_infra.errors import CoreError
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "data" / "raw" / "starr_claims_v1" / "claims_index.json"
UNKNOWN_POLICY, UNKNOWN_CLAIM = "STH0000000", "COPILOT-NEVER-SENT"
_ELEMENT = re.compile(r"<([\w:.-]+)([^<>]*)>([^<]+)<")
_READABLE = {"status", "plan"}  # their values are what we want to learn, and name nobody


def masked(reply: str) -> str:
    reply = reply.replace("<![CDATA[", "").replace("]]>", "")
    fault = re.search(r"<([\w.-]+:)?Fault\b", reply, re.IGNORECASE)

    def mask(element: re.Match[str]) -> str:
        tag, attributes, text = element.groups()
        text = re.sub(r"\d", "9", text)
        if not fault and tag.rpartition(":")[2].casefold() not in _READABLE:
            text = re.sub(r"[^\W\d_]", "a", text)
        return f"<{tag}{attributes}>{text}<"

    return _ELEMENT.sub(mask, reply)


class CoreCheck:
    def __init__(
        self, http: httpx2.AsyncClient, url: str, credentials: Credentials, book: RuleBook
    ) -> None:
        http.event_hooks = {"response": [self._show]}
        self._http, self._url, self._credentials, self._book = http, url, credentials, book
        self._core = self._new_client()
        self._shown: set[str] = set()
        self._logins, self.problems = 0, 0

    async def run(self, policy_number: str, *, submit: bool) -> int:
        """The number of problems."""
        steps = [self._policy(policy_number), self._unknown(), self._sessions(policy_number)]
        steps += [self._submission()] if submit else []
        for step in steps:
            try:
                await step
            except CoreError as exc:
                self._verdict(False, str(exc))
        return self.problems

    async def _policy(self, number: str) -> None:
        record = await self._core.policy(number)
        self._verdict(record is not None, "a policy of the claims pack is found")
        if record is None:
            return
        plan = self._book.plan_for(record.plan)
        self._verdict(plan is not None, f"its plan matches a ruleset: {plan}")
        values = {
            "member name": record.member_name, "date of birth": record.date_of_birth,
            "sum insured": record.sum_insured, "first policy start": record.first_policy_start,
        }  # fmt: skip
        for name, value in values.items():
            self._verdict(bool(value), f"its {name} is understood")

    async def _unknown(self) -> None:
        self._verdict(
            await self._core.policy(UNKNOWN_POLICY) is None, "a made-up policy is not found"
        )
        held = await self._core.claim(UNKNOWN_CLAIM)
        self._verdict(held is None, "a claim it has never seen has no decision")

    async def _sessions(self, number: str) -> None:
        await self._core.policy(number)
        await self._new_client().policy(number)
        before = self._logins
        await self._core.policy(number)
        self._verdict(self._logins == before, "a session outlives a newer login")

    async def _submission(self) -> None:
        claim_id = f"COPILOT-CHECK-{uuid4().hex[:8]}"
        remarks = "Connection test by the claims copilot, please ignore"
        made = Submission(claim_id, Decision.QUERY, Decimal(0), remarks, request_id=str(uuid4()))
        first, again = await self._core.submit(made), await self._core.submit(made)
        self._verdict(first == again, "the same request id gives the same reference")
        held = await self._core.claim(claim_id)
        same = held is not None and (held.reference, held.payable) == (first.reference, Decimal(0))
        self._verdict(same, "its status shows our reference and amount")

    def _new_client(self) -> SoapCore:
        return SoapCore(self._http, self._url, self._credentials)

    async def _show(self, response: httpx2.Response) -> None:
        """Each reply, once per shape."""
        body = masked((await response.aread()).decode("utf-8", "replace"))[:1500]
        operation = response.request.headers["soapaction"].strip('"').rpartition("/")[2]
        self._logins += operation == "Login"
        seconds = response.elapsed.total_seconds()
        print(f"   {operation}: HTTP {response.status_code} in {seconds:.1f} s")
        if body not in self._shown:
            self._shown.add(body)
            print("\n".join(f"      {line}" for line in body.splitlines()))

    def _verdict(self, ok: bool, text: str) -> None:
        self.problems += not ok
        print(f"{'ok ' if ok else 'NO '} {text}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", help="a policy number the core should know (default: CLM001's)")
    parser.add_argument("--submit", action="store_true", help="also submit a made-up claim")
    args = parser.parse_args()
    policy = args.policy or json.loads(INDEX.read_text())[0]["policy_number"]
    settings = Settings()
    try:
        url, credentials = endpoint(settings)
    except CoreError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(f"{url}, user {credentials.username}")
    book = load_rulebook(ROOT / "rulesets")
    timeout = settings.core_timeout_seconds
    async with httpx2.AsyncClient(timeout=timeout, trust_env=False) as http:
        problems = await CoreCheck(http, url, credentials, book).run(policy, submit=args.submit)
    print(f"{problems} problems" if problems else "everything is as the client expects")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
