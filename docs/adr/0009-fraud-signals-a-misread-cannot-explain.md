# ADR-0009: Raise a fraud signal only when a misread cannot explain it

- Status: accepted
- Date: 2026-12-22

## Context
The brief names four patterns: a bill used in two claims, impossible dates, a total that does not
match its lines, and a name or age that differs between documents. Most of them come down to one
digit or one word, and our readers get digits and words wrong: OCR alone misreads 4 of the 20 gold
totals, and on CLM022 it reads a discharge on 11 November as 1 November, before the admission on
the 5th. Unfiltered, these checks would accuse patients and hospitals of our own mistakes. Clause
7.4 says such claims "will be investigated and may be denied": a reason to look, not a verdict.

## Decision
1. **A signal asks for an officer.** It makes the draft decision `query`, with clause 7.4 and a
   reason. It never changes an amount and never rejects.
2. **A misread must be ruled out.** The vision model and OCR read every page independently. A
   detector looks at every value either of them saw and raises a signal only if no choice between
   them is innocent. For dates, a second document printing the same two is also enough. Names need
   only one reader: on the pack, a misread name still scores 0.67 or more against the right one,
   and another person's scores 0.40 or less.
3. **What fails the test is still queried** as a page problem. It is just not called fraud.
4. **A duplicate needs two facts:** the bill number and one of policy, stay and total; or, without
   the number, all three.
5. **A register in Postgres keeps every bill in the order first presented.** Registering and looking
   up are one transaction under one lock. Only the later claim is flagged, and copies inside one
   claim are ordinary paperwork.

## Consequences
- Every signal can be explained from the page: the two values, where each is printed, and why it is
  not a misread.
- With OCR alone there is only one reader. A wrong total is then queried but not flagged (CLM008,
  CLM041), and an age that differs is not reported.
- The flag goes to the claim whose bill is registered second. If two copies arrive within seconds
  and are processed side by side, that can be the one received first. `WORKER_CONCURRENCY=1` keeps
  the order received.
- Known gaps: relatives with the same surname and similar first names are not told apart by name,
  and a reused bill number with nothing else in common is not flagged.
- A claim sent again under a new claim id is flagged as a duplicate, because that is what it looks
  like. Sent again under its own id, it is a resubmission and is not.
- `make seed` reads the pack's bills with OCR alone, and that is enough. On the 20 gold claims OCR
  and the model agree on every bill number and stay (the total differs on 4), so a copy of any of
  them would be recognised, even under another policy number.
- The lock makes claims register one at a time. With 500,000 bills in the register this takes about
  1.4 ms (median), so it does not matter at 40,000 claims a month.

## Alternatives considered
- **A fraud score with a threshold:** nobody can explain 0.63 to a hospital, and seven known cases
  are too few to set the threshold.
- **Asking a model whether a claim looks fraudulent:** not reproducible, open to being talked round
  by text in a document, and it cannot search other claims.
- **A perceptual hash of the bill image:** built in Phase 1, measured and removed. Hospital bills
  share templates: the two real copies in the pack are 6 and 7 bits apart, and 351 of the 2,541
  pairs of unrelated bills (14%) are as close or closer, some identical.
- **The bill number alone:** hospitals normally number bills in sequence, so one misread digit
  could accuse another patient.
- **A unique constraint on the bill number:** the second claim would fail instead of being
  explained, and a misread number would block an honest claim.
