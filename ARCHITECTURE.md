# Architecture: Starr Health Claims Copilot

This is the system as it has run since 25 Dec 2026. The [README](README.md) says what it can do and how well,
[`docs/build-plan.md`](docs/build-plan.md) in which order it was built, and [`docs/adr/`](docs/adr/) why it is
built this way.

## 1. Context

Starr Health processes ~40,000 health claims a month. A claim is 10 to 40 pages: hospital bill,
discharge summary, prescriptions, lab reports and the member ID card. A claims officer reads them,
applies the policy (room-rent capping, waiting periods, co-pay, sub-limits, non-payable items),
looks for fraud and decides. Turnaround is 4 days and the regulator wants it faster. The core
system is a legacy SOAP service, data must stay in India, and the client changed the scope in the
middle of the week.

**Goals:** accurate extraction from messy documents; deterministic, explainable payable amounts
with policy citations; fraud and quality signals with few false alarms; a workbench where
officers approve or override; safe integration with the SOAP core; a complete audit trail;
reproducible evals; India data residency.

**Non-goals for the pilot:** cashless pre-authorisation, hospital portals, payments, training
models on customer data.

## 2. Design principles

1. **LLM reads, code decides.** Models read documents and map free text to policy concepts.
   Money, dates, limits and decisions are deterministic code (ADR-0001).
2. **Every number is traceable.** Field → source page and box. Line amount → rule, clause,
   formula. Decision → reason codes. Nothing on screen is unexplained.
3. **Humans own payouts.** Automation earns trust in stages: shadow, assisted, then
   straight-through for a narrow low-risk segment (see `docs/discovery/rollout-plan.md`).
4. **Rules are versioned configuration.** Each adjudication pins the ruleset version it used, so a
   changed rule never rewrites past decisions (ADR-0006).
5. **Boring, durable infrastructure.** Postgres is the system of record and the job queue. One
   Docker Compose stack serves the cloud VM and the on-prem install (ADR-0002).
6. **Residency by construction.** Storage and compute in India; a residency guard in the LLM
   gateway; PII minimised before any model call (ADR-0004).

## 3. System overview

```mermaid
flowchart LR
  subgraph Insurer["Starr Health"]
    OFF["Claims officers (browser)"]
    CORE[("Legacy core system<br/>SOAP/XML, 2-6 s, expiring sessions")]
  end
  subgraph Deploy["Copilot: one server in AWS Mumbai or on-prem (the same Compose file)"]
    CADDY["Caddy: TLS, workbench<br/>the only part the network reaches"]
    API["API (FastAPI)<br/>workbench + eval hook"]
    WP["Worker: claim pipeline<br/>OCR, extraction, rules, fraud<br/>and officers' questions"]
    WS["Worker: core sync<br/>delivers decisions, one at a time"]
    PG[("Postgres<br/>state, job queue, audit log")]
    FS[("Document store<br/>originals + page images")]
  end
  LLM["LLM provider: Gemini today<br/>(only via the LLM gateway: per-task<br/>routes, residency guard, cache, cost)"]
  TESTS["Automated tests"]

  OFF --> CADDY --> API
  TESTS -->|"POST /api/eval/claims"| CADDY
  API --> PG
  API --> FS
  WP --> PG
  WP --> FS
  WP --> LLM
  WP -->|member lookup| CORE
  WS -->|push decision, read status| CORE
  WS --> PG
```

| Component | Responsibility | Tech |
|---|---|---|
| `apps/web` | Officer workbench: queue, claim view with source highlights, adjudication lines with citations, flags, approve/override, audit timeline, metrics | React, Vite, TypeScript, TanStack Query, Tailwind, shadcn/ui on Base UI |
| `services/api` | Thin HTTP layer: auth, claims and decisions API, uploads, questions about a claim, eval hook, metrics | FastAPI |
| `services/worker` | Two processes: one runs the claim pipeline and, in a lane beside it, answers what officers ask; the other, the core sync, delivers decisions. The reconciliation command | asyncio workers on the Postgres queue |
| `services/core-mock` | Mirror of the published core contract (`Login`, `GetPolicy`, `SubmitClaimDecision`, `GetClaimStatus`) with latency, session limits and fault injection; shares no code with our client | FastAPI |
| `packages/claims-core` | Pure domain: models, rules engine, fraud detectors, field resolution, policy clause index | Python, pydantic |
| `packages/claims-infra` | Adapters: Postgres repositories, job queue, storage, Tesseract OCR, LLM gateway, SOAP client, audit writer, settings | psycopg, httpx2, provider SDKs (adapters only) |
| Postgres | System of record, job queue, audit log, bill register | Postgres 17 |
| Document store | Original files (content-addressed by SHA-256) and rendered page images | A folder on the server's data disk |

## 4. Claim lifecycle

```mermaid
stateDiagram-v2
  [*] --> received
  received --> processing: pipeline job leased
  processing --> ready: draft decision, lines, flags computed
  processing --> failed: retries exhausted (dead letter)
  failed --> received: an officer has it read again
  ready --> received: read again, after the AI service was away
  ready --> in_review: officer opens the claim
  ready --> deleted: an officer deletes it, and says why
  in_review --> deleted
  failed --> deleted
  deleted --> ready: restored
  deleted --> failed: restored, had it failed
  in_review --> decided: draft accepted, or decided otherwise with a reason
  in_review --> received: an officer says whether the hospital is in the network
  decided --> synced: the core confirmed the decision
  decided --> sync_retrying: the core did not answer, or refused it
  sync_retrying --> synced
  synced --> decided: the officer changes the decision
  synced --> [*]
```

