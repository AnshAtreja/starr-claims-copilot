# ADR-0010: Deliver each decision to the core once, and ask it who is insured

- Status: accepted
- Date: 2026-12-22

## Context
The insurer's core takes 2 to 6 seconds a call, ends a session after 5 minutes or 25 calls and is
sometimes busy. A call that times out may still have been carried out, and a decision sent again
without the same `RequestId` becomes a second submission: a claim could be paid twice. A decision
that is lost leaves a patient unpaid. Officers cannot wait for any of this. There is no WSDL, only
a page of text that leaves some details of the replies open.

## Decision
1. **One transaction, then delivery in the background.** An officer's decision, the job that
   delivers it, the claim's status and the audit event are saved together or not at all. The `jobs`
   table is the outbox: it already has leases, retries and a dead letter, so there is no second
   queue to run. The core's answer is stored on the decision.
2. **The decision's random id is the `RequestId`.** Every retry carries the same one, so the core
   answers with its first result. A new decision has a new id and is a new submission on purpose.
3. **One process of its own sends them, one at a time, in order** (`make core-sync`). A slow core
   never holds up the reading of claims, and a claim's latest decision arrives last. A decision that
   was replaced before it was sent is not sent.
4. **Retries at two levels.** Inside a call: up to 4 attempts, seconds apart, after a busy core, a
   timeout or an unreadable reply. Then the job: up to 300 runs, at most 10 minutes apart, which is
   about a day. A fault that says the request itself is wrong is not retried.
5. **Sessions are replaced early,** after 20 calls or 4.5 minutes. If the core still says
   `SESSION_EXPIRED`, all waiting callers share one new login and the call is made again.
6. **A circuit breaker** stops calling after 5 failures in a row and looks again every 30 seconds.
   A refused login opens it at once: repeating a wrong password could lock the account.
7. **The core's record of a policy wins over the ID card** for plan, sum insured, date of birth and
   first policy start. Differences are noted for the officer. If the core does not know the policy,
   or names someone who cannot be the patient, the claim is a `query`. If it does not answer, the
   claim goes on with the ID card, and the waiting periods are marked as not verified.
8. **Reconciliation repairs only what is safe.** `make reconcile` compares the last days' decisions
   with `GetClaimStatus`. A decision the core does not have is sent again with its own `RequestId`.
   If the core holds something we never sent, a person looks.
9. **We write strictly and read liberally.** Requests follow the contract to the letter. Replies are
   read by element name in any case, namespace or nesting, and a fault by the contract's code
   anywhere in it.
10. **The mock shares no code with the client** and refuses anything the contract does not allow, so
    a misreading on one side shows up as a failing test.

## Consequences
- The core ends up with each decision once as long as it honours `RequestId`, as its contract
  says. The insurer's sandbox does (22 Dec, `make core-check SUBMIT=1`): a submission sent twice
  came back with one reference.
- Run exactly one core-sync process. Two could deliver two decisions on one claim in the wrong
  order. At about 4 seconds each, one process delivers over 6,000 decisions in a working day, and
  40,000 claims a month are about 2,000.
- A claim read while the core is down is not looked up again by itself. Its draft says that the waiting
  periods were not verified. Since 27 Dec the officer can have it read again once the core is back:
  no page is read a second time, and the policy is looked up.
- A person must act on two things: a dead delivery (an error in the log and an audit event; the
  claim keeps the status `sync_retrying`) and a difference that reconciliation reports.
- Reconciliation runs on demand. Scheduling it belongs to the deployment.

## Alternatives considered
- **Calling the core from the workbench:** the officer would wait up to a minute, and would have to
  guess what a timeout means.
- **A separate outbox table with its own poller:** a second queue with the same rules as the first.
- **`RequestId` as a hash of claim and decision ids** (our first design): it adds nothing when the
  decision's id is already random. With numbered ids, a rebuilt database would repeat old keys, and
  the core would answer a new decision with an old result.
- **Correcting every difference automatically:** it could undo a correction made in the core on
  purpose, or pay twice.
- **A SOAP library (zeep) or lxml:** zeep needs a WSDL and there is none. Python's own XML parser is
  enough for four small messages. A reply with a document type declaration, which entity attacks
  need, is refused before parsing.
