# Build plan

We work in phases, not days. Each phase has a goal and exit criteria, and it is done when the
exit criteria pass, not when a date arrives. Three dates are fixed by the brief and sit outside
the phases:

| Fixed date (IST) | What it means for the plan |
|---|---|
| Wed 23 Dec, 10:00 | The change request unlocks. Phase 6 starts within the hour and interrupts whatever phase is running. |
| Sun 27 Dec, 23:59 | Submission closes. We aim to submit by 20:00, leaving 4 hours of buffer. |
| Until 31 Jan 2027 | The live link must keep working without us. |

## Order, and why

Scoring drives the order. 48 of 100 points come from accuracy on hidden claims (extraction 18,
adjudication 20, fraud 10), so the end-to-end path through the eval hook comes first, accuracy is
tuned with evals, and the workbench and polish come after. The rules engine (Phase 2) should exist
before the change request lands, because the change request changes rules.

Infrastructure is a parallel track. As soon as AWS access works, a walking skeleton (health check
and eval hook) goes live in Mumbai, so every later phase ships to the real environment and
Phase 7 hardens a running system instead of deploying for the first time.

## Overview

| Phase | Goal | Brief | Status |
|---|---|---|---|
| 0. Foundations | Understand the problem and set up the repo | M1 (draft) | Done |
| 1. Ingestion and extraction | Turn uploaded files into structured, source-linked fields | M2, eval hook | Done 22 Dec |
| 2. Adjudication | Compute the payable amount with a reason on every line | M3 | Done 22 Dec |
| 3. Fraud signals | Catch the four planted fraud patterns, with evidence | M4 | Done 22 Dec |
| 4. Core integration | Push decisions safely to the legacy SOAP core | M6 | Done 22 Dec |
| 5. Workbench and audit | Officers can trust a number, decide and be accountable | M5, G2 | Done 22 Dec |
| 6. Change request | Ship the client's mid-week change safely | M7 | Done 24 Dec, live 25 Dec |
| 7. Deploy and harden | The live link survives evaluation unattended | G1, live link | Done 23 Dec |
| 8. Bonus | Extra points once the core is solid | Bonus | Done 25 Dec |
| 9. Submission | Hand in a complete, public, explainable repo | Checklist | Repo ready 25 Dec |

## Phase details

### Phase 0: Foundations (done)

- **Scope:** claims-pack analysis, discovery, rollout plan, architecture, ADRs, agent rules,
  workspace skeleton, CI.
- **Exit criteria:** `make check` green; docs pushed. Met on 22 Dec.

### Phase 1: Ingestion and extraction

- **Scope:** Postgres schema and migrations; job queue (leases, backoff, dead letter); document
  storage; intake (multi-file upload and SSRF-safe URL download); page rendering; Tesseract OCR
  with word boxes; page classifier; LLM gateway (per-task provider routes, residency guard,
  record/replay cache, cost tracking: built 22 Dec with the Gemini adapter); extraction
  schemas per document type; grounding values to OCR boxes; field resolution across documents;
  eval hook wired end to end; field-level evals.
- **Exit criteria:** `make eval` reports field F1 on the 20 gold claims; the report compares at
  least two route configurations on field F1 and ₹ per claim; the eval hook returns `ready` for
  a local claim.
- **Status (22 Dec):** done; all three exit criteria met. Field F1 on the 20 gold claims: 1.000
  with Gemini Helium reading (₹2.58 per claim, 8.3 s), 1.000 with Gemini Flash-Lite (₹0.44 per
  claim, 5.0 s), 0.960 with OCR alone (₹0, 1.8 s): `evals/reports/2026-12-22-fields.md`. The
  eval hook returns `ready` through Postgres and a separate worker process (CLM001 in 5.3 s).
  Helium stayed the default reader until a stricter test could tell the two apart. None did, not
  even all 60 claims page by page (Phase 3), so Flash-Lite reads now.

### Phase 2: Adjudication

- **Scope:** clause index from the policy wordings; versioned plan rulesets; rules engine with a
  step trail on every line; decision logic; LLM categorisation of bill lines with verified
  citations; member lookup through the core client (mock first).
- **Exit criteria:** gold payable exact on at least 18 of 20 claims (target 20); decision
  accuracy at least 18 of 20.
