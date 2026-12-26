# CR-001 on made-up claims, badly photographed, 2026-12-27

The claims pack has no claim of 2027 and no same-day stay, so CR-001 is tried on made-up claims (`evals/labels/cr-001.yaml`), whose answers were worked out by hand first. Each is drawn as a bill, a discharge summary and an ID card, and goes through the worker's own stages twice. *Before* is without the rulesets that the change added, *after* is with them. All papers are bad phone photos: crooked, small, out of focus and in poor light (`bad_photo.py`). A person can still read them, but OCR reads next to nothing.

Configuration `default`. Reproduce with `make eval-change ARGS="--bad-photos --config default"`.

## Scores

| | Decision | Payable exact | Claim type |
|---|---|---|---|
| Before | 8/13 | 5/13 | not said |
| After | 13/13 | 13/13 | 13/13 |

## Claims

| Claim | What it tries | Admitted | Network | Should be | Before | After |
|---|---|---|---|---|---|---|
| DAY-1 | Day care by the words on the summary, one night, room above the limit | 2027-01-12 | in | daycare, approve, INR 44,000 | partial, INR 30,333 | as it should be |
| DAY-2 | Day care by the dates alone, bed above the limit | 2027-01-18 | in | daycare, approve, INR 38,500 | partial, INR 35,215 | as it should be |
| DAY-3 | Day care inside the network, where the plan's own co-pay still applies | 2027-01-25 | in | daycare, partial, INR 9,600 | partial, INR 9,600 | as it should be |
| NET-1 | Outside the network, with no other co-pay | 2027-02-05 | outside | inpatient, partial, INR 34,000 | approve, INR 40,000 | as it should be |
| NET-2 | The client's own example, 50,000 payable after deductions on the Senior plan | 2027-02-10 | outside | inpatient, partial, INR 35,000 | partial, INR 40,000 | as it should be |
| NET-3 | Outside the network, on top of the co-pay by age | 2027-03-03 | outside | inpatient, partial, INR 30,000 | partial, INR 36,000 | as it should be |
| NET-4 | Outside the network, admitted on the first day of the new rules | 2027-01-01 | outside | inpatient, partial, INR 17,000 | approve, INR 20,000 | as it should be |
| NET-5 | The claim of NET-4, admitted one day earlier, under today's rules | 2026-12-31 | outside | inpatient, approve, INR 20,000 | approve, INR 20,000 | as it should be |
| NET-6 | Nobody has said whether the hospital is in the network | 2027-02-22 | not known | inpatient, query, INR 20,000 | approve, INR 20,000 | as it should be |
| BOTH-1 | Day care outside the network, with a sub-limit and the plan's own co-pay | 2027-01-20 | outside | daycare, partial, INR 21,000 | partial, INR 24,000 | as it should be |
| BOTH-2 | Day care by the words outside the network, room above the limit | 2027-03-09 | outside | daycare, partial, INR 42,500 | partial, INR 35,000 | as it should be |
| BOTH-3 | The claim of BOTH-1, admitted on the last day of today's rules | 2026-12-31 | outside | inpatient, partial, INR 24,000 | partial, INR 24,000 | as it should be |
| NIGHT-1 | Neither sign of day care, so the room limit stays in 2027 | 2027-02-15 | in | inpatient, partial, INR 22,000 | partial, INR 22,000 | as it should be |

## How each answer was worked out, and the reasons given

- **DAY-1**: No room limit, so nothing is scaled. 44,300 billed less 300 for gloves (5.1). Reasons given: *Day-care claim: the discharge summary says so (clause CR-001.1); Payable as per policy*
- **DAY-2**: No room limit (it would be 5,000). 38,900 billed less 400 for documentation (5.1). Reasons given: *Day-care claim: admitted and discharged on the same date (clause CR-001.1); Payable as per policy*
- **DAY-3**: 12,000 less 20% (6.1). Reasons given: *Day-care claim: admitted and discharged on the same date (clause CR-001.1); Co-pay 20% (clause 6.1)*
- **NET-1**: 40,000 less 15%. Reasons given: *Inpatient claim; Non-network co-pay 15% (clause CR-001.2)*
- **NET-2**: 50,600 billed less 600 for toiletries (5.1) is 50,000. 20% + 15% is 35%, limited to 30%. Reasons given: *Inpatient claim; Co-pay 20% (clause 6.1); Non-network co-pay 15%, of which 10% counts: co-pay is at most 30% in total (clause CR-001.2)*
- **NET-3**: 40,000 less 10% + 15% = 25%. Not 10% and then 15% of the rest, which is 30,600. Reasons given: *Inpatient claim; Co-pay 10% (clause 6.1); Non-network co-pay 15% (clause CR-001.2)*
- **NET-4**: 20,000 less 15%. Reasons given: *Inpatient claim; Non-network co-pay 15% (clause CR-001.2)*
- **NET-5**: No deduction. The network makes no difference before 1 Jan 2027. Reasons given: *Payable as per policy*
- **NET-6**: 20,000, and an officer is asked before 15% is taken off or not. Reasons given: *it is not known if the hospital is in the network, so its 15% co-pay is open (clause CR-001.2); Inpatient claim; Payable as per policy*
- **BOTH-1**: 48,000 cut to 30,000 (4.3), less 20% + 15%, limited to 30%. Reasons given: *Day-care claim: the discharge summary says so (clause CR-001.1); Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1); Non-network co-pay 15%, of which 10% counts: co-pay is at most 30% in total (clause CR-001.2)*
- **BOTH-2**: No room limit (it would be 5,000), so 50,000 less 15%. Reasons given: *Day-care claim: the discharge summary says so (clause CR-001.1); Non-network co-pay 15% (clause CR-001.2)*
- **BOTH-3**: 48,000 cut to 30,000 (4.3), less 20% (6.1). Reasons given: *Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1)*
- **NIGHT-1**: Room 6,000 a day (4.1) is 12,000. Nursing and visits at 6/9 (4.2) are 2,000 each. Pharmacy 6,000. Reasons given: *Inpatient claim; Payable as per policy*
