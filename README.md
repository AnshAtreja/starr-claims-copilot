# Starr Health Claims Copilot

A claims copilot for a health insurer. It reads messy claim documents (scans, phone photos,
handwriting), extracts the facts with links back to the source page, adjudicates against the
policy wording with a deterministic rules engine and cited clauses, flags fraud, and gives claims
officers a workbench to approve or override. Decisions go to the insurer's legacy SOAP core
through an idempotent, retrying adapter, and everything is audited and measured by reproducible
evals. Designed to run in India: an AWS Mumbai VM, or on-prem with the same Docker Compose stack.

> Status: in active development (21-27 Dec 2026). The table below shows what is live.
>
> **Live link: https://starr-claims.13-206-153-33.sslip.io** ([test logins](#test-logins))

## Feature status

| Area | Requirement | Status |
|---|---|---|
| M1 | Discovery, architecture, rollout plan, data residency | Drafted: [`docs/discovery/`](docs/discovery/), [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| M2 | Ingestion: multi-file upload, page classification, structured extraction, async with retries and progress | Phase 1, built 22 Dec: multi-file claims from the workbench or the eval hook, page rendering with deskew, OCR with word boxes, rule-first page classifier, vision model + OCR readings with deterministic checks and re-reads, fields resolved across documents; Postgres job queue with retries, dead letter, resume from the last stage and progress. Field F1 on the 20 gold claims: 1.000 with the vision model (Gemini Flash-Lite by default, ₹0.43 per claim; Helium reads the same at ₹2.70), 0.960 with OCR alone (free) |
| M3 | Adjudication: deterministic rules + LLM clause interpretation with citations, reason on every line | Phase 2, built 22 Dec: versioned plan rulesets with the clause index of each policy wording; thirteen rules, one module each (waiting periods, exclusions, line categories, non-payables, room-rent limit and proportionate deduction, sub-limits, co-pay, sum insured, rounding, and since the change request the claim type and the co-pay outside the network), each step with its rule id, clause and amounts before and after; the wording table places bill lines, and a model task places unfamiliar wording and answers clause questions, used only when its quote checks out against the clause. On the 20 gold claims: 20/20 decisions and 20/20 payables exact with the model readings. With the policy start dates that only the core has, the gold claims stay at 20/20, and 11 of the other 40 are inside a waiting period and pay nothing ([data findings](docs/discovery/data-findings.md), section 9). No claim of the pack needs a model for unfamiliar bill wording or for the accident and exclusion questions, so those are tried on 24 made-up cases: all 24 answers are right ([report](evals/reports/2026-12-22-wording.md)) |
| M4 | Fraud and quality signals | Phase 3, built 22 Dec: four detectors, one module each (`duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`), each with the values that disagree and the pages they are printed on. A signal sends the claim to an officer under clause 7.4 and never changes the amount. It is raised only when a misread cannot explain it: the vision model and OCR both read every page ([ADR-0009](docs/adr/0009-fraud-signals-a-misread-cannot-explain.md)). A bill register finds the same bill in another claim. Against our own labels (the client gave none), on all 60 claims: 7 of 7 flags with the model readings (Gemini Helium or Flash-Lite), 5 of 7 with OCR alone, no false alarm in any |
| M5 | Officer workbench: queue, source-linked fields, approve/override, turnaround metrics | Phase 5, built 22 Dec: a queue with the longest wait first; a claim view where every value leads to its place on the page it was read from, and back; what was taken off the bill and by which clause, then every line with its steps and the clause's own words; the fraud flags, each to be ticked off before deciding; accept the draft with one press, or pay another amount, reject or query with a reason; upload with progress; turnaround, override and cost metrics. The rules for a decision are in the tested core, not in the page: paying more than ₹1,00,000 against the draft takes a supervisor, and nobody overwrites a colleague's decision unseen ([ADR-0011](docs/adr/0011-the-server-keeps-the-session-and-checks-every-decision.md)). In a light and a dark look ([ADR-0012](docs/adr/0012-our-own-copy-of-a-component-library.md)); works by keyboard and on a phone |
| M6 | SOAP core adapter: sessions, retries, idempotency, reconciliation | Phase 4, built 22 Dec against our mock of the published contract and checked against the insurer's sandbox the same day ([contract](docs/integration/core-soap-contract.md), last section). The claim pipeline asks the core who is insured (plan, sum insured, date of birth, first policy start for the waiting periods) and goes on with the ID card when it is down. An officer's decision and its delivery job are saved in one transaction; one process sends decisions in order, renews sessions before they expire and retries for a day; the decision's id is the `RequestId`, so a repeated call is not a second submission. `make reconcile` compares our decisions with the core's ([ADR-0010](docs/adr/0010-deliver-decisions-to-the-core-once.md)) |
| M7 | Change request: new claim type and co-pay rule | Phase 6, built 24 Dec ([CR-001](docs/change-requests/CR-001.md)): day-care claims and a 15% co-pay outside the network, for claims admitted from 1 Jan 2027. Three new ruleset versions beside today's, two new rule modules, `claim_type` in the test hook; the workbench shows the claim type and asks an officer once about a hospital nobody has spoken for. [Before and after](#change-request-before-and-after) |
| G1 | Reproducible evals: field F1, payable error, decision accuracy, rupee cost, latency per step | `make eval` reports field F1, ₹ per claim and latency per step (Phase 1), decision accuracy, exact payables, payable error, clauses and reasons (Phase 2), and precision and recall of the fraud flags (Phase 3); `--core` runs them with the core's records (Phase 4). `make eval-wording` tries the model tasks that the pack never needs on made-up wording, and `make eval-chat` asks the officer chat 37 questions with known answers, in two sets: 25 that it was improved with and 12 that it had never met. `make eval-hindi` reads the 13 made-up pages in Hindi, with the stage for them and without it, and as bad phone photos |
| G2 | Audit trail of every automated and human decision | Append-only, hash-chained `audit_events` (Phase 1). The workbench shows each claim's history in words and says when an entry was changed after it was written; a supervisor can check the whole chain (Phase 5) |
| Live link | Works without us until 31 Jan, test hook on | Phase 7, up since 23 Dec on one small server in AWS Mumbai: every push to `main` goes there once all tests have passed, a version that does not start is undone, and the server repairs itself ([how, costs, and what we broke on purpose](docs/deployment/aws.md)). Gemini reads the pages and the insurer's sandbox answers. All 60 claims of the pack went through it on 23 Dec: 20 of 20 gold decisions and amounts, 7 of 7 fraud flags, no false alarm, at 17 s and ₹0.45 a claim |
| Bonus | Docker Compose on-prem install | Built 23 Dec: the live link and an insurer's own server run the same Compose file and script ([guide](docs/deployment/on-prem.md)) |
| Bonus | Officer chat grounded on one claim's documents | Phase 8, built 24 and 25 Dec, not on the live link yet: an officer asks, and a model answers from the claim's pages, the policy and the working alone. Each statement stands beside the words it rests on. Code looks up every quote and every number first and leaves out what it cannot prove, so the chat cannot invent an amount or add one up ([ADR-0016](docs/adr/0016-the-chat-shows-only-what-code-can-prove.md)). Of 12 questions that it had never met, with the answers written down first, Gemini Helium gets 12 right ([report](evals/reports/2026-12-25-chat-unseen-gemini-helium.md)) and its stand-in Flash-Lite 9, with 2 incomplete and 1 wrong ([report](evals/reports/2026-12-25-chat-unseen-gemini-3.5-flash-lite.md)). Of the 25 that it was improved with, they get 25 and 24. A question costs ₹1.25 and ₹0.22 |
| Bonus | Handwritten documents in Hindi | Phase 8, built 25 Dec, not on the live link yet: two models copy the page, and code compares the copies and checks their English with our own list of hospital words, so a model's translation never decides alone what is paid. The officer sees the page's own words beside every value, and can read the whole page in English ([ADR-0017](docs/adr/0017-in-hindi-a-second-model-and-our-word-list-replace-ocr.md)). Seven made-up claims with 13 pages in Hindi and answers worked out by hand ([labels](evals/labels/hindi.yaml)) go through it in every test run, with readers that copy the pages without a mistake. Read by Gemini, all seven end as worked out ([report](evals/reports/2026-12-25-hindi.md)). As bad phone photos, all seven get the right decision, one of them (a question for the officer) with a wrong amount: 8 of 134 values are wrong, and each has the mark "Compare with the page" ([report](evals/reports/2026-12-25-hindi-bad-photos.md)). The pages are drawn, and real handwriting is harder |

## How it works

```
upload / eval hook → render pages → OCR (in-region) → classify → vision extraction (grounded to OCR boxes)
→ pages in Hindi: a second model and our own word list → resolve fields across documents
→ member lookup (SOAP core) → fraud detectors → rules engine (cited clauses) → draft decision
→ officer approves or overrides → outbox → SOAP core
```

The model reads; deterministic code decides every rupee. See [`ARCHITECTURE.md`](ARCHITECTURE.md)
for the design, data model and trade-offs, and [`docs/adr/`](docs/adr/) for the decisions behind
it.

## Quickstart (local)

Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), Docker, Tesseract
(`brew install tesseract`) and [pnpm](https://pnpm.io/installation) 10 (it fetches the right Node by
itself).

