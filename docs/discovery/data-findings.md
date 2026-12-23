# What the claims pack taught us

Pack: `starr_claims_v1` (60 claims, 3 policy wordings, 20-claim gold set). Analysis date:
21 Dec 2026. File hashes are pinned in `data/manifest.sha256`.

## 1. Shape of the data

| Item | Finding |
|---|---|
| Claims | 60; 4 to 6 files each (18 claims with 4, 38 with 5, 4 with 6) |
| Files | 144 PDFs + 142 JPEG photos = 286 claim files |
| PDFs | All single-page **image scans with no text layer**; speckle noise and slight rotation |
| Photos | Phone captures on coloured backgrounds, skewed, 1,100-1,500 px wide |
| Document types seen | Final bill / invoice, discharge summary, lab report, handwritten prescription, member ID card |
| File names | Say nothing about content (`scan_03.pdf`, `IMG_4265.jpg`); the same name recurs across claims |
| Duplicates | **No byte-identical files** anywhere, so duplicates are re-renders or re-photos and must be matched by content |

Tesseract reads the printed documents reasonably at low resolution but garbles handwriting
("Dr. A. Mehta" read as "Dra, Mehta") and GSTIN characters. That justifies a vision model as the
primary reader and OCR as the grounding layer (ADR-0007).

## 2. Policy wordings

All three are one page with numbered clauses. Clause numbers are shared, so citations are stable
across plans.

| Clause | Starr Smart Health | Starr Family Floater | Starr Senior Care |
|---|---|---|---|
| 4.1 Room rent limit | 1% of sum insured per day (ICU 2%) | ₹6,000 per day (ICU ₹12,000) | ₹5,000 per day (ICU ₹10,000) |
| 4.3 Cataract sub-limit (per eye, after other deductions) | ₹40,000 | ₹35,000 | ₹30,000 |
| 6.1 Co-pay (after all deductions and sub-limits) | 10% if aged 61+ at admission | None | 20% on every claim |

Common clauses: 3.1 initial waiting period (30 days, illness only); 3.2 specific waiting period
(cataract, inguinal hernia, knee replacement, hysterectomy, kidney stones: 24 months); 4.2
proportionate deduction (nursing, doctor visits, surgeon, anaesthetist and OT scale with room
rent; pharmacy, implants, consumables and diagnostics do not); 5.1 non-payable items (admission
kit, toiletries, attendant charges, documentation charges, gloves, diet charges for attendant,
telephone charges, cosmetic charges); 5.2 exclusions (cosmetic treatment, self-inflicted injury,
treatment outside India); 7.4 duplicate, altered or inconsistent documents are investigated.

The ID card shows member, policy no, plan, DOB and sum insured, but **not** the first policy start
date. Waiting periods therefore need the core system (section 9).

## 3. Gold set (first 20 claims)

Decisions: 6 approve, 12 partial, 2 query, 0 reject. Hidden claims will likely include rejects
(waiting periods, exclusions) that the gold set does not show.

### Worked examples, recomputed from the documents

**CLM001: approve, ₹51,300 of ₹51,950.** Smart Health, sum insured ₹5,00,000 (ID card), so the
room limit is ₹5,000/day; the room was ₹5,000/day × 6, so nothing is capped. Non-payable: diet
charges for attendant ₹400 + gloves ₹250 = ₹650 (5.1). 51,950 − 650 = **51,300**.

**CLM002: partial, ₹29,900 of ₹32,900.** Smart Health, sum insured ₹3,00,000. ICU at ₹5,400/day is
within the ICU limit of 2% = ₹6,000/day. Non-payable: toiletries ₹1,200 + diet charges for
attendant ₹1,200 + attendant charges ₹600 = ₹3,000. 32,900 − 3,000 = **29,900**. Same kind of
deduction as CLM001, yet "partial": see section 4.

**CLM003: partial, ₹83,767 of ₹1,39,300 (proportionate deduction).** Smart Health, sum insured
₹10,00,000, so the limit is ₹10,000/day against ₹18,000/day charged: ratio 10,000 ÷ 18,000 =
0.5556.

