# Architecture: Starr Health Claims Copilot

Status: design baseline (22 Dec 2026). Sections marked _planned_ describe the build in
`docs/build-plan.md`; the README's status table shows what is live.

## 1. Context

Starr Health processes ~40,000 health claims a month. A claim is 10 to 40 pages: hospital bill,
discharge summary, prescriptions, lab reports and the member ID card. A claims officer reads them,
applies the policy (room-rent capping, waiting periods, co-pay, sub-limits, non-payable items),
looks for fraud and decides. Turnaround is 4 days and the regulator wants it faster. The core
system is a legacy SOAP service, data must stay in India, and the client will change scope
mid-week.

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
   mid-week rule change never rewrites past decisions (ADR-0006).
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
  subgraph Deploy["Copilot: AWS ap-south-1 Mumbai VM or on-prem (Docker Compose)"]
    CADDY["Caddy<br/>TLS + static SPA"]
    API["API (FastAPI)<br/>workbench + eval hook"]
    WP["Worker: claim pipeline<br/>OCR, extraction, rules, fraud"]
    WS["Worker: core sync<br/>outbox delivery + reconcile"]
    PG[("Postgres<br/>state, job queue, audit log")]
    FS[("Document store<br/>originals + page images")]
  end
  LLM["LLM providers: OpenAI, Gemini, Claude<br/>(only via the LLM gateway: per-task<br/>routes, residency guard, cache, cost)"]
  TESTS["Automated tests"]

  OFF --> CADDY --> API
  TESTS -->|"POST /api/eval/claims"| API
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
| `apps/web` | Officer workbench: queue, claim view with source highlights, adjudication lines with citations, flags, approve/override, audit timeline, metrics | React, Vite, TypeScript, TanStack Query, Tailwind |
| `services/api` | Thin HTTP layer: auth, claims and decisions API, uploads, eval hook, metrics | FastAPI |
| `services/worker` | Claim pipeline stages; core-sync outbox; reconciliation; periodic jobs | asyncio workers on the Postgres queue |
| `services/core-mock` | Mirror of the published core contract (`Login`, `GetPolicy`, `SubmitClaimDecision`, `GetClaimStatus`) with latency, session limits and fault injection | FastAPI + lxml |
| `packages/claims-core` | Pure domain: models, rules engine, fraud detectors, field resolution, policy clause index | Python, pydantic |
| `packages/claims-infra` | Adapters: SQLAlchemy repositories, job queue, storage, Tesseract OCR, LLM gateway, SOAP client, audit writer, settings | SQLAlchemy, httpx2, lxml, provider SDKs (adapters only) |
| Postgres | System of record, job queue, audit log, bill register | Postgres 17 |
| Document store | Original files (content-addressed by SHA-256) and rendered page images | Local volume (VM/on-prem) or S3 ap-south-1 |

## 4. Claim lifecycle

```mermaid
stateDiagram-v2
  [*] --> received
  received --> processing: pipeline job leased
  processing --> ready: draft decision, lines, flags computed
  processing --> failed: retries exhausted (dead letter)
  failed --> processing: manual retry
  ready --> in_review: officer opens the claim
  in_review --> decided: approve or override (reason required on override)
  decided --> synced: core acknowledged the decision
  decided --> sync_retrying: timeout, fault or expired session
  sync_retrying --> synced
  synced --> [*]
```

Eval hook status mapping: `received` → `queued`; `processing` → `processing`; `ready`,
`in_review`, `decided`, `synced` → `ready`; `failed` → `failed`.

## 5. Processing pipeline

One `process_claim` job per claim runs the stages in order. Every stage is idempotent and
persists its output, so a retry resumes after the last completed stage. Pages are processed
concurrently inside a stage (bounded semaphore), every stage writes a `stage_runs` row (timings
for the latency metrics), and every decision writes an audit event.

