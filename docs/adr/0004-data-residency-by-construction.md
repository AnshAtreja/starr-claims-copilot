# ADR-0004: Data residency by construction

- Status: accepted (updated 2026-12-22: provider options checked)
- Date: 2026-12-21

## Context
Claim documents are health and identity data, and the brief requires that data stay in India. The
Claude API's geography controls offer `global` or `us` processing, not India. Amazon Bedrock is
regional, so in-region processing in ap-south-1 depends on which models AWS serves there.

## Decision
1. Host everything in India: the AWS ap-south-1 (Mumbai) VM for the pilot, or Starr's own data
   centre with the same Docker Compose stack.
2. Run OCR inside the deployment.
3. Route every model call through one gateway whose provider adapters declare their processing
   region. Requests carrying document content are refused unless the region is in
   `LLM_ALLOWED_REGIONS`. Every call is logged with its region.
4. Pilot exception: the take-home sends synthetic documents to global API endpoints, configured
   explicitly (`LLM_ALLOWED_REGIONS=global`) and documented.
5. Production: an in-India processing path from the update below, agreed with Starr's compliance
   team and enforced with `LLM_ALLOWED_REGIONS=in`; otherwise a self-hosted vision model on
   in-region GPUs for reading, sending only de-identified text onward for clause reasoning.

## Consequences
- Residency is enforced in code and visible in logs, not just stated in a document.
- Switching providers is configuration plus an adapter, with evals deciding whether quality holds.
- The pilot's accuracy numbers come from a stronger model than a self-hosted fallback may match;
  the eval suite exists to measure that gap before switching.

## Alternatives considered
- **Ignore residency for the pilot:** fails the brief and builds the wrong habits.
- **OCR and templates only:** compliant but brittle on photos and handwriting, with a far lower
  automation rate. Kept as a degraded mode.

## Update (2026-12-22): which providers can process data in India
Checked against each provider's documentation on 22 Dec 2026 (links in ADR-0008):

| Provider | Processing in India | Conditions |
|---|---|---|
| OpenAI API | Only `gpt-6-luna` (Responses and Chat Completions), through an India project at `in.api.openai.com` | Eligibility through OpenAI sales; image input there needs further approval; 10% price uplift |
| Gemini on Vertex AI, Mumbai | Listed for Gemini 3.5 Flash, 3.5 Flash-Lite and 2.5 Flash | Online processing outside the US and EU needs Single Zone Provisioned Throughput, a capacity commitment |
| Gemini API (AI Studio key) | No: global | Free-tier content may be used to improve Google's products, so free keys never see claim documents |
| Claude API | No: `global` or `us` only | |
| Amazon Bedrock | India geo inference profiles (Mumbai and Hyderabad), listed ACTIVE in this account's ap-south-1 on 22 Dec: `in.anthropic.claude-haiku-5-5`, `in.anthropic.claude-sonnet-5-6`, `in.anthropic.claude-sonnet-5`, `in.anthropic.claude-opus-5`, `in.openai.gpt-5.6-luna`, `in.openai.gpt-5.6-terra`. Newer models (Claude Opus 5.5, GPT-6) have no India profile | IAM credentials, no vendor API key. Third-party models are billed through AWS Marketplace, and the free account plan excludes some Marketplace offers. On 22 Dec `GetFoundationModelAvailability` reported the region and entitlement AVAILABLE but no Marketplace agreement yet (NOT_AVAILABLE, NOT_AUTHORIZED): the first call creates the subscription, which needs a payment method for Marketplace purchases and accepts the model's EULA, so it waits for the owner's approval. The offers are priced per token only (no fixed fee or term; no refunds), and the in-region rate is 10% above the global one: Claude Haiku 5.5 $0.11 / $0.55 and Sonnet 5.6 $2.20 / $11 per million input / output tokens |

Production order of preference: (a) Bedrock's India inference profiles, which keep traffic inside
AWS in India and need no API key on the server, once confirmed; (b) OpenAI's India project with
`gpt-6-luna` reading pages, once image input is approved; (c) Vertex AI in Mumbai with provisioned
throughput; (d) a self-hosted model. Routes are per task (ADR-0008), so page reading, which sees
names and policy numbers, can take an in-India path while other tasks follow Starr's answer to
discovery question 10.

**Bedrock status, 22 Dec:** every model call from this account, in the console and the CLI, fails
with HTTP 400 `ValidationException: Operation not allowed`. Service Quotas shows why: AWS has set
207 of the account's 209 per-minute and per-day Bedrock inference quotas in ap-south-1 to 0. The
default for Claude Haiku 5.5 is 10 million cross-region tokens per minute; for Amazon Nova Micro
it is 400 requests per minute, a quota only AWS can change. Amazon's own models are blocked too,
so this is an account-level restriction, not an Anthropic, Marketplace or IAM problem. AWS says
applied quotas depend on account age, usage and payment history. Service Quotas refuses an
increase request below the 10 million default, so only AWS support can restore the quota, and a
support case is open. Until AWS lifts the restriction, the Gemini API is the only working
provider, and option (a) stays a design waiting on the cloud account.