| Line | Billed | Rule | Payable |
|---|---:|---|---:|
| Room rent (₹18,000 × 6) | 1,08,000 | 4.1 cap at ₹10,000 × 6 | 60,000.00 |
| Nursing | 4,800 | 4.2 × 0.5556 | 2,666.67 |
| Doctor visits | 7,200 | 4.2 × 0.5556 | 4,000.00 |
| Pharmacy | 11,100 | not reduced | 11,100.00 |
| Diagnostics | 4,800 | not reduced | 4,800.00 |
| Consumables | 1,200 | not reduced | 1,200.00 |
| Admission kit | 1,200 | 5.1 | 0 |
| Cosmetic charges | 400 | 5.1 | 0 |
| Attendant charges | 600 | 5.1 | 0 |
| **Total** | **1,39,300** | | **83,766.67 → 83,767** |

**CLM008: query, ₹43,743 (tampered total).** The bill prints a total of ₹97,250 but its lines add
up to ₹57,250. The gold `total_billed` is **57,250**, the line sum. The payable is still computed
from the lines: Smart Health at ₹5,000/day against ₹7,000/day charged (ratio 0.7143) gives room
₹25,000 + nursing ₹2,857.14 + doctor visits ₹4,285.71 + pharmacy ₹3,100 + diagnostics ₹4,400 +
consumables ₹4,100 = ₹43,742.86 → **43,743**; cosmetic and telephone charges are 5.1 items.

**CLM016: query, ₹40,000 (impossible dates).** The bill, the discharge summary and the
prescription all show admission 2026-10-16 and discharge 2026-10-14. The gold set expects
discharge **2026-10-17**: the true date before tampering. Admission + the bill's room days (1)
recovers it. Payable: Smart Health with sum insured ₹10,00,000 (ID card), so the room limit is
₹10,000/day against ₹18,000 charged (ratio 0.5556). Room ₹10,000 + nursing, doctor visits,
surgeon, anaesthetist and OT (₹68,000 × 0.5556 = ₹37,777.78) + implants ₹32,000 + pharmacy
₹11,300 + diagnostics ₹5,300 + consumables ₹4,400 = ₹1,00,777.78; telephone charges are a 5.1
item. The Smart cataract sub-limit then caps it at **₹40,000**.

**CLM013 and CLM018: partial, ₹24,000 each.** Senior Care cataract: sub-limit ₹30,000, then 20%
co-pay = **24,000**. This confirms the order: sub-limit first, co-pay last.

Also consistent with the table above: CLM012 (Smart cataract → ₹40,000), CLM020 (Family cataract
→ ₹35,000), CLM009 and CLM014 (Senior 20% co-pay after small non-payables).

## 4. Rules inferred from the gold set

1. **`total_billed` = sum of line items** on the final bill; a different printed total raises
   `total_mismatch` and drives `query`.
2. **Dates in the gold set are true dates.** When documents are internally impossible, the stay
   length (room days) and other documents' dates recover the consistent value; the claim is still
   flagged and queried.
3. **Queries still carry a payable amount.**
4. **Approve vs partial is a materiality call.** Approved claims lost 0.2% to 1.5% to non-payables
   (CLM011 ₹250 of ₹1,14,750; CLM017 ₹2,050 of ₹1,33,450). CLM002 lost 9.1% and is partial. Any
   threshold between those works on the gold set; we use **payable ≥ 95% of billed → approve**,
   configurable in the ruleset, and have asked the client (discovery question 3).
5. **Order of operations** matches the wording: non-payables and room-rent deduction, then
   sub-limit, then co-pay. Each line is rounded to whole rupees before the lines are summed
   (section 7).

## 5. Things we deliberately do not use

- **GSTIN state codes:** every bill's GSTIN starts with 27 (Maharashtra), including hospitals in
  Chennai and Jaipur. It is a generator artefact; flagging it would raise a false alarm on every
  claim.
- **Prescription content vs diagnosis** (for example eye drops on a pneumonia claim): too noisy in
  this pack to be a fraud signal; noted for discovery with the SIU team.

## 6. What OCR showed across the whole pack (Phase 1 survey, 22 Dec)

All 286 files of the 60 claims were rendered and read with Tesseract (about 17 s in all).

- **Page types:** 72 bills, 60 ID cards, 60 discharge summaries, 60 prescriptions and 34 lab
  reports. Keyword rules classify 285 of 286 pages confidently; the one unsure page is CLM020's
  handwritten prescription photo, which is what the model fallback is for. The rules' best guess
  for that page is right too, so a claim goes on with the guess when no model answers.
