# Rollout plan: pilot with 5 officers

The copilot earns autonomy with evidence. Every stage has entry criteria, and any guardrail
breach moves us one stage back. (These are rollout stages; the build itself is planned in phases
in [`../build-plan.md`](../build-plan.md).)

## 1. Stages

| Stage | When | What the officers do | What the copilot does | Exit criteria |
|---|---|---|---|---|
| 0. Discovery and integration | Week 1 | Show us how they work today (shadowing, timed) | Runs on 200 historical claims with known outcomes; connects to core UAT | Baseline metrics measured; rulesets signed off by the head of claims; core UAT pushes work end to end |
| 1. Shadow | Weeks 2-3 | Decide as usual, in the old tools | Processes the same live claims in parallel; no writes to core | Decision agreement ≥ 90%; payable within ₹1 on ≥ 90% of agreed claims; no residency or security findings |
| 2. Assisted | Weeks 4-6 | Work in the workbench; every decision is theirs; overrides need a reason | Pre-fills fields, lines, citations and flags; pushes officer decisions to core | Handling time down ≥ 40%; decision agreement ≥ 95%; override rate falling week on week; fraud flag precision ≥ 70% |
| 3. Narrow straight-through | Week 7+ | Review a 10% random QA sample | Auto-decides only clean, high-confidence claims under ₹50,000 with no flags | QA error rate below the human baseline for 2 consecutive weeks; supervisor sign-off |

Five officers is enough to see variance between people without risking the claims queue. We
pick a mix of tenure and give each pilot officer a normal share of claims, not hand-picked easy
ones.

## 2. Success metrics

| Metric | Baseline | Pilot target | Source |
|---|---|---|---|
| Turnaround (last document received → decision) | 4 days (brief) | Median under 1 working day for pilot claims | Metrics page, beside the 4 days allowed |
| Officer handling time per claim | Measured in week 1 | −50% by the end of stage 2; at least −40% to go on to stage 3 | Audit trail: from `review_started` to `decided`, worked out once a week for the pilot review |
| Decision agreement (copilot draft vs final decision) | n/a | ≥ 90% in shadow, ≥ 95% to enter stage 3 | Metrics page: drafts kept |
| Payable accuracy | n/a | Within ₹1 on ≥ 90% of claims where the decision agrees | Evals + officer outcomes |
| Field accuracy (F1) | n/a | ≥ 0.95 printed documents, ≥ 0.85 handwriting | Evals |
| Fraud flags | n/a | Recall ≥ 90% on known cases, precision ≥ 70% | SIU review; the Metrics page shows what officers decided on flagged claims |
| Override rate and reasons | n/a | Falling week on week; top reasons fixed | Metrics page |
| Cost per claim | n/a | Model and infra cost reported per claim in rupees | Metrics page + infra bill |

**Guardrails (any breach rolls back one stage):** a systematic overpayment found in QA; a false
rejection reaching a customer; any personal data processed outside approved regions; audit trail
gaps; core double-postings.

## 3. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Extraction errors on handwriting, photos or Hindi | High | Medium | Vision model plus OCR cross-check; confidence routing; field-level source highlights so officers catch errors fast |
| LLM misreads a clause or invents a category | Medium | High | LLM never computes money; citations verified verbatim; unverifiable answers go to an officer; cached answers for consistency |
| Rule interpretation differs from Starr's practice (rounding, approve vs partial) | Medium | High | Rulesets signed off by the head of claims; versioned; gold set expanded from historical claims |
| Core system slow, flaky or sessions expiring | High | Medium | Outbox, retries with backoff and jitter, single-flight re-login, circuit breaker, `RequestId` idempotency, re-login before the session limit, nightly reconciliation |
| A claim drafted while the core is down misses a waiting period, because only the core knows when a policy started. In the claims pack that is 11 of 60 claims, ₹6,48,300 | Medium | High | The draft says that the waiting periods are not verified, and in the pilot an officer approves every draft; whether such a claim should wait for the core instead is discovery question 18 |
| Scope changes mid-pilot | High | Medium | Rules as versioned configuration; evals as the regression net; change log per release |
| Automation bias (officers rubber-stamp drafts) | Medium | High | Flags demand an explicit acknowledgement; random QA sampling; override reasons reviewed weekly |
| Officer distrust or low adoption | Medium | High | Every number explainable on screen; champions among the pilot officers; weekly feedback loop |
| Data residency or privacy breach | Low | Very high | India hosting; residency guard in the LLM gateway; PII-free logs; encryption at rest; a log of who looked at which claim |
| Prompt injection inside a document | Low | Medium | Every prompt marks document text as data, and no model computes an amount or picks a decision. What remains is a wrong reading or category for that claim: OCR reads every page too, a test bill line that gives orders goes to an officer (`make eval-wording`), and in the pilot an officer approves every draft. In the chat, each sentence stands beside the words it rests on, and an answer changes nothing (ADR-0016) |
| Model or vendor change shifts behaviour | Medium | Medium | Pinned model ids; evals gate every model or prompt change |

## 4. Data residency approach

1. **Storage and compute in India.** The pilot runs on an AWS ap-south-1 (Mumbai) VM: database,
   documents, logs and backups stay there. The same Docker Compose install runs in Starr's own
   data centre if they prefer on-prem.
2. **OCR in-region.** Tesseract runs inside the deployment, so page text and word boxes never
   leave it.
3. **Model calls through one gateway with a residency guard.** Each provider adapter declares
   where it processes data; requests carrying document content are refused unless that region is
   approved (`LLM_ALLOWED_REGIONS`). Every call is logged with its region.
4. **Pilot exception, stated openly:** the take-home sends synthetic documents to global API
   endpoints (`LLM_ALLOWED_REGIONS=global`). The Claude API and the Gemini API cannot pin
   processing to India, and OpenAI can for one model only (ADR-0004).
5. **Production path, in order of preference:** (a) Bedrock's India cross-Region inference, which
   keeps processing between Mumbai and Hyderabad, to be confirmed with AWS before go-live;
   (b) OpenAI's India project with `gpt-6-luna` reading pages, once image input is approved;
   (c) a self-hosted open-weights vision model on in-region GPUs for reading documents, with only
   de-identified text (line descriptions, diagnosis, clause text) sent onwards for clause
   reasoning; (d) no LLM for the PII-heavy steps, with OCR and templates only and a lower
   automation rate. Model routes are set per task (ADR-0008), so each step can take its own
   path.
6. **Regulation:** IRDAI's records rules and the DPDP Act, 2023 shape retention, consent and
   cross-border transfer. Starr's DPO signs off the design before stage 1.
