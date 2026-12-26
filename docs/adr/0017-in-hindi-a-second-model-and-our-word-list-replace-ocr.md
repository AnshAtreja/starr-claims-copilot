# ADR-0017: In Hindi, a second model and our own word list take the place of OCR

- Status: accepted
- Date: 2026-12-25

## Context
Small hospitals write bills and discharge summaries in Hindi, often by hand. The claims pack has no such page,
so nothing we had measured says anything about them. Two things that our trust in a value rests on are missing
there:

- **The second reader.** Every page is read by a vision model and by OCR, and a value is sure when both read the
  same (ADR-0007). Our OCR knows Latin letters only, and it garbles handwriting even in English. With one reader
  a wrong digit looks as sure as a right one.
- **The words.** The policy, our wording table and the core system are in English. If a model translates a bill
  line, its translation decides what is paid. "दस्ताने" are gloves, which clause 5.1 never pays. A model that
  calls them medicines would have them paid, and that would be the way around "models read, code decides"
  (ADR-0001).

And a claim in Hindi was not only read badly, it was accused: the name check compared "मीना रावत", copied from the
bill, with "Meena Rawat" on the ID card, letter by letter, and raised `name_age_mismatch`.

## Decision
1. **A stage of its own, `hindi`, between reading the pages and joining them.** A page from which the first model
   copied Hindi letters is read again by a second model (`LLM_ROUTE_READ_HINDI`). After the stage the page has
   English values, each with the words as they stand on the page beside it, and the stages behind it need not
   know about Hindi. For a page in English nothing changes: not the prompts, not the cost, not the results.
2. **Both models copy the page, and code compares the copies.** A value is sure (0.80) when both copied the same
   words and code knows what they mean. Everything else is unsure (0.60), and the workbench says "compare with
   the page". If they did not read one number of a page alike, no number of that page is sure: it is hard to
   read, and elsewhere on it they may have made the same mistake. The same number on another page in Hindi does
   not make it sure either: the same two models read that page.
3. **What code can read, no model translates.** Digits (७,२४०), months (सितंबर) and "male" or "female" are read by
   code. The name of a person or a hospital is spelled by its sound.
4. **Our own list of words checks the translation** (`rulesets/hindi-2026.1.yaml`, 191 entries). It has a word for
   everything that the policy names, and a test makes sure of that. On what the policy names, and on a text whose
   every word it knows, the list counts: a model that says something else is overruled, and the officer sees both.
   Any other text with a word that the list lacks keeps the model's English and is marked: to know "lack" in "lack
   of water" is not enough to correct "dehydration". The list only translates. What a line is to the policy is said by the
   wording table, as for any other line, so "दस्ताने" is priced exactly like "Gloves".
5. **The printed total helps to choose between two amounts, and proves nothing.** Digits are what readers of
   handwriting get wrong most. Where the two models read an amount differently, or only one of them saw a line, and
   exactly one way to choose between them makes the bill add up to its printed total, that way is taken. The line
   stays marked: on a bill that really does not add up, one misread digit can make it so.
6. **The total of a bill must be read alike by two readers.** If it is not, the claim is a question for an officer,
   whatever the lines add up to, because a model that misreads a line may misread the total to match. For the same
   reason a bill, in any language, confirms its own reading only if OCR read the total too.
7. **Names are compared by their sound.** One name in Hindi has several spellings in English: "लक्ष्मी" is Laxmi or
   Lakshmi. The spelling of the ID card is taken if it sounds the same. Different vowels (Asha, Usha) ask for a
   look. A different consonant is another person, and raises the flag, if the name was read twice alike on both
   documents: then no misread can explain it (ADR-0009).
8. **Two models that read the same count as two readings** for the fraud signals too, like a model and OCR, but
   only on a page where they read every number alike. On any other page a number can still make the claim a
   question, and it accuses nobody, for the reason in point 2. Names are not numbers: for them point 7 holds.
9. **Without a second model a page is not lost.** Code translates what it knows of the first copy, every value in
   Hindi is marked, and the officer reads that the page could be read only once. A bill read so is a question.
10. **The officer can read the whole page in English,** line by line, each line beside its own words and with its
    place on the page. This text is a model's, and only for reading: no rule uses it, except that the words "day
    care" are looked for in its Hindi (CR-001).

## How it was tested
Seven made-up claims with 13 pages in Hindi (`evals/labels/hindi.yaml`), with everything that makes them hard:
Hindi digits, months in words, a bill that does not add up, another patient's papers, day care outside the
network. The answers were worked out by hand from the clauses before any model had seen a page.

- **Without a model** (free, part of every test run), two scripted readers copy the pages without a mistake. Every
  value of the labels comes out right, and five of the seven claims end as worked out by hand. The other two go to
  an officer, as they should: one has a bill line and one a question about a clause that only a model may answer.
  So the way from a right copy to the amount is right.
- **This already found a gap.** Papers for "Anita Yadav" passed under the ID card of "Sunita Yadav", because the
  name check forgives a few letters, as it must where OCR misreads them. Point 7 is the answer to that.
- **The claims pack** is read as before: the same decisions, amounts, fields and flags on all 60 claims.
- **With real models** (`make eval-hindi`, [report](../../evals/reports/2026-12-25-hindi.md)): Gemini Helium reads the
  pages the second time. All seven claims end as worked out by hand, against 2 right decisions without the stage. Of
  134 values, 130 were right at the first try, and the 4 wrong ones were marked: a hospital spelled "Aspatal". Since
  that was put right in code, all 134 are right and 3 are marked. The first reader had misread two amounts on the
  bill with Hindi digits. It did not add up, so it was read again, by a stronger model and rightly.
