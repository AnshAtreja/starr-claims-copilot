# Papers in Hindi on made-up claims, badly photographed, 2026-12-25

No page of the claims pack is in Hindi, so papers in Hindi are tried on made-up claims (`evals/labels/hindi.yaml`), whose answers were worked out by hand first. Each goes through the worker's own stages twice: *before* is without the stage for Hindi, *after* is with it. The pages were drawn to look like handwriting. Here each of them is a bad phone photo as well: crooked, small, out of focus and in poor light (`bad_photo.py`). A person can still read it, with effort. So this shows what happens when the models misread: whether the officer is asked.

Read a second time by gemini:gemini-helium. Reproduce with `make eval-hindi ARGS="--bad-photos"`.

## Scores

| | Decision | Payable exact | Flags and claim type |
|---|---|---|---|
| Before | 2/7 | 2/7 | 1/7 |
| After | 7/7 | 6/7 | 6/7 |

## What was read on the pages in Hindi

*Marked* means that the workbench asks the officer to compare the value with the page. What must not happen is the last column: a wrong value that is shown as sure.

| Page | Words copied exactly | Right | Right, marked | Not found | Wrong, marked | Wrong, unmarked |
|---|---|---|---|---|---|---|
| HI-1 bill | 57/59 | 2 | 11 | 0 | 0 | 0 |
| HI-1 summary | 44/45 | 5 | 2 | 0 | 0 | 0 |
| HI-2 bill | 59/63 | 2 | 11 | 0 | 3 | 0 |
| HI-2 summary | 33/33 | 3 | 4 | 0 | 0 | 0 |
| HI-3 bill | 65/65 | 1 | 14 | 0 | 0 | 0 |
| HI-3 summary | 33/34 | 6 | 1 | 0 | 0 | 0 |
| HI-4 bill | 63/65 | 2 | 12 | 0 | 2 | 0 |
| HI-4 summary | 35/35 | 6 | 1 | 0 | 0 | 0 |
| HI-5 summary | 49/49 | 7 | 0 | 0 | 0 | 0 |
| HI-6 bill | 63/63 | 14 | 0 | 0 | 0 | 0 |
| HI-6 summary | 37/37 | 6 | 1 | 0 | 0 | 0 |
| HI-7 bill | 48/51 | 2 | 6 | 0 | 3 | 0 |
| HI-7 summary | 39/39 | 4 | 3 | 0 | 0 | 0 |
| **All** | 625/638 | 60 | 66 | 0 | 8 | 0 |

Values that are not right:

- HI-2 bill, age: should be *34*, was *38*, marked
- HI-2 bill, printed total: should be *61100*, was *61300*, marked
- HI-2 bill, bill line: should be *documentation or documents or document, 300*, was *Documentation charges, 500*, marked
- HI-4 bill, printed total: should be *49550*, was *41550*, marked
- HI-4 bill, bill line: should be *operation theatre or ot, 9000*, was *Operation theatre, 4000*, marked
- HI-7 bill, admission date: should be *2027-01-19*, was *2027-01-14*, marked
- HI-7 bill, discharge date: should be *2027-01-19*, was *2027-01-14*, marked
- HI-7 bill, bill date: should be *2027-01-19*, was *2027-01-14*, marked

The second reading costs ₹1.61 a page (at ₹88.0 per US dollar) and takes 7 s for the page in the middle, 9 s at most. With everything that models do for it, a claim of these costs ₹4.49.

## Claims

| Claim | What it tries | Should be | Before | After |
|---|---|---|---|---|
| HI-1 | Cataract of one eye, gloves on the bill, a form filled in by hand | partial, INR 40,000 | query, INR 55,500, name_age_mismatch | as it should be |
| HI-2 | Hindi digits, the month in words, a room above the limit, all by hand | partial, INR 50,100 | query, INR 50,100, name_age_mismatch | as it should be |
| HI-3 | The papers are of another person than the ID card, with nearly the same name | query, INR 18,830, name_age_mismatch | query, INR 18,650, name_age_mismatch | as it should be |
| HI-4 | A bill whose lines do not add up to its total, in a hurried hand | query, INR 46,550, total_mismatch | query, INR 41,550, name_age_mismatch | **query, INR 41,550** |
| HI-5 | An English bill with a discharge summary in Hindi, and a surname that is spelled in two ways | partial, INR 41,600 | query, INR 41,600, name_age_mismatch | as it should be |
| HI-6 | A treatment that the policy excludes, typed and not written by hand | reject, INR 0 | query, INR 71,600, name_age_mismatch | as it should be |
| HI-7 | Day care outside the network under the rules of 2027 (CR-001) | partial, INR 10,200 | query, INR 0, name_age_mismatch | as it should be |

## How each answer was worked out, and the reasons given

- **HI-1**: 55,950 billed less 450 for gloves (5.1) is 55,500, cut to 40,000 for one eye (4.3). Reasons given: *Cataract sub-limit INR 40,000 (clause 4.3)*
- **HI-2**: 61,100 billed. The room limit is 6,000 a day, so 24,000 of the room rent is paid (4.1), and nursing and doctor visits at 6/8, which is 3,600 and 4,500 (4.2). Blood tests 5,650 and medicines 12,350 are paid in full, documentation is not payable (5.1). Reasons given: *Payable as per policy*
- **HI-3**: Nothing is deducted from 18,830, but the papers name Anita and the ID card Sunita (7.4). Reasons given: *The printed total could not be read for certain; Patient name differs between documents (clause 7.4); Payable as per policy*
- **HI-4**: The lines add up to 46,550 and the bill says 49,550 (7.4). No line has a deduction. Reasons given: *The printed total could not be read for certain; Payable as per policy*
- **HI-5**: 52,000 less 20% (6.1). The room is within its limit of 5,000 a day. Reasons given: *Co-pay 20% (clause 6.1)*
- **HI-6**: Cosmetic treatment is excluded (5.2). Reasons given: *Excluded: cosmetic treatment (clause 5.2)*
- **HI-7**: 12,000 less 15% outside the network (CR-001.2). Reasons given: *Day-care claim: the discharge summary says so (clause CR-001.1); Non-network co-pay 15% (clause CR-001.2)*