Eval hook status mapping: `received` → `queued`; `processing` → `processing`; `ready`,
`in_review`, `decided`, `synced`, `sync_retrying` → `ready`; `failed` → `failed`. A deleted claim keeps the
status it had, so whoever sent it still gets its result.

## 5. Processing pipeline

One `process_claim` job per claim runs the stages in order. Every stage is idempotent and
persists its output, so a retry resumes after the last completed stage. Pages are processed
concurrently inside a stage (bounded semaphore), every stage writes a `stage_runs` row (timings
for the latency metrics), and every decision writes an audit event.

A retried claim reloads its pages, OCR words, page types and readings from Postgres and runs only what
is missing (`services/worker/src/claims_worker/checkpoint.py`). The worker extends its job lease with a
heartbeat while a claim runs, and every lease carries a fencing token, so a worker that lost its
lease can no longer complete or fail the job. A try counts even if the worker dies in it: after five, the
claim is given up, and an officer can have it read again (ADR-0018).

| # | Stage | What it does | LLM | Output | Idempotency key |
|---|---|---|---|---|---|
| 1 | intake | Accept uploads or download URLs (SSRF-safe), store originals content-addressed | - | `claim_files` | file SHA-256 |
| 2 | normalise | Draw PDFs page by page, so a long one needs no more memory; PNG at fixed DPI, fix EXIF rotation and tilt | - | `pages` | file hash + page index |
| 3 | ocr | Tesseract words with boxes, confidences and line numbers | - | `pages.ocr` | page hash + engine version |
| 4 | classify | Keyword and layout rules → bill / discharge / prescription / ID / lab / other; LLM only when unsure; when none answers, the rules' best guess with a note for the officer | fallback | `pages.doc_type` | page hash + classifier version |
| 5 | extract | Vision LLM with a per-type JSON schema; each value grounded to OCR boxes. On the discharge summary the model is also asked for the words "day care"; code looks for them in its answer and in what OCR read | yes | `extracted_fields`, `line_items` | model + prompt version + image hash |
| 6 | hindi | A page from which the model copied Hindi is read again by a second model. Code compares the two copies and checks their English with our own word list, so the later stages see English values (ADR-0017) | only for Hindi | the same rows, in English and as written; `pages.hindi_lines` | model + prompt version + image hash |
| 7 | resolve | Duplicate pages set aside, then one value per field across documents, with candidates, chosen source and reason | - | `pages.duplicate_of`, resolved facts | deterministic |
| 8 | member | The core's record of the policy: plan, sum insured, DOB, first policy start date; the ID card when the core does not answer. An unknown policy, or another person's, is a problem for an officer | - | `adjudications.member` | policy no |
| 9 | fraud | Register the claim's bills and find them in earlier claims; four detectors → signals with evidence. Runs before the decision, which a signal turns into `query` | - | `bill_register`, `fraud_signals` | claim + the bill's position in it |
| 10 | adjudicate | Bill lines → policy categories by the wording table, or by the LLM with a verified clause citation; rules engine → payable per line with steps and citations; draft decision. Whether the hospital is in the network: as the sender or an officer said, else as known for this hospital | fallback | `adjudications`, `adjudication_lines`, claim status `ready` | inputs hash + ruleset and wording versions |

## 6. Extraction (hybrid: vision LLM + OCR grounding)

- **Reading:** a vision model is the primary reader because the pack mixes clean scans, skewed
  phone photos and handwriting. Which model reads is a per-task setting (ADR-0008): a small model
  reads every page and a stronger one re-reads only the bills that fail a check. Each document type
  has its own strict JSON schema (structured outputs): bill (hospital, bill no, dates, patient, age/sex, policy no, room type, rate and days,
  line items, printed total), discharge summary (name, age, sex, dates, diagnosis + ICD-10,
  procedure), prescription (doctor, patient, date, drugs), ID card (member, policy no, plan, DOB,
  sum insured), lab report (patient, collection date, tests).
- **Grounding:** Tesseract runs in-region and returns word boxes. Every extracted value is
  fuzzy-matched to OCR tokens to get the highlight box the workbench draws. OCR is also an
  independent second reading: agreement raises confidence, disagreement lowers it and can route
  the field to review.
- **Validation (deterministic):** line items sum vs printed total; room line = rate × days;
  dates parse and are ordered; age agrees with DOB.
- **Resolution across documents:** source priority per field (dates: discharge summary > bill >
  prescription), plus consistency checks. When documents conflict, the system raises a flag and
  proposes the most consistent value with its reasoning. Example: CLM016 shows discharge before
  admission on every document; length of stay from the bill's room line (1 day) gives the
  consistent discharge date.
- `total_billed` is the sum of the bill's line items. A different printed total is evidence of
  tampering (`total_mismatch`), not the billed amount (gold-set finding, CLM008).
- **How the two readings meet:** pages are deskewed before OCR (projection profile, coarse then fine
  pass), and OCR rows are grouped along the page's measured slope, so a tilted phone photo keeps
  each label on the same row as its value. The OCR reader is label-based and needs no model; it
  is the free baseline and the fallback when no model answers. The two readings merge with fixed
  confidence levels: both agree 0.95; model only, found on the page 0.80; disagree or not found
  0.60 (the OCR value is kept as the alternative); OCR only, OCR confidence x 0.8. A bill that
  fails a check (lines vs total, room rate x days, unreadable amount) is re-read on the
  `reread_page` route, and the re-read is kept only if it leaves fewer problems.