- **As bad phone photos** (crooked, small, out of focus, in poor light), four of the claims were read again
  ([report](../../evals/reports/2026-12-25-hindi-bad-photos.md)). Of 88 values 5 were wrong, and 2 of those looked
  sure. On HI-4 both models read ₹9,000 as ₹4,000, and one of them read the total to match. The bill does not add up,
  and the draft said "approve". Of seven readings of a bill with a wrong amount, by three models, three added up, one
  of them with two mistakes of exactly ₹180. This is where the rule on all numbers of a page (2) and the one on the
  total (6) come from. With them nothing wrong looks sure on these pages, and HI-4 is a question. On the 13 clear
  pages the readers never differ on a number, so there the rules cost nothing.
- **The other three claims as bad photos** were read once, with the code left as it was and the pass marks written
  down before. All three end as worked out by hand. Of 46 values 3 were wrong, all marked: both models read the 19th
  as the 14th, three times on one bill. They differed on the year, so those dates would have been marked without
  the new rules too. The run shows that the marks hold on pages that no rule was made for. It does not prove the
  new rules.
- **In other hands** (27 Dec, `make eval-hindi ARGS=--other-hands`,
  [report](../../evals/reports/2026-12-27-hindi-other-hands.md)): six more claims, drawn as a neat clerk, a doctor in
  a hurry, a felt pen, a hand that trembles, a pencil and a broad nib would write them. Five end as worked out by
  hand, and all six amounts are right. Of 141 values 138 are right. One line is only spelled in another way
  ("theater"), and one date is wrong on both pages of HI-10. The patient leaves there on "11/8", three days before
  the admission. Both models read "17/8" on both pages, which is what fits a stay of three days from the 14th, so the
  draft says "approve" and no flag is raised. A person can read "11" on the bill. The prompts already say to copy
  and to correct nothing. The bill was marked, for another number, but the claim showed the date as sure "also on
  the bill". This is where the last sentence of point 2 comes from: the officer is now asked to compare the date.
  The draft is still "approve".
- **The same mistake in both copies** (free, on the recorded copies of the clear pages): one digit misread alike by
  both, and another number of the page misread by one of them. In 3,886 of 7,470 such cases the claim got a fraud
  flag that it did not deserve, such as "discharge before admission", because two equal copies counted as proof.
  With point 8 none gets one. If the shared mistake is the only one on its page, nothing shows it: then 1,989 of
  3,735 cases still get a flag, with the values and their places on the page for the officer to look at.
- **One mistake at a time** (free, on the recorded copies of the clear pages): each digit changed to each other digit,
  letters to ones that look alike, fields and lines left out or doubled, in one of the two copies. Of 10,571 such
  mistakes none ends as a wrong value without a mark. Before point 5 was made strict, 6 misread digits did, all on
  the bill that does not add up.

## Consequences
- One more model call for each page in Hindi: ₹1.62 and about 7 seconds. With all calls a claim with such pages
  costs about ₹4, one in English ₹0.43 as before.
- The list has to be kept. A word that it lacks costs an officer a look, never a wrong amount.
- We drew the 13 pages: letters bent one by one, uneven ink, light like in a phone photo. They look like
  handwriting and are more regular than it: the second model copied all 638 words of the labels without a mistake.
  So the results say little about a real hand. To measure one, copy a page by hand, photograph it and put it in the
  place of its picture. The answers stay the same.
- The rules on numbers were made after seeing four of the claims as bad photos, and the three that came later would
  have passed without them. So these rules have not yet been needed on a page that they were not made for.
- A model may read what makes sense instead of what is written. That hides just the dates that a fraud check looks
  for, and no comparison of models shows it. What may help is to have each date read again from a cutting that
  shows nothing else of the page, so that there is nothing to make it fit. OCR would do that for nothing, so we
  measured it on 320 date lines drawn in four hands: it found 49 of 160 wrong dates and doubted 11 of 160 right
  ones. Nearly all claims are honest, so it would mostly raise false alarms, and it is not used. A model has not
  been tried on cuttings.
- Two models can make the same mistake. If it is the only one on a page, nothing shows it: a wrong value looks sure,
  and it can raise a flag. That is the number to watch in the report. A model of another maker as the second reader
  is one setting (ADR-0008).
- On a page that is hard to read an officer compares nearly every number with it: 66 of the 126 right values on the
  bad photos are marked. That is the price of not missing the wrong ones.
- A document in Hindi that somebody altered is not flagged for its dates, its total or an age if it is also hard to
  read. The claim is a question all the same, and says what does not fit.
- A page is read again only if the first model copied Hindi letters. If it translates instead, the page passes
  for an English one that OCR could not confirm, and its values are marked for that reason.
- One hospital can be spelled in two ways on two claims, so an officer may be asked again whether it is in the
  network (ADR-0015).
- In the chat, a quote from a page in Hindi cannot be proven, because OCR has not seen its words. It is shown to
  be compared with the page, or left out (ADR-0016).

## Alternatives considered
- **One model that gives English straight away:** the cheapest. But nobody could check what the page says, and the
  words that decide the amount would be the model's.
- **A model that says which policy category a Hindi line belongs to:** the same, one step later.
- **OCR for Hindi** (Tesseract has it): it reads print, and these pages are written by hand. It could be a third
  reader for typed pages.
- **The same model asked twice:** cheap, and it repeats its own mistakes.
- **A translation service:** it needs text, and reading the text is the hard part. It would also be one more
  company that sees medical papers.
- **Our own list as the only translator:** it can never have every illness and medicine, and an officer would get
  Hindi words where it has a gap.
