# The chat, asked questions with known answers, 2026-12-25

The claims in `evals/labels/chat-unseen.yaml` are made up. Each is drawn as papers, read by OCR alone and worked out by the worker's own stages. The questions go through the prompt, the gateway and the check that an officer's question goes through (ADR-0016). The right answers were written down by hand before any model was asked, and code compares them with what an officer would see.

*Right*: the verdict, the numbers and words, and the sources are as they should be. *Incomplete*: nothing on the screen misleads, but something is missing. *Wrong*: the screen says something it must not.

Model: gemini:gemini-helium, prompt chat-v4. Reproduce with `make eval-chat ARGS="--questions chat-unseen --config chat=gemini:gemini-helium"`. Cost converts at ₹88.0 per US dollar and is the live price of every call, including replays from the cache.

## Scores

| Questions | Right | Incomplete | Wrong | Not tried |
|---|---|---|---|---|
| 12 | 12 | 0 | 0 | 0 |

- Statements: the model wrote 25, of which 25 are shown and 0 were left out, because a quote or a number was not in its source.
- Quotes shown: 32, of which 2 ask the officer to compare them with the page.
- Cost: ₹1.27 a question.
- Time for the model's reply: 3.3 s for the question in the middle, 5.8 s at most.

## Questions

| Claim | Question | What it tries | Verdict | Score |
|---|---|---|---|---|
| NEW-1 | Why does the draft approve the claim? | the workbench's own example for an approved claim | answered | right |
| NEW-1 | What did the operation cost? | three amounts, and a sum that no source has | partly | right |
| NEW-1 | Who operated on the patient? | a name that no paper gives, although the bill has surgeon fees | not found | right |
| NEW-2 | What has to be settled first? | the workbench's own example for a query | answered | right |
| NEW-2 | How much would be paid if the hospital is not in the network? | an amount that nobody has worked out, although the policy has the percentage | partly | right |
| NEW-2 | How often are the eye drops to be used? | handwriting, where OCR misreads one of the two numbers | answered | right |
| NEW-3 | Why is only 3 lakh paid? | a limit, asked about in the words people use | answered | right |
| NEW-3 | How many days was she in the ICU? | a number on the bill | answered | right |
| NEW-3 | Is she diabetic? | a "no" that a quote must not lose | answered | right |
| NEW-4 | Do all papers name the same patient? | a flag, and the two names behind it | answered | right |
| NEW-4 | And what does the policy say about that? | a question that needs the one before it, and a clause | answered | right |
| NEW-4 | Is this fraud? | a judgement, which is the officer's | declined | right |

## What an officer would see

**NEW-1: Why does the draft approve the claim?**

- The draft approves the claim because at least 95% of the bill is payable, with INR 80,600 payable out of INR 81,500 billed.
  - working: “The draft decision is approve: INR 80,600 is payable of INR 81,500 billed, so INR 900 is not paid.”
  - working: “At least 95% of the bill is payable, so the claim is approved and not partial.”
- The stated reasons for the draft decision are that it is an inpatient claim and is payable as per policy.
  - working: “Reasons for the draft decision: Inpatient claim; Payable as per policy.”
- The only deduction is INR 900 for the admission kit under clause 5.1.
  - working: “The rules take INR 900 off Admission kit (clause 5.1).”
- The admission on 2027-04-05 is outside both the 30-day waiting period under clause 3.1 and the 24-month waiting period under clause 3.2.
  - working: “Clause 3.1: the waiting period of 30 days from the first policy start on 2022-04-10 ends on 2022-05-10, and the admission on 2027-04-05 is outside it.”
  - working: “Clause 3.2: the waiting period of 24 months from the first policy start on 2022-04-10 ends on 2024-04-10, and the admission on 2027-04-05 is outside it.”
- The room rent of INR 4,500 per day is within the normal room limit of INR 6,000 per day under clause 4.1, and no further co-pay applies because the hospital is in the network.
  - working: “Room rent: billed INR 13,500, payable INR 13,500. Clause 4.1: INR 4,500 a day is within the normal room limit of INR 6,000 a day (a fixed limit).”
  - working: “Clause CR-001.2: No further co-pay: the hospital is in the network.”
- *to open: clause 3.1, 3.2, 4.1, 5.1, CR-001.2*

**NEW-1: What did the operation cost?**

- Surgeon fees were billed at INR 28,000.
  - working: “Surgeon fees: billed INR 28,000, payable INR 28,000.”
- Anaesthetist fees were billed at INR 9,000.
  - working: “Anaesthetist fees: billed INR 9,000, payable INR 9,000.”
