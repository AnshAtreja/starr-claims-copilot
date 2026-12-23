"""The SOAP client against the mock core: sessions, retries, lost answers and the circuit breaker.

The mock follows the published contract strictly and shares no code with the client."""

import asyncio
import threading
import time
from dataclasses import replace
from datetime import date
from decimal import Decimal

import httpx2
import pytest
import uvicorn
from pydantic import SecretStr

from claims_core.contract import Decision
from claims_core.submission import Submission
from claims_infra.core_system.client import Credentials, SoapCore
from claims_infra.core_system.factory import MOCK
from claims_infra.errors import CoreRejectedError, CoreUnavailableError
from core_mock.app import create_app
from core_mock.policies import MADE_UP
from core_mock.system import CoreSystem

SMART = "STH2409318"
DECISION = Submission("CLM-1", Decision.PARTIAL, Decimal("83767"), "Room rent limit", "r-1")


def test_a_policy_is_read_into_typed_values(mock_core) -> None:
    record = asyncio.run(mock_core.client.policy(SMART))
    assert (record.plan, record.sum_insured) == ("SMART", Decimal(1000000))
    assert (record.date_of_birth, record.first_policy_start) == (
        date(1985, 3, 14), date(2021, 4, 1),
    )  # fmt: skip
    assert (record.age, record.gender) == (41, "F")


def test_an_unknown_policy_is_none_and_is_not_asked_again(mock_core) -> None:
    assert asyncio.run(mock_core.client.policy("STH0000000")) is None
    assert mock_core.system.calls == ["Login", "GetPolicy"]


# --- Sessions ---


def test_one_login_serves_many_calls_and_is_renewed_before_the_core_ends_it(mock_core) -> None:
    async def scenario() -> None:
        for _ in range(45):
            assert await mock_core.client.claim("CLM-1") is None

    asyncio.run(scenario())
    assert mock_core.system.calls.count("Login") == 3  # after 20 calls and after 40
    assert mock_core.wire.sent == 48  # nothing was refused, so nothing was sent twice


def test_an_old_session_is_renewed_before_five_minutes(mock_core) -> None:
    async def scenario() -> None:
        await mock_core.client.claim("CLM-1")
        mock_core.now += 269
        await mock_core.client.claim("CLM-1")
        assert mock_core.system.calls.count("Login") == 1
        mock_core.now += 1
        await mock_core.client.claim("CLM-1")

    asyncio.run(scenario())
    assert mock_core.system.calls.count("Login") == 2
    assert mock_core.wire.sent == 5


def test_a_session_the_core_drops_is_replaced_and_the_call_made_again(mock_core) -> None:
    async def scenario() -> None:
        await mock_core.client.claim("CLM-1")
        mock_core.system.sessions.clear()  # as if the core had restarted
        assert await mock_core.client.policy(SMART) is not None

    asyncio.run(scenario())
    assert mock_core.system.calls == ["Login", "GetClaimStatus", "GetPolicy", "Login", "GetPolicy"]
    assert mock_core.waits == []


def test_callers_that_lose_their_session_together_share_one_login(mock_core) -> None:
    async def scenario() -> None:
        await mock_core.client.claim("CLM-1")
        mock_core.system.sessions.clear()
        found = await asyncio.gather(*(mock_core.client.policy(SMART) for _ in range(6)))
        assert None not in found

    asyncio.run(scenario())
    assert mock_core.system.calls.count("Login") == 2


# --- Retries ---


def test_a_busy_core_is_asked_again_after_growing_waits(mock_core) -> None:
    mock_core.system.next_faults.extend(["SYSTEM_BUSY"] * 3)
    assert asyncio.run(mock_core.client.policy(SMART)) is not None
    assert mock_core.waits == [1, 2, 4]


def test_a_core_that_stays_busy_is_reported_as_unavailable(mock_core) -> None:
    mock_core.system.next_faults.extend(["SYSTEM_BUSY"] * 4)
    with pytest.raises(CoreUnavailableError, match=r"failed 4 times.*SYSTEM_BUSY") as error:
        asyncio.run(mock_core.client.policy(SMART))
    assert error.value.retryable


def test_a_lost_answer_does_not_make_a_second_submission(mock_core) -> None:
    async def scenario() -> None:
        await mock_core.client.claim("CLM-1")  # logged in before the network fails
        mock_core.wire.lose_answers = 2
        receipt = await mock_core.client.submit(DECISION)
        (made,) = mock_core.system.submissions["CLM-1"]
        assert receipt.reference == made.reference
        assert (made.decision, made.amount) == ("PARTIAL", Decimal(83767))
        assert await mock_core.client.submit(DECISION) == receipt  # nor does sending it again
        later = await mock_core.client.submit(replace(DECISION, request_id="r-2"))
        assert later.reference != receipt.reference  # a new decision is a new submission

    asyncio.run(scenario())
    assert len(mock_core.system.submissions["CLM-1"]) == 2


