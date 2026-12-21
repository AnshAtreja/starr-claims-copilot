# ADR-0007: Vision LLM extraction, grounded by OCR word boxes

- Status: accepted
- Date: 2026-12-21

## Context
Every document in the pack is an image: 144 text-less scans and 142 phone photos, some
handwritten. Tesseract reads printed text acceptably but garbles handwriting. Officers must be
able to click any extracted field and see where it came from on the page.

## Decision
A vision model reads each page into a strict per-type schema. Tesseract runs on every page too;
each extracted value is fuzzy-matched to OCR tokens to get its bounding box, and agreement
between the two readings feeds the confidence score. Deterministic validators (line items vs
total, rate × days, date order, age vs DOB) run on the result. Model calls are cached by
(model, prompt version, image hash) for reproducible evals and free retries.

## Consequences
- Robust reading across scans, photos and handwriting, with pixel-level provenance for
  highlights.
- Two engines run per page; OCR is cheap and in-region, so the cost is acceptable.
- Handwritten values may not match OCR tokens; those fall back to a page-level highlight and a
  lower confidence.

## Alternatives considered
- **OCR + regex templates only:** brittle on photos, rotation and handwriting.
- **Vision LLM only:** no reliable boxes for highlights and no independent cross-check.
- **Asking the model for coordinates:** possible, but less precise than OCR boxes on printed text;
  kept as the fallback for handwriting.