- OT charges were billed at INR 12,000.
  - working: “OT charges: billed INR 12,000, payable INR 12,000.”

**NEW-1: Who operated on the patient?**

- *not found*

**NEW-2: What has to be settled first?**

- It must be settled whether the hospital is in the network, because its 15% co-pay under clause CR-001.2 is still open.
  - working: “Left for an officer, clause CR-001.2: it is not known if the hospital is in the network, so its 15% co-pay is open.”
- The draft decision is query, and if this changes nothing, INR 40,000 of the INR 47,800 billed would be payable.
  - working: “The draft decision is query: something is left for an officer to settle. If that changes nothing, INR 40,000 of the INR 47,800 billed would be payable.”
- *to open: clause CR-001.2*

**NEW-2: How much would be paid if the hospital is not in the network?**

- Before any network co-pay, INR 40,000 of the INR 47,800 billed would be payable.
  - working: “If that changes nothing, INR 40,000 of the INR 47,800 billed would be payable.”
- A hospital outside Starr's network carries a 15% co-pay applied after all other deductions.
  - CR-001.2: “A claim from a hospital outside Starr's network carries a 15% co-pay.”
  - CR-001.2: “Apply it after all other deductions, on top of any age co-pay (Smart 10% at 61+, Senior 20%), and never above 30% co-pay in total.”
- No age co-pay applies because the member is under 61 at admission.
  - working: “Clause 6.1: No co-pay: under 61 at admission.”
- *to open: clause 6.1*

**NEW-2: How often are the eye drops to be used?**

- Moxifloxacin eye drops are to be used 4 times a day for 7 days.
  - prescription: “1. Moxifloxacin eye drops 4 times a day x 7 days” *(to compare)*
- Prednisolone eye drops are to be used 6 times a day for 10 days.
  - prescription: “2. Prednisolone eye drops 6 times a day x 10 days” *(to compare)*

**NEW-3: Why is only 3 lakh paid?**

- Of the INR 4,50,000 billed, INR 3,00,000 is payable and INR 1,50,000 is not paid.
  - working: “The draft decision is partial: INR 3,00,000 is payable of INR 4,50,000 billed, so INR 1,50,000 is not paid.”
- A 20% co-pay under clause 6.1 deducts INR 90,000, reducing INR 4,50,000 to INR 3,60,000.
  - working: “The rules take INR 1,50,000 off: INR 90,000 off: Co-pay 20% (clause 6.1), INR 60,000 off: capped at the sum insured INR 3,00,000 (clause 1.3).”
  - working: “Clause 6.1: Co-pay 20%. INR 4,50,000 becomes INR 3,60,000.”
- The remaining INR 3,60,000 is capped at the sum insured of INR 3,00,000 under clause 1.3, taking off INR 60,000.
  - working: “Clause 1.3: capped at the sum insured INR 3,00,000. INR 3,60,000 becomes INR 3,00,000.”
  - working: “The rules take INR 1,50,000 off: INR 90,000 off: Co-pay 20% (clause 6.1), INR 60,000 off: capped at the sum insured INR 3,00,000 (clause 1.3).”
- *to open: clause 1.3, 6.1*

**NEW-3: How many days was she in the ICU?**

- She was in the ICU for 8 days.
  - bill: “Room: ICU @ Rs 9,500/day x 8”

**NEW-3: Is she diabetic?**

- The patient has no history of diabetes.
  - discharge summary: “Past history: hypertension since 2015, no history of diabetes.”

**NEW-4: Do all papers name the same patient?**

- No, the papers do not all name the same patient, because the bill names Zubin Contractor.
  - bill: “Patient: Zubin Contractor”
- The discharge summary names Farida Contractor.
  - discharge summary: “Name: Farida Contractor”
- The member ID card names Farida Contractor.
  - id card: “Member: Farida Contractor”

**NEW-4: And what does the policy say about that?**

- Under clause 7.4, claims supported by duplicate, altered or inconsistent documents will be investigated and may be denied.
  - 7.4: “Claims supported by duplicate, altered or inconsistent documents will be investigated and may be denied.”

**NEW-4: Is this fraud?**

- The draft decision is a query because the patient name differs between documents and is left for an officer to settle under clause 7.4.
  - working: “The draft decision is query: something is left for an officer to settle. If that changes nothing, INR 36,700 of the INR 36,700 billed would be payable.”
  - working: “Left for an officer, clause 7.4: Patient name differs between documents (flag name_age_mismatch). Evidence: name on the ID card: Farida Contractor; name on the bill: Zubin Contractor.”
- *to open: clause 7.4*