- **Status (22 Dec):** done; both exit criteria met at the target. With the model readings,
  20 of 20 decisions, 20 of 20 payables exact, 20 of 20 clause sets and reason texts, for Gemini
  Helium and for Flash-Lite alike; OCR alone gets 15 of 20 decisions, its misses all safe
  queries: `evals/reports/2026-12-22-claims.md`. The gold set rounds each line, not the total
  (data findings, section 7). The core lookup is a port with no adapter yet: waiting periods are
  noted as not verified until Phase 4 supplies the first policy start date.

### Phase 3: Fraud signals

- **Scope:** the four detectors (`duplicate_bill`, `impossible_dates`, `total_mismatch`,
  `name_age_mismatch`); a bill registry pre-seeded with the 60-claim pack; evidence for officers.
- **Exit criteria:** precision and recall on the pack reported in the eval report.
- **Status (22 Dec):** done; the exit criterion is met: `evals/reports/2026-12-22-claims.md`. The
  client gave no fraud labels, so we labelled all 60 claims from the page images first: 7 flags
  on 7 claims. With the model readings precision and recall are both 1.00 (7/7), for Gemini Helium
  and for Flash-Lite alike. With OCR alone precision is 1.00 (5/5) and recall 0.71 (5/7): the two
  misses are `total_mismatch`, which needs the second reader, and both claims are still queried.
  The two models also read all 286 pages alike, so every claim comes out the same to the rupee;
  Flash-Lite costs ₹0.43 a claim against ₹2.70 and is now the default reader (ADR-0008).

### Phase 4: Core integration

- **Scope:** SOAP adapter for the published contract
  ([`integration/core-soap-contract.md`](integration/core-soap-contract.md)); a session manager
  for the 5-minute / 25-call limit; retries on `SYSTEM_BUSY` and timeouts; circuit breaker;
  `RequestId` idempotency; transactional outbox; reconciliation; the core mock mirrors the
  contract and injects faults.
- **Exit criteria:** adapter tests green under injected faults; a live check against the sandbox
  passes.
- **Status (22 Dec):** done. The live check found one difference, the core's names for the plans,
  now fixed ([contract](integration/core-soap-contract.md), last section). The tests cover expired
  and dropped sessions, a busy core, lost answers, broken replies, a refused login, an outage, and a
  crash between the core's answer and our record of it. A lost answer, an outage or that crash still
  leaves one submission in the core. A drill with the real processes was cut short by a restart of
  the machine itself: both decisions waiting for the core were delivered once after it.
  Reconciliation was on demand at first. Since Phase 7 it also runs every night.
- **Also (22 Dec):** the model tasks that no claim of the pack needs were tried for the first time,
  on 24 made-up cases (`make eval-wording`). All 24 answers were right.

### Phase 5: Workbench and audit

- **Scope:** login and seeded users; queue; claim view with page viewer and highlight boxes;
  adjudication table with citations; flags panel; approve and override with reasons; audit
  timeline; turnaround and override metrics.
- **Exit criteria:** an officer processes a claim end to end in the browser, and every action
  appears in the audit trail.
- **Status (22 Dec):** done; the exit criterion is met with the pack's claims on the local stack. In
  the browser, CLM023's query was sent after its flag was checked, CLM001 was paid differently with a
  reason, and scans were uploaded and read; the mock core confirmed both decisions, and each step is
  in the claim's history. An end-to-end test does the same through the API with the real worker, and
  the web app has its own tests. Trying it also changed the copilot: a bill whose lines add up to
  its printed total now confirms its own reading, which settles the one amount that the two readers
  read differently in 12 of the 60 claims. On 23 Dec the app moved onto a component library, with a
  light and a dark look (ADR-0012). On 25 Dec every page was looked at again in eleven sizes, from a
  small phone to a wide screen; the sign-in page and the queue were rebuilt for it.

### Phase 6: Change request (starts Wed 23 Dec, 10:00)

- **Scope:** the request restated in writing, with questions and an impact analysis, within the
  hour; a new ruleset version; the new claim type; the new co-pay rule; evals before and after;
  changelog.
- **Exit criteria:** change-request evals green; `CHANGELOG.md` and
  `docs/change-requests/CR-001.md` written.
- **Status (done 24 Dec, live 25 Dec):** three new rulesets beside the old ones and two new rule modules; choosing the
  rules by admission date was there already (ADR-0006). 13 made-up claims: 13 of 13 decisions, amounts and
  claim types, against 8 and 5 of 13 without the new rulesets. All 60 claims of the pack come out exactly
  as before. Added on the way: an officer is asked about a hospital once (ADR-0015).

