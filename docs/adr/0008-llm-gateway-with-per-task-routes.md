# ADR-0008: One LLM gateway, any provider, a route per task

- Status: accepted
- Date: 2026-12-22

## Context
The first design named one provider (the Claude API) and two model settings. Three facts argue
against tying the system to one vendor or one model:

- **The price depends on the tier, not the vendor.** List prices on 22 Dec 2026, USD per million
  input / output tokens:

  | Tier | Gemini API (paid tier) | OpenAI | Claude API |
  |---|---|---|---|
  | Small | `gemini-3.5-flash-lite` 0.30 / 2.50 | `gpt-6-luna` 0.10 / 0.50 | `claude-haiku-5-5` 0.10 / 0.50 |
  | Middle | `gemini-helium` 1.50 / 7.50 | `gpt-6.1-terra` 1 / 5 | |
  | Large | `gemini-4-neon` 3 / 15 | `gpt-6.2-sol` 2 / 10 | `claude-sonnet-5-5` 2 / 10 |
  | Largest | `gemini-4-carbon` 4 / 20 | `gpt-6.3-astra` 8 / 40 | `claude-opus-5-5` 4 / 20 |

  A token on the largest models costs 13 to 80 times what it costs on the smallest. Prices move:
  `gemini-3.8-flash` (0.75 / 3.75) doubles on 1 Jan 2027, to the price of `gemini-helium`.
- **Residency differs by provider and by model.** Only some set-ups can process data in India,
  and each covers only some models (ADR-0004).
- **Outages happen.** Hidden test claims arrive one after another; one model's bad hour should
  not stop the pipeline.

## Decision
1. Code asks for a **task**, never a model: `classify_page`, `extract_page`, `reread_page`,
   `categorise_lines`, `interpret_clause`, `chat`.
2. Settings give each task a **route**: `provider:model`, then fallbacks tried in order, for
   example `LLM_ROUTE_EXTRACT_PAGE=gemini:gemini-3.5-flash-lite,gemini:gemini-helium`. An optional
   shared fallback (`LLM_FALLBACK_ROUTE`) is appended to every route as the last resort, normally
   a model at a second provider.
3. Each provider gets one thin **adapter** behind the `LlmProvider` protocol. Provider SDKs are
   imported only in `claims_infra/llm/providers/`, and an architecture test enforces it.
4. Everything else is shared, whatever the provider: output constrained to a schema and validated
   with pydantic (free text is never parsed); the record/replay cache, keyed by provider, model,
   prompt, schema and content; a versioned price table; the residency guard; and a call record
   (model, region, outcome, reason, cost, latency) for every attempt.
5. The gateway checks its configuration when it is built. Every model that any route can reach,
   fallbacks included, must have an adapter, a key, a price and an allowed region, or the worker
   does not start. A Gemini key also needs `GEMINI_PAID_TIER=true`: on the free tier Google may
   use prompts to improve its products, so claim documents only go through a billed project.
6. **Failures are handled in layers.** The adapter retries a transient HTTP error (429, 5xx) once.
   The gateway gives each model a time limit (`LLM_TIMEOUT_SECONDS`, 45 seconds: the slowest of
   561 recorded answers took 12) and moves to the next model on a provider error, a timeout, an
   answer cut short (output limit) or refused (safety), or a reply outside the schema. Cut-short
   and invalid replies are billed, so their cost is recorded.
   When the whole route fails, the error says whether a later retry can help, and the job queue
   backs off or sends the claim to an officer. An unknown exception is a bug and propagates.
   Failure records carry status codes and field names, never document text or values read.
7. **Starting provider: Gemini**, the account the owner set up first. The routes, as the evals of
   22 Dec left them:

   | Task | Primary, then fallback | Why |
   |---|---|---|
   | Classify a page | `gemini-3.5-flash-lite`, then `gemini-helium` | Easy; only when the OCR keyword rules are unsure |
   | Read a page | `gemini-3.5-flash-lite`, then `gemini-helium` | Reads the pack exactly as Helium does, for about a sixth of the price |
   | Re-read a page that failed a check | `gemini-4-neon`, then `gemini-helium` | Few pages, the hardest ones (handwriting, photos) |
   | Categorise unfamiliar bill lines | `gemini-3.5-flash-lite`, then `gemini-helium` | Short text, cached by description |
   | Interpret a clause | `gemini-4-neon`, then `gemini-helium` | Few calls, high stakes; the quote is checked in code |
   | Officer chat | `gemini-helium`, then `gemini-3.5-flash-lite` | All 51 test questions right, against 45; ₹1.23 a question instead of ₹0.20, but few calls (ADR-0016, ADR-0022, 26 Dec) |

   Effort maps to Gemini's thinking level: low for reading, high for clauses.

   Reading started on the middle tier (`gemini-helium`, then `gemini-4-neon`) on purpose, so that a
   cheap model was not a suspect in every extraction error. On 22 Dec both models read all 60
   claims of the pack: the same values on all 286 pages, so the same decisions, payables and
   fraud flags, at ₹0.43 a claim against ₹2.70 (`evals/reports/2026-12-22-claims.md`). Flash-Lite
   has read the pages since then. The pack cannot show how either copes with harder paper, such as
   real handwriting or Hindi: when such claims arrive, run both on them before trusting the
   cheaper one.

