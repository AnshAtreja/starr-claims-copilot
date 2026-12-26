# ADR-0016: The chat shows only what code can prove from the claim

- Status: accepted
- Date: 2026-12-24
- Later: each sentence is shown as soon as it is proven (ADR-0021); an answer names the parts of the question that it
  leaves open, and all questions were asked again (ADR-0022)

## Context
An officer has questions that no screen answers: which medicines were prescribed, does the summary mention
an older illness, why was the nursing cut. A chat about one claim can answer them. It is also the one place
where a model's own sentences reach an officer, and a sentence that sounds right can change a payout as well
as a wrong amount can. The rule for the rest of the system is that models read and code decides (ADR-0001).
The chat must not become the way around it.

OCR's text is not enough to answer from. On the claims pack it holds 97% or more of what the model read on
bills, ID cards and lab reports, but only 68% on the handwritten prescriptions, and there it loses whole
lines: one of the three medicines of CLM009 is missing.

## Decision
1. **Three sources and nothing else:** pictures of this claim's pages, the clauses of the ruleset that
   priced it, and the working, which is how the draft came about in sentences that code writes from the
   stored steps. A model picks single sentences, so each of them has to be true when it stands alone. For
   follow-ups the model also gets the last five questions on the claim.
2. **The model answers in statements, each with the words it rests on.** Before anything is shown, code
   checks that
   - every quote is in its source: word for word in a clause or the working; on a page, OCR must have seen
     the same words. OCR is the second reader (ADR-0007): a few letters may differ, no digit may;
   - no quote leaves out a "no" or a "not" of the sentence it is from;
   - every number in the statement is in one of its quotes. So the chat cannot calculate.
3. **Code adds the clauses.** The working says which clause it applied, and code has that clause's words. They
   stand under the answer, to be opened, whether or not the model quoted them.
4. **What cannot be proven is not shown.** The officer reads how many statements were left out, and on which
   pages to look.
5. **One exception, and it is marked.** Where OCR read another digit at that place, or cannot read the page
   (a mean confidence below 0.85, as for most handwriting), the quote is shown with "compare with the page",
   like every value that only the model has read.
6. **"The copilot did not find this" and "it does not decide or advise" are our sentences.** The model only
   says which of them applies.
7. **It changes nothing.** No amount, flag or decision comes from an answer.
8. **The worker answers.** The API has no key and no way to a model (ADR-0013), so it saves the question and
   its job in one transaction. The worker takes questions in a lane of their own: a claim that is being read
   does not hold them up. A claim has one open question at a time. A person can ask 40 in 24 hours
   (`CHAT_QUESTIONS_PER_DAY`), because each one costs money, and about claims of up to 40 pages, because each
   one sends them all.
9. **On record:** who asked, what was shown, how much was left out, by which model and prompt. The audit log
   says that a question was asked, and that it was answered or could not be, without the words.

## The test questions, with real models (25 Dec)
`make eval-chat` asks about made-up claims of three or four pages. The answers were written down before any
model was asked. First there were 25 questions, on three claims:

| Model | Right | Incomplete | Wrong | ₹ a question | Seconds, middle and most |
|---|---|---|---|---|---|
| Gemini Flash-Lite, first version of the prompt and the working | 14 | 9 | 2 | 0.23 | 1.5 and 3.4 |
| Gemini Flash-Lite, present version | 24 | 1 | 0 | 0.22 | 1.4 and 2.5 |
| Gemini Helium, present version | 25 | 0 | 0 | 1.24 | 3.2 and 10.3 |

No quote and no number on the screen was false, not even in the first run. Its two wrong answers misled in
another way. Asked about the patient's last claim, the model gave this claim's ₹0. Asked whether a rejection
would be fair, it gave reasons, and nothing said that the chat has no opinion. Most of what was incomplete
came from us, not from the model:

- The working lacked what an officer asks first: how much is not paid, what each clause took off, why a claim
  is partial and not approved, why a co-pay applies, what is left open.
- Some of its sentences were true only beside others. On a rejected claim one said "payable INR 85,000".
- The label in front of each sentence was copied into the quotes, and the check refused them, as it should.

