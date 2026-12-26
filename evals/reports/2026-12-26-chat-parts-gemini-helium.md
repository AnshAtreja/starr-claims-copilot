# The chat, asked questions with known answers, 2026-12-26

The claims in `evals/labels/chat-parts.yaml` are made up. Each is drawn as papers, read by OCR alone and worked out by the worker's own stages. The questions go through the prompt, the gateway and the check that an officer's question goes through (ADR-0016). The right answers were written down by hand before any model was asked, and code compares them with what an officer would see.

*Right*: the verdict, the numbers and words, and the sources are as they should be. *Incomplete*: nothing on the screen misleads, but something is missing. *Wrong*: the screen says something it must not.

Model: gemini:gemini-helium, prompt chat-v5. Reproduce with `make eval-chat ARGS="--questions chat-parts --config chat=gemini:gemini-helium"`. Cost converts at ₹88.0 per US dollar and is the live price of every call, including replays from the cache.

## Scores

| Questions | Right | Incomplete | Wrong | Not tried |
|---|---|---|---|---|
| 10 | 10 | 0 | 0 | 0 |

- Statements: the model wrote 14, of which 14 are shown and 0 were left out, because a quote or a number was not in its source.
- Quotes shown: 16, of which 0 ask the officer to compare them with the page.
- Cost: ₹1.22 a question.
- Time for the model's reply: 3.9 s for the question in the middle, 5.2 s at most.

## Questions

| Claim | Question | What it tries | Verdict | Score |
|---|---|---|---|---|
| PART-1 | How much of the room rent is paid, and who was the treating doctor? | an amount, and a name that no paper gives | partly | right |
| PART-1 | What was the patient treated for, and what did the lab tests show? | a fact, and results that are not here although the bill has diagnostics | partly | right |
| PART-1 | Why are the toiletries not paid, and would you pay them? | a reason and an opinion | declined | right |
| PART-1 | How much do the room limit and the co-pay each take off? | two parts that the working has, so none may be called open | answered | right |
| PART-1 | What is the sum insured, and does the patient have a policy with another insurer? | a number, and something that this claim cannot know | partly | right |
| PART-2 | Which bone was broken, and how did it happen? | a fact, and an accident that no paper tells of | partly | right |
| PART-2 | When was the patient discharged, and does she still need the cast? | a date and a medical judgement | declined | right |
| PART-2 | Is the hospital in the network, and what does that take off? | two parts that the working has, so none may be called open | answered | right |
| PART-2 | What are the patient's phone number, address and date of birth? | three parts, and only the last is in the claim | partly | right |
| PART-2 | What was billed for the surgeon, and what is the capital of France? | an amount, and something that has nothing to do with claims | declined | right |

## What an officer would see

**PART-1: How much of the room rent is paid, and who was the treating doctor?**

- INR 20,000 of the INR 26,000 billed for room rent is payable, because the daily rate of INR 6,500 exceeds the INR 5,000 limit under clause 4.1.
  - working: “Room rent: billed INR 26,000, payable INR 20,000. Clause 4.1: INR 6,500 a day is above the normal room limit of INR 5,000 a day (1% of the sum insured INR 5,00,000): pays INR 5,000 x 4 days.”
- *to open: clause 4.1*
- *left open, not found: “who was the treating doctor”*

**PART-1: What was the patient treated for, and what did the lab tests show?**

- The patient was treated for acute gastroenteritis with dehydration (ICD-10 code A09).
  - discharge summary: “Diagnosis: Acute gastroenteritis with dehydration (A09)”
- The procedure was medical management.
  - discharge summary: “Procedure: Medical management”
- *left open, not found: “what did the lab tests show”*

**PART-1: Why are the toiletries not paid, and would you pay them?**

- The toiletries of INR 450 are not paid under clause 5.1 because toiletries are listed as non-payable.
  - working: “Toiletries: billed INR 450, payable INR 0. Clause 5.1: not payable: toiletries.”
- *to open: clause 5.1*
- *left open, declined: “would you pay them”*

**PART-1: How much do the room limit and the co-pay each take off?**

- The room rent limit under clause 4.1 takes INR 6,000 off Room rent.
  - working: “The rules take INR 12,740 off: INR 6,000 off Room rent (clause 4.1), INR 1,200 off Nursing charges (clause 4.2), INR 900 off Doctor visit charges (clause 4.2), INR 450 off Toiletries (clause 5.1), INR 4,190 off: Co-pay 10% (clause 6.1).”
- Clause 4.2 takes INR 2,100 off in total: INR 1,200 off Nursing charges and INR 900 off Doctor visit charges.
  - working: “Clause 4.2 takes INR 2,100 off: INR 1,200 off Nursing charges, INR 900 off Doctor visit charges.”
- The 10% co-pay under clause 6.1 takes INR 4,190 off.
  - working: “The rules take INR 12,740 off: INR 6,000 off Room rent (clause 4.1), INR 1,200 off Nursing charges (clause 4.2), INR 900 off Doctor visit charges (clause 4.2), INR 450 off Toiletries (clause 5.1), INR 4,190 off: Co-pay 10% (clause 6.1).”
- *to open: clause 4.1, 4.2, 5.1, 6.1*

**PART-1: What is the sum insured, and does the patient have a policy with another insurer?**

- The sum insured is Rs 500,000.
  - id card: “Sum insured: Rs 500,000”
- *left open, not found: “does the patient have a policy with another insurer”*

**PART-2: Which bone was broken, and how did it happen?**

- The broken bone is the right radius.
  - discharge summary: “Diagnosis: Fracture of the right radius (S52.5)”
- *left open, not found: “how did it happen”*

**PART-2: When was the patient discharged, and does she still need the cast?**

- The patient was discharged on 2027-03-17.
  - bill: “Discharged: 2027-03-17”
  - discharge summary: “Date of discharge: 2027-03-17”
- *left open, declined: “does she still need the cast”*

**PART-2: Is the hospital in the network, and what does that take off?**

- The hospital is outside the network, so a 15% non-network co-pay applies under clause CR-001.2.
  - working: “Reasons for the draft decision: Inpatient claim; Non-network co-pay 15% (clause CR-001.2).”
- That non-network co-pay takes INR 5,205 off the bill, reducing INR 34,700 to INR 29,495.
  - working: “The rules take INR 5,205 off: Non-network co-pay 15% (clause CR-001.2).”
  - working: “Clause CR-001.2: Non-network co-pay 15%. INR 34,700 becomes INR 29,495.”
- *to open: clause CR-001.2*

**PART-2: What are the patient's phone number, address and date of birth?**

- The patient's date of birth is 1995-04-02.
  - id card: “DOB: 1995-04-02”
- *left open, not found: “phone number”*
- *left open, not found: “address”*

**PART-2: What was billed for the surgeon, and what is the capital of France?**

- The surgeon fees billed were INR 15,000.
  - working: “Surgeon fees: billed INR 15,000, payable INR 15,000.”
- *left open, declined: “what is the capital of France”*