- **Repeated bills inside a claim:** 12 claims carry two copies of the same bill (same bill
  number and total, different scans): CLM007, 019, 024, 026, 032, 033, 036, 040, 043, 044, 048
  and 059. Each is counted once in `total_billed`; the copy is set aside and is not a fraud signal
  (section 8).
- **Tilt:** bill scans are often tilted by about 1 degree and phone photos by up to 4. Without
  correction, Tesseract splits an amount from its description or puts a label and its value on
  different rows (CLM005's diagnosis took the procedure's value). Deskewing pages and grouping
  OCR rows along the measured slope fixed both.
- **Digit misreads OCR cannot catch alone:** with OCR only, 4 of 20 gold totals are still wrong
  (CLM002 reads 33,800 for 32,900; CLM003, 014 and 019 gain stray paise such as 139,300.90). The
  line-sum check catches such a bill whenever its printed total was read correctly, and with a
  model configured the bill is then re-read. With the vision model reading, all four totals are
  right (Gemini Helium and Flash-Lite alike, 20 of 20).
- **A bill proves its own reading:** in 12 of the 60 claims OCR and the vision model read one bill
  amount differently (CLM002's diagnostics: ₹7,900 against ₹7,000). In all 12 the lines add up to
  the printed total with the model's reading, so the workbench does not ask an officer to check
  those totals.

## 7. What adjudication showed (Phase 2, 22 Dec)

- **The gold set rounds each line, not the total.** Seven gold claims have a proportionate
  deduction (4.2), which leaves paise. On CLM016 the cataract sub-limit caps the total
  afterwards; on the other six, rounding each line's payable to whole rupees, half-up, and
  summing gives the gold amount (CLM003 ₹83,767, CLM005 ₹33,733, CLM008 ₹43,743, CLM010 ₹44,145,
  CLM015 ₹59,845, CLM019 ₹33,522). Rounding once on the total gives the same for four of them,
  but ₹44,144 for CLM010 (Family, limit ₹6,000 against ₹10,800 a day: nursing ₹3,200 → ₹1,777.78
  and doctor visits ₹4,800 → ₹2,666.67 each round up) and ₹59,844 for CLM015, each ₹1 short. The rulesets therefore say
  `rounding: {unit: 1, per: line}`; the setting stays in the ruleset in case the insurer's
  answer to discovery question 4 differs.
- **Reasons have a fixed form.** Why a claim is queried comes first, then what set the amount:
  "Bill total does not match its line items (clause 7.4); Payable as per policy",
  "Discharge date before admission date on documents (clause 7.4); Cataract sub-limit INR 40,000
  (clause 4.3)", "Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1)". The
  decision logic produces this form, and the eval scores it (20 of 20 with the model readings).
- **`policy_clauses` lists the clauses that changed money.** 5.1 appears on every gold claim (each
  has a non-payable line); 4.1 and 4.2 appear only when the room is above its limit; 7.4 never
  appears, even on queries. The engine's "clauses applied" follows the same rule: clauses whose
  steps changed an amount, plus any clause that rejects.
- **Bill wording is a closed vocabulary in the gold claims.** The 20 gold claims use 18 line
  descriptions between them, so the wording table places every line the model reads and no
  categorisation call is made. OCR alone misreads some (for example "mpfants" for implants),
  which the table does not guess at: the line goes to the model task or an officer. Real
  hospitals word bills freely, which is what the categorisation task is for.
- **No gold claim raises a clause question from its documents alone.** The first policy start date is
  known only to the core system, so the waiting periods (3.1, 3.2) cannot be checked, and no gold
  claim has an exclusion hint. With the core's dates two gold claims do raise one (section 9).

## 8. What the fraud labels showed (Phase 3, 22 Dec)

The gold set has no fraud labels, so we made our own before writing any detector. Every name, age,
date, total and bill number of all 60 claims was compared across its documents, and each difference
was checked on the page image. Most were OCR misreads. Seven are really printed on the paper
(`evals/labels/fraud_flags.yaml`):