def test_a_malformed_request_is_never_sent_again(mock_core) -> None:
    with pytest.raises(CoreRejectedError, match="INVALID_REQUEST") as error:
        asyncio.run(mock_core.client.submit(replace(DECISION, claim_id="")))
    assert not error.value.retryable
    assert mock_core.system.calls == ["Login", "SubmitClaimDecision"]


def test_remarks_survive_the_trip_whatever_they_contain(mock_core) -> None:
    remarks = 'Room < limit & "co-pay" </Remarks><Decision>APPROVE</Decision> ₹83,767\x0b'
    asyncio.run(mock_core.client.submit(replace(DECISION, remarks=remarks)))
    (made,) = mock_core.system.submissions["CLM-1"]
    assert made.remarks == remarks.replace("\x0b", " ")  # XML cannot carry a control character
    assert made.decision == "PARTIAL"


# --- A core that is down ---


def test_a_dead_core_is_left_alone_until_a_cooldown_has_passed(mock_core) -> None:
    async def scenario() -> None:
        mock_core.wire.cut = True
        for _ in range(10):
            with pytest.raises(CoreUnavailableError):
                await mock_core.client.policy(SMART)
        assert mock_core.wire.sent == 5  # not 40: the circuit opened on the fifth failure
        mock_core.now += 30
        with pytest.raises(CoreUnavailableError):
            await mock_core.client.policy(SMART)
        assert mock_core.wire.sent == 6  # one look, still down
        mock_core.wire.cut = False
        mock_core.now += 30
        assert await mock_core.client.policy(SMART) is not None
        assert await mock_core.client.policy(SMART) is not None

    asyncio.run(scenario())


def test_refusals_do_not_count_as_a_dead_core(mock_core) -> None:
    async def scenario() -> None:
        for _ in range(8):
            assert await mock_core.client.policy("STH0000000") is None
        assert await mock_core.client.policy(SMART) is not None

    asyncio.run(scenario())


def test_a_refused_login_is_not_repeated_at_once(mock_core) -> None:
    http = httpx2.AsyncClient(transport=mock_core.wire)
    wrong = Credentials("mock", SecretStr("old-password"))
    core = SoapCore(http, "http://core.test/core", wrong, clock=lambda: mock_core.now)

    async def scenario() -> None:
        for _ in range(3):
            with pytest.raises(CoreUnavailableError) as error:
                await core.policy(SMART)
            assert "old-password" not in str(error.value)

    asyncio.run(scenario())
    assert mock_core.system.calls == ["Login"]


# --- Replies the contract does not describe ---


def client_for(*replies: tuple[int, str]) -> SoapCore:
    """A client whose every call gets the next scripted reply; waits cost nothing."""
    script = iter(replies)

    async def handler(request: httpx2.Request) -> httpx2.Response:
        status, body = next(script)
        return httpx2.Response(status, text=body)

    async def no_wait(seconds: float) -> None:
        return None

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return SoapCore(http, "http://core.test/core", MOCK, sleep=no_wait)


def soap(body: str, prefix: str = "soapenv") -> str:
    return (
        f'<{prefix}:Envelope xmlns:{prefix}="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<{prefix}:Body>{body}</{prefix}:Body></{prefix}:Envelope>"
    )


LOGIN = (200, soap("<LoginResponse><SessionToken>t</SessionToken></LoginResponse>"))


def test_element_case_nesting_and_formats_may_differ_from_what_we_expect() -> None:
    policy = (
        '<ns1:getPolicyResponse xmlns:ns1="urn:x"><return><policynumber>STH1</policynumber>'
        "<PLAN>Starr Senior Care</PLAN><sumInsured>INR 5,00,000.00</sumInsured>"
        "<dateOfBirth>02/08/1959</dateOfBirth><age/>"
        "<firstPolicyStartDate>2026-01-15T00:00:00+05:30</firstPolicyStartDate>"
        "</return></ns1:getPolicyResponse>"
    )
    record = asyncio.run(client_for(LOGIN, (200, soap(policy, "S"))).policy("STH1"))
    assert record is not None
    assert (record.plan, record.sum_insured) == ("Starr Senior Care", Decimal(500000))
    assert (record.date_of_birth, record.first_policy_start) == (
        date(1959, 8, 2), date(2026, 1, 15),
    )  # fmt: skip
    assert (record.age, record.gender) == (None, None)


