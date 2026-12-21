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
   example `LLM_ROUTE_EXTRACT_PAGE=gemini:gemini-helium,gemini:gemini-4-neon`. An optional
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
   The gateway gives each model a time limit (`LLM_TIMEOUT_SECONDS`) and moves to the next model
   on a provider error, a timeout, an answer cut short (output limit) or refused (safety), or a
   reply outside the schema. Cut-short and invalid replies are billed, so their cost is recorded.
   When the whole route fails, the error says whether a later retry can help, and the job queue
   backs off or sends the claim to an officer. An unknown exception is a bug and propagates.
   Failure records carry status codes and field names, never document text or values read.
7. **Starting provider: Gemini**, the account the owner set up first. Starting routes, to be
   confirmed by the Phase 1 evals:

   | Task | Primary, then fallback | Why |
   |---|---|---|
   | Classify a page | `gemini-3.5-flash-lite`, then `gemini-helium` | Easy; only when the OCR keyword rules are unsure |
   | Read a page | `gemini-helium`, then `gemini-4-neon` | Every field an officer sees starts here: accuracy first |
   | Re-read a page that failed a check | `gemini-4-neon`, then `gemini-helium` | Few pages, the hardest ones (handwriting, photos) |
   | Categorise unfamiliar bill lines | `gemini-3.5-flash-lite`, then `gemini-helium` | Short text, cached by description |
   | Interpret a clause | `gemini-4-neon`, then `gemini-helium` | Few calls, high stakes; the quote is checked in code |
   | Officer chat | `gemini-helium`, then `gemini-3.5-flash-lite` | Interactive |

   Effort maps to Gemini's thinking level: low for reading, high for clauses. Reading starts on
   the middle tier on purpose: the eval decides whether Flash-Lite reads as well and earns the
   cheaper route, rather than a cheap model starting out as a suspect in every extraction error.

## Consequences
- Changing a vendor or a tier is a settings change. Evals replay recorded replies, so two
  configurations can be compared on field F1, payable error, decision accuracy and ₹ per claim.
- Money, dates, limits, decisions and fraud checks never depend on the model (ADR-0001). A
  provider change can only change what was read, and that is exactly what the evals measure.
- Citations stay provider-neutral: every quoted clause is checked against the local clause index.
- The eval hook and its contract do not change.
- Each new provider costs one adapter and its price rows. When prices change (Gemini 3.8 Flash on
  1 Jan 2027), a new price-table version is added rather than edited, and the table in force on
  the day is used, so earlier reports keep their meaning.
- With only Gemini configured, every route has a second Gemini model but no second provider: a
  Gemini-wide outage or an empty prepaid balance stops LLM work until a second provider is added
  as the shared fallback (Claude through Amazon Bedrock is the candidate, ADR-0004).
- `make llm-check` verifies keys, prices, residency and model ids with free calls;
  `make llm-smoke` sends one tiny synthetic request to each routed model.

## Cost estimate (to be replaced by measured numbers)
Assumptions: a 20-page claim; about 3,000 input and 600 output tokens to read a page; 15% of pages
re-read; three clause questions per claim: about 84,000 input and 17,000 output tokens. Thinking
is billed as output; the second column adds an assumed 300 thinking tokens per page read and 2,000
per clause question.

| Configuration | Per claim | With thinking | 40,000 claims a month, with thinking |
|---|---|---|---|
| Starting Gemini routes | $0.30 (₹26) | $0.47 (₹41) | $18,800 |
| Gemini, Flash-Lite reading too | $0.17 (₹15) | $0.31 (₹27) | $12,300 |
| Gemini Helium everywhere | $0.25 (₹22) | $0.36 (₹32) | $14,600 |
| OpenAI: Luna reads, Sol checks and clauses | $0.09 (₹8) | $0.18 (₹15) | $7,000 |
| Claude Opus 5.5 everywhere | $0.68 (₹59) | $0.97 (₹85) | $38,800 |

Clause questions at high thinking are the largest single cost, and they repeat across claims
(same policy, same question), so the cache absorbs much of it. The levers, in order: cache
clause answers per policy version, read with Flash-Lite if the eval allows, move clauses to
Helium, and, for production volume, compare an OpenAI or Bedrock route. Image token counts differ
by model, so only the evals' measured cost per claim counts.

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