```bash
cp .env.example .env          # then fill in secrets (never commit .env)
make install                  # Python workspace, dev tools, web app
make llm-check                # LLM keys, routes and model ids (free); needs GEMINI_API_KEY
make data FROM=~/Downloads/starr_claims_v1   # or plain `make data` to download the pack
make up                       # local stack: Postgres on localhost:15432
make check                    # lint, format check, strict types, tests (database tests need `make up`)
```

### The workbench

```bash
make seed                                 # once: the pack's bills and members (about a minute, free)
make claims CLAIMS="CLM003 CLM016 CLM023" # puts claims in the queue; all 60 when none is named
make core-mock                            # terminal 1: stands in for the insurer's core system
EXTRACT_WITH_MODEL=false make api         # terminal 2: API on :8080
EXTRACT_WITH_MODEL=false make worker      # terminal 3: reads the claims; free, with OCR alone
make core-sync                            # terminal 4: delivers officers' decisions to the core
make web                                  # terminal 5: http://localhost:5173
```

Sign in with a [test login](#test-logins). Three claims to start with: CLM003 (a room above the
limit, ₹83,767 of ₹1,39,300), CLM016 (discharged before admitted) and CLM023 (another patient's name
on the discharge summary). Without `EXTRACT_WITH_MODEL=false` the vision model reads too, for about
₹0.43 a claim, and officers can ask questions about a claim.