- **Pages in Hindi (ADR-0017):** OCR reads no Hindi, so a second model takes its place as the second
  reader. Both models copy the page as it stands. A value is sure (0.80) when both copied the same words and code
  knows what they mean, else it is one to compare with the page (0.60). Code reads the digits and the months by
  itself, spells names by their sound (as the ID card does, if that sounds the same), and checks every other word
  against our own list, `rulesets/hindi-2026.1.yaml`: a model that says something else is overruled on what the
  policy names, and on a text whose every word the list knows. Where the two read an amount differently, the one
  that makes the bill add up is taken, and it stays marked. If they differ on one number of a page, every number on
  it is marked, the fraud checks use none of them, and another page in Hindi with the same number does not make it
  sure. If they do not agree on the bill's total, the claim is a question. Without a second model, all of the page's
  Hindi is marked for the officer.
- **What an officer is asked to check:** a value below 0.70 is pointed out in the workbench, with
  the page beside it. A bill whose lines add up to its printed total confirms its own reading, so
  the total billed is as sure as a value on which both readers agree, even if OCR misread a line.
  OCR must have read that total too: a model can misread a line and the total to match (ADR-0017).

## 7. Adjudication

One module per rule in `packages/claims-core/src/claims_core/rules/`, run in a fixed order by
`engine.adjudicate`. Rules 1 and 13 came with the client's change request
([CR-001](docs/change-requests/CR-001.md)). Each rule is a pure function from a frozen working
state to a new one: it adds steps (rule id, clause, a plain-words note, amount before and after)
to a line or to the claim, or a finding (reject, officer, note). `decision.decide` then turns the
adjudication and the documents' problems into the draft decision.

