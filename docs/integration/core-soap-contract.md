# Core system contract (SOAP sandbox)

**Source:** the plain-text description served at the sandbox root,
`GET https://d1zpa9eaxy19y4.cloudfront.net/`, read on 22 Dec 2026 at 00:42 IST without
credentials. `?wsdl` returns the same text, so there is no WSDL: this page is our copy of the
contract. The host first given in the brief (`d1qs58m00pgcoj.cloudfront.net`) had no DNS record on
21 Dec; see the blocker log in [`../discovery/discovery.md`](../discovery/discovery.md).

## Transport

- SOAP 1.1 envelopes, `POST /core`, with a `SOAPAction` header.
- Namespace `http://starrhealth.example/core/v1`.
- Responses take 2 to 6 seconds.
- A session expires after 5 minutes or 25 calls, whichever comes first.

## Operations

| Operation | Inputs | Outputs | Where we use it |
|---|---|---|---|
| `Login` | `Username`, `Password` | `SessionToken` | Session manager |
| `GetPolicy` | `SessionToken`, `PolicyNumber` | `Policy`: `PolicyNumber`, `Plan`, `MemberName`, `Age`, `Gender`, `DateOfBirth`, `SumInsured`, `FirstPolicyStartDate` | Member stage: plan and sum insured (limits), age (co-pay), first policy start date (waiting periods), name and age cross-check (`name_age_mismatch`) |
| `SubmitClaimDecision` | `SessionToken`, `ClaimId`, `Decision` (`APPROVE`, `PARTIAL`, `REJECT`, `QUERY`), `PayableAmount`, `Remarks`, `RequestId` | `ReferenceNumber`, `Status` | Core-sync outbox |
| `GetClaimStatus` | `SessionToken`, `ClaimId` | `Status`, `ReferenceNumber`, `PayableAmount` | Delivery confirmation and reconciliation |

Our decision values map one to one: `approve` → `APPROVE`, `partial` → `PARTIAL`,
`reject` → `REJECT`, `query` → `QUERY`.

## Faults

| Fault | Meaning | Our handling |
|---|---|---|
| `SESSION_EXPIRED` | The session is older than 5 minutes or past 25 calls | One single-flight re-login, then retry the call once |
| `SYSTEM_BUSY` | Transient overload | Retry with exponential backoff and full jitter, then dead-letter |
| `POLICY_NOT_FOUND` | Unknown policy number | No retry; the claim goes to an officer as a query |
| `INVALID_REQUEST` | Our request is malformed | No retry; dead-letter and alert, because it is a bug on our side |

## Idempotency

The contract says that `RequestId` makes `SubmitClaimDecision` idempotent: the same `RequestId`
returns the first result, and without it every call creates a new submission. So every
submission carries `RequestId = sha256(claim_id + decision_id)`, the outbox message's idempotency
key. A retry after a timeout re-sends the same `RequestId` and gets the original
`ReferenceNumber` back. A new officer decision (an override) has a new decision id, so it is a new
submission on purpose.

## Session policy

Each worker process holds its own session token and counts its calls and its age. It logs in
again before the limits, after 20 calls or 4.5 minutes, so normal traffic never meets
`SESSION_EXPIRED`; the fault path stays as the safety net.

## Still to confirm with the owner's live smoke test

The owner runs the first authenticated calls; agent sessions do not sign in to the sandbox.

- Element names and casing in responses, and the shape of a fault (`faultcode`, `faultstring`
  or a detail element).
- Date format (`DateOfBirth`, `FirstPolicyStartDate`) and amount format (`SumInsured`,
  `PayableAmount`).
- The values `Status` can take.
- Whether `Login` counts toward the 25 calls, and whether several sessions may be open at once.