@pytest.mark.parametrize(
    "fault",
    [
        "<soapenv:Fault><faultcode>POLICY_NOT_FOUND</faultcode><faultstring>no</faultstring>"
        "</soapenv:Fault>",
        "<Fault><faultcode>soap:Client</faultcode><faultstring>Policy lookup failed</faultstring>"
        "<detail><code>POLICY_NOT_FOUND</code></detail></Fault>",
    ],
)
def test_the_contracts_code_is_found_anywhere_in_a_fault(fault: str) -> None:
    assert asyncio.run(client_for(LOGIN, (500, soap(fault))).policy("STH1")) is None


def test_an_unpublished_client_fault_is_our_mistake_and_a_server_fault_may_pass() -> None:
    def fault(side: str) -> tuple[int, str]:
        code = f"<faultcode>soapenv:{side}</faultcode><faultstring>odd</faultstring>"
        return 500, soap(f"<soapenv:Fault>{code}</soapenv:Fault>")

    with pytest.raises(CoreRejectedError):
        asyncio.run(client_for(LOGIN, fault("Client")).policy("STH1"))
    answer = (200, soap("<Policy><PolicyNumber>STH1</PolicyNumber></Policy>"))
    record = asyncio.run(client_for(LOGIN, fault("Server"), answer).policy("STH1"))
    assert record is not None


def test_an_empty_policy_is_not_an_answer() -> None:
    empty = (200, soap("<GetPolicyResponse><Policy/></GetPolicyResponse>"))
    with pytest.raises(CoreUnavailableError, match="no PolicyNumber"):
        asyncio.run(client_for(LOGIN, *[empty] * 4).policy("STH1"))


def test_a_claim_the_core_knows_nothing_about_is_none_however_it_says_so() -> None:
    refused = (
        "<Fault><faultcode>Client</faultcode><faultstring>INVALID_REQUEST</faultstring></Fault>"
    )
    for reply in ((200, soap("<r><Status>UNKNOWN</Status></r>")), (500, soap(refused))):
        assert asyncio.run(client_for(LOGIN, reply).claim("CLM-9")) is None


@pytest.mark.parametrize(
    "broken",
    [
        (502, "<html><body>Bad gateway</body></html>"),
        (504, "<!DOCTYPE html><html></html>"),
        (200, ""),
        (200, "<soapenv:Envelope"),
        (200, '<!DOCTYPE x [<!ENTITY e "x">]>' + soap("<Status>&e;</Status>")),
    ],
)
def test_a_reply_that_is_not_soap_is_tried_again(broken: tuple[int, str]) -> None:
    answer = (200, soap("<r><ReferenceNumber>R1</ReferenceNumber></r>"))
    receipt = asyncio.run(client_for(LOGIN, broken, answer).submit(DECISION))
    assert receipt.reference == "R1"


def test_a_submission_without_a_reference_is_not_taken_as_delivered() -> None:
    empty = (200, soap("<SubmitClaimDecisionResponse/>"))
    with pytest.raises(CoreUnavailableError, match="no ReferenceNumber"):
        asyncio.run(client_for(LOGIN, *[empty] * 4).submit(DECISION))


# --- Over a real socket ---


def test_a_real_timeout_loses_the_answer_and_not_the_submission() -> None:
    """No stand-ins: a server that needs longer than the client waits. The core has the decision
    after the first attempt, the client gives up, and there is still only one submission."""
    core = CoreSystem(MADE_UP)
    config = uvicorn.Config(create_app(core, latency=(0.4, 0.4)), port=0, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]

    async def no_wait(seconds: float) -> None:
        return None

    async def scenario() -> None:
        async with httpx2.AsyncClient(timeout=2, trust_env=False) as http:
            client = SoapCore(http, f"http://127.0.0.1:{port}/core", MOCK, sleep=no_wait)
            assert await client.claim("CLM-1") is None
            http.timeout = httpx2.Timeout(0.1)
            with pytest.raises(CoreUnavailableError, match="ReadTimeout"):
                await client.submit(DECISION)
            http.timeout = httpx2.Timeout(2)
            receipt = await client.submit(DECISION)
            (made,) = core.submissions["CLM-1"]
            assert receipt.reference == made.reference

    try:
        asyncio.run(scenario())
    finally:
        server.should_exit = True
        thread.join(timeout=5)
