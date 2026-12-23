"""The mock keeps the core's published contract. Envelopes are written out by hand here, so these
tests check the wire format itself and not our own client's idea of it."""

import re

import httpx2
import pytest
from fastapi.testclient import TestClient

from core_mock.app import create_app
from core_mock.policies import MADE_UP
from core_mock.system import CoreSystem

NAMESPACE = "http://starrhealth.example/core/v1"
ENVELOPE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
    '<{operation} xmlns="{namespace}">{values}</{operation}></s:Body></s:Envelope>'
)


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


class Wire:
    def __init__(self) -> None:
        self.clock = Clock()
        self.core = CoreSystem(MADE_UP, clock=self.clock)
        self.http = TestClient(create_app(self.core, latency=(0, 0)))

    def post(self, operation: str, *, namespace: str = NAMESPACE, action: str | None = None,
             **values: str) -> httpx2.Response:  # fmt: skip
        inner = "".join(f"<{name}>{value}</{name}>" for name, value in values.items())
        body = ENVELOPE.format(operation=operation, namespace=namespace, values=inner)
        headers = {"SOAPAction": f'"{namespace}/{operation}"' if action is None else action}
        return self.http.post("/core", content=body, headers=headers)

    def login(self) -> str:
        reply = self.post("Login", Username="mock", Password="mock")
        assert reply.status_code == 200
        return value(reply, "SessionToken")


def value(reply: httpx2.Response, name: str) -> str:
    match = re.search(rf"<(?:\w+:)?{name}>([^<]*)<", reply.text)
    return match.group(1) if match else ""


def fault(reply: httpx2.Response) -> str:
    assert reply.status_code == 500  # SOAP 1.1: every fault is an HTTP 500
    return value(reply, "ErrorCode")


@pytest.fixture
def wire() -> Wire:
    return Wire()


def test_a_policy_comes_back_with_the_eight_published_elements(wire: Wire) -> None:
    reply = wire.post("GetPolicy", SessionToken=wire.login(), PolicyNumber="STH2409318")
    assert reply.status_code == 200
    names = ("PolicyNumber", "Plan", "Age", "Gender", "SumInsured", "FirstPolicyStartDate")
    assert [value(reply, name) for name in names] == [
        "STH2409318", "SMART", "41", "F", "1000000", "2021-04-01",
    ]  # fmt: skip
    assert value(reply, "MemberName")
    assert value(reply, "DateOfBirth")


def test_an_unknown_policy_is_a_fault_with_its_code_in_the_detail(wire: Wire) -> None:
    """Letter for letter the fault that the insurer's sandbox sent on 22 Dec 2026."""
    reply = wire.post("GetPolicy", SessionToken=wire.login(), PolicyNumber="STH0000000")
    assert fault(reply) == "POLICY_NOT_FOUND"
    assert (
        "<soapenv:Fault><faultcode>soapenv:Client</faultcode>"
        "<faultstring>No such policy</faultstring>"
        "<detail><core:ErrorCode>POLICY_NOT_FOUND</core:ErrorCode></detail></soapenv:Fault>"
    ) in reply.text


def test_a_login_says_how_long_the_session_lives(wire: Wire) -> None:
    assert value(wire.post("Login", Username="mock", Password="mock"), "ExpiresInSeconds") == "300"


def test_a_session_ends_after_25_calls(wire: Wire) -> None:
    token = wire.login()
    replies = [wire.post("GetClaimStatus", SessionToken=token, ClaimId="C") for _ in range(26)]
    assert [r.status_code for r in replies] == [200] * 25 + [500]
    assert fault(replies[-1]) == "SESSION_EXPIRED"


def test_a_session_ends_after_five_minutes(wire: Wire) -> None:
    token = wire.login()
    wire.clock.now += 299
    assert wire.post("GetClaimStatus", SessionToken=token, ClaimId="C").status_code == 200
    wire.clock.now += 1
    reply = wire.post("GetClaimStatus", SessionToken=token, ClaimId="C")
    assert fault(reply) == "SESSION_EXPIRED"


def submit(wire: Wire, token: str, **changes: str) -> httpx2.Response:
    values = {"ClaimId": "CLM-1", "Decision": "PARTIAL", "PayableAmount": "83767.00",
              "Remarks": "Room rent limit (clause 4.1)", "RequestId": "r-1"} | changes  # fmt: skip
    return wire.post("SubmitClaimDecision", SessionToken=token, **values)


def test_the_same_request_id_returns_the_first_result(wire: Wire) -> None:
    token = wire.login()
    first, again = submit(wire, token), submit(wire, token, PayableAmount="1.00")
    assert value(first, "ReferenceNumber") == value(again, "ReferenceNumber") != ""
    assert len(wire.core.submissions["CLM-1"]) == 1


def test_without_a_request_id_every_call_is_a_new_submission(wire: Wire) -> None:
    token = wire.login()
    first, again = submit(wire, token, RequestId=""), submit(wire, token, RequestId="")
    assert value(first, "ReferenceNumber") != value(again, "ReferenceNumber")


def test_a_claims_status_is_its_latest_submission(wire: Wire) -> None:
    token = wire.login()
    assert value(submit(wire, token), "Status") == "RECORDED"
    latest = submit(wire, token, RequestId="r-2", PayableAmount="90000.00")
    reply = wire.post("GetClaimStatus", SessionToken=token, ClaimId="CLM-1")
    names = ("Status", "ReferenceNumber", "PayableAmount")
    reference = value(latest, "ReferenceNumber")
    assert [value(reply, name) for name in names] == ["DECIDED", reference, "90000"]
    unknown = wire.post("GetClaimStatus", SessionToken=token, ClaimId="CLM-2")
    assert [value(unknown, name) for name in names] == ["PENDING", "", ""]


@pytest.mark.parametrize(
    "changes",
    [{"Decision": "approve"}, {"PayableAmount": "83,767"}, {"PayableAmount": "-1"},
     {"PayableAmount": "NaN"}, {"ClaimId": ""}],
)  # fmt: skip
def test_a_submission_outside_the_contract_is_refused(wire: Wire, changes: dict[str, str]) -> None:
    assert fault(submit(wire, wire.login(), **changes)) == "INVALID_REQUEST"
    assert wire.core.submissions == {}


def test_a_call_outside_the_contract_is_refused(wire: Wire) -> None:
    login = {"Username": "mock", "Password": "mock"}
    assert fault(wire.post("Login", namespace="http://other.example", **login)) == "INVALID_REQUEST"
    assert fault(wire.post("Login", action="", **login)) == "INVALID_REQUEST"
    assert fault(wire.post("Login", action='"x/GetPolicy"', **login)) == "INVALID_REQUEST"
    assert fault(wire.post("Login", Username="mock", Password="wrong")) == "INVALID_REQUEST"
    assert fault(wire.http.post("/core", content=b"hello")) == "INVALID_REQUEST"


def test_a_scripted_fault_hits_one_call(wire: Wire) -> None:
    token = wire.login()
    wire.core.next_faults.append("SYSTEM_BUSY")
    assert fault(submit(wire, token)) == "SYSTEM_BUSY"
    assert submit(wire, token).status_code == 200