Without the mock core, claims still work: the member's details come from the ID card, and the
waiting periods are marked as not verified. `make core-check` calls the core once in every way we
use it, and `make core-mock ARGS="--busy-rate 0.3 --latency 10 20"` makes it a bad day: busy a third
of the time and often slower than our 15 second timeout.

### The eval hook

```bash
EVAL_HOOK_ENABLED=true make api                               # terminal 1
EVAL_HOOK_ENABLED=true EXTRACT_WITH_MODEL=false make worker   # terminal 2
make submit CLAIM=CLM032                                      # terminal 3: sends it and waits for `ready`
```

The answer is a query, because CLM032's bill came with CLM004 first (this needs `make seed`).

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

## Change request: before and after

On 24 Dec the client asked for two new rules, for claims admitted on or after 1 Jan 2027: day-care claims,
and a co-pay outside the network. What was asked, what we asked back and how it went live without touching
the claims in the queue: [CR-001](docs/change-requests/CR-001.md).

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
([working](evals/labels/cr-001.yaml)). `make eval-change` runs them again with OCR alone, for free. Reading
them with Gemini cost ₹2.78 (`make eval-change ARGS="--config default --allow-spend --max-spend-inr 10"`).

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
evals/                  eval runners, our labels and committed reports
infra/                  the two images, the Compose file for a server, and the AWS set-up
docs/                   discovery, rollout plan, build plan, ADRs, integration, deployment
```

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md): system design, data model, trade-offs
- [`docs/discovery/discovery.md`](docs/discovery/discovery.md): stakeholders, process, open questions, blockers
- [`docs/discovery/data-findings.md`](docs/discovery/data-findings.md): what the claims pack taught us, with worked examples
- [`docs/discovery/rollout-plan.md`](docs/discovery/rollout-plan.md): 5-officer pilot, success metrics, risks, data residency
- [`docs/build-plan.md`](docs/build-plan.md): phased build plan and cut list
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
| 21-22 Dec | Surveyed the claims pack (page renders, OCR sample, hash checks), diagnosed the unreachable SOAP host, recomputed gold-set amounts from the documents, drafted the discovery, architecture and ADR documents, scaffolded the workspace, CI and agent rules | Chose the stack (Python + React/Vite), the Claude API for the pilot, a Mumbai VM for hosting, and a private repo until submission |
| 22 Dec | Read the relocated SOAP sandbox's published contract (without credentials) and updated the integration design; researched the AWS free-plan limits and sized the deployment; created a local AWS CLI profile; reworked the build plan into phases | Asked for a phased plan; supplied the new sandbox URL; opened the AWS account on the free plan; does every sign-in personally |
| 22 Dec | Phase 1: surveyed OCR on all 286 pack files, then built page rendering with deskew, OCR row grouping, the page classifier, the OCR and vision-model readers, checks and re-reads, resolution across documents, the eval runner, the Postgres schema, job queue, audit chain, SSRF-safe downloader, worker and eval hook, with unit, database and end-to-end tests | Asked for Phase 1; ran nothing billed without approval (every eval so far is OCR-only and free) |
| 22 Dec | Added a spending cap to the eval runner, piloted the paid eval on 2 claims (₹5.04), then compared OCR only, Gemini Helium and Gemini Flash-Lite on the 20 gold claims (₹53.14) | Approved the paid run with a budget of about $1-2 (at most ₹170); ₹58 spent in all |
| 22 Dec | Phase 2: transcribed the three policy wordings into versioned rulesets with a script and tests that check them against the PDFs, found from the gold set that payables are rounded per line, then built the rules engine, decision logic, citation checks, the categorisation and clause-question model tasks, the member and adjudicate stages, migration 0002 and decision scoring in the evals | Asked for Phase 2; the evals ran on recorded model answers only (free) |
| 22 Dec | Phase 3: labelled fraud in all 60 claims from the page images before writing any detector, then built the four detectors, the bill register, the signals table, the fraud stage and its scoring; found and fixed a Phase 1 gap (a claim with no readable bill came out as partial with ₹0 instead of a query); measured the planned image hash and removed it because it misled; ran both models on claims 21 to 60 and compared them on all 60 | Asked for Phase 3, and for modular code that does not guess the coming change request; approved the paid run (₹124 spent of ₹170 allowed); made Flash-Lite the default reader on its results |
| 22 Dec | Phase 4: built a mock of the published SOAP contract that shares no code with our client, then the client (sessions, retries, circuit breaker), the member lookup, the decisions table with its delivery job, the core sync process, reconciliation and a masked live check; tested them under injected faults and with the real processes, including a restart of the machine in the middle of a delivery. Ran the live check against the insurer's sandbox (every policy of the pack looked up, one made-up ₹0 claim submitted twice) and fixed what it showed: the core's names for the plans, and a rejection that an open question had turned into a query. Asked a real model the pack's three open clause questions (₹2.19) and fixed what that showed: a right answer was refused because it cited "Clause 3.2" instead of "3.2". Then wrote 24 made-up bill lines and treatments for the model tasks that the pack never needs, decided each right answer before asking, and fixed what they showed (24 of 24 right, ₹5.12): a capital letter in a model's answer could switch off the cataract sub-limit, and the answer for a long bill would have been cut off | Asked for Phase 4, for the live check and for the made-up cases, and approved the paid questions; keeps the sandbox password in their own `.env` |
| 22 Dec | Phase 5: designed the workbench around the paper bill and a highlighter, then built the sign-in, the decision rules in the core, the claims API, the React app and its tests; used it in a browser with the pack's claims and fixed what that showed (signing out left the claim on the screen, evidence without the name of its document, technical wording in the rules' notes, a bill that adds up being called doubtful) | Asked for Phase 5 |
| 22 Dec | Compared OpenAI, Gemini and Claude prices and India-residency options from the providers' own documentation; designed per-task model routes; built the provider-neutral LLM gateway core with tests; then compared Gemini models per task, built the Gemini adapter, timeouts and fallbacks, and checked Bedrock's India profiles with read-only AWS calls | Raised the cost question and asked for switchable providers; chose Gemini as the first provider; created and funded the key, kept it out of chat, and approved the live smoke test (3 calls, $0.0032) |
| 23 Dec | Moved the workbench onto a component library whose code is copied into the repo (shadcn/ui), cut to what the app uses; gave it a light and a dark look in black and white with coloured icons, and a test that measures the contrast of every colour; went through every screen in both looks, on a phone's width and by keyboard, and fixed what that showed (on a phone, two icons were squeezed to nothing and the tab of the page on the screen was cut off; a mistyped claim address gave a technical message; the history named one flag twice) | Asked for a component library, for light and dark, and for a simple look in black and white with the colour in the icons |
| 23 Dec | Went through what happens when no model answers: a page that the keyword rules could not sort made the whole claim fail, so it now gets their best guess and the officer reads that next to the amount; ran all 60 claims with every model down; measured the recorded answers and lowered a model's time limit from 120 to 45 seconds | Chose to close the gap and to shorten the wait |
| 23 Dec | Phase 7: put the whole system into containers and one Compose file for the live link and an insurer's own server; described the AWS side in one template with a role for each job and the secrets outside the server; deployed it, then broke it on purpose in eight ways and shortened the three recoveries that took too long; found that the test hook would have repeated old answers after a change of the rules | Said yes to the server and its cost ($19 of the credits); asked who needs admin rights, how the keys are stored and which database fits; copies the keys to AWS personally |
| 23 Dec | Compared the AWS free plan with seven other hosting providers on their own pages (Indian region, cost to 31 Jan, what could take the link down), confirmed our prices with AWS's price list and measured the memory that reading needs | Asked for a cheaper place than AWS |
| 24 Dec | Compared GitHub Actions with AWS's own pipeline and set up the automatic deployment: every push to `main` goes live once all tests have passed, without an AWS key at GitHub | Asked for it, and said yes to setting it up |
| 24 Dec | Phase 6: restated the client's change request with eight questions, then built it: the two rules and three rulesets for 2027, the day-care words found on the discharge summary, the question about a hospital in the workbench, and 13 made-up claims with answers worked out by hand, read by OCR alone and with Gemini. Compared old and new code on all 60 claims of the pack: the same output to the last byte. Found and fixed on the way that two people on one claim could block each other in the database | Passed on the change request; had asked earlier for code that is modular and does not guess at a change; approved the paid run of the 13 claims (₹2.78 spent of ₹10 allowed) |
| 24 Dec | Phase 8, the officer chat: measured first how much of a page OCR's text holds, and let the model see the pictures for that reason; built the check of every quote and number and tried to fool it with 4,430 altered lines from the claims pack; built the question's way through the queue and the chat in the workbench; used it in a browser with a scripted model and fixed what that showed (a new answer below the edge of the screen, a warning in the wrong place, a control hidden behind the papers on a phone); wrote 25 test questions with their answers before any model was asked | Asked for the chat first |
| 25 Dec | Put the 25 questions to Gemini Flash-Lite: 14 right, 9 incomplete, 2 wrong. Traced most of it to our own side (sentences missing from the working, or true only beside others; a label that the model copied into its quotes) and fixed that in three rounds, then asked Gemini Helium as well: 24 and 25 right, none wrong. Replayed the recorded answers in the workbench and shortened what an answer repeated. Then wrote 12 new questions about four other claims, with their answers, asked both models once and changed nothing afterwards: 9 and 12 right | Approved the paid runs (₹70.84 spent of ₹80 allowed) |
| 25 Dec | Phase 8, papers in Hindi: found that a claim in Hindi was not only read badly but flagged for a name that differs, because its letters were compared with those of the ID card. Built the second reading, the list of hospital words, the comparison of names by their sound, and the view of the page in English; wrote and drew seven made-up claims with 13 pages in Hindi and worked out their answers before any model saw them. They showed at once that another patient's papers could pass (Anita under Sunita's card), which is fixed. Tried 267 spellings of common names and 196 ways to translate the usual bill lines: no two people taken for one, and no translation that changes what is paid. Then had Gemini read the pages: all seven claims right. As bad photos, both models misread the same amount, one of them the total to match, and the draft said "approve" for a bill that does not add up. So now one number in dispute puts all numbers of a page in doubt, and a total that is not read alike twice is a question. Planted 10,571 single mistakes: none ends as a wrong value without a mark. Then had the last three claims read as bad photos, once, with the code left as it was and the pass marks written down before: all right, 3 of 46 values wrong and marked. Both models had read the same wrong day there. Planted mistakes showed that the fraud checks would believe such a pair: 3,886 of 7,470 cases were flagged without a reason. Now a number accuses nobody if the two readers differ on any number of its page, and none of the cases is flagged | Asked for the handwritten Hindi documents, and approved the paid run on the 13 pages (₹29.62 spent of ₹60 allowed). The first run on bad photos (₹23.37) was not part of that yes: the assistant started it without asking, and reported it. Approved the second one, on the last three claims (₹7.95 spent of ₹15 allowed) |
