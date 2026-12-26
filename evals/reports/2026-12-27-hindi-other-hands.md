# Papers in Hindi on made-up claims, in other hands, 2026-12-27

No page of the claims pack is in Hindi, so papers in Hindi are tried on made-up claims (`evals/labels/hindi-hands.yaml`), whose answers were worked out by hand first. Each goes through the worker's own stages twice: *before* is without the stage for Hindi, *after* is with it. The pages were drawn to look like handwriting. Here each claim has a hand of its own: a neat clerk, a doctor in a hurry, a felt pen, a hand that trembles, a pencil, a broad nib. A script drew them, so **a real hand is still harder**.

Read a second time by gemini:gemini-helium. Reproduce with `make eval-hindi ARGS="--other-hands"`.

## Scores

| | Decision | Payable exact | Flags and claim type |
|---|---|---|---|
| Before | 2/6 | 3/6 | 0/6 |
| After | 5/6 | 6/6 | 5/6 |

## What was read on the pages in Hindi

*Marked* means that the workbench asks the officer to compare the value with the page. What must not happen is the last column: a wrong value that is shown as sure.

| Page | Words copied exactly | Right | Right, marked | Not found | Wrong, marked | Wrong, unmarked |
|---|---|---|---|---|---|---|
| HI-8 bill | 86/86 | 17 | 1 | 0 | 0 | 0 |
| HI-8 summary | 47/47 | 7 | 0 | 0 | 0 | 0 |
| HI-9 bill | 66/66 | 16 | 0 | 0 | 0 | 0 |
| HI-9 summary | 34/34 | 3 | 4 | 0 | 0 | 0 |
| HI-10 bill | 66/67 | 2 | 13 | 0 | 1 | 0 |
| HI-10 summary | 36/37 | 6 | 0 | 0 | 0 | 1 |
| HI-11 bill | 61/61 | 13 | 0 | 0 | 0 | 0 |
| HI-11 summary | 44/44 | 7 | 0 | 0 | 0 | 0 |
| HI-12 bill | 78/78 | 2 | 17 | 0 | 1 | 0 |
| HI-12 summary | 40/41 | 7 | 0 | 0 | 0 | 0 |
| HI-13 bill | 71/73 | 16 | 0 | 0 | 0 | 0 |
| HI-13 summary | 33/33 | 7 | 0 | 0 | 0 | 0 |
| **All** | 662/667 | 103 | 35 | 0 | 2 | 1 |

Values that are not right:

- HI-10 bill, discharge date: should be *2026-08-11*, was *2026-08-17*, marked
- HI-10 summary, discharge date: should be *2026-08-11*, was *2026-08-17*, unmarked
- HI-12 bill, bill line: should be *operation theatre or ot, 10000*, was *Operation theater, 10000*, marked

The second reading costs ₹1.75 a page (at ₹88.0 per US dollar) and takes 8 s for the page in the middle, 13 s at most. With everything that models do for it, a claim of these costs ₹4.42.

## Claims

| Claim | What it tries | Should be | Before | After |
|---|---|---|---|---|
| HI-8 | Everything in Hindi digits, a room above the limit and a co-payment, in a neat hand | partial, INR 67,176 | query, INR 67,176, name_age_mismatch | as it should be |
| HI-9 | A doctor's fast hand without the line over the letters, a stamp over it, a child in the ICU | approve, INR 36,340 | query, INR 27,682, name_age_mismatch | as it should be |
| HI-10 | A discharge dated before the admission, written with a felt pen | query, INR 10,850, impossible_dates | query, INR 10,850, name_age_mismatch | **approve, INR 10,850** |
| HI-11 | Cataract of both eyes, in a hand that trembles | partial, INR 48,000 | query, INR 79,200, name_age_mismatch | as it should be |
| HI-12 | Pencil on ruled paper, an amount struck out and written again, a long bill | partial, INR 68,260 | query, INR 68,260, name_age_mismatch | as it should be |
| HI-13 | The bill of HI-9 once more, copied out by somebody else and sent in on another policy | query, INR 36,340, duplicate_bill | query, INR 27,682, name_age_mismatch | as it should be |

## How each answer was worked out, and the reasons given

- **HI-8**: 91,640 billed. The room limit is 5,000 of 6,250 a day, so 20,000 of the room rent is paid (4.1), and nurse, surgeon, anaesthetist and theatre at 5/6.25, which is 3,200, 24,000, 6,400 and 9,600 (4.2). Medicines 9,640 and sonography 1,800 are paid in full, the attendant's food is not (5.1). That is 74,640, less 10% (6.1). Reasons given: *Co-pay 10% (clause 6.1)*
- **HI-9**: 36,690 less 350 for soap and a towel, which are toiletries (5.1). The ICU is within 12,000 a day. Reasons given: *Payable as per policy*
- **HI-10**: Nothing is deducted from 10,850, but nobody leaves on 11 August who came on 14 August (7.4). Reasons given: *Payable as per policy*
- **HI-11**: 99,000 is cut to 30,000 for each of two eyes (4.3), which is 60,000, less 20% (6.1). Reasons given: *Cataract sub-limit INR 30,000 per eye x 2 (clause 4.3); Co-pay 20% (clause 6.1)*
- **HI-12**: 81,380 billed. The room limit is 6,000 of 7,500 a day, so 18,000 of the room rent is paid (4.1), and nurse, surgeon, anaesthetist and theatre at 6/7.5, which is 2,400, 16,000, 4,000 and 8,000 (4.2). The implant 14,500, medicines 4,260 and the x-ray 1,100 are paid in full, the attendant's food and the phone are not (5.1). Reasons given: *Payable as per policy*
- **HI-13**: The bill is that of HI-9, with its number, stay and total (7.4). The amount is worked out as there. Reasons given: *Bill already presented with claim HI-9 (clause 7.4); Payable as per policy*