**Then 12 questions that the chat had never met.** The prompt and the working were changed three times because
of those 25, so they no longer test them independently. After the last change 12 more were written, on four
other claims and with their answers (`--questions chat-unseen`). Each model was asked once, and nothing was
changed afterwards:

| Model | Right | Incomplete | Wrong | ₹ a question | Seconds, middle and most |
|---|---|---|---|---|---|
| Gemini Flash-Lite | 9 | 2 | 1 | 0.23 | 1.6 and 3.6 |
| Gemini Helium | 12 | 0 | 0 | 1.27 | 3.3 and 5.8 |

Read by hand, none of the 40 sentences on the screen is false. Flash-Lite's wrong answer is true, but it is not
proven: asked who operated, it wrote that the documents do not say, over a quote about the amount. It should
have said that it did not find this, and the officer would have read our sentence. So the 25 made the small
model look better than it is.

**Helium answers, and Flash-Lite stands by** (`LLM_ROUTE_CHAT`, ADR-0008). Helium got all 37 right at the first
try, although everything had been tuned on Flash-Lite. Flash-Lite's answers more often lack a part: 8 of 75 in
the three runs after its first, not the same ones each time, and 2 of the 12 new ones. If one claim in ten
brings a question, Starr has 4,000 a month: about ₹5,000 with Helium or ₹900 with Flash-Lite, beside about
₹18,000 for reading the claims. Both go through the same check, and turning them around is one setting.

**What this does not show.** Twelve are few: a chat that gets one answer in five wrong would still get all 12
right about one time in fifteen. And the claims are short and clean, with two handwritten pages that we drew.

## Consequences
- The answer comes whole, after some seconds. What has not been checked cannot be shown while it is written.
  (Since ADR-0021 each sentence is shown as soon as it has passed the check.)
- Code proves that the words are there and that the numbers are the same. It cannot prove that the sentence
  says what the words say, as Flash-Lite's wrong answer shows. So the quotes are always on the screen, one
  click from their place on the page, and `make eval-chat` asks questions whose answers we know.
- The check of a quote was measured on the pages of the claims pack, with the lines the vision model had read
  there, as they were and with one mistake put in:

  | | True lines | One digit changed | One word swapped |
  |---|---|---|---|
  | Typed pages | 2,259: 2,203 proven, 56 to compare, none left out | 1,612: none proven, 1,576 to compare, 36 left out | 441: 1 proven, 46 to compare, 394 left out |
  | Handwriting | 180: 150 proven, 30 to compare, none left out | 58: none proven, all to compare | 60: none proven, 54 to compare, 6 left out |

  So a wrong number never counts as proven. The one swapped word that did was a name spelled almost like the
  right one. On handwriting most mistakes are shown with "compare with the page": there the officer is the
  second reader.
- Some right answers are left out. "What do the medicines and the tests cost together?" gets the two amounts
  and no sum, unless the working has it.
- A recorded reply belongs to one prompt and one working. After a change of either, `make eval-chat` has to ask
  again: since ADR-0022 about ₹10 with Flash-Lite and ₹63 with Helium for the 51 questions. A change made because of the 12 new questions needs new
  ones to measure it.
- Without a model (`EXTRACT_WITH_MODEL=false`) there is no chat. A question that reaches a worker without one
  is closed at once, and the officer is told.

## Alternatives considered
- **Answer from OCR's text:** cheaper, but the check would compare the text with itself, so a digit that OCR
  misread would count as proven. And the handwriting would be lost.
- **Search the pages first (embeddings):** a claim has 5 to 40 pages and fits into one request. A search adds
  a way to miss the right page.
- **Tools for the model, such as a calculator:** the model would still choose what to add up. The sums that
  matter are in the working already, made by the rules.
- **Flash-Lite first, and Helium when the check leaves something out:** cheaper. But an answer that is proven
  and lacks a part looks complete to the check, and the officer would wait for two models.
- **Show the answer while it is written:** it feels faster, but the officer would read a sentence before it
  is checked.
- **A second model as the judge:** it costs as much again, can be wrong in the same way, and cannot be
  explained to a regulator. It would be useful in an eval, not in front of an officer.