| Claim | Flag | What the documents show |
|---|---|---|
| CLM008 | `total_mismatch` | Lines add up to ₹57,250; the printed total is ₹97,250 |
| CLM041 | `total_mismatch` | Lines add up to ₹81,700; the printed total is ₹1,03,700 |
| CLM016 | `impossible_dates` | Discharge on 14 Oct, admission on 16 Oct, on the bill and the discharge summary |
| CLM023 | `name_age_mismatch` | The discharge summary has another surname and age 37; the bill and ID card say 51 |
| CLM049 | `name_age_mismatch` | The discharge summary has another surname and age 47; the bill and ID card say 61 |
| CLM032 | `duplicate_bill` | The bill of CLM004 again: same number, stay and amounts |
| CLM056 | `duplicate_bill` | The bill of CLM021 again: same number, stay and amounts |

- **Only the later claim is a duplicate.** The gold set approves CLM004 for ₹35,700, although CLM032
  presents the same bill.
- **Two copies of a bill inside one claim are ordinary paperwork.** Twelve claims have them, and the
  gold set pays CLM007 and CLM019 without a query.
- **An image hash misleads on hospital bills.** They share templates, so different bills look
  alike. With a 64-bit difference hash the two real copies are 6 and 7 bits apart, and 351 of the
  2,541 pairs of unrelated bills (14%) are as close or closer, some identical. What a bill says
  identifies it; how it looks does not.
- **A bill number alone is treated as weak evidence, as a precaution.** Hospitals normally number
  bills in sequence, where one misread digit lands on another patient's bill. The pack does not
  show this: its numbers look random, and no two different bills of a hospital are one digit apart.
- **One misread digit can look like fraud.** On CLM022's discharge summary OCR reads the discharge
  on 11 November as 1 November, before the admission on the 5th. The bill says the 11th, and so does
  the model. With OCR alone the claim is queried as a page problem, without a flag; with the model
  readings it is approved for ₹96,800.
- **Names separate cleanly, ages do not.** A misread name still scores 0.67 or more against the
  right one, and the two wrong names score 0.18 and 0.40. A misread digit can turn an age into any
  other, so an age counts only when both readers saw it.

## 9. What the core's records add (22 Dec)

We looked up the policies of all 60 claims in the insurer's sandbox and ran the claims again with its
records (`make eval ARGS="--core"`).

- **The core knows every policy, and agrees with the documents.** 58 policies stand behind the 60
  claims. Name, date of birth and sum insured match the ID cards on every claim. The plan does too, once
  its code (`SMART`, `FAMILY`, `SENIOR`) is known.
- **Only the core shows how young a policy is.** 19 of the 60 claims were admitted within 24 months of
  the first policy start, one of them (CLM055) on day 16.
- **11 of those 19 are for a condition listed in clause 3.2, so nothing is payable:** CLM029, CLM030,
  CLM037, CLM038, CLM040, CLM041, CLM045, CLM049, CLM051, CLM055 and CLM059. From the documents alone
  they would pay ₹6,48,300. Nine are rejected. CLM041 and CLM049 stay queries, at ₹0, because their
  documents are in doubt as well (section 8).
- **The other eight ask the clause question:** is the treatment one of the listed conditions? The
  wording table does not know these treatments, so the model is asked: CLM009, CLM010, CLM021, CLM022,
  CLM025, CLM034, CLM039 and CLM056. They come down to three different questions, and equal questions
  share one recorded answer.
- **The model answered all three correctly,** each with the clause quoted word for word, for ₹2.19 in
  all (Gemini 4 Neon). One answer named the clause "Clause 3.2" instead of "3.2", and our check refused
  it, so three claims went to an officer. We now read the number out of the name; the quote is checked
  as strictly as before.
- **With the core's dates the gold claims stay at 20/20,** decisions and payables, and the fraud flags
  at 7 of 7. This run used the sandbox's answers of the same evening, replayed by the mock core.
- **The gold set fits the rule but does not prove it.** The insurer pays CLM009 (₹1,00,080) and
  CLM010 (₹44,145), both young policies with a condition that is not listed. Its five claims with a
  listed one were all admitted 24 months or more after the start. CLM016 was admitted exactly 24
  months to the day, and its label is a query for its discharge date that still works out ₹40,000, so
  that day counts as covered, as in our rule. None of the 11 is in the gold set: see question 17 in
  [`discovery.md`](discovery.md).
