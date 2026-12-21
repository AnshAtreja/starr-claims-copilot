# ADR-0004: Data residency by construction

- Status: accepted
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
4. Pilot exception: the take-home processes synthetic documents with the Claude API, configured
   explicitly (`LLM_ALLOWED_REGIONS=global`) and documented.
5. Production: Claude on Bedrock in ap-south-1 if the chosen model is served in-region (verify
   before go-live), otherwise a self-hosted vision model on in-region GPUs for reading, sending
   only de-identified text onward for clause reasoning.

## Consequences
- Residency is enforced in code and visible in logs, not just stated in a document.
- Switching providers is configuration plus an adapter, with evals deciding whether quality holds.
- The pilot's accuracy numbers come from a stronger model than a self-hosted fallback may match;
  the eval suite exists to measure that gap before switching.

## Alternatives considered
- **Ignore residency for the pilot:** fails the brief and builds the wrong habits.
- **OCR and templates only:** compliant but brittle on photos and handwriting, with a far lower
  automation rate. Kept as a degraded mode.