## Consequences
- Changing a vendor or a tier is a settings change. Evals replay recorded replies, so two
  configurations can be compared on field F1, payable error, decision accuracy and ₹ per claim. Since
  25 Dec the replies about made-up claims are in the repo (`evals/recorded/`), so anyone can make those
  reports again without a key. Those about the claims pack are not: they repeat what its documents say.
- Money, dates, limits, decisions and fraud checks never depend on the model (ADR-0001). A
  provider change can only change what was read, and that is exactly what the evals measure.
- Citations stay provider-neutral: every quoted clause is checked against the local clause index.
- The eval hook and its contract do not change.
- Each new provider costs one adapter and its price rows. When prices change (Gemini 3.8 Flash on
  1 Jan 2027), a new price-table version is added rather than edited, and the table in force on
  the day is used, so earlier reports keep their meaning.
- With only Gemini configured, every route has a second Gemini model but no second provider: a
  Gemini-wide outage or an empty prepaid balance stops LLM work until a second provider is added
  as the shared fallback (Claude through Amazon Bedrock is the candidate, ADR-0004). Claims still
  finish meanwhile: pages keep their OCR reading, a page the keyword rules are unsure about keeps
  their best guess, open questions go to an officer, and the draft says so next to the amount. With
  every model down, all 60 claims of the pack finish with the results of OCR alone.
- `make llm-check` verifies keys, prices, residency and model ids with free calls;
  `make llm-smoke` sends one tiny synthetic request to each routed model.

## Cost estimate (to be replaced by measured numbers)
Assumptions: a 20-page claim; about 3,000 input and 600 output tokens to read a page; 15% of pages
re-read; three clause questions per claim: about 84,000 input and 17,000 output tokens. Thinking
is billed as output; the second column adds an assumed 300 thinking tokens per page read and 2,000
per clause question.

| Configuration | Per claim | With thinking | 40,000 claims a month, with thinking |
|---|---|---|---|
| Starting Gemini routes (Helium reads) | $0.30 (₹26) | $0.47 (₹41) | $18,800 |
| Current Gemini routes (Flash-Lite reads) | $0.17 (₹15) | $0.31 (₹27) | $12,300 |
| Gemini Helium everywhere | $0.25 (₹22) | $0.36 (₹32) | $14,600 |
| OpenAI: Luna reads, Sol checks and clauses | $0.09 (₹8) | $0.18 (₹15) | $7,000 |
| Claude Opus 5.5 everywhere | $0.68 (₹59) | $0.97 (₹85) | $38,800 |

Clause questions at high thinking are the largest single cost, and they repeat across claims
(same policy, same question), so the cache absorbs much of it. The levers, in order: cache
clause answers per policy version, read with Flash-Lite (done on 22 Dec), move clauses to Helium,
and, for production volume, compare an OpenAI or Bedrock route. Image token counts differ by
model, so only the evals' measured cost per claim counts.

Measured on the pack, about 5 pages a claim: ₹0.43 a claim. 2 of the 286 pages were re-read, not
15%, and no clause question needed a model. With the core's policy dates 8 of the 60 claims ask one,
at ₹0.73 each: ₹0.52 a claim, and less in practice, because equal questions share one answer. Five
questions with made-up treatments cost ₹0.60 to ₹1.57 each: the less obvious the case, the longer the
model reasons. Placing 19 unfamiliar bill lines in one call cost ₹0.20 (`make eval-wording`).

## Alternatives considered
- **Hard-code one vendor:** simplest, but every cost or residency change becomes a rewrite.
- **Start on OpenAI:** the cheapest reading tier, but no OpenAI account was set up; it stays one
  adapter and one settings change away.
- **A hosted router (for example OpenRouter):** puts another company, outside India, in the data
  path.
- **A routing library (LiteLLM, LangChain):** workable, but the residency guard, cache key and cost
  record must sit in our own code path anyway. With a few providers the adapters stay small, and
  every line stays explainable.

## Sources (read 22 Dec 2026)
- Google: [Gemini API models](https://ai.google.dev/gemini-api/docs/models),
  [pricing](https://ai.google.dev/gemini-api/docs/pricing),
  [billing](https://ai.google.dev/gemini-api/docs/billing),
  [API keys](https://ai.google.dev/gemini-api/docs/api-key),
  [Gen AI SDK for Python](https://googleapis.github.io/python-genai/),
  [Vertex AI data residency](https://cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency)
- OpenAI: [pricing](https://developers.openai.com/api/docs/pricing),
  [models](https://developers.openai.com/api/docs/models),
  [data residency](https://developers.openai.com/api/docs/guides/data-residency)
- Anthropic: [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)
