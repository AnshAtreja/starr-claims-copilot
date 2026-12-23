# Core system contract (SOAP sandbox)

**Source:** the plain-text description served at the sandbox root,
`GET https://d1zpa9eaxy19y4.cloudfront.net/`, read on 22 Dec 2026 at 00:42 IST without
credentials. `?wsdl` returns the same text, so there is no WSDL: this page is our copy of the
contract. What it leaves open we learned by calling the sandbox on the evening of 22 Dec (last two
sections). The host first given in the brief (`d1qs58m00pgcoj.cloudfront.net`) had no DNS record on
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
| `GetPolicy` | `SessionToken`, `PolicyNumber` | `Policy`: `PolicyNumber`, `Plan`, `MemberName`, `Age`, `Gender`, `DateOfBirth`, `SumInsured`, `FirstPolicyStartDate` | Member stage: plan and sum insured (limits), date of birth (co-pay), first policy start date (waiting periods), and whether the member is the patient |
| `SubmitClaimDecision` | `SessionToken`, `ClaimId`, `Decision` (`APPROVE`, `PARTIAL`, `REJECT`, `QUERY`), `PayableAmount`, `Remarks`, `RequestId` | `ReferenceNumber`, `Status` | The core sync process, once per officer decision |
| `GetClaimStatus` | `SessionToken`, `ClaimId` | `Status`, `ReferenceNumber`, `PayableAmount` | Reconciliation |

Our decision values map one to one: `approve` → `APPROVE`, `partial` → `PARTIAL`,
`reject` → `REJECT`, `query` → `QUERY`.

## Faults

| Fault | Meaning | Our handling |
|---|---|---|
| `SESSION_EXPIRED` | The session is older than 5 minutes or past 25 calls | One new login, shared by every caller that was waiting, then the call once more |
| `SYSTEM_BUSY` | Transient overload | Up to 4 attempts with exponential backoff and full jitter. Then a claim goes on without the core, and a decision waits for the next run of its job |
| `POLICY_NOT_FOUND` | Unknown policy number | No retry; the claim goes to an officer as a query |
| `INVALID_REQUEST` | Our request is malformed | No retry. A decision is dead-lettered with an audit event, because it is a bug on our side. From `Login` it means that our credentials were refused: calls stop, and one looks again every 30 seconds |

## Idempotency

The contract says that `RequestId` makes `SubmitClaimDecision` idempotent: the same `RequestId`
returns the first result, and without it every call creates a new submission. So every submission
carries the id of the officer's decision, a random UUID, as its `RequestId`. A retry after a timeout
sends the same one and gets the original `ReferenceNumber` back. A new officer decision has a new id,
so it is a new submission on purpose.

## Session policy

Each process holds its own session token and counts its calls and its age. It logs in again before
the limits, after 20 calls or 4.5 minutes, so normal traffic never meets `SESSION_EXPIRED`; the
fault path stays as the safety net.

## What the page leaves open

There is no WSDL, so we write exactly what the page says and read replies liberally
(`packages/claims-infra/src/claims_infra/core_system/envelope.py`). The sandbox's answers are those
of 22 Dec; the mock core gives the same ones.

| Open point | What the sandbox does | What our client does |
|---|---|---|
| The name of a plan | A code: `SMART`, `FAMILY` or `SENIOR`, not the name printed on the ID card | Each ruleset lists its plan's names (`plan_names`) |
| What `GetClaimStatus` answers for a claim without a decision | `Status` `PENDING`, with an empty `ReferenceNumber` and `PayableAmount`, also for a claim it has never seen | Reads a reply without a `ReferenceNumber`, or a refusal, as "none" |
| The values `Status` can take | `RECORDED` from a submission, then `DECIDED` from `GetClaimStatus` | Stores it; nothing depends on it |
| Where a fault carries its code | HTTP 500; the code in `detail/core:ErrorCode`, a sentence in `faultstring` ("No such policy"), `soapenv:Client` in `faultcode` | Looks for the contract's codes anywhere in the fault. A fault with none of them counts as our mistake when SOAP calls it a `Client` fault; otherwise it is retried |
| Case, prefix and nesting of the element names in replies | The published names with a `core:` prefix, a policy's values inside `core:Policy` | Finds a value by its element name, whatever the case, prefix or nesting |
| Formats of dates and amounts | ISO dates; whole rupees without commas (we submitted 0.00 and read back 0) | Reads ISO and day-first dates, with or without a time, and amounts with or without commas, a currency or decimals |
| The value of `SOAPAction` | Accepts ours | Sends `"http://starrhealth.example/core/v1/<Operation>"`, the usual form |
| Whether a login ends the user's older session | No | Each process keeps its own session |
| Whether `Login` counts toward the 25 calls | Not tried | It does not matter: we log in again after 20 |
| Whether `Login` returns more than the token | Yes: `ExpiresInSeconds`, 300 | Does not need it: a session is replaced after 4.5 minutes |
| The longest `Remarks` it accepts | Not tried | Sends the officer's reason in full |
| Whether `MemberName` is the patient or the policyholder | The patient, in all 60 claims of the pack | Someone else's name makes the claim a query |

## Live check

With `CORE_SOAP_PASSWORD` in `.env`:

```bash
CORE_USE_MOCK=false make core-check             # reads only, under a minute
CORE_USE_MOCK=false make core-check SUBMIT=1    # also submits one made-up claim twice, under one RequestId
CORE_USE_MOCK=false make eval ARGS="--core --config default"   # the pack's 60 claims with the core's records
```

The first two print every reply with its values masked and say what differs from what the client
expects. The third replays the recorded model answers, so it costs nothing, and writes its report to
`data/work/evals/`. All three ran on 22 Dec 2026:

- **One difference, now fixed:** the names of the plans matched no ruleset, so the plan on the ID card
  was used. The first command now ends with "everything is as the client expects".
- **Submitting twice is safe:** the same `RequestId` gave the same `ReferenceNumber`, and
  `GetClaimStatus` shows it. This left one made-up claim in the sandbox (`COPILOT-CHECK-...`, a query
  for ₹0).
- **The core knows all 58 policies** behind the pack's 60 claims, and their start dates put 11 claims
  inside a waiting period ([data findings](../discovery/data-findings.md), section 9).
- **Speed:** 4.3 s for a typical call and 6.3 s for the slowest of 59. One answered `SYSTEM_BUSY` and
  went through on the retry. Asking the core adds about 5 s to a claim, logins included.
- **Eight of the 60 claims also need a model's answer** to a clause question. None was recorded at the
  time, so the live run stopped there for them. The three different answers were bought afterwards
  (₹2.19). With them, and the sandbox's answers replayed, every claim finishes and the gold claims are
  20/20.