Built by 22 Dec: 1-7 in Phase 1 (dedupe is done inside resolve), 8 and 10 in Phase 2 (the member
snapshot is saved with the adjudication it was used for), 9 in Phase 3. Still to come: the core
lookup in stage 8 (Phase 4) and uploads from the workbench in stage 1 (Phase 5). A retried claim
reloads its pages, OCR words, page types and readings from Postgres and runs only what is missing
(`services/worker/src/claims_worker/checkpoint.py`). The worker extends its job lease with a
heartbeat while a claim runs, and every lease carries a fencing token, so a worker that lost its
lease can no longer complete or fail the job.

| # | Stage | What it does | LLM | Output | Idempotency key |
|---|---|---|---|---|---|
| 1 | intake | Accept uploads or download URLs (SSRF-safe), store originals content-addressed | - | `claim_files` | file SHA-256 |
| 2 | normalise | Split PDFs into pages, render PNG at fixed DPI, fix EXIF rotation and tilt | - | `pages` | file hash + page index |
| 3 | ocr | Tesseract words with boxes, confidences and line numbers | - | `pages.ocr` | page hash + engine version |
| 4 | classify | Keyword and layout rules → bill / discharge / prescription / ID / lab / other; LLM only when unsure | fallback | `pages.doc_type` | page hash + classifier version |
| 5 | extract | Vision LLM with a per-type JSON schema; each value grounded to OCR boxes | yes | `extracted_fields`, `line_items` | model + prompt version + image hash |
| 6 | dedupe | Duplicate pages inside the claim excluded from totals | - | `pages.duplicate_of` | deterministic |
| 7 | resolve | One value per field across documents, with candidates, chosen source and reason | - | resolved facts | deterministic |
| 8 | member | Core lookup (Phase 4): plan, DOB, sum insured, first policy start date; ID card as unverified fallback | - | `adjudications.member` | policy no |
| 9 | fraud | Register the claim's bills and find them in earlier claims; four detectors → signals with evidence. Runs before the decision, which a signal turns into `query` | - | `bill_register`, `fraud_signals` | claim + the bill's position in it |
| 10 | adjudicate | Bill lines → policy categories by the wording table, or by the LLM with a verified clause citation; rules engine → payable per line with steps and citations; draft decision | fallback | `adjudications`, `adjudication_lines`, claim status `ready` | inputs hash + ruleset and wording versions |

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
- **As built (Phase 1):** pages are deskewed before OCR (projection profile, coarse then fine
  pass), and OCR rows are grouped along the page's measured slope, so a tilted phone photo keeps
  each label on the same row as its value. The OCR reader is label-based and needs no model; it
  is the free baseline and the fallback when no model answers. The two readings merge with fixed
  confidence levels: both agree 0.95; model only, found on the page 0.80; disagree or not found
  0.60 (the OCR value is kept as the alternative); OCR only, OCR confidence x 0.8. A bill that
  fails a check (lines vs total, room rate x days, unreadable amount) is re-read on the
  `reread_page` route, and the re-read is kept only if it leaves fewer problems.

## 7. Adjudication

Built in Phase 2 (22 Dec). One module per rule in `packages/claims-core/src/claims_core/rules/`,
run in a fixed order by `engine.adjudicate`. Each rule is a pure function from a frozen working
state to a new one: it adds steps (rule id, clause, a plain-words note, amount before and after)
to a line or to the claim, or a finding (reject, officer, note). `decision.decide` then turns the
adjudication and the documents' problems into the draft decision.

