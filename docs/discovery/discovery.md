# Discovery: Starr Health claims copilot

Owner: Ansh Atreja · Started 21 Dec 2026 · Living document (updated as answers arrive)

## 1. The problem in one paragraph

Starr Health receives ~40,000 claims a month. Each claim is a bundle of 10 to 40 pages that an
officer reads end to end, re-keys, checks against one of three policy wordings, checks for fraud
and decides. Turnaround is 4 days and the regulator wants it faster. The work is mostly reading
and arithmetic under rules that are written down: exactly where software can take the load off,
as long as an officer stays accountable and can see why every number is what it is.

## 2. Stakeholders

| Who | What they need from the copilot | How we involve them |
|---|---|---|
| Claims officers (5 in the pilot) | Less re-keying, fewer missed deductions, confidence in every number | Shadowing in week 1, daily feedback in the pilot, override reasons |
| Head of claims / medical adjudicator | Correct rule interpretation, consistency across officers | Signs off the rulesets and every rule change |
| Fraud / SIU team | Early, explainable signals with few false alarms | Reviews flag precision weekly; supplies known fraud patterns |
| IT (core system owners) | A safe integration with the SOAP core; no duplicate postings | WSDL, UAT access, session limits, change windows |
| Compliance / DPO | Data in India, auditability, DPDP and IRDAI obligations | Approves the residency design and model providers |
| Finance | Correct payouts, no leakage | QA sampling results |
| Policyholders and hospitals (indirect) | Faster, consistent decisions | Turnaround and grievance metrics |

## 3. Current process (as-is, to validate on site)

1. Claim pack arrives (scans, photos) and is indexed against the policy number.
2. Officer reads every page, re-keys patient, dates, diagnosis and bill lines.
3. Officer looks up the member in the core system: plan, age, sum insured, policy start date.
4. Officer applies waiting periods, exclusions, non-payables, room-rent limit with proportionate
   deduction, sub-limits and co-pay, usually in a spreadsheet.
5. Officer checks for duplicates and inconsistencies from memory and by eye.
6. Officer decides; the decision is keyed into the core system.

Hypothesis on where the 4 days go: most of it is queue wait plus document chasing, not reading
time. We will measure: arrival → first touch → decision → posted, per officer, in week 1.

## 4. Constraints from the brief

- The core system is a legacy SOAP service with 2 to 6 second responses and sessions that expire
  after 5 minutes or 25 calls (from its published contract).
- Data must stay in India.
- The client will change scope mid-week (change request lands Wed 23 Dec, 10:00).
- Automated tests call an exact eval hook contract on our deployment with hidden claims,
  including planted fraud, one after another.

## 5. What the data showed

Summary below; details and worked examples in `data-findings.md`.

- All 144 claim PDFs are single-page image scans with no text layer, and 142 more files are phone
  photos (skew, background, handwriting). OCR or a vision model is mandatory for everything.
- The three policy wordings are one page each, with numbered clauses that differ on room-rent
  limit, cataract sub-limit and co-pay. Our arithmetic reproduces the gold payable amounts to the
  rupee for every case checked so far.
- The gold set's `total_billed` is the sum of line items, even when the printed total was
  tampered (CLM008). Its dates are the true dates even when the documents were tampered (CLM016).
- "approve" allows small non-payable deductions; "partial" starts somewhere between 1.5% and 9.1%
  deducted. We calibrate a materiality threshold and confirm it with the client.
- No two files are byte-identical, so duplicates must be found by content, not by file hash.

## 6. Questions for the client (prioritised)