### Phase 7: Deploy and harden (parallel track)

- **Scope:** AWS account baseline (MFA, budget alerts); one free-tier-eligible t4g.small in
  Mumbai ([`deployment/aws.md`](deployment/aws.md)); Compose; Caddy serving the workbench and the API
  at one address, with security headers; TLS; backups; eval hook enabled; the
  sandbox instead of the mock core (`CORE_USE_MOCK=false`); one core sync process that restarts by
  itself, and a nightly `make reconcile`; all 60 claims through the live URL; failure
  drills (kill a worker, core down, slow core); a credit forecast to 31 Jan.
- **Exit criteria:** the live link works from an incognito window; drills recover; the
  remaining credits cover the instance until 31 Jan.
- **Status (done 23 Dec):** the link is up and passed eight drills (`deployment/aws.md`); a server that is
  busy day and night until 31 Jan costs $79 of the $160. All 60 claims of the pack went through the link
  twice, and none failed. With Gemini and the insurer's sandbox: 20 of 20 gold decisions and amounts, field
  F1 1.000, 7 of 7 fraud flags, no false alarm, at 17.2 s and ₹0.45 a claim. With OCR alone and the mock
  core: 16 of 20, 18 of 20, 0.970, 5 of 7, no false alarm, 12.4 s. Changed on the way: AWS refused
  CloudFront to a new account, so TLS ends on our server (ADR-0013). Added on 24 Dec: every push to `main`
  goes live once all tests have passed (ADR-0014).

### Phase 8: Bonus

- **Scope:** officer chat grounded on one claim's documents; Hindi handwriting. The on-prem install came
  with Phase 7 (`deployment/on-prem.md`).
- **Exit criteria:** each bonus feature has a test or a recorded demo.
- **Status (25 Dec):** the chat is built and measured (ADR-0016). Each part has its tests, and one test goes
  all the way from an officer's question to the answer that the workbench gets. Of 12 questions that it had
  never met (`make eval-chat`), Gemini Helium gets 12 right. Its stand-in Flash-Lite gets 9, with 2 incomplete
  and 1 wrong. Of the 25 that it was improved with, they get 25 and 24. A question costs ₹1.25 and ₹0.22.
  Since 26 Dec an answer also names the parts of a question that it leaves open (ADR-0022, with newer results).
  Papers in Hindi are built as well (ADR-0017). Seven made-up claims with 13 pages in Hindi go through them in
  every test run, read by scripted models that copy the pages without a mistake, and one test goes all the way
  from the test hook to the workbench. Read by Gemini (`make eval-hindi`), all seven end as they should. As
  bad phone photos they get the right decisions too, one with a wrong amount that an officer is asked about: 8 of
  134 values are wrong, all marked. Six more claims, each in a hand of its own, get 5 right decisions and 6 right
  amounts. The pages are drawn, so how well a real hand is read is still open. Both are on the live link since
  25 Dec.

### Phase 9: Submission

- **Scope:** final eval report; README, ARCHITECTURE and AI usage log; demo script; repo made
  public; 3-line summary.
- **Exit criteria:** submitted by 20:00 on Sun 27 Dec.
- **Status (25 Dec):** the repo is ready. It was tried as a stranger would try it: a fresh copy, no key, only the
  README. Three gaps came out of that and are closed. Four of the five evals ended in an error without a key. The
  recorded answers about made-up claims are in the repo now, so anyone can make those reports again, and CI does it
  at every push (`make eval-check`). No test had sent a claim as links, the way the brief describes it; one does
  now, with a redirect, a broken download and two files of the same name. And the documents described the system of
  some days ago. The history was searched for secrets and has none. On 26 Dec the system was tried at the client's
  full volume, with a year of claims and 400 officers at once. Seven things did not hold and are fixed (ADR-0018).
  Then every part was made to fail, to see what an officer reads: each message now says what happened and what to do
  about it (ADR-0019). A claim that came in by mistake can be deleted and restored, and stays on record (ADR-0020).

## Cut list (if we fall behind, cut from the top)

1. Bonus features (grounded chat, Hindi handwriting).
2. Metrics charts (keep the numbers, drop the charts).
3. Reconciliation scheduling (keep the on-demand reconcile command).

Already cut: the perceptual-hash fallback for duplicate bills, which misled when measured (data
findings, section 8).

Never cut: the eval hook, payable accuracy, the audit trail, the change request, the deployment.