| Order | Rule id (clause) | Effect |
|---|---|---|
| 1 | `CLAIM_TYPE` (CR-001.1) | From 1 Jan 2027: day care when the discharge summary says so or the stay begins and ends on one date, else in-patient. Rules 7 and 8 then leave a day-care claim alone |
| 2 | `INITIAL_WAITING_PERIOD` (3.1) | Illness within 30 days of first policy start → reject (accidents exempt) |
| 3 | `SPECIFIC_WAITING_PERIOD` (3.2) | Cataract, hernia, knee replacement, hysterectomy, kidney stones within 24 months → reject |
| 4 | `EXCLUSIONS` (5.2) | Cosmetic treatment, self-inflicted injury, treatment outside India → reject (only on a verified answer) |
| 5 | `LINE_CATEGORIES` | A line with no category → officer, paid as billed meanwhile; a line with no readable amount → officer, counted as ₹0 |
| 6 | `NON_PAYABLE_ITEMS` (5.1) | Listed items → line pays 0 |
| 7 | `ROOM_RENT_LIMIT` (4.1) | Room line capped at the plan's daily limit × days (absolute, or % of sum insured; ICU or normal) |
| 8 | `ROOM_RENT_PROPORTIONATE` (4.2) | Nursing, doctor visits, surgeon, anaesthetist, OT × limit ÷ rate charged; pharmacy, implants, consumables and diagnostics unchanged, with a step that says so |
| 9 | `ROUNDING` | Each line to whole rupees, half-up (the gold set's convention, below) |
| 10 | `LINE_TOTAL` | Sum of the line payables |
| 11 | `SUB_LIMIT` (4.3) | Cataract per eye (twice for both eyes), after the other deductions |
| 12 | `CO_PAY` (6.1) | After all deductions and sub-limits: Senior 20%; Smart 10% if aged 61+ at admission; Family none; rounded half-up |
| 13 | `NON_NETWORK_CO_PAY` (CR-001.2) | From 1 Jan 2027, outside the network: 15 points more of the amount before any co-pay, both together at most 30%. When nobody knows if the hospital is in the network → officer |
| 14 | `SUM_INSURED_CAP` (1.3) | Cap at the sum insured |

Waiting periods need the first policy start date, which only the core system knows. When it did not
answer, or was not asked (the evals without `--core`), rules 2 and 3 record a note, "not verified",
instead of guessing.

**Decision:** `reject` when an eligibility rule fails (payable 0), whatever the rules left open
about the rest of the claim, unless the documents themselves are in doubt; `query` when the
documents are inconsistent (clause 7.4: lines do not add up to the total, discharge before
admission, room line not rate × days, two copies of a bill differ), when the core system does not
know the policy or has it under another person's name, or when something needs an officer (a line
the rules could not place, a clause question not settled, an unreadable amount, the total of a bill
in Hindi that two readers did not read alike); the payable is still computed so the officer sees it.
Otherwise `approve` when the payable is at least 95% of billed (calibrated on the gold set, set in
the ruleset), else `partial`. A claim whose plan neither the core nor the ID card gives is `query`
with nothing computed. Reasons follow the insurer's wording: why the claim is queried, then what set
the amount ("Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1)", or "Payable as
per policy"). Between the two, a claim admitted from 2027 says what type it is, and why.

**Worked example (CLM003, Smart Health, sum insured ₹10,00,000):** the room is charged at
₹18,000/day for 6 days against a limit of 1% of sum insured = ₹10,000/day. Room ₹1,08,000 →
₹60,000; nursing ₹4,800 × 10,000 ÷ 18,000 = ₹2,666.67 → ₹2,667; doctor visits ₹7,200 → ₹4,000;
pharmacy ₹11,100, diagnostics ₹4,800 and consumables ₹1,200 unchanged; admission kit, cosmetic
charges and attendant charges → ₹0 (5.1). Total **₹83,767**, matching the gold set. Rounding
each line, not the total, is what the gold set does: on CLM010 the lines give ₹44,145 (gold)
where one rounding of the total would give ₹44,144 (data findings, section 7).

**Where the LLM helps, and how it is contained:** placing bill wording the table does not know
("bystander food" → diet charges for attendant, 5.1) and answering the clause questions it cannot (is
a wrist fracture a 3.2 condition; was it an accident, 3.1; is it excluded, 5.2). The table itself
knows that "renal calculi" are kidney stones. A question is asked only when its answer can change the
outcome: 3.1 and 3.2 only inside their waiting periods, 5.2 only when the table spots a hint, and
nothing once the table finds a condition that 3.2 rejects. The model returns a proposal with a clause
id, a quote and a confidence; `claims_core.citations` accepts it only if the quote is in that clause's
text (case and spacing ignored), the clause is the one the category or question belongs to, the quote
contains the clause's words for that category or the item it names, a named item is on the
clause's list, and the confidence is at least 0.7. An accepted answer carries the item as the ruleset
spells it, because the rules look it up there. Anything else, or a model outage, sends the
line or question to an officer with the reason. Only bill line descriptions and treatment
details (diagnosis, ICD-10 code, procedure; the hospital only for an exclusion question) reach
the model: no patient details, dates or amounts. Replies are cached by request, so a retried
claim gets the same answers at no cost. The claims pack needs few of these answers, so
`make eval-wording` tries the rest on made-up wording (`evals/labels/unfamiliar_wording.yaml`).

**Rulesets** are versioned YAML at `rulesets/`, one file per plan version (`smart-2026.1.yaml`)
with an effective date, every parameter filed under its clause, and the clause index of the
policy wording. One shared wording table (`wording-2026.1.yaml`) maps hospital wording to policy
terms: bill-line patterns, ICU room words, condition terms with ICD-10 prefixes, exclusion and
accident hints. The ruleset in force on the admission date is used (without one, on the discharge date,
or else on the day the claim arrived), and each adjudication stores `ruleset_version` and
`terms_version`. So the files of 2027 stand beside those of 2026, and a claim admitted on 31 Dec 2026
keeps its rules whenever it is read. A rule that only some rulesets have is a section that the others
leave out. Tests check every parameter against its clause text and,
where the claims pack is present, every clause index against its wording PDF, so a
transcription mistake fails the build.

## 8. Fraud and quality signals

One module per detector in `packages/claims-core/src/claims_core/fraud/`, each with a stable code, a version and its evidence. A signal means "an officer must look", not
"this is fraud": clause 7.4 says such claims "will be investigated and may be denied". So a signal
makes the draft decision a `query`, with the clause and the reason, and never changes an amount or
rejects a claim.

The hard part is telling an altered document from a misread one. CLM008's bill prints ₹97,250 for
lines worth ₹57,250: one digit, which a reader could also get wrong. So a signal is raised only
when a misread cannot explain it (ADR-0009). Every page is read twice, by the vision model and by
OCR; for amounts, dates and ages, no choice between the two readings may make the document right.
A page in Hindi is read twice by models, and where it is hard to read they misread alike. So its
numbers count only if both read every number on it the same (ADR-0017).

| Signal | Raised when | Not raised when |
|---|---|---|
| `duplicate_bill` | Another claim presented the bill first: the same bill number and also the same policy, stay or total; or, without the number, all three | Only the number matches (hospitals normally number bills in sequence, so a misread digit can land on another patient's bill); the hospitals differ; both copies are in one claim, which is ordinary paperwork |
| `impossible_dates` | Discharge before admission, or a bill dated before the admission | Either reader saw dates that fit, unless a second document prints the same two; a lab report or prescription outside the stay, which is normal care |
| `total_mismatch` | The printed total is not the sum of the lines, whichever reader is believed | Only one reader saw the total, or some mix of the two readings adds up |
| `name_age_mismatch` | A document names someone who cannot be the ID card's member; or the ages on the bill, the discharge summary and from the date of birth are more than a year apart | Names differ by spelling, word order, initials, titles or a middle name; only one reader saw the age |

- **Evidence:** the values that disagree, each with the page and field it was read from, so the
  workbench can open and highlight it. `duplicate_bill` also names the earlier claim and says what
  the two bills share.
- **What fails the test is not dropped.** It stays a page problem (`checks.py`): lines that do not
  add up, a room line that is not rate × days, discharge before admission, two copies of a bill
  that disagree, an unreadable amount, a missing field. The claim still goes to an officer; it is
  just not called fraud.
- **The bill register** holds every bill in the order first presented. A claim registers its bills
  and looks up earlier ones in one transaction under one lock, so when two claims with the same
  bill are processed at the same moment, exactly one is flagged. A bill is keyed by its claim and
  its position in it: a retry or a better reading updates it and keeps its place. `make seed`
  registers the 60-claim pack first, so a new claim that reuses one of its bills is recognised.
- **Measured** on all 60 claims against our own labels, because the client gave none: 7 of 7 flags
  with either model reading, 5 of 7 with OCR alone, no false alarm in any of the three
  ([report](evals/reports/2026-12-25-claims.md)).

## 9. Core system integration (SOAP)

Checked against the insurer's sandbox on 22 Dec, and used by the live link since 23 Dec; the reasons are in
ADR-0010. The sandbox publishes its contract, transcribed with what it leaves open in
[`docs/integration/core-soap-contract.md`](docs/integration/core-soap-contract.md): `Login`,
`GetPolicy`, `SubmitClaimDecision` and `GetClaimStatus` over SOAP 1.1 at `POST /core`, 2-6 s a call,
and sessions that end after 5 minutes or 25 calls.

- **One client, two ports.** `SoapCore` (`claims_infra/core_system/`) implements both ports of
  `claims_core.ports`: `PolicyDirectory` (who is insured, asked by the claim pipeline) and
  `DecisionLedger` (submit a decision, read it back, used by the core sync). `CORE_USE_MOCK` chooses
  the insurer's core or the mock; the mock is never sent the insurer's password.
- **Plan names:** the ID card says "Starr Smart Health", the core says `SMART`. Each ruleset lists the
  names its plan goes by, so a name in another system is data, not code.
- **Sessions:** one per process, replaced after 20 calls or 4.5 minutes, so a normal call never
  meets an expired one. On `SESSION_EXPIRED`, all waiting callers share one new login and the call
  is made again.
- **Retries:** up to 4 attempts with exponential backoff and full jitter after a timeout (15 s), a
  lost connection, an unreadable reply or `SYSTEM_BUSY`. A fault about the request itself is raised
  at once. After 5 failures in a row a circuit breaker stops the calls and lets one through every
  30 s to look. A refused login opens it at once.
- **Delivering a decision:** the officer's decision, a `push_decision` job, the claim's status and
  the audit event are one transaction, so the `jobs` table is the outbox. One separate process
  delivers the jobs one at a time, in the order decided, and skips a decision that a later one
  replaced. A job that fails is run again for about a day, at most 10 minutes apart, while the claim
  shows `sync_retrying`; then it is dead, with an error in the log and an audit event.
- **Delivering it once:** the decision's own id is the `RequestId`, for which the core returns the
  first result. So a call whose answer was lost is simply made again, by the client or by a later
  run of the job, even after a crash.
- **Reconciliation** (every night at 01:30 on a server, or `make reconcile`) compares the last 7 days'
  decisions with `GetClaimStatus`. A decision the core does not have, or for which it still holds our earlier one,
  is sent again with its own `RequestId`. Anything else that differs (a reference or an amount we
  never sent) is listed for a person and never overwritten. Both write audit events.
- **When the core is down,** claims go on with the ID card, and the draft says that the waiting
  periods are not verified. The officer must heed that note: 11 of the pack's 60 claims are inside
  one (discovery question 18). Decisions wait in the queue. Nothing is lost and nobody waits.

```mermaid
sequenceDiagram
  participant O as Officer
  participant P as Postgres
  participant W as Core sync
  participant C as SOAP core
  O->>P: decision + push_decision job + audit event (one transaction)
  W->>P: lease the job
  W->>C: Login (only without a fresh session)
  C-->>W: SessionToken
  W->>C: SubmitClaimDecision(RequestId = decision id)
  C-->>W: fault SESSION_EXPIRED
  W->>C: Login
  W->>C: SubmitClaimDecision(same RequestId)
  C--xW: timeout: did the core take it?
  W->>C: SubmitClaimDecision(same RequestId)
  C-->>W: the first ReferenceNumber
  W->>P: core reference, claim synced, audit event
```

## 10. Eval hook (contract kept exactly)

Enabled only when `EVAL_HOOK_ENABLED=true`.

- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": ["<url>", ...],
  "network": true}` queues the claim and returns `{"status_url"}`. The worker downloads the files
  (public addresses only, with size and type limits).
- `GET <status_url>` returns `{"status": "queued|processing|ready|failed", "result":
  {"decision": "approve|partial|reject|query", "payable_amount", "fields": {"patient_name",
  "admission_date", "discharge_date", "diagnosis", "total_billed"}, "fraud_flags": [...],
  "claim_type": "inpatient|daycare"}}`. The client added `claim_type` with CR-001; a result stored
  before that has none and is given out as `inpatient`, the only type there was.
- `network` says whether the hospital is in Starr's network. It sets the co-pay of claims admitted from
  1 Jan 2027 (CR-001) and changes nothing for earlier ones.
- The brief shows the items of `files` only as `...`, so the hook reads them liberally: a URL, a
  `data:` URI or bare base64 string, or an object with `url` or base64 `content` (and an
  optional `name`). Inline files are checked and stored at once; URLs are downloaded by the
  worker. Plain http is accepted as well as https: the SSRF risk is the destination, and every
  hop must resolve only to public addresses on ports 80 or 443.
- The POST answers 200 (the brief names no code). The same request sent again within five minutes is
  a client that got no answer: it returns the same status URL and is processed once, and a claim that
  had failed is tried again. Later it is a new claim, because the rules may have changed since.
  `result` is `null` until the status is `ready`.

## 11. Workbench

A React app (`apps/web`) over the API's `/api/session`, `/api/claims`,
`/api/metrics` and `/api/audit/check`. It is served from the same address as the API, so the session
cookie never leaves the site.

- **Queue:** claims to decide, the longest wait first, with the draft, its amount and its flags;
  claims being read, with progress; decided claims. The arrow keys go from claim to claim. A claim that a
  colleague has open says so. The officer chooses how many claims a page has. The way back from a claim leads to the list as it was left.
- **Next claim:** after a decision the server hands out the claim that has waited longest, of those that
  nobody has opened and that the officer's filter of the queue lets through. It chooses the claim and opens
  it in one transaction (`db/next_claim.py`), so officers who ask at the same moment get one each.
- **Claim:** the pages on the left, the working on the right. Each value leads to its place on the
  page it was read from, and a place on the page leads back to its value. The draft says what was
  taken off the bill, by which clause (`claims_core.deductions`; the parts add up to the
  difference), then every line with its steps and the clause's own words.
- **Claim type and network (CR-001):** the queue and the claim say whether it is day care or in-patient.
  When the co-pay depends on the hospital and nobody has said whether it is in the network, the draft
  asks. The officer's answer sends the claim to the worker, which has a new draft within seconds, and it
  is kept for the hospital's next claims (ADR-0015).
- **Decision:** accept the draft with one press, or pay another amount, reject or query. The rules
  for this are in `claims_core.review`, and only there: the page sends what the officer chose and
  shows each refusal beside its control (ADR-0011). A decision names the draft it was made on, and is
  refused if the claim has been worked out again since. It stands at the foot of the claim, always in view.
- **Questions (ADR-0016):** an officer can ask about the claim: which medicines were prescribed, why
  the nursing was cut. The chat opens above the decision, beside the papers. A model sees the pages,
  the policy's clauses and the working, and answers in statements, each with the words it rests on. Code
  looks up every quote and every number before anything is shown (`claims_core.chat`). What it cannot prove is
  left out, and the officer is told how much and where to look. A part of the question that stays open is named in
  the officer's own words, with the reason: not found, or not for the copilot to say (ADR-0022).
  The reply is read while the model writes it: each statement is checked as soon as it is finished, and shown then,
  under what the copilot has done so far (ADR-0021).
  A quote leads to its place on the page, and the clauses that the quoted working names can be opened under
  the answer. An answer changes nothing about the claim, and it is marked when the draft has been worked out
  again since.
- **Papers in Hindi (ADR-0017):** a value read from Hindi stands in English with the words on the page
  under it, on the claim and on every line of the bill. "This page in English" opens a translation of the whole
  page, and each of its lines leads to its place on the paper.
- **Deleting (ADR-0020):** a claim without a decision can be taken out of the lists, with a reason. Its papers,
  its draft and its history stay, and it can be restored. A decided claim cannot be deleted, because the core has it.
- **Before what is hard to take back** the app asks, and says what follows: a decision other than the draft, a
  changed decision, deleting, reading again, leaving chosen files behind. Accepting the draft stays one press.
- **History (ADR-0023):** the claim's audit trail in words, in a tab beside the claim, each entry checked against
  its hash. It is loaded when somebody opens it, the latest ten entries first. A supervisor can check the whole chain.
- **When something fails (ADR-0019):** the page says what happened and what the officer can do: which file is
  damaged and needs a new copy, which pages were read without the AI service, that the server is away and the
  page may be out of date, that the core system did not take a decision. The program's own error stays on the
  server, for operators.
- **Metrics:** section 14.

It is black and white, in a light or a dark look, and its icons have the colour: green pays, red does
not, blue asks, amber warns. The words beside an icon always say the same. Scanned pages stay white in
both looks, and highlighter yellow means one thing: a value was read here. The look is the computer's
until the officer presses the button that changes it. The controls are our own copies of shadcn/ui's
(ADR-0012).

The same pages serve a phone and a wide screen. Where the columns of the queue do not fit, each claim
stands on a few lines instead; where the papers and the working do not fit side by side, they stand one
above the other.

While something loads, its outline stands in its place (`components/Loading.tsx`). What opens and closes does so in
200 ms, through one shared component (`components/ui/collapsible.tsx`), or at once for somebody who has asked their
computer for less motion.

The app decides nothing: amounts, reasons, flags and "compare with the page" marks are shown as the API sent
them. Its types are generated from the API's OpenAPI schema (`make web-types`), a test fails when
the committed schema is out of date, and CI fails when the types are. Server state lives in TanStack
Query, which asks again while something is still moving (a claim being read, a decision on its way
to the core).

## 12. Data model

```mermaid
erDiagram
  claims ||--o{ claim_files : has
  claim_files ||--o{ pages : renders
  pages ||--o{ extracted_fields : yields
  pages ||--o{ line_items : lists
  claims ||--o{ adjudications : versions
  adjudications ||--o{ adjudication_lines : explains
  line_items ||--o{ adjudication_lines : priced_by
  claims ||--o{ fraud_signals : raises
  claims ||--o{ decisions : records
  adjudications |o--o{ decisions : drafts
  decisions ||--|| jobs : delivered_by
  claims ||--o{ stage_runs : timed_by
  claims ||--o{ llm_calls : costs
  claims ||--o{ audit_events : audited_by
  claims |o--o{ access_log : looked_at_in
  claims |o--o{ bill_register : presents
  users ||--o{ sessions : signs_in
  users ||--o{ access_log : seen_in
  users |o--o{ claims : reviews
  claims ||--o{ questions : asked_about
  users ||--o{ questions : ask
```

| Table | Purpose (key columns) |
|---|---|
| `claims` | One row per claim: external id, policy no, source (upload, eval hook, seed), claim type, network flag and who said it, status (for a deleted claim also the one it had), progress; the draft an officer works from (decision, payable, reasons, the adjudication behind it); who opened it for review, and when; if it could not be read, the error for operators, and which file is to blame |
| `claim_files` | Originals: name, source URL, SHA-256, MIME, size, storage key |
| `pages` | Rendered pages: image key, size, SHA-256, OCR words with boxes (JSONB) and engine, doc type, classifier, reader, duplicate-of; for a page in Hindi, its lines with their English and boxes |
| `extracted_fields` | Field values per page: as printed and normalised, who read it (OCR, a model, both, two models), confidence, box, what the other reader saw |
| `line_items` | Bill lines in the order of the page: description, the words on the page when they are not English, the amount as printed and as a number, who read it, confidence, box, what the other reader saw |
| `adjudications` | One row per distinct claim, inputs hash, ruleset version and wording version: member snapshot (plan, sum insured, age at admission, first policy start, each with its source), clause answers and how each was settled, billed, payable, decision, reasons, clauses, claim-level steps, findings |
| `adjudication_lines` | Per line: page and position, description, category with its source and citation, billed, payable, ordered steps `{rule_id, clause_id, note, before, after}` |
| `fraud_signals` | Per signal: code, detector version, reason, evidence (JSONB: label, value, page, field) |
| `decisions` | What officers decided: actor, decision, payable, how it compares with the draft (accepted, settled, overridden), the kind of reason and the words, the draft it was made on, whether a later decision replaced it, and the core's reference and status once it is delivered. Its id is the core's `RequestId`; the copilot's own drafts stay in `adjudications` |
| `jobs` | Queue, and outbox to the core: kind (`process_claim`, `answer_question`, `push_decision`), payload, status, attempts, run-after, lease owner and expiry, last error, idempotency key |
| `stage_runs` | Per run of a stage: attempt, start, duration, what it did in a few words, error |
| `llm_calls` | One row per call of a model: claim, task, model, region, prompt version, cost, time, outcome (ok, cache hit, invalid output, incomplete, provider error) with its reason |
| `bill_register` | Every bill presented, in the order first presented: the sender's claim id and the bill's position in it, hospital, bill no, policy no, stay, total; indexed by bill no and by policy and stay. Seeded bills have no `claims` row |
| `hospitals` | What officers have said about a hospital: its name, in the network or not, who said it and when |
| `llm_replies` | Record/replay cache: one stored reply per request hash, so a retried claim pays nothing |
| `questions` | What officers asked about a claim: who, when and the words; what the copilot did for the answer; while it is written, the statements proven so far; the answer as it was shown (JSONB: statements with their quotes, the clauses to read with them, the parts of the question left open, how many statements were left out), the adjudication it rests on, model and prompt version. At most one open question per claim |
| `audit_events` | What was decided or changed. Append-only, hash-chained: time, actor, claim, event type, payload, previous hash, hash; triggers refuse UPDATE, DELETE and TRUNCATE |
| `access_log` | Who signed in or out, and who looked at which claim (once in 12 hours). Not chained: it may be deleted when its time is over |
| `users` | Officers and supervisors: username, name, role, password hash (scrypt), when they were locked out |
| `sessions` | Who is signed in: the SHA-256 of the browser's token, the user, when it ends |

The tables are made by plain SQL files in `packages/claims-infra/src/claims_infra/db/migrations/`, each named
after what it brought. Whichever process starts first applies the missing ones, each once, under an advisory
lock. A retried claim writes the same `adjudications` row again; a new ruleset version adds one beside it.

Claims and decisions are kept, so these tables only grow. The queue, the list of decided claims and the metrics
therefore read only what they show: each order has its index, and a test counts the rows that are read (ADR-0018).

## 13. Security, privacy and residency

- **Hosting:** one server in AWS Mumbai (ap-south-1); database, documents, backups and disk copies stay
  in India, and TLS ends on the server itself. The same Compose file installs on an insurer's own
  server (ADR-0013).
- **LLM residency guard:** each provider account declares where it processes data
  (`LLM_REGION_<PROVIDER>`). The gateway refuses to start if any route, fallbacks included, could
  reach a region outside `LLM_ALLOWED_REGIONS`, and every call record carries its region. The
  pilot runs synthetic data on global endpoints as a documented exception. ADR-0004 lists which
  providers can process in India and the production order (Bedrock India inference profiles,
  OpenAI's India project for `gpt-6-luna`, Vertex AI in Mumbai, or a self-hosted model).
- **Untrusted input:** SSRF-safe downloader; file type sniffing and size limits; every prompt marks
  document text as data, never instructions. No model computes an amount or picks a decision, so the
  most a document could talk one into is a wrong reading, category or clause answer about its own
  claim. Against that: OCR reads every page too, a quote must match its clause, and in the pilot an
  officer approves every draft. In the chat a model's own sentences reach the officer: each one stands beside
  the words it rests on, so text that gives orders is seen to come from the page (ADR-0016).
- **Little to reach:** only the web server faces the network. The API and the database are on a network
  without a way out; only the worker, the core sync and the nightly comparison may call other systems. The containers run
  without root rights and cannot change their own files.
- **Access:** every workbench route needs a session, kept in the database and ended by signing out;
  passwords are hashed with scrypt, and guessing them is slowed down. Two roles, officer and
  supervisor: paying more than `OFFICER_LIMIT_INR` against the draft takes a supervisor (ADR-0011).
  Page images are marked `private`, so no shared cache keeps them, and signing out clears them from
  the browser.
- **Audit:** what was decided or changed, append-only and hash-chained. The database refuses to change, delete or empty audit rows
  (triggers). Somebody with full rights to the database could switch that off; a changed row, or one missing
  from the middle, then breaks the chain, and a supervisor's check finds it. Rows cut off at the end do not
  break it, but the nightly dumps still hold them. In production the application should also get a database
  role that may only add audit rows. Who signed in and who looked at a claim is in `access_log`, which can be
  emptied (ADR-0023).
- **Secrets:** in AWS Parameter Store, read into memory when the server starts and handed to each
  container as files, only the ones it needs (on-prem: a folder that only root can open). Never in
  git, an image, a setting or a log. No PII in logs.
- **Administration:** accounts are managed by a command on the server (`./starr people`), and each
  change is an audit event. There is no admin screen to attack (ADR-0013).

## 14. Observability and metrics

- JSON logs bound to claim, job and stage ids; no PII.
- `stage_runs` give the time of each step; `llm_calls` give the cost and time of each call, and how it ended.
- Workbench metrics (`GET /api/metrics`), for the targets of the rollout plan. What needs somebody now: claims
  waiting, the oldest, those past the 4-day target or within a day of it, claims that could not be read, and decisions that the core
  never took. Over 7 days, 30 days or 13 weeks: turnaround from receipt to the first decision (the median, and how
  many claims were in time), what the officer who asks has decided, drafts kept, queries settled and
  drafts overridden, with the reasons counted, and the model cost per claim, with the questions asked about it; most
  of them beside the same number for the period before. Then what was decided, in rupees, what became of the claims
  with a flag, and the claims received and decided on each day. All come from tables that exist for other reasons;
  nothing is counted separately.
- **Evals** ([`evals/`](evals/README.md)) put claims whose right answers are known through the worker's own
  stages. What a model answers is recorded under a hash of the model, the prompt, the schema and the page, so a
  report can be made again without a key, word for word. The answers about made-up claims are in the repo, and
  CI makes their thirteen reports again at every push. Those about the claims pack stay out, because they repeat
  what stands in its documents.

## 15. Deployment

- `infra/compose.yaml` runs the live link and an on-prem install alike. Its parts: `web` (Caddy with the
  built workbench, the only one that faces the network), `api`, `worker`, `core-sync`, `reconcile`
  (every night), `db` (PostgreSQL 17), `backup` (every night) and, for trials, `core-mock`. There are two
  images, one for the web server and one for everything else.
- `infra/starr` is the one script to run it with: install, start, status, logs, people, backup, restore.
  On-prem guide: [`docs/deployment/on-prem.md`](docs/deployment/on-prem.md).
- The live link: one t4g.small (2 cores, 2 GiB) in Mumbai, described by one CloudFormation template
  (`infra/aws/stack.yaml`) with the data on a disk of its own. How to deploy, costs and credits:
  [`docs/deployment/aws.md`](docs/deployment/aws.md).
- Every push to `main` goes live once all tests have passed (ADR-0014). GitHub then runs `make deploy`, as a
  laptop can: it builds the images, uploads them and switches the server over, and a version that does not
  come up is undone. GitHub holds no AWS key, and one variable switches the automatic part off.
- It has to run alone until 31 Jan: Docker restarts what stops, a timer restarts what no longer
  answers, and AWS restarts a server that hangs. One step of a claim cannot block the queue: a page
  gets 60 seconds of OCR, a download two minutes, a model 45 seconds, a whole claim 45 minutes. An officer's
  question gets two minutes.
- Limits protect the server from what arrives: a request may bring 100 MB, a file 15 MB and 60 pages. With less than
  2 GB free on the disk (`STORAGE_KEEP_FREE_MB`) no claim is taken in, because the database is on the same disk.
- **Scale (ADR-0018):** one server covers the pilot. The code was tried with a year of claims at the full 40,000 a
  month and with 400 officers at once. What grows with the volume is the reading and the documents: about 970 hours
  and 1.4 TB a month for claims with 25 pages. More workers can be added on this server, because the `SKIP LOCKED`
  queue gives each claim to one of them. A second server needs the documents in object storage first, since they are
  files on this server's disk. A second API process needs the count of wrong passwords in the database, since it is
  in the first one's memory. Each of these has one place in the code.

## 16. Key trade-offs

| Decision | Chosen | Alternatives | Why |
|---|---|---|---|
| Queue | Postgres `SKIP LOCKED` | Redis/RQ, Celery, Kafka, SQS | Enqueue in the same transaction as state; one less system; ample for this volume |
| Extraction | Vision LLM + OCR grounding | OCR + regex; LLM only | Regex breaks on photos and handwriting; LLM-only gives no pixel-level provenance |
| Pages in Hindi | Two models copy, code compares and translates with our own list | One model that gives English; OCR for Hindi | A translation would decide what is paid, and nobody could check it (ADR-0017) |
| Model access | One gateway, a `provider:model` route per task | One vendor's SDK; a hosted router | Price is set by tier and residency by provider; fallbacks ride out outages; evals compare routes (ADR-0008) |
| Adjudication | Deterministic engine, LLM for semantic mapping | LLM computes the amount | Money must be reproducible, testable and auditable |
| Fraud signals | Rules over two independent readings; a signal only asks for an officer | A fraud score; asking a model "is this fraud?" | Explainable and reproducible; a misread digit accuses no one (ADR-0009) |
| Core integration | Outbox + idempotency + reconcile | Synchronous call from the UI | The core is slow and sessions expire; officers must not wait on it (ADR-0010) |
| Frontend | React SPA | Next.js | Internal tool behind a login; static files; nothing extra to run |
| Officer chat | Statements with quotes that code looks up | Free text; a second model as the judge | A sentence that sounds right can change a payout. Code can prove words and numbers, and says what it left out (ADR-0016) |
| A fact that comes after the draft | The officer's answer is kept, and the worker works the claim out again | The API works it out at once; the officer types another amount | One place prices claims, and every calculation is on record (ADR-0015) |
| Look and controls | shadcn/ui, copied into the repo and cut down | MUI or Mantine as a package; our own controls | Code we can explain and change; keyboard and screen readers come with it (ADR-0012) |
| Sign-in | Sessions in Postgres, an `HttpOnly` cookie | JWT; a hosted identity provider | Can be ended at once; no script can read it; no extra service for five officers (ADR-0011) |
| Releases | Every push to `main`, after all tests | A button; AWS CodePipeline; the server fetches versions itself | The tests already run on GitHub; what is live is always a tested commit (ADR-0014) |
| Deployment | One server + Compose | Kubernetes, ECS | Mumbai residency, the same on-prem, cost, operable by a small team (ADR-0013) |
| Growth | One server made to carry the volume; the next steps named, not built | Object storage, RDS and several servers now; Kafka | Tried at the client's volume: details gave out, not the design (ADR-0018) |
| Database | PostgreSQL on the same server | Amazon RDS | Costs nothing more and is the same on-prem; RDS is the step for production in the cloud (ADR-0013) |
| Secrets | Parameter Store, read into memory | Secrets Manager; an `.env` file on the server | Free, encrypted, in no disk copy; each part sees only its own (ADR-0013) |
| Rules | Versioned YAML + code | Hard-coded; a rules product (Drools) | Fast change requests, reproducible history, small rule surface |

## 17. Open questions

Tracked in `docs/discovery/discovery.md` (section 6), with the assumptions we run on until they
are answered.