| # | Question | Why it matters | Assumption until answered |
|---|---|---|---|
| 1 | The core sandbox URL has no DNS record (checked 21 Dec 23:45 IST). What is the correct endpoint and WSDL? | Member data (plan, age, sum insured, first policy start date) lives only there | **Answered 22 Dec:** new host `d1zpa9eaxy19y4.cloudfront.net`, with a plain-text contract instead of a WSDL ([`../integration/core-soap-contract.md`](../integration/core-soap-contract.md)) |
| 2 | Which operations exist (login, member lookup, decision push, status)? Does the core honour an idempotency key? | Safe retries without double posting | **Answered 22 Dec:** `Login`, `GetPolicy`, `SubmitClaimDecision` and `GetClaimStatus`; `RequestId` makes submissions idempotent |
| 3 | When is a claim "approve" vs "partial" if only small non-payables are deducted? | Decision accuracy | Approve when payable ≥ 95% of billed |
| 4 | Rounding: per line or on the total? Half-up? | Payable accuracy | **Answered by the gold set (22 Dec):** each line to whole rupees, half-up (CLM010, CLM015; data findings, section 7); still to confirm with the client |
| 5 | What does `"network": true` in the test payload mean: network hospital (clause 1.2)? | A co-pay or limit may depend on it | **Answered by the change request (24 Dec):** yes. From 1 Jan 2027 a hospital outside the network costs a 15% co-pay. Which hospitals are in it is open ([CR-001](../change-requests/CR-001.md), question 5) |
| 6 | For a "query", should the payable amount still be computed? | The gold set shows amounts on queries | Yes, always compute it |
| 7 | Is a duplicate bill only across claims, or also a resubmission of the same claim? | Avoid flagging legitimate resubmissions | Across different claims, and only the later claim is flagged; copies inside one claim are set aside; a claim sent again under its own id is a resubmission, not a duplicate |
| 8 | Does the core return the remaining sum insured for the policy year? | Clause 1.3 cap | `GetPolicy` returns the sum insured but not the remaining balance: cap at the full sum insured |
| 9 | Annexure II (day-care procedures) is not in the pack. Is cataract day care? | Clause 1.1 (24-hour rule) | **Answered by the change request (24 Dec):** yes, and five more treatments. Whether the six are the whole annexure is open ([CR-001](../change-requests/CR-001.md), question 1) |
| 10 | Which model providers and regions are approved? Can de-identified text leave India? | Residency design | Only synthetic data leaves India in the pilot; provider options checked 22 Dec (ADR-0004) |
| 11 | Who may override, up to what amount? | Workbench permissions | Officers override with a reason; above ₹1,00,000 needs a supervisor |
| 12 | Turnaround clock: from upload, from the last document, or from registration? | The success metric | From receipt of the last document |
| 13 | Can several core sessions be open at once, and does `Login` count toward the 25-call limit? | Session design for concurrent workers | **Answered by the sandbox (22 Dec):** several can be open, and a login does not end the older one. We log in again after 20 calls or 4.5 minutes, so whether `Login` counts does not matter |
| 14 | The gold set has no fraud labels. Do you agree with the seven claims we marked in the pack? | Fraud precision and recall are measured against them | Our labels stand (data findings, section 8) |
| 15 | In the core's `GetPolicy`, is `MemberName` the patient or the policyholder? On a family policy they can be two people | A claim under somebody else's policy must not be paid | The patient, as in all 60 claims of the pack: someone else's name sends the claim to an officer, and no fraud flag is raised |
| 16 | What should happen to a claim whose policy number the core does not know? And does the sandbox hold the policies of every claim that will be sent to the live link? | A mistyped number must not be paid, and must not look like fraud. But every claim under a policy that is missing in the sandbox becomes a query | A query, with the amount still worked out |
| 17 | Is the core's `FirstPolicyStartDate` the start of continuous cover (clause 3.2)? After a break in cover, or a move from another insurer, another date may count | It decides whether a claim is rejected: 11 of the pack's 60 claims | It is the start of continuous cover, as the core holds it |
| 18 | When the core does not answer, should a claim for a condition listed in clause 3.2 wait for it, or go to an officer as a query? | Without the date its draft says payable. In the pack that is ₹6,48,300 over 11 claims | The draft says that the waiting periods are not verified; in the pilot an officer approves every draft |
| 19 | Clause 3.1 exempts accidents and clause 3.2 does not mention them. Is a listed treatment after an accident, such as a knee replacement, also refused for 24 months? | We reject it without asking whether it was an accident | As written: clause 3.2 has no exception |
| 20 | No clause names some usual hospital charges, such as an ambulance or physiotherapy. Are they payable, and are they reduced with the room (clause 4.2)? | One such line sends the whole claim to an officer. The pack has none, so we cannot say how often that happens | The software does not decide: an officer looks, and the amount counts the line as billed |

## 7. Blocker log

| Date | Blocker | Evidence | Action | Mitigation |
|---|---|---|---|---|
| 21 Dec | Core SOAP sandbox unreachable | `d1qs58m00pgcoj.cloudfront.net` returns NOERROR with no A, AAAA or CNAME record from the system resolver, 8.8.8.8 and 1.1.1.1; the claims-pack host on the same CDN resolves | Raised with the organisers with the evidence | Built to an interface plus a mock core (ADR-0005); switch by configuration when it is back |
| 22 Dec | Resolved: the organisers published a new host | `d1zpa9eaxy19y4.cloudfront.net` resolves and serves the contract (checked 00:42 IST) | Contract transcribed in `docs/integration/core-soap-contract.md` | The adapter targets it; the mock mirrors it for tests and fault drills; checked live the same evening (last section of the contract) |