| Order | Rule id (clause) | Effect |
|---|---|---|
| 1 | `INITIAL_WAITING_PERIOD` (3.1) | Illness within 30 days of first policy start → reject (accidents exempt) |
| 2 | `SPECIFIC_WAITING_PERIOD` (3.2) | Cataract, hernia, knee replacement, hysterectomy, kidney stones within 24 months → reject |
| 3 | `EXCLUSIONS` (5.2) | Cosmetic treatment, self-inflicted injury, treatment outside India → reject (only on a verified answer) |
| 4 | `LINE_CATEGORIES` | A line with no category → officer, paid as billed meanwhile; a line with no readable amount → officer, counted as ₹0 |
| 5 | `NON_PAYABLE_ITEMS` (5.1) | Listed items → line pays 0 |
| 6 | `ROOM_RENT_LIMIT` (4.1) | Room line capped at the plan's daily limit × days (absolute, or % of sum insured; ICU or normal) |
| 7 | `ROOM_RENT_PROPORTIONATE` (4.2) | Nursing, doctor visits, surgeon, anaesthetist, OT × limit ÷ rate charged; pharmacy, implants, consumables and diagnostics unchanged, with a step that says so |
| 8 | `ROUNDING` | Each line to whole rupees, half-up (the gold set's convention, below) |
| 9 | `LINE_TOTAL` | Sum of the line payables |
| 10 | `SUB_LIMIT` (4.3) | Cataract per eye (twice for both eyes), after the other deductions |
| 11 | `CO_PAY` (6.1) | After all deductions and sub-limits: Senior 20%; Smart 10% if aged 61+ at admission; Family none; rounded half-up |
| 12 | `SUM_INSURED_CAP` (1.3) | Cap at the sum insured |

Waiting periods need the first policy start date, which only the core system knows. Until the
core adapter lands (Phase 4) rules 1 and 2 record a note, "not verified", instead of guessing.

**Decision:** `reject` when an eligibility rule fails (payable 0); `query` when the documents
are inconsistent (clause 7.4: lines do not add up to the total, discharge before admission, room
line not rate × days, two copies of a bill differ) or something needs an officer (a line the
rules could not place, a clause question not settled, an unreadable amount); the payable is
still computed so the officer sees it. Otherwise `approve` when the payable is at least 95% of
billed (calibrated on the gold set, set in the ruleset), else `partial`. A claim whose plan
cannot be read is `query` with nothing computed. Reasons follow the insurer's wording: why the
claim is queried, then what set the amount ("Cataract sub-limit INR 30,000 (clause 4.3); Co-pay
20% (clause 6.1)", or "Payable as per policy").

**Worked example (CLM003, Smart Health, sum insured ₹10,00,000):** the room is charged at
₹18,000/day for 6 days against a limit of 1% of sum insured = ₹10,000/day. Room ₹1,08,000 →
₹60,000; nursing ₹4,800 × 10,000 ÷ 18,000 = ₹2,666.67 → ₹2,667; doctor visits ₹7,200 → ₹4,000;
pharmacy ₹11,100, diagnostics ₹4,800 and consumables ₹1,200 unchanged; admission kit, cosmetic
charges and attendant charges → ₹0 (5.1). Total **₹83,767**, matching the gold set. Rounding
each line, not the total, is what the gold set does: on CLM010 the lines give ₹44,145 (gold)
where one rounding of the total would give ₹44,144 (data findings, section 7).

**Where the LLM helps, and how it is contained:** placing bill wording the table does not know
("bystander food" → diet charges for attendant, 5.1) and answering clause questions (is "renal
calculi" a 3.2 condition; was it an accident, 3.1; is it excluded, 5.2). A question is asked only
when its answer can change the outcome: 3.1 and 3.2 only inside their waiting periods, 5.2 only
when the table spots a hint. The model returns a proposal with a clause id, a quote and a
confidence; `claims_core.citations` accepts it only if the quote is in that clause's text (case
and spacing ignored), the clause is the one the category or question belongs to, the quote
contains the clause's words for that category or the item it names, a named item is on the
clause's list, and the confidence is at least 0.7. Anything else, or a model outage, sends the
line or question to an officer with the reason. Only bill line descriptions and treatment
details (diagnosis, ICD-10 code, procedure; the hospital only for an exclusion question) reach
the model: no patient details, dates or amounts. Replies are cached by request, so a retried
claim gets the same answers at no cost.

**Rulesets** are versioned YAML at `rulesets/`, one file per plan version (`smart-2026.1.yaml`)
with an effective date, every parameter filed under its clause, and the clause index of the
policy wording. One shared wording table (`wording-2026.1.yaml`) maps hospital wording to policy
terms: bill-line patterns, ICU room words, condition terms with ICD-10 prefixes, exclusion and
accident hints. The ruleset in force on the admission date is used, and each adjudication stores
`ruleset_version` and `terms_version`. Tests check every parameter against its clause text and,
where the claims pack is present, every clause index against its wording PDF, so a
transcription mistake fails the build.

## 8. Fraud and quality signals

Built in Phase 3 (22 Dec). One module per detector in `packages/claims-core/src/claims_core/fraud/`,
each with a stable code, a version and its evidence. A signal means "an officer must look", not
"this is fraud": clause 7.4 says such claims "will be investigated and may be denied". So a signal
makes the draft decision a `query`, with the clause and the reason, and never changes an amount or
rejects a claim.

The hard part is telling an altered document from a misread one. CLM008's bill prints ₹97,250 for
lines worth ₹57,250: one digit, which a reader could also get wrong. So a signal is raised only
when a misread cannot explain it (ADR-0009). Every page is read twice, by the vision model and by
OCR; for amounts, dates and ages, no choice between the two readings may make the document right.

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
  (`evals/reports/2026-12-22-claims.md`).

## 9. Core system integration (SOAP)

The sandbox publishes its contract, transcribed in
[`docs/integration/core-soap-contract.md`](docs/integration/core-soap-contract.md): `Login`,
`GetPolicy`, `SubmitClaimDecision` and `GetClaimStatus` over SOAP 1.1 at `POST /core`, 2-6 s
responses, and sessions that expire after 5 minutes or 25 calls.

- A `CoreClient` port (`get_policy`, `submit_decision`, `get_claim_status`) with two adapters:
  the real SOAP client (httpx2 + lxml) and the mock, which mirrors the published contract.
- **Sessions:** lazy login; each worker process counts its calls and the token's age and logs in
  again after 20 calls or 4.5 minutes; on `SESSION_EXPIRED`, one single-flight re-login shared by
  concurrent callers, then one retry.
- **Retries:** exponential backoff with full jitter on timeouts, 5xx and `SYSTEM_BUSY`; a per-call
  timeout above the 6 s worst case; a circuit breaker so a dead core degrades the pipeline (member
  data from the ID card, marked unverified) instead of stalling it. `POLICY_NOT_FOUND` and
  `INVALID_REQUEST` are never retried.
- **Idempotency:** every submission carries `RequestId = sha256(claim_id + decision_id)`, and the
  core returns the first result for a repeated `RequestId`. The transactional outbox guarantees
  at-least-once delivery, so a re-send after a timeout gets the original `ReferenceNumber` back
  instead of creating a second submission.
- **Reconciliation:** a periodic job compares our decided claims with `GetClaimStatus` and repairs
  drift (missing or mismatched), writing audit events.

```mermaid
sequenceDiagram
  participant W as Core-sync worker
  participant O as Outbox (Postgres)
  participant S as Session manager
  participant C as SOAP core
  W->>O: lease next pending message
  W->>S: get session
  S->>C: Login (only if no valid token)
  C-->>S: SessionToken
  W->>C: SubmitClaimDecision(RequestId = key, ...)
  C-->>W: Fault: SESSION_EXPIRED
  W->>S: refresh (single-flight)
  S->>C: Login
  W->>C: SubmitClaimDecision(same RequestId)
  C--xW: timeout (ambiguous)
  W->>C: SubmitClaimDecision(same RequestId)
  C-->>W: original ReferenceNumber and Status
  W->>O: mark confirmed + audit event
```

## 10. Eval hook (contract kept exactly)

Enabled only when `EVAL_HOOK_ENABLED=true`.

- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": ["<url>", ...],
  "network": true}` downloads the files (https only, public addresses only, size and type
  limits), queues the claim and returns `{"status_url"}`.
- `GET <status_url>` returns `{"status": "queued|processing|ready|failed", "result":
  {"decision": "approve|partial|reject|query", "payable_amount", "fields": {"patient_name",
  "admission_date", "discharge_date", "diagnosis", "total_billed"}, "fraud_flags": [...]}}`.
- `network` is stored on the claim. We read it as the network-hospital indicator (clause 1.2);
  this is an open question to the client (`docs/discovery/discovery.md`).
- The brief shows the items of `files` only as `...`, so the hook reads them liberally: a URL, a
  `data:` URI or bare base64 string, or an object with `url` or base64 `content` (and an
  optional `name`). Inline files are checked and stored at once; URLs are downloaded by the
  worker. Plain http is accepted as well as https: the SSRF risk is the destination, and every
  hop must resolve only to public addresses on ports 80 or 443.
- The POST answers 200 (the brief names no code). The same request sent again returns the same
  status URL and is processed once. `result` is `null` until the status is `ready`.

## 11. Data model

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
  decisions ||--o| core_outbox : delivers
  claims ||--o{ stage_runs : timed_by
  claims ||--o{ llm_calls : costs
  claims ||--o{ audit_events : audited_by
  claims |o--o{ bill_register : presents
```

| Table | Purpose (key columns) |
|---|---|
| `claims` | One row per claim: external id, policy no, source (upload, eval hook, seed), network flag, status, progress, current draft decision and payable |
| `claim_files` | Originals: name, source URL, SHA-256, MIME, size, storage key |
| `pages` | Rendered pages: image key, size, SHA-256, OCR words with boxes (JSONB) and engine, doc type, classifier, reader, duplicate-of |
| `extracted_fields` | Field values per page: raw and normalised value, confidence, method, box, LLM call id |
| `line_items` | Bill lines: description, amount, category, category method and clause, confidence, box |
| `adjudications` | One row per distinct claim, inputs hash, ruleset version and wording version: member snapshot (plan, sum insured, age at admission, first policy start, each with its source), clause answers and how each was settled, billed, payable, decision, reasons, clauses, claim-level steps, findings |
| `adjudication_lines` | Per line: page and position, description, category with its source and citation, billed, payable, ordered steps `{rule_id, clause_id, note, before, after}` |
| `fraud_signals` | Per signal: code, detector version, reason, evidence (JSONB: label, value, page, field) |
| `decisions` | System and human decisions: actor, decision, payable, reason, override-of |
| `core_outbox` | Pushes to the core: idempotency key (unique), payload, status, attempts, next attempt, core reference |
| `jobs` | Queue: kind, payload, status, attempts, run-after, lease owner and expiry, last error, idempotency key |
| `stage_runs` | Per stage: start, end, duration, attempt, error |
| `llm_calls` | Provider and model, task, region, prompt version, tokens, cost, latency, outcome (ok, cache hit, invalid output, incomplete, provider error) with its reason, request hash |
| `bill_register` | Every bill presented, in the order first presented: the sender's claim id and the bill's position in it, hospital, bill no, policy no, stay, total; indexed by bill no and by policy and stay. Seeded bills have no `claims` row |
| `llm_replies` | Record/replay cache: one stored reply per request hash, so a retried claim pays nothing |
| `audit_events` | Append-only, hash-chained: time, actor, claim, event type, payload, previous hash, hash; a trigger refuses UPDATE and DELETE |
| `users` | Officers, supervisors, admins: password hash, role |

Built in migration `0001_phase1.sql`: `claims`, `claim_files`, `pages`, `extracted_fields`,
`line_items`, `jobs`, `stage_runs`, `llm_calls`, `llm_replies` and `audit_events`. Built in
`0002_adjudication.sql`: `adjudications` and `adjudication_lines` (a retried claim upserts the
same row; a new ruleset version adds one beside it). Built in `0004_fraud.sql`: `bill_register` and
`fraud_signals`. The other tables arrive with their phases. Migrations are plain SQL, applied once
each under an advisory lock by whichever process starts first.

## 12. Security, privacy and residency

- **Hosting:** AWS ap-south-1 (Mumbai) VM; database, documents and backups stay in India. The
  same Compose stack installs on-prem.
- **LLM residency guard:** each provider account declares where it processes data
  (`LLM_REGION_<PROVIDER>`). The gateway refuses to start if any route, fallbacks included, could
  reach a region outside `LLM_ALLOWED_REGIONS`, and every call record carries its region. The
  pilot runs synthetic data on global endpoints as a documented exception. ADR-0004 lists which
  providers can process in India and the production order (Bedrock India inference profiles,
  OpenAI's India project for `gpt-6-luna`, Vertex AI in Mumbai, or a self-hosted model).
- **Untrusted input:** SSRF-safe downloader; file type sniffing and size limits; documents are
  data, never instructions, and no model output can change a rule or a decision.
- **Access:** officer accounts with hashed passwords, short-lived JWTs, roles (officer,
  supervisor, admin); overrides above a configurable amount need a supervisor.
- **Audit:** append-only and hash-chained; the application role cannot update or delete audit
  rows.
- **Secrets:** environment or secret store only; never in git. No PII in logs.

## 13. Observability and metrics

- JSON logs bound to claim, job and stage ids; no PII.
- `stage_runs` give latency per step; `llm_calls` give tokens, cost and cache hit rate.
- Workbench metrics: turnaround (received → decided), queue age, query rate, override rate and
  reasons, straight-through-eligible share.

## 14. Deployment

- Docker Compose services: `caddy`, `api`, `worker-pipeline`, `worker-core-sync`, `postgres`, and
  `core-mock` (dev and demo only). The same file runs the cloud deployment and the on-prem
  install.
- Cloud: one free-tier-eligible t4g.small (Graviton, 2 GiB) in ap-south-1 on the AWS free plan,
  sized so the credits last past 31 Jan; nightly `pg_dump` and EBS snapshots kept in-region; TLS
  by Caddy with Let's Encrypt or by a CloudFront edge (decided in Phase 7). Sizing, credit
  forecast and access: [`docs/deployment/aws.md`](docs/deployment/aws.md).
- Scale: 40,000 claims a month is about 2,000 per working day, single-digit claims per minute at
  peak. One VM covers the pilot; API and workers are stateless and scale out, and the
  `SKIP LOCKED` queue lets workers be added without coordination.

## 15. Key trade-offs

| Decision | Chosen | Alternatives | Why |
|---|---|---|---|
| Queue | Postgres `SKIP LOCKED` | Redis/RQ, Celery, Kafka, SQS | Enqueue in the same transaction as state; one less system; ample for this volume |
| Extraction | Vision LLM + OCR grounding | OCR + regex; LLM only | Regex breaks on photos and handwriting; LLM-only gives no pixel-level provenance |
| Model access | One gateway, a `provider:model` route per task | One vendor's SDK; a hosted router | Price is set by tier and residency by provider; fallbacks ride out outages; evals compare routes (ADR-0008) |
| Adjudication | Deterministic engine, LLM for semantic mapping | LLM computes the amount | Money must be reproducible, testable and auditable |
| Fraud signals | Rules over two independent readings; a signal only asks for an officer | A fraud score; asking a model "is this fraud?" | Explainable and reproducible; a misread digit accuses no one (ADR-0009) |
| Core integration | Outbox + idempotency + reconcile | Synchronous call from the UI | The core is slow and sessions expire; officers must not wait on it |
| Frontend | React SPA | Next.js | Internal tool behind a login; static files; nothing extra to run |
| Deployment | One VM + Compose | Kubernetes, PaaS | Mumbai residency, on-prem parity, cost, operable by a small team |
| Rules | Versioned YAML + code | Hard-coded; a rules product (Drools) | Fast change requests, reproducible history, small rule surface |

## 16. Open questions

Tracked in `docs/discovery/discovery.md` (section 6), with the assumptions we run on until they
are answered.
