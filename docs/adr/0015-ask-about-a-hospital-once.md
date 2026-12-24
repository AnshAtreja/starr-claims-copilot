# ADR-0015: An officer is asked about a hospital once, and the worker works the claim out again

- Status: accepted
- Date: 2026-12-24

## Context
From 1 Jan 2027 a claim from a hospital outside Starr's network carries a 15% co-pay (CR-001). The test
hook says with every claim whether the hospital is in the network. An uploaded claim may not, the
documents do not print it, and we have no list of the network's hospitals. The client's words: "take it
from the hospital and let the officer set it when it is unknown". So a fact that changes the amount can
arrive after the draft was made, and until now nothing could change a draft but reading the claim anew.

## Decision
- **Who is believed:** what came with the claim, then what an officer said about this claim, then what
  is known about its hospital. If nobody has said, the draft is a query that asks, and the amount is
  shown without the co-pay.
- **Asked once:** the answer is kept under the hospital's name, compared by its letters and digits only,
  so "City-Care Hospital" and "CITY CARE HOSPITAL" are one. The next claim from there needs no question.
- **Worked out again by the worker:** an answer takes back the draft and puts the claim's own job first
  in the queue. The steps that read pages are finished and are not repeated, so it takes seconds and
  asks no model to read anything. Other waiting claims are worked out again only if their amount rests
  on the same hospital's status. Decided claims are never touched.
- **Nobody decides on a draft they have not seen:** a decision names the calculation that was on the
  officer's screen, as it already names the decision it replaces (ADR-0011). If the claim has been worked
  out again since, the decision is refused and the page shows the new draft.
- **On record:** every claim that an answer changes gets an audit event with who gave it, and every
  calculation says which network status it used.

## Consequences
- One place prices claims. The API only records what the officer said.
- One officer's answer can change the draft that a colleague is looking at. Their page notices within 20
  seconds, and the server at once if they decide before that. The old calculation is kept beside the new.
- A name that is misread badly is a new hospital, and the officer is asked again. That costs a question,
  never a wrong amount without a trace.
- Two hospitals with the same name are one to us. A number for each hospital in the client's list would
  settle that (CR-001, question 5).

## Alternatives considered
- **Work it out in the API, at once:** quicker by a second or two, but then two programs price claims,
  and the audit trail would have two kinds of calculation.
- **Leave it to the officer's amount:** they would do the 15% and the 30% limit by hand, which is what
  the copilot is for.
- **A list of hospitals in a file:** the right source once the client sends one. It would fill the same
  table; nothing else would change.
