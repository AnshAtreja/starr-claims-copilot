# ADR-0005: Build to an interface and a mock core while the sandbox is down

- Status: accepted (updated 2026-12-22: sandbox back, contract published)
- Date: 2026-12-21

## Context
The hosted SOAP sandbox (`d1qs58m00pgcoj.cloudfront.net`) had no DNS record on 21 Dec, from three
independent resolvers, while the claims-pack host on the same CDN resolved. Member details (plan,
age, sum insured, first policy start date) live only in the core system. Waiting for the
organisers would block adjudication work.

## Decision
Define a `CoreClient` port (`get_member`, `submit_decision`, `get_claim_status`) and build two
adapters: the real SOAP client and `services/core-mock`, a SOAP/XML service that reproduces the
brief's behaviour (login sessions that expire, 2-6 s latency, injectable faults, duplicate
submissions). The adapter is chosen by `CORE_USE_MOCK`. The blocker and its evidence went to the
organisers immediately.

## Consequences
- The session, retry and idempotency logic is tested deterministically, including failure modes
  the real sandbox would rarely show on demand.
- When the sandbox returns, only the SOAP envelope mapping may need adjusting to the real WSDL;
  a smoke test confirms it.
- Until then, member data comes from ID cards (marked unverified), and the first policy start
  date, which only the core holds, is taken from the mock.

## Alternatives considered
- **Wait for the sandbox:** loses days with no guarantee of a fix.
- **Hard-code member data:** cannot exercise sessions, retries or idempotency, which are graded.

## Update (2026-12-22)
The organisers published a working host, `d1zpa9eaxy19y4.cloudfront.net`, which serves a
plain-text contract instead of a WSDL
([`../integration/core-soap-contract.md`](../integration/core-soap-contract.md)). It matches what
we built for: expiring sessions (5 minutes or 25 calls), 2-6 s latency and an idempotency key
(`RequestId`). The port's member lookup becomes `get_policy`, after the `GetPolicy` operation.
The decision stands: the adapter targets the published contract, and the mock mirrors it for tests
and fault drills.

As built in Phase 4, there is one adapter, the SOAP client, and it talks to either core; the mock is
a server with the same contract, not a second adapter. The port became two, one per use:
`PolicyDirectory` and `DecisionLedger` (ADR-0010).

The live check on the evening of 22 Dec found that one thing was read wrongly: the core names plans
by a code (`SMART`), not as the ID card prints them. Where the contract is silent, the mock now
answers as the sandbox does.
