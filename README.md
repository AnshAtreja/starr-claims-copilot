# Starr Health Claims Copilot

A claims copilot for a health insurer. It reads messy claim documents (scans, phone photos, handwriting),
works out the payable amount with the policy clause behind every cut, points out signs of fraud, and gives a
claims officer a draft to accept or override. Decisions go on to the insurer's old SOAP core, and every step
is on record. It runs on one server in Mumbai, and the same Compose file installs it on an insurer's own.

**Live: https://starr-claims.13-206-153-33.sslip.io** ([test logins](#test-logins))

[Results](#results) · [Feature status](#feature-status) · [Run it yourself](#run-it-yourself) ·
[Eval hook](#eval-hook-automated-tests) · [Change request](#change-request-before-and-after) ·
[Architecture](ARCHITECTURE.md) · [AI usage log](#ai-usage-log)

![The workbench with a claim. The line for the room rent is marked on the bill, and beside it stands why ₹20,000 of ₹32,000 is paid. Below, the lines and two co-pays lead from ₹66,000 billed to ₹36,000 payable.](docs/images/workbench.jpg)

*A made-up claim in the workbench. A click on a line shows where it stands on the bill, and why it is paid or cut.*

## Results

| What was tried | Result |
|---|---|
| The client's 20 labelled claims: decisions, and amounts to the rupee | 20 of 20, 20 of 20 |
| The five fields of the brief on those claims, F1 | 1.000 |
| Fraud flags on all 60 claims of the pack, against our own labels | 7 of 7, no false alarm |
| Cost and time of a claim on the live link | ₹0.45, and 17 seconds (the slowest took 25.5) |
| The same with OCR alone, no model and no cost | 15 of 20 decisions, 17 of 20 amounts, F1 0.960, 5 of 7 flags. The missed decisions all ask an officer |
| The client's change request, on 13 made-up claims | 13 of 13 decisions and amounts, against 8 and 5 before it |
| The officer chat, on 22 questions that it was not improved with | 21 right when first asked, none wrong; 22 since a repair of our check |
| Papers in Hindi, on 7 made-up claims with 13 drawn pages | 7 of 7 decisions and amounts; as bad phone photos 7 and 6 |
| 6 more in Hindi, each in a handwriting of its own | 5 of 6 decisions, 6 of 6 amounts. Missed: a discharge date before the admission, which both models read as one that fits |

The copilot was built with these 60 claims at hand, so new ones may well show something that these did not.
[`evals/`](evals/) has the reports, where the right answers come from, and how to repeat everything. The
reports on made-up claims can be repeated by anyone, without a key: `make eval-check`.

## Feature status

| Area | Requirement | Status |
|---|---|---|
| M1 | Discovery, architecture, rollout plan, data residency | **Done.** [Discovery](docs/discovery/discovery.md), [what the claims pack taught us](docs/discovery/data-findings.md), [rollout plan](docs/discovery/rollout-plan.md), [architecture](ARCHITECTURE.md) |
| M2 | Ingestion and extraction | **Live.** Several files per claim, from the workbench or the eval hook. Pages are straightened, sorted by type and read twice, by a vision model and by OCR. Code compares the two, has a doubtful bill read again, and settles each field across the documents. A Postgres queue retries, goes on after a crash where it stopped, and shows progress |
| M3 | Adjudication | **Live.** Thirteen rules, one module each, over versioned rulesets for each plan. Every line shows the rule, the clause and the amount before and after. A model may place unfamiliar wording or answer a clause question, and counts only with a quote that code finds in that clause |
| M4 | Fraud and quality signals | **Live.** `duplicate_bill`, `impossible_dates`, `total_mismatch` and `name_age_mismatch`, each with its evidence. A signal is raised only when a misread cannot explain it, sends the claim to an officer and never changes the amount ([ADR-0009](docs/adr/0009-fraud-signals-a-misread-cannot-explain.md)) |
| M5 | Officer workbench | **Live.** A queue that hands out the next claim, a claim view where every value leads to its place on the page, accept or override with a reason, turnaround and override metrics. A claim sent by mistake can be deleted and restored, and nothing is erased ([ADR-0020](docs/adr/0020-a-deleted-claim-leaves-the-lists-not-the-record.md)). The rules for a decision are in the tested core ([ADR-0011](docs/adr/0011-the-server-keeps-the-session-and-checks-every-decision.md)). When something fails, the page says what happened and what the officer can do ([ADR-0019](docs/adr/0019-tell-each-person-what-went-wrong-and-what-they-can-do.md)). Light and dark, by keyboard and on a phone |
| M6 | SOAP core adapter | **Live**, against the insurer's sandbox. Sessions are renewed before they end, calls are repeated safely, a decision reaches the core once even after a crash, and a comparison runs every night ([ADR-0010](docs/adr/0010-deliver-decisions-to-the-core-once.md), [the contract](docs/integration/core-soap-contract.md)) |
| M7 | Change request | **Live** since 25 Dec. Day-care claims and a 15% co-pay outside the network, for claims admitted from 1 Jan 2027 ([before and after](#change-request-before-and-after), [CR-001](docs/change-requests/CR-001.md)) |
| G1 | Reproducible evals | **Done.** Field F1, decisions, amounts and their error, flags, rupees and time per step ([evals](evals/README.md)). CI makes the reports on made-up claims again at every push and stops when one comes out different |
| G2 | Audit trail | **Live.** Every decision and change by the copilot or a person, append-only and hash-chained. The workbench shows a claim's history in words, and a supervisor can check the whole chain |
| Live link | Works without us until 31 Jan, eval hook on | **Up** since 23 Dec, on one small server in AWS Mumbai. A push to `main` goes live once all checks have passed; a version that does not start is undone, and the server repairs itself ([how, what it costs, and what we broke on purpose](docs/deployment/aws.md)) |
| Bonus | On-prem install with Docker Compose | **Done.** The same file and script as the live link ([guide](docs/deployment/on-prem.md)) |
| Bonus | Officer chat about one claim | **Live** since 25 Dec. A model answers from the claim's pages, the policy and the working. Code looks up every quote and number first and leaves out what it cannot prove ([ADR-0016](docs/adr/0016-the-chat-shows-only-what-code-can-prove.md)). About ₹1.25 a question |
| Bonus | Handwritten papers in Hindi | **Live** since 25 Dec. Two models copy the page, and code compares the copies and checks their English with our own list of hospital words, so a translation never decides alone what is paid ([ADR-0017](docs/adr/0017-in-hindi-a-second-model-and-our-word-list-replace-ocr.md)). Tried on drawn pages in eight hands; a real hand is harder |

## How it works

```
upload / eval hook → render pages → OCR (on our server) → sort by type → a vision model reads, OCR checks
→ pages in Hindi: a second model and our own word list → one value per field across the documents
→ who is insured (SOAP core) → fraud detectors → rules engine (cited clauses) → draft decision
→ an officer approves or overrides → outbox → SOAP core
```

The model reads; tested code decides every rupee. [`ARCHITECTURE.md`](ARCHITECTURE.md) has the design, the data
model and the trade-offs, and [`docs/adr/`](docs/adr/) the decisions behind it.

## Run it yourself

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Docker, Tesseract (`brew install tesseract`) and
[pnpm](https://pnpm.io/installation) 10, which fetches the right Node by itself. No key is needed: OCR alone reads
the claims then, for free. [`.env.example`](.env.example) lists every setting and says what it does.

```bash
cp .env.example .env     # works as it is (never commit .env)
make install             # Python workspace, dev tools, web app
make data                # the claims pack, 46 MB; FROM=~/Downloads/starr_claims_v1 copies one you have
make up                  # Postgres in Docker, on localhost:15432
make seed                # once: the pack's bills and members (about a minute)
make claims CLAIMS="CLM005 CLM016 CLM023"   # puts claims in the queue; all 60 when none is named
```

Then, each in its own terminal:

```bash
make core-mock                          # stands in for the insurer's core system
EXTRACT_WITH_MODEL=false make api       # the API on :8080
EXTRACT_WITH_MODEL=false make worker    # reads the claims
make core-sync                          # delivers officers' decisions to the core
make web                                # the workbench: http://localhost:5173
```

Sign in with a [test login](#test-logins). Three claims to start with: CLM005 (a room above the limit, ₹33,733 of
₹53,200), CLM016 (discharged before admitted) and CLM023 (another patient's name on the discharge summary).

**With the models:** put a Gemini key into `.env`, set `GEMINI_PAID_TIER=true`, check both with `make llm-check`
(free), and leave out `EXTRACT_WITH_MODEL=false`. A claim then costs about ₹0.45, and officers can ask about it.

**Without the core:** claims still work. The member's details come from the ID card, and the waiting periods
are marked as not verified. `make core-check` calls the core once in every way we use it, and
`make core-mock ARGS="--busy-rate 0.3 --latency 10 20"` gives it a bad day: busy a third of the time and
often slower than our time limit of 15 seconds.

**The checks:** `make check` runs lint, types, all tests, the reports on made-up claims and the web app's
checks. The database tests need `make up`.

## Eval hook (automated tests)

Enabled with `EVAL_HOOK_ENABLED=true`. The contract is kept exactly as specified:

- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": ["<url>", ...], "network": true}`
  → `{"status_url"}`
- `GET <status_url>` → `{"status": "queued|processing|ready|failed", "result": {"decision":
  "approve|partial|reject|query", "payable_amount", "fields": {"patient_name", "admission_date",
  "discharge_date", "diagnosis", "total_billed"}, "fraud_flags": [...],
  "claim_type": "inpatient|daycare"}}`

`claim_type` came with the client's change request, and `network` now counts: from 1 Jan 2027 a claim
from a hospital outside the network carries a 15% co-pay.

Each item of `files` may be a URL (http or https; downloaded only from public addresses), a `data:` URI
or bare base64 string, or an object with `url` or base64 `content` and an optional `name`. The same
request sent again within five minutes returns the same status URL; later it is a new claim. `result` is
`null` until the claim is `ready`. The decision and payable come from the rules engine; a claim whose
plan neither the core system nor the ID card gives is `query` with nothing payable, for an officer.

To try it on your own machine, with the pack loaded as above (`make seed`):

```bash
EVAL_HOOK_ENABLED=true make api                               # terminal 1
EVAL_HOOK_ENABLED=true EXTRACT_WITH_MODEL=false make worker   # terminal 2
make submit CLAIM=CLM032                                      # terminal 3: sends it and waits for `ready`
```

The answer is a query, because CLM032's bill came with CLM004 first.

## Change request: before and after

On 24 Dec the client asked for two new rules, for claims admitted on or after 1 Jan 2027: day-care claims,
and a co-pay outside the network. Both are live since 25 Dec. What was asked, what we asked back and how it
went live without touching the claims in the queue: [CR-001](docs/change-requests/CR-001.md).

| Eval | Before | After |
|---|---|---|
| 13 made-up claims for the change, read by OCR alone ([report](evals/reports/2026-12-24-cr-001.md)) or with Gemini ([report](evals/reports/2026-12-24-cr-001-default.md)): decisions | 8 of 13 | 13 of 13 |
| The same: exact amounts | 5 of 13 | 13 of 13 |
| The same: claim types | not said | 13 of 13 |
| The client's 20 gold claims, all of 2026 ([report](evals/reports/2026-12-24-claims.md)): decisions, exact amounts | 20, 20 | 20, 20 |
| All 60 claims of the pack: decision, amount, reasons and every step | | the same as before |

Four of the thirteen, in rupees paid:

| Claim | Before | After |
|---|---|---|
| Day care: a tonsillectomy with one night in a room above the limit, ₹44,300 billed | 30,333 | 44,000 |
| Outside the network: the client's example, ₹50,000 after deductions on the Senior plan | 40,000 | 35,000 |
| Both: a day-care cataract operation outside the network, on the Senior plan | 24,000 | 21,000 |
| That cataract claim admitted on 31 Dec 2026, the last day of today's rules | 24,000 | 24,000 |

Each answer was worked out by hand before the rules saw the claim
([working](evals/labels/cr-001.yaml)). `make eval-change` tries them again with OCR alone, and
`make eval-change ARGS="--config default"` with what Gemini read. Both are free: Gemini was asked once, for ₹2.78.

## Test logins

| Username | Password | Role |
|---|---|---|
| `asha` | `starr-officer-1` | Officer |
| `kiran` | `starr-officer-2` | Officer |
| `nisha` | `starr-supervisor` | Supervisor: may also pay more than ₹1,00,000 against a draft, and check the whole audit trail |

They are created at start-up while `SEED_DEMO_USERS=true`, which is only for made-up claims. For real
people, turn it off and use `make user ARGS='add meera "Meera Rao" --role officer'`; it asks for the
password. On a server the same is `./starr people add meera "Meera Rao" --role officer`.

## Repository layout

```
apps/web/               officer workbench (React + Vite + TypeScript)
packages/claims-core/   pure domain: rules engine, fraud detectors, field resolution
packages/claims-infra/  adapters: Postgres, queue, storage, OCR, LLM gateway, SOAP client
services/api/           FastAPI: workbench API and eval hook
services/worker/        claim pipeline, core sync (delivers decisions) and reconciliation
services/core-mock/     mock of the legacy SOAP core (sessions, latency, faults)
rulesets/               the plans' rules by year, the policy's clauses, the lists of words
evals/                  eval runners, our labels, recorded answers and reports
tests/                  end-to-end tests, and tests of who may import what
infra/                  the two images, the Compose file for a server, and the AWS set-up
scripts/                fetch and load the claims pack, check the core
docs/                   discovery, rollout plan, build plan, ADRs, integration, deployment
```

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md): system design, data model, trade-offs
- [`docs/discovery/discovery.md`](docs/discovery/discovery.md): stakeholders, process, open questions, blockers
- [`docs/discovery/data-findings.md`](docs/discovery/data-findings.md): what the claims pack taught us, with worked examples
- [`docs/discovery/rollout-plan.md`](docs/discovery/rollout-plan.md): 5-officer pilot, success metrics, risks, data residency
- [`docs/build-plan.md`](docs/build-plan.md): phased build plan and cut list
- [`docs/change-requests/CR-001.md`](docs/change-requests/CR-001.md): the client's change request, our questions and how it went live
- [`evals/README.md`](evals/README.md): what is measured, the newest reports, how to repeat them
- [`docs/integration/core-soap-contract.md`](docs/integration/core-soap-contract.md): the core system's SOAP contract and how we use it
- [`docs/deployment/on-prem.md`](docs/deployment/on-prem.md): installing the copilot on an insurer's own server
- [`docs/deployment/aws.md`](docs/deployment/aws.md): the live link on AWS: how to deploy, costs and credits
- [`docs/adr/`](docs/adr/): architecture decision records
- [`AGENTS.md`](AGENTS.md): engineering rules for contributors and coding agents

## AI usage log

I use an AI coding assistant (Claude Code) as a pair programmer. It explores data, drafts code and
documents under my direction; I review the changes and keep the decisions in `docs/adr/`.

| Date | What the assistant did | Owner decisions and checks |
|---|---|---|
| 21-22 Dec | Phase 0. Surveyed the claims pack and recomputed the gold amounts from the documents, found that the SOAP address did not answer, and drafted the discovery, the architecture, the first ADRs, CI and the rules for coding agents | Chose Python with React and Vite, a server in Mumbai, and a private repo until submission; asked for a plan in phases instead of days |
| 22 Dec | Read the contract that the new SOAP sandbox publishes, without credentials. Compared OpenAI, Gemini and Claude on price and on processing in India, and built the gateway with a route per task. Checked the limits of the AWS free plan | Supplied the new address; opened the AWS account and does every sign-in; asked for models that can be switched, chose Gemini, created the key and keeps it out of the chat |
| 22 Dec | Phase 1, reading. Tried OCR on all pages of the pack first, then built both readers, the checks between them, the job queue, the audit chain, the eval hook and the eval runner | Approved the first paid comparison of three ways to read (₹58) |
| 22 Dec | Phase 2, adjudication. Turned the policy wordings into versioned rulesets that tests hold against the PDFs, found from the gold set that every line is rounded, not the total, and built the rules and the check of a model's citations | Asked for it; no paid run |
| 22 Dec | Phase 3, fraud. Labelled all 60 claims from the page images before writing a detector; dropped the planned image hash, because it misled when measured | Asked for modular code that does not guess the coming change request; approved a paid run on all claims (₹124 of ₹170 spent), and made the cheaper model the default reader on its result |
| 22 Dec | Phase 4, the SOAP core. Built a mock that shares no code with our client, then the client, the delivery and the comparison, and tried them under faults. A live check against the insurer's sandbox showed two mistakes and 24 made-up cases for the models two more; all four are fixed | Asked for the live check and for the made-up cases; approved the paid questions (₹7); keeps the sandbox password in their own `.env` |
| 22-23 Dec | Phase 5, the workbench. Built it, used it in a browser with the pack's claims and fixed what that showed. Then moved it onto a component library, in a light and a dark look, with a test of every colour's contrast | Asked for the library, for light and dark, and for black and white with the colour in the icons |
| 23 Dec | Ran all 60 claims with every model down: one page that could not be sorted made a whole claim fail. Closed that gap and cut a model's time limit from 120 to 45 seconds | Chose to close the gap and to shorten the wait |
| 23-24 Dec | Phase 7, the live link. Compared AWS with seven other hosts, put the system into one Compose file, described the server in one template, broke it on purpose in eight ways and shortened three recoveries. Then set up GitHub to deploy every push that passes, without an AWS key at GitHub | Asked for a cheaper place than AWS and for the automatic deployment; said yes to the server and its cost ($19 of the credits); copies the keys to AWS personally |
| 24 Dec | Phase 6, the change request. Restated it with eight questions, then built two rules, three rulesets for 2027 and 13 made-up claims with answers worked out first. The pack's 60 claims come out the same, to the last byte | Passed the request on; approved the paid run (₹2.78) |
| 24-25 Dec | Phase 8, the officer chat. Built the check of every quote and number and tried to fool it with 4,430 altered lines. At first 14 of 25 questions were right; most faults were on our side and are fixed. Then wrote 12 new questions, asked them once and changed nothing afterwards | Asked for the chat first; approved the paid runs (₹71 of ₹80 spent) |
| 25 Dec | Phase 8, papers in Hindi. Drew seven made-up claims with answers worked out first. They showed that another patient's papers could pass, and later that two models can misread a number alike; so one number in dispute now puts every number of a page in doubt. Planted thousands of single mistakes to see that none passes as sure | Asked for the handwritten Hindi documents; approved two paid runs (₹38 spent). A third one between them (₹23) was started without asking; the assistant reported it |
| 25 Dec | Put all three on the live link and sent two made-up claims through it: both came back as worked out beforehand | Approved the release and the two claims (₹4) |
| 25 Dec | Phase 9, the submission. Tried the repo as a stranger would: a fresh copy, no key. No test had sent a claim as links, which is the brief's own format, four of the five evals did not run without a key, and this README was out of date. All three are fixed | Asked for it |
| 25 Dec | Phase 5 again, the workbench on every screen. Looked at each page in eleven sizes, from a small phone to a wide screen, in both looks. Rebuilt the sign-in page and the queue for it, and put the choice of light or dark on one button | Found the sign-in page odd and missed a way to show the password; asked to look through the other pages too, and for light and dark, which was there but behind a small icon |
| 26 Dec | Load test. Filled test databases with a month and a year of made-up claims, let up to 400 simulated officers work, killed workers and filled up a disk. The design held, seven details did not: the queue page, for example, took 6 seconds after a month at full volume. All seven are fixed and were measured again ([ADR-0018](docs/adr/0018-make-one-server-carry-the-full-volume-first.md)) | Asked whether the design holds for many users, and had all seven fixed |
| 26 Dec | Phase 5 once more. Made every part fail on purpose, from the AI service to the core system, and read what an officer would see. Mostly it was the program's own error, or nothing. Now each message says what happened and what to do. Also moved the chat to the foot of the claim, let the server hand out the next claim, and rebuilt the metrics page | Asked for a way back from a claim, how the next claim is chosen, what an officer sees when a call to the AI fails, and for better metrics; found that the chat was too far down the page |
| 26 Dec | The chat as a conversation. An answer now comes sentence by sentence, and each is checked before it is shown, so the rule that nothing unproven reaches an officer still holds ([ADR-0021](docs/adr/0021-show-an-answer-sentence-by-sentence-once-each-is-proven.md)). The search in the queue follows what is typed | Asked for a chat with two sides, for answers that are written out as they come, for a word on what the copilot is doing meanwhile, and for a search without a button |
| 26 Dec | Tried the chat with real questions. Of a question with two parts it had passed over one. An answer now names each part that it leaves open, in the officer's own words, and says why ([ADR-0022](docs/adr/0022-an-answer-names-the-parts-it-leaves-open.md)). Ten new questions were written before the change, to measure it; one of them found a fault in our own check | Asked for the trial, and chose the repair with new tests over a sentence that hides the gap |
