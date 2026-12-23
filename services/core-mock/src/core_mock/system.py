"""What the core knows and does, without the SOAP around it: policies, sessions, submissions."""

import secrets
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

SESSION_SECONDS, SESSION_CALLS = 300, 25
USERNAME, PASSWORD = "mock", "mock"
DECISIONS = {"APPROVE", "PARTIAL", "REJECT", "QUERY"}

type Values = Mapping[str, str]
type Policy = dict[str, str]  # the elements of the contract's Policy, by name


class CoreFaultError(Exception):
    """A SOAP fault with one of the contract's four codes, and words for a person."""

    def __init__(self, code: str, text: str = "") -> None:
        super().__init__(code)
        self.code, self.text = code, text or code.replace("_", " ").capitalize()


@dataclass
class Session:
    opened: float
    calls: int = 0


@dataclass(frozen=True)
class Submission:
    reference: str
    decision: str
    amount: Decimal
    remarks: str


class CoreSystem:
    """Everything a test may want to see or change is public: `calls` lists each operation asked
    for, and `next_faults` holds codes that the next calls fail with, one each."""

    def __init__(
        self, policies: Mapping[str, Policy], *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.policies = dict(policies)
        self.sessions: dict[str, Session] = {}
        self.submissions: dict[str, list[Submission]] = {}  # claim id -> oldest first
        self.answered: dict[str, Submission] = {}  # RequestId -> what it created
        self.calls: list[str] = []
        self.next_faults: deque[str] = deque()
        self._clock = clock
        self._operations: dict[str, Callable[[Values], dict[str, str]]] = {
            "GetPolicy": self._get_policy,
            "SubmitClaimDecision": self._submit,
            "GetClaimStatus": self._status,
        }

    def call(self, operation: str, values: Values) -> dict[str, str]:
        self.calls.append(operation)
        if self.next_faults:
            raise CoreFaultError(self.next_faults.popleft())
        if operation == "Login":
            return self._login(values)
        if operation not in self._operations:
            raise CoreFaultError("INVALID_REQUEST", f"unknown operation {operation}")
        self._use_session(values.get("SessionToken", ""))
        return self._operations[operation](values)

    def _login(self, values: Values) -> dict[str, str]:
        if (values.get("Username"), values.get("Password")) != (USERNAME, PASSWORD):
            raise CoreFaultError("INVALID_REQUEST", "wrong username or password")
        token = secrets.token_hex(16)
        self.sessions[token] = Session(self._clock())
        return {"SessionToken": token, "ExpiresInSeconds": str(SESSION_SECONDS)}

    def _use_session(self, token: str) -> None:
        session = self.sessions.get(token)
        if session is None:
            raise CoreFaultError("SESSION_EXPIRED")
        age = self._clock() - session.opened
        if age >= SESSION_SECONDS or session.calls >= SESSION_CALLS:
            del self.sessions[token]
            raise CoreFaultError("SESSION_EXPIRED")
        session.calls += 1

    def _get_policy(self, values: Values) -> dict[str, str]:
        policy = self.policies.get(values.get("PolicyNumber", ""))
        if policy is None:
            raise CoreFaultError("POLICY_NOT_FOUND", "No such policy")
        return policy

    def _submit(self, values: Values) -> dict[str, str]:
        request_id = values.get("RequestId", "")
        first = self.answered.get(request_id) if request_id else None
        if first is None:
            first = self._create(values)
            if request_id:
                self.answered[request_id] = first
        return {"ReferenceNumber": first.reference, "Status": "RECORDED"}

    def _create(self, values: Values) -> Submission:
        claim_id, decision = values.get("ClaimId", ""), values.get("Decision", "")
        amount = _amount(values.get("PayableAmount", ""))
        if not claim_id or decision not in DECISIONS or amount is None:
            raise CoreFaultError("INVALID_REQUEST", "ClaimId, Decision or PayableAmount")
        number = sum(len(made) for made in self.submissions.values()) + 1
        made = Submission(f"MOCK-{number:06d}", decision, amount, values.get("Remarks", ""))
        self.submissions.setdefault(claim_id, []).append(made)
        return made

    def _status(self, values: Values) -> dict[str, str]:
        made = self.submissions.get(values.get("ClaimId", ""))
        if not made:  # the same answer for a claim it has never seen
            return {"Status": "PENDING", "ReferenceNumber": "", "PayableAmount": ""}
        latest = made[-1]
        return {
            "Status": "DECIDED",
            "ReferenceNumber": latest.reference,
            "PayableAmount": f"{latest.amount.normalize():f}",  # 83767.00 comes back as 83767
        }


def _amount(text: str) -> Decimal | None:
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None
