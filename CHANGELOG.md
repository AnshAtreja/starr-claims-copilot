# Changelog

Notable changes, newest first. Format based on [Keep a Changelog](https://keepachangelog.com/).

## 26 Dec 2026: what went wrong, and what to do about it

Nothing changes in the test hook. The workbench's own API changes: a claim and the metrics have new fields, claims can
be deleted and restored, and the program's error texts no longer go to the browser (ADR-0019, ADR-0020).

### Added
- "Queue" at the top of a claim leads back to the list as the officer left it: the same filter, at the same place.
- The chat opens at the foot of the claim, beside the decision, which is always in view. The papers stay in sight.
  Before, it was below the bill, far down the page.
- While the server does not answer, a line at the top says so, and that what is on the screen may be out of date. The
  page fills itself in when the server is back.
- A claim that was read while the AI service did not answer names the pages that this concerns. An officer can have it
  read again and gets a new draft. What was read already is not paid for twice.
- A claim with a file that cannot be used can be sent again with its id and policy number filled in.
- Metrics: what needs somebody now, with the way there; each number beside the period before; what was decided, in
  rupees; what became of the claims with a flag; and a chart of the claims received and decided.
- An officer chooses how many claims the queue shows at a time: 10, 25, 50 or 100. It starts at 10,
  and the browser remembers the choice. In the API, `GET /api/claims` takes `page_size`.
- The queue is searched while an officer types, a moment after the last key. There is no "Find" button any more.
- An officer can delete a claim that has no decision yet, for example one that was uploaded twice, and says why. It
  leaves the queue and the metrics. Nothing is erased: "Deleted" in the queue lists such claims, and each can be
  restored (ADR-0020).
- The app asks before a decision other than the draft, before a decision is changed, before a claim is deleted or read
  again, and before chosen files are lost. Accepting the draft stays one press.
- Buttons that are only an icon say what they do when the pointer or the keyboard is on them.
- Migrations `0013_bad_file.sql`, `0014_metrics.sql` and `0015_deleted_claims.sql`: two columns, a status and three
  indexes.

### Changed
- The chat is a conversation: questions on the right, answers on the left. An answer is written out as it comes, each
  sentence once code has found its proof in the claim, and above it stands what the copilot is doing: opening the
  pages, asking the model, where it found something. In the API a question has `steps` and `so_far` for it
  (migration `0016_live_answers.sql`, ADR-0021).
- An answer names each part of a question that it leaves open, in the officer's own words, and says whether it was not
  found or is not for the copilot to say. Before, a question with two parts could lose one without a word. In the API
  an answer has `leaves` for it (ADR-0022).
- The chat no longer leaves out a right sentence because it says "ICD-10": the 10 was taken for a number without proof.
- The server chooses the next claim and opens it in the same step: of those that nobody has opened and that the
  officer's filter lets through, the one that has waited longest. Before, the browser chose among the first 50 and
  ignored the filter, and two officers who pressed at the same moment got the same claim.
- A file that cannot be used is named with what is wrong with it: damaged, locked with a password, too long, too large,
  of another type, or not to be had from its link. Before, the page showed the program's own error and offered to read
  the same file again, also where that could not help.
- When no model answers a question, the chat says that the AI service did not answer and that the question is kept. After
  20 seconds it says that the answer takes longer than usual.
- When the core system has not taken a decision after a day of tries, the claim says that we have stopped trying, and
  whom to tell. Before, it went on saying that we keep trying.
- What opens on a page unfolds and folds away smoothly: the clauses, the lines of the bill, the questions, the decision
  form and the chat. Whoever has asked their computer for less motion sees it at once.
- While a page loads it shows its own outline in grey, in place of a line that says "Loading".
- A refused upload says beside the field what is wrong, and with which file.
- The metrics show how many claims the officer has decided, in the period and today, and how many will be late within a
  day. The officer's time and the copilot's time on a claim are gone: nobody could act on them. The first can still be
  worked out from the audit trail, the second is in the evals for each step.
- The name and "Sign out" are behind the icon of a person, and the button for light and dark is an icon.
- The typefaces are Figtree, and Source Serif 4 for the words of the policy.
- The metrics cover whole days in India, so that their totals are the sums of the days: 7 days, 30 days or 13 weeks. They
  say how many claims were decided within the days allowed, instead of what nine in ten claims stay under.

## 26 Dec 2026: the client's full volume

Tried with a year of claims at 40,000 a month, 400 officers at once, long scans, killed workers and a full disk
(ADR-0018). Nothing changes in the paths, the fields and the values of the test hook.

### Fixed
- The queue, the list of decided claims and the metrics stay quick however many claims there are. After a month at
  full volume the queue took 6 seconds, and after a year about 2 minutes. Now it takes some milliseconds.
- A long PDF needs no more memory than a short one. With 40 pages a worker needed more than it may use.
- A claim that takes its worker down every time is given up after five tries, like any other claim that fails, and an
  officer can have it read again. Before, it was tried for ever.
- When many people sign in at the same moment, nobody else has to wait for a claim or a page.
- Wrong passwords that are sent all at once are counted as well. Before, a hundred guesses at once were all checked.

### Added
- With less than 2 GB free on the disk (`STORAGE_KEEP_FREE_MB`) no new claims are taken in, because the database is on
  the same disk. An upload and the test hook then answer 503 and say why. Claims that wait stay in the queue, and
  officers can go on deciding.
- Migration `0012_a_year_of_claims.sql`, which only changes indexes.

## 25 Dec 2026: the workbench on every screen

Nothing changes in the API or in the test hook.

### Added
- The password can be shown on the sign-in page. It is hidden again when it is sent.
- One button changes between the light and the dark look, in the top bar and on the sign-in page. Before, the choice
  was in a menu behind a small icon.

### Changed
- The sign-in page has the name and the look at the top and the form in the middle, on a phone as on a wide screen.
  The bill beside the form shows only where there is room for both.
- Where the columns of the queue do not fit (phone, tablet, half a screen), each claim stands on a few lines with
  everything in view. Before, the table had to be moved sideways to see the amount and the flags.
- On a phone held sideways the papers stand beside the working, as on a laptop.
- The zoom buttons stand above the page and no longer cover a part of it.
- The form for another decision moves into view when it opens at the lower edge of the screen.
- The browser loads 168 kB of code instead of 207 kB (compressed), because the menu is gone.

## 25 Dec 2026: evals that anyone can repeat

Nothing changes for officers or in the test hook.

### Added
- The models' recorded answers about made-up claims (`evals/recorded/`). `make eval-wording`, `eval-change`,
  `eval-chat` and `eval-hindi` need no key now and cost nothing. The answers about the claims pack stay out of the
  repo, because they repeat what stands in its documents.
- `make eval-check` makes the nine reports on made-up claims again and compares them, word for word, with those in
  the repo. CI does it at every push, and nothing goes live when one comes out different.
- `--date` makes a report as of an earlier day, with the prices of that day.
- [`evals/README.md`](evals/README.md): what is measured, the newest reports, how to repeat them, and where the
  right answers come from.
- An end-to-end test that sends a claim the way the brief describes it, as links to its files. The files come by a
  redirect, two have the same name, and one fails at the first try.

### Changed
- `make eval` without a key or recorded answers scores OCR alone and says what the models would need. Before, it
  ended in an error.
- The README, the architecture document and the build plan describe the system as it runs today.

## 25 Dec 2026: papers in Hindi

### Added
- Bills and discharge summaries in Hindi, also written by hand. Two models copy each page, and code compares the
  two copies. Digits, months and dates are read by code. Every other word is checked with our own list of
  hospital words, so a model's translation never decides alone what is paid (ADR-0017).
- The workbench shows every value in English, with the words on the page under it. "This page in English" opens
  the whole page line by line, and each line leads to its place on the paper.
- Where the two models read an amount differently, the one that makes the bill add up is shown, with the mark
  "Compare with the page". If they differ on one number of a page, all numbers on it have the mark.
- If the two models do not agree on the total of a bill in Hindi, the claim is a question for an officer.
- The fraud checks take a date, an amount or an age from a page in Hindi only if the two models read every number
  of that page alike. On a page that is hard to read they can make the same mistake, and it must accuse nobody.
- `LLM_ROUTE_READ_HINDI`: which model reads a page in Hindi the second time. A page in English costs what it did.
- Migration `0011_hindi.sql`, which only adds to the database.
- `make eval-hindi` tries seven made-up claims with 13 pages in Hindi, with this and without it. With real models
  all seven end as they should. With `ARGS="--bad-photos"` the pages are bad phone photos: all seven decisions are
  right, one amount of a claim that is a question is wrong, and no wrong value is shown as sure.

### Changed
- A value to look at now says "Compare with the page" instead of "Hard to read, please check". Often the page can
  be read very well, and it is two papers that disagree. Lines of the bill can have the mark too.
- A bill that adds up confirms its own reading only if OCR read its total too. On the claims pack OCR always did.

### Fixed
- A patient's name in Hindi no longer counts as another name than the same one in Latin letters on the ID card.
  Before, a claim whose papers give the name in Hindi letters was flagged for it.

## 25 Dec 2026: ask about a claim

### Added
- Officers can ask about a claim: which medicines were prescribed, why the draft does not pay in full. The
  answer comes from the claim's papers, the policy's clauses and the way the draft was worked out, and from
  nothing else. Every sentence stands beside the words it rests on, and a click shows them on the page. The
  clauses behind an answer can be opened under it.
- Before an answer is shown, code looks up its quotes and its numbers. What it cannot prove is left out, and
  the officer is told how much and which page to look at (ADR-0016).
- Questions and answers stay with the claim, for every colleague who opens it, and are part of its history.
- `CHAT_QUESTIONS_PER_DAY`: how many questions one person may ask in 24 hours, 40 unless it is set. 0
  switches the chat off, and so does `EXTRACT_WITH_MODEL=false`.
- Migration `0010_questions.sql`, which only adds to the database.
- `make eval-chat` asks questions with known answers about made-up claims. Of 12 that were written after the
  last change to the chat, Gemini Helium, which answers in the workbench, gets all right. Its stand-in,
  Flash-Lite, gets 9 right, 2 not complete and 1 wrong. Of the 25 that the chat was improved with, they get 25
  and 24 right.

### Fixed
- In a narrow window, a control on the claim page that gets the focus no longer hides behind the papers.

## 25 Dec 2026: change request CR-001

Asked for and built on 24 Dec, shipped on 25 Dec 2026. For claims admitted on or after 1 Jan 2027, when
Starr Health's new policy year starts. Claims admitted before that keep today's rules and get the same
answers as before. The client's words, our questions and how it went live are in
[`docs/change-requests/CR-001.md`](docs/change-requests/CR-001.md).

### Added
- Day-care claims. A claim is one when its discharge summary says "day care" or "day-care", or when the
  patient came and left on the same date. The room rent limit (4.1) and the proportionate deduction (4.2)
  do not apply to it, because there is no room stay. Everything else does.
- A 15% co-pay for a hospital outside Starr's network, because the new policy year asks for one. It is
  taken after all other deductions and on top of the plan's own co-pay, and both together are never more
  than 30%.
- `claim_type` in the test hook's result: `inpatient` or `daycare`. Nothing else in the hook changes.
- The claim type in the workbench, in the queue and on the claim, and among the decision's reasons.
- When nobody has said whether a hospital is in the network, the officer is asked, once for each
  hospital. The draft is then worked out again within seconds, and so are the other waiting claims
  that depend on the answer (ADR-0015).
- A decision names the draft it was made on. If the claim has been worked out again since the officer
  opened it, the decision is refused and the new draft is shown.
- Rulesets `smart-2027.1`, `family-2027.1` and `senior-2027.1` beside those of 2026, which stay as they
  were, and migration `0009_claim_type_and_network.sql`, which only adds to the database.
- `make eval-change` runs 13 made-up claims for this change, without the new rulesets and with them.

### Changed
- `make claims` no longer says that the pack's hospitals are in the network: nothing in the pack does.
- The audit event of a calculation also names the claim type and the network status it used.

### Fixed
- An officer can open a claim at the very moment a colleague decides it. Before, the two could wait for
  each other until the database stopped one of them with an error.

## 21 to 24 Dec 2026: the first version

### Changed
- The test hook treats the same request as the same claim for five minutes, and as a new claim after
  that. Before, a claim sent again after a change of the rules would have got its old answer. A claim
  that had failed is tried again when it is sent again. The contract itself is unchanged.
- `make user` takes a command: `make user ARGS='add meera "Meera Rao" --role officer'`. It can also set a
  new password, block, unblock and list people, and each change is an audit event.
- A claim whose worker was killed is taken up again after two minutes at most, not five.
- A page that OCR cannot finish in 60 seconds goes on without OCR's words, a download is given up after
  two minutes in all, and a claim after 45 minutes, so that nothing can hold up the queue.
- An installation without a model key starts when no model is switched on. One that should ask the
  insurer's core does not start without the core's address, as before without its password.
- Files that are too large together get a message that says so.
- A bill whose lines add up to its printed total confirms its own reading: the total's confidence is
  then 0.95 even when OCR read one of the lines differently, as it did in 12 of the pack's 60 claims.
  The field's reason says whether the printed total agrees.
- The rules' notes read as sentences for an officer ("INR 18,000 a day is above the normal room limit
  of INR 10,000 a day"), evidence of impossible dates names the document of each date, and amounts in
  evidence are written like all others.
- A model that does not answer is given up after 45 seconds, not 120. With both models of a route
  silent, a claim of five pages takes 3 minutes instead of 8. An existing `.env` may still pin the
  old value: change or remove its `LLM_TIMEOUT_SECONDS` line.
- What is unsure about a page stands next to the amount in the workbench: a page type that is only a
  guess, pages that only OCR could read, and a bill that could not be read a second time.
- `make install` and `make check` cover the web app too, and CI has a job for it.
- The worker asks the insurer's core system for the member's plan, sum insured, date of birth and
  first policy start, so the waiting periods (3.1, 3.2) are now checked. When the core does not
  answer, the ID card is used, as before.
- `make seed` also writes the pack's members to the mock core's policy file (`data/work/`).
- Eval reports list the claims that a clause rejects, with what would have been paid otherwise, and
  say whether the core was asked. With `--core` a report has a name of its own. Each report names
  the exact command that gives it again.
- Log lines written while a job runs carry its job, claim and stage.
- Gemini 3.5 Flash-Lite reads the pages by default, with Gemini Helium as its fallback
  (`LLM_ROUTE_EXTRACT_PAGE`). On the 60-claim pack both read every page alike, at ₹0.43 a claim
  against ₹2.70 (ADR-0008).
- Payables are rounded per line, half-up, as the gold set shows (data findings, section 7); the
  docs said "on the claim total" before.
- The files of a claim are rendered side by side: about 0.5 s a claim instead of 1.3 s
  on the development Mac.

### Fixed
- The workbench's cost per claim counts only the model calls that were paid for. Before, an answer that
  was already known counted again at its first price.
- The audit log cannot be emptied with `TRUNCATE` either (migration
  `0008_audit_log_cannot_be_emptied.sql`). Before, the database refused only to change or delete a row.
- A claim goes on when no model can sort one of its pages: the page gets the keyword rules' best
  guess. Before, the claim was tried five times and then failed, as CLM020 would have in an outage.
- An accepted model answer names the item in the policy's own words. Before, "Cataract" did not
  count as "cataract", so an officer overriding the waiting period would have seen a payable without
  the cataract sub-limit: ₹65,000 instead of ₹40,000 on a made-up claim. Found by
  `make eval-wording`.
- The room for a model's answer about bill lines grows with the bill. Before, a bill with more than
  about 33 lines that the wording table does not know would have been cut off, and all of them sent
  to an officer.
- A model's answer that names its clause "Clause 3.2" counts as citing 3.2. Before, it was refused
  although its quote was right, and three claims of the pack went to an officer. Found with the first
  answers of a real model to a clause question.
- The core's names for the plans (`SMART`, `FAMILY`, `SENIOR`) match their rulesets. Before, the plan
  on the ID card was used instead, with a note. Found by calling the insurer's sandbox.
- A claim that a clause rejects stays rejected when another question about it is open, and no model is
  asked that question. Before, a hernia operation 16 days after the policy started was a `query`,
  because nobody had settled whether it was an accident.
- A claim with one of the brief's five fields on no document (for example no readable bill) is now
  a `query` with the reason. Before, a claim without a bill came out as `partial` with ₹0.

### Removed
- The settings `APP_ENV`, `STORAGE_BACKEND`, `S3_BUCKET` and `S3_REGION`, which nothing read.
- The perceptual hash of each page (migration `0003_drop_page_dhash.sql`). It was meant to spot
  copied bills, but unrelated hospital bills look more alike than some real copies (data findings,
  section 8).

### Added
- Every push to `main` goes live once all tests have passed (ADR-0014). GitHub signs in to AWS without a stored
  key, and the variable `DEPLOY_ON_PUSH` switches it off ([guide](docs/deployment/aws.md)).
- The whole system in containers for one server (Phase 7, ADR-0013): `infra/compose.yaml`, two images,
  and one script to install, start, look after, back up and restore it (`infra/starr`). The live link
  and an insurer's own server run the same file ([on-prem guide](docs/deployment/on-prem.md)).
- The live link on AWS: one CloudFormation template, the secrets in Parameter Store, and `make deploy`,
  which undoes a version that does not come up ([guide](docs/deployment/aws.md)).
- `make eval-live URL=https://...` sends the pack's claims through the test hook of a running copy and
  scores its answers.
- The officer workbench (Phase 5, M5, G2), a React app over a new API (ADR-0011):
  - sign-in with sessions kept in the database (migration `0006_workbench.sql`), officers and
    supervisors, three test logins (`SEED_DEMO_USERS`) and `make user` for real people;
  - the queue: claims to decide, being read, and decided; by claim id, draft or flags;
  - the claim: every value linked to its place on the page, what was taken off the bill and by which
    clause, each line with its working, fraud flags with their evidence, the claim's history;
  - decisions: accept the draft, or pay another amount, reject or query with a reason. Flags have to
    be ticked off, and paying more than `OFFICER_LIMIT_INR` (₹1,00,000) against the draft takes a
    supervisor;
  - uploads with progress, and reading a failed claim again;
  - metrics: turnaround against `TURNAROUND_TARGET_DAYS`, waiting and late claims, drafts kept and
    overridden with the reasons, time and model cost per claim; and a check of the whole audit chain
    for supervisors;
  - a light and a dark look, as the computer is set or as the officer chooses, in black and white with
    coloured icons, on our own copies of shadcn/ui's components (ADR-0012).
- `make claims` puts the pack's claims in the queue, `make web` runs the workbench, and
  `make web-types` regenerates its types from the API's schema.
- `make eval-wording` tries the model tasks that no claim of the pack needs (unfamiliar bill lines,
  was it an accident, is it excluded) on 24 made-up cases in `evals/labels/unfamiliar_wording.yaml`.
  Each answer scores right, left to an officer, or wrong.
- Core integration (Phase 4, M6): a SOAP client for the published contract with one session per
  process, renewed after 20 calls or 4.5 minutes; retries with backoff and jitter on a busy core, a
  lost answer or a broken reply; a circuit breaker; and no retry of a request the core refuses.
  `CORE_USE_MOCK` chooses the insurer's core or the mock (ADR-0010).
- Officers' decisions (migration `0005_decisions.sql`), each saved with the job that delivers it.
  `make core-sync` runs the process that sends them to the core, once each and in order: the
  decision's id is the `RequestId`.
- `make reconcile` compares the last days' decisions with the core's, sends again what the core does
  not have, and lists what differs for a person.
- Two reasons for a query: the core has no policy with the claim's number, and the policy is another
  member's in the core.
- `services/core-mock`: a mock of the core with expiring sessions, 2 to 6 second answers, faults on
  demand and one submission per `RequestId` (`make core-mock`). Where the contract is silent it
  answers as the insurer's sandbox does.
- `make core-check` calls the core in every way we use it and prints its replies with the values
  masked; `make eval ARGS="--core"` runs the evals with the core's records.
- Fraud signals (Phase 3, M4): `duplicate_bill`, `impossible_dates`, `total_mismatch` and
  `name_age_mismatch`, one module each, with evidence that points to the page and field. A signal
  makes the decision a `query` under clause 7.4 and never changes the amount; it is raised only
  when a misread cannot explain it (ADR-0009). The eval hook's `fraud_flags` now come from them.
- Bill register: every bill is recorded in the order first presented, and the later claim with the
  same bill is flagged. `make seed` registers the claims pack's bills (free, safe to run again).
  Migration `0004_fraud.sql` adds `bill_register` and `fraud_signals`; signals are audited.
- Evals score the fraud flags (precision, recall, every miss and false alarm) against our labels in
  `evals/labels/fraud_flags.yaml`. A run now covers all 60 claims (`--claims gold` for the 20 the
  client labelled). On the pack: 7 of 7 flags with either model, 5 of 7 with OCR alone, no false
  alarm in any.
- Adjudication (Phase 2, M3): versioned plan rulesets in `rulesets/` (Smart, Family, Senior),
  each with its policy wording's clause index, and a shared wording table for hospital terms;
  `scripts/clause_index.py` builds the index from a wording PDF. A rules engine with one module
  per rule (waiting periods 3.1 and 3.2, exclusions 5.2, non-payables 5.1, room-rent limit 4.1
  and proportionate deduction 4.2, cataract sub-limit 4.3, co-pay 6.1, sum insured 1.3,
  rounding), each step recorded with rule id, clause, note and amounts before and after; decision
  logic with the insurer's reason wording. Model tasks `categorise_lines` and `interpret_clause`
  propose answers with a quoted clause, used only if the quote checks out; otherwise the line or
  question goes to an officer.
- Worker stages `member` and `adjudicate`: the eval hook's decision and payable now come from the
  rules. Migration `0002_adjudication.sql` stores each adjudication with its member snapshot,
  clause answers, lines and steps, keyed by an inputs hash and the ruleset versions, and audits it.
- Evals score the decision, exact payable, payable error, clauses and reason text. First report
  (`evals/reports/2026-12-22-claims.md`): 20/20 decisions and payables with the model readings
  (Gemini Helium or Flash-Lite), 15/20 decisions with OCR alone.
- `RULESETS_DIR` setting; `EXTRACT_WITH_MODEL=false` now turns off every model task.
- Ingestion and extraction (Phase 1, M2): PDF and photo rendering with EXIF rotation and deskew;
  Tesseract OCR with word boxes and slope-corrected rows; a keyword page classifier that asks a
  model only when unsure; a label-based OCR reader and a vision-model reader with per-type
  schemas, merged with fixed confidence levels and grounded to OCR boxes; deterministic checks
  (line items vs printed total, room rate x days, dates in order), with a second reading of a bill
  whose amounts fail them; fields resolved across documents with source priority, duplicate bill
  copies counted once and a reason for every choice.
- Postgres schema (`0001_phase1.sql`) and a migration runner; a job queue with leases,
  heartbeats, fencing tokens, backoff with jitter and a dead letter; content-addressed file
  storage; a hash-chained, append-only audit log with a chain verifier; the record/replay cache
  in Postgres.
- Worker (`python -m claims_worker`): runs claims a few at a time, checkpoints every stage so a
  retry resumes where it stopped, records progress, stage timings and model calls per claim.
- Eval hook (`POST /api/eval/claims`, `GET /api/eval/claims/{id}`), behind `EVAL_HOOK_ENABLED`:
  files as URLs (SSRF-safe download: public addresses only, every redirect checked, size and
  type limits) or inline base64; idempotent resubmission.
- Field-level evals (`make eval`): field F1 per configuration, ₹ per claim, latency per step and
  model calls, replayed from a cache so reruns cost nothing. First report: field F1 1.000 with
  Gemini Helium (₹2.58 per claim) or Flash-Lite (₹0.44), 0.960 with OCR alone. A paid
  run needs `--allow-spend` with a budget (`--max-spend-inr`); it stops before a claim that could
  push it past the budget.
- `make api`, `make worker`, `make submit CLAIM=...`; `EXTRACT_WITH_MODEL=false` runs OCR only.
- CI installs Tesseract and runs the database tests against a Postgres service.
- Provider-neutral LLM gateway core (ADR-0008): a `provider:model` route per task with fallbacks
  (`LLM_ROUTE_*`), a versioned price table, startup checks for providers, prices and residency,
  the record/replay cache, and a cost and latency record for every call; a scripted fake provider
  for tests; an architecture test that keeps provider SDKs inside the adapters.
- Gemini adapter (Google Gen AI SDK): page images inline, JSON constrained to the schema, effort
  mapped to thinking levels, usage normalised, HTTP and network failures mapped to retryable or
  final errors. Gateway hardening: a time limit per model, stop reasons (cut short, refused)
  billed and never used, a shared last-resort fallback (`LLM_FALLBACK_ROUTE`), and a reason on
  every failed call record without claim content. `make llm-check` (free) and `make llm-smoke`.
- Discovery pack (M1): stakeholders, as-is process, open questions and blocker log; data findings
  with worked gold-set examples; 5-officer rollout plan with success metrics, risks and the data
  residency approach.
- `ARCHITECTURE.md` and ADRs 0001-0008.
- Python `uv` workspace (`claims-core`, `claims-infra`, `api`, `worker`, `core-mock`, `evals`),
  strict typing, linting, import-boundary tests and CI.
- Eval hook contract vocabulary (`claims_core.contract`) pinned by tests.
- `make data`: fetches or copies the claims pack and verifies it against a SHA-256 manifest.

### Changed
- Postgres listens on host port 15432 (was 5433, which local installs often hold); update
  `DATABASE_URL` in an existing `.env`.
- LLM settings: `LLM_MODEL_EXTRACTION`, `LLM_MODEL_REASONING` and `LLM_PROVIDER_REGION` are replaced
  by per-task routes (`LLM_ROUTE_*`) and per-provider regions (`LLM_REGION_*`); `OPENAI_API_KEY`
  and `GEMINI_API_KEY` join `ANTHROPIC_API_KEY`.
- Default routes now use Gemini (3.5 Flash-Lite, Helium, 4 Neon), each task with a fallback
  model; a Gemini key also needs `GEMINI_PAID_TIER=true`.
