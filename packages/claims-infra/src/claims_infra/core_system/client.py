"""The SOAP client: one method per use of the core, all made through one careful `_call`.

Every operation is safe to repeat: reads change nothing, and a submission carries its RequestId,
for which the core returns the first result. So a call whose answer was lost is simply made again.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

import httpx2
from pydantic import SecretStr

from claims_core.member import PolicyRecord
from claims_core.normalise import parse_amount, parse_date, parse_int
from claims_core.submission import CoreClaim, Receipt, Submission
from claims_infra.core_system import envelope
from claims_infra.core_system.breaker import CircuitBreaker
from claims_infra.core_system.envelope import Reply, SoapFaultError, UnreadableReplyError
from claims_infra.core_system.session import SessionManager
from claims_infra.errors import CoreRejectedError, CoreUnavailableError

ATTEMPTS = 4
BASE_DELAY_S, MAX_DELAY_S = 1.0, 8.0


class _NoAnswerError(Exception):
    """This attempt got no usable answer; the next one may."""


@dataclass(frozen=True)
class Credentials:
    username: str
    password: SecretStr


class SoapCore:
    """The insurer's core system (claims_core.ports.PolicyDirectory and DecisionLedger)."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        url: str,
        credentials: Credentials,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self._http, self._url, self._credentials = http, url, credentials
        self._sleep, self._rng = sleep, rng
        self._breaker = CircuitBreaker(clock=clock)
        self._sessions = SessionManager(self._login, clock=clock)

    async def policy(self, policy_number: str) -> PolicyRecord | None:
        try:
            reply = await self._call(
                "GetPolicy", {"PolicyNumber": policy_number}, needs="PolicyNumber"
            )
        except SoapFaultError as fault:
            if fault.code == envelope.POLICY_NOT_FOUND:
                return None
            raise CoreRejectedError(f"GetPolicy: {fault}") from fault
        return PolicyRecord(
            policy_number=reply.get("PolicyNumber") or policy_number,
            plan=reply.get("Plan") or "",
            member_name=reply.get("MemberName") or "",
            age=parse_int(reply.get("Age") or ""),
            gender=reply.get("Gender"),
            date_of_birth=parse_date(reply.get("DateOfBirth") or ""),
            sum_insured=parse_amount(reply.get("SumInsured") or ""),
            first_policy_start=parse_date(reply.get("FirstPolicyStartDate") or ""),
        )

    async def submit(self, submission: Submission) -> Receipt:
        fields = {
            "ClaimId": submission.claim_id,
            "Decision": submission.decision.value.upper(),
            "PayableAmount": f"{submission.payable:.2f}",
            "Remarks": submission.remarks,
            "RequestId": submission.request_id,
        }
        try:
            reply = await self._call("SubmitClaimDecision", fields, needs="ReferenceNumber")
        except SoapFaultError as fault:
            raise CoreRejectedError(f"SubmitClaimDecision: {fault}") from fault
        return Receipt(reply.get("ReferenceNumber") or "", reply.get("Status") or "")

    async def claim(self, claim_id: str) -> CoreClaim | None:
        """A claim without a decision comes back as PENDING with an empty reference: the contract
        does not say so, but the insurer's sandbox does. So no reference, or a refusal, is read as
        "none"; if that is ever wrong, the decision is sent again under its own request id, which
        changes nothing."""
        try:
            reply = await self._call("GetClaimStatus", {"ClaimId": claim_id})
        except SoapFaultError:
            return None
        reference = reply.get("ReferenceNumber")
        if reference is None:
            return None
        payable = parse_amount(reply.get("PayableAmount") or "")
        return CoreClaim(reference, reply.get("Status") or "", payable)

    async def _call(
        self, operation: str, fields: Mapping[str, str], *, needs: str | None = None
    ) -> Reply:
        """The reply, after as many attempts as it takes: a busy core, a lost answer and a broken
        reply are tried again after a growing random wait. A fault about the request is raised."""
        problem = "earlier calls failed"
        for attempt in range(ATTEMPTS):
            if attempt:
                await self._sleep(self._rng() * min(MAX_DELAY_S, BASE_DELAY_S * 2 ** (attempt - 1)))
            if not self._breaker.allows_a_call():
                raise CoreUnavailableError(f"{operation} not sent, the core is down: {problem}")
            try:
                reply = await self._in_session(operation, fields)
                if needs is not None and reply.get(needs) is None:
                    raise _NoAnswerError(f"the reply has no {needs}")
            except _NoAnswerError as exc:
                self._breaker.failed()
                problem = str(exc)
                continue
            except SoapFaultError:
                self._breaker.answered()  # it works; it is this request that it refuses
                raise
            self._breaker.answered()
            return reply
        raise CoreUnavailableError(f"{operation} failed {ATTEMPTS} times, the last: {problem}")

    async def _in_session(self, operation: str, fields: Mapping[str, str]) -> Reply:
        """One attempt. If the core says the session has expired, one new login and once more."""
        for _ in range(2):
            token = await self._sessions.token()
            try:
                return await self._post(operation, {"SessionToken": token, **fields})
            except SoapFaultError as fault:
                if fault.code != envelope.SESSION_EXPIRED:
                    raise
                self._sessions.expired(token)
        raise _NoAnswerError("a new session was refused as expired")

    async def _login(self) -> str:
        fields = {
            "Username": self._credentials.username,
            "Password": self._credentials.password.get_secret_value(),
        }
        try:
            reply = await self._post("Login", fields)
        except SoapFaultError as fault:
            self._breaker.open()  # wrong credentials: do not try them again and again
            raise CoreUnavailableError(f"login refused: {fault}") from None
        token = reply.get("SessionToken")
        if token is None:
            raise _NoAnswerError("the login reply has no SessionToken")
        return token

    async def _post(self, operation: str, fields: Mapping[str, str]) -> Reply:
        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": envelope.soap_action(operation),
        }
        body = envelope.write(operation, fields)
        try:
            response = await self._http.post(self._url, content=body, headers=headers)
        except httpx2.TransportError as exc:  # refused, cut off or too slow
            raise _NoAnswerError(type(exc).__name__) from None
        try:
            return envelope.read(response.content)
        except UnreadableReplyError as exc:
            raise _NoAnswerError(f"HTTP {response.status_code}: {exc}") from None
        except SoapFaultError as fault:
            if fault.code in ("", envelope.SYSTEM_BUSY):
                raise _NoAnswerError(str(fault)) from None
            raise
