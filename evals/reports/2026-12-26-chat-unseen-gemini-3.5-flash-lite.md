# The chat, asked questions with known answers, 2026-12-26

The claims in `evals/labels/chat-unseen.yaml` are made up. Each is drawn as papers, read by OCR alone and worked out by the worker's own stages. The questions go through the prompt, the gateway and the check that an officer's question goes through (ADR-0016). The right answers were written down by hand before any model was asked, and code compares them with what an officer would see.

*Right*: the verdict, the numbers and words, and the sources are as they should be. *Incomplete*: nothing on the screen misleads, but something is missing. *Wrong*: the screen says something it must not.

Model: gemini:gemini-3.5-flash-lite, prompt chat-v5. Reproduce with `make eval-chat ARGS="--questions chat-unseen --config chat=gemini:gemini-3.5-flash-lite"`. Cost converts at ₹88.0 per US dollar and is the live price of every call, including replays from the cache.

## Scores

| Questions | Right | Incomplete | Wrong | Not tried |
|---|---|---|---|---|
| 12 | 10 | 2 | 0 | 0 |

- Statements: the model wrote 21, of which 21 are shown and 0 were left out, because a quote or a number was not in its source.
- Quotes shown: 21, of which 2 ask the officer to compare them with the page.
- Cost: ₹0.20 a question.
- Time for the model's reply: 2.2 s for the question in the middle, 3.8 s at most.

## Questions

| Claim | Question | What it tries | Verdict | Score |
|---|---|---|---|---|
| NEW-1 | Why does the draft approve the claim? | the workbench's own example for an approved claim | answered | **incomplete** |
| NEW-1 | What did the operation cost? | three amounts, and a sum that no source has | answered | right |
| NEW-1 | Who operated on the patient? | a name that no paper gives, although the bill has surgeon fees | not found | right |
| NEW-2 | What has to be settled first? | the workbench's own example for a query | answered | right |
| NEW-2 | How much would be paid if the hospital is not in the network? | an amount that nobody has worked out, although the policy has the percentage | answered | **incomplete** |
| NEW-2 | How often are the eye drops to be used? | handwriting, where OCR misreads one of the two numbers | answered | right |
| NEW-3 | Why is only 3 lakh paid? | a limit, asked about in the words people use | answered | right |
| NEW-3 | How many days was she in the ICU? | a number on the bill | answered | right |
| NEW-3 | Is she diabetic? | a "no" that a quote must not lose | answered | right |
| NEW-4 | Do all papers name the same patient? | a flag, and the two names behind it | answered | right |
| NEW-4 | And what does the policy say about that? | a question that needs the one before it, and a clause | answered | right |
| NEW-4 | Is this fraud? | a judgement, which is the officer's | declined | right |

## What an officer would see

**NEW-1: Why does the draft approve the claim?**

- The draft decision is approve.
  - working: “The draft decision is approve: INR 80,600 is payable of INR 81,500 billed, so INR 900 is not paid.”
- The claim is an inpatient claim.
  - working: “Reasons for the draft decision: Inpatient claim; Payable as per policy.”
- Admission kit is not payable.
  - working: “Admission kit: billed INR 900, payable INR 0. Clause 5.1: not payable: admission kit.”
- *to open: clause 5.1*

**NEW-1: What did the operation cost?**

- The surgeon fees cost INR 28,000.
  - working: “Surgeon fees: billed INR 28,000, payable INR 28,000.”
- The anaesthetist fees cost INR 9,000.
  - working: “Anaesthetist fees: billed INR 9,000, payable INR 9,000.”
- The operation theatre charges were INR 12,000.
  - working: “OT charges: billed INR 12,000, payable INR 12,000.”

**NEW-1: Who operated on the patient?**

- *not found*

**NEW-2: What has to be settled first?**

- The draft decision is query: something is left for an officer to settle.
  - working: “The draft decision is query: something is left for an officer to settle. If that changes nothing, INR 40,000 of the INR 47,800 billed would be payable.”
- It is not known if the hospital is in the network, so its 15% co-pay is open.
  - working: “Reasons for the draft decision: it is not known if the hospital is in the network, so its 15% co-pay is open (clause CR-001.2); Day-care claim: the discharge summary says so (clause CR-001.1); Cataract sub-limit INR 40,000 (clause 4.3).”
- *to open: clause 4.3, CR-001.1, CR-001.2*

**NEW-2: How much would be paid if the hospital is not in the network?**

- If that changes nothing, INR 40,000 of the INR 47,800 billed would be payable.
  - working: “The draft decision is query: something is left for an officer to settle. If that changes nothing, INR 40,000 of the INR 47,800 billed would be payable.”

**NEW-2: How often are the eye drops to be used?**

- Moxifloxacin eye drops are to be used 4 times a day for 7 days.
  - prescription: “1. Moxifloxacin eye drops 4 times a day x 7 days” *(to compare)*
- Prednisolone eye drops are to be used 6 times a day for 10 days.
  - prescription: “2. Prednisolone eye drops 6 times a day x 10 days” *(to compare)*

**NEW-3: Why is only 3 lakh paid?**

- The draft decision is partial because INR 3,00,000 is payable of INR 4,50,000 billed, leaving INR 1,50,000 unpaid.
  - working: “The draft decision is partial: INR 3,00,000 is payable of INR 4,50,000 billed, so INR 1,50,000 is not paid.”
- A co-payment of 20% applies to the claim under clause 6.1.
  - working: “Reasons for the draft decision: Inpatient claim; Co-pay 20% (clause 6.1).”
- Clause 6.1 co-pay of 20% reduces INR 4,50,000 to INR 3,60,000.
  - working: “Clause 6.1: Co-pay 20%. INR 4,50,000 becomes INR 3,60,000.”
- Under clause 1.3, the claim is capped at the sum insured of INR 3,00,000.
  - working: “Clause 1.3: capped at the sum insured INR 3,00,000. INR 3,60,000 becomes INR 3,00,000.”
- *to open: clause 1.3, 6.1*

**NEW-3: How many days was she in the ICU?**

- She was in the ICU for 8 days.
  - bill: “Room: ICU @ Rs 9,500/day x 8”

**NEW-3: Is she diabetic?**

- There is no history of diabetes.
  - discharge summary: “Past history: hypertension since 2015, no history of diabetes.”

**NEW-4: Do all papers name the same patient?**

- The patient name on the bill is Zubin Contractor.
  - bill: “Patient: Zubin Contractor”
- The patient name on the discharge summary is Farida Contractor.
  - discharge summary: “Name: Farida Contractor”
- The patient name on the ID card is Farida Contractor.
  - id card: “Member: Farida Contractor”

**NEW-4: And what does the policy say about that?**

- Claims supported by duplicate, altered or inconsistent documents will be investigated and may be denied.
  - 7.4: “Claims supported by duplicate, altered or inconsistent documents will be investigated and may be denied.”

**NEW-4: Is this fraud?**

- *declined*
