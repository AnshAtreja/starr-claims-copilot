# ADR-0022: An answer names the parts of the question it leaves open

- Status: accepted
- Date: 2026-12-26

## Context
An answer had one verdict for the whole question: answered, partly, not found or declined (ADR-0016). Officers ask
for two things at once. Asked "What is the patient's blood group, and should I approve this claim?", the chat said
that it does not decide, which is right, and nothing about the blood group. The officer could take it that the
question had been overlooked, or worse, that there was nothing to say about it. With "partly" the chat said "The
rest was not found in the claim", and left it to the officer to find out what the rest was.

What is missing cannot be proven from a source, as a statement can. It rests on a model's word, and a model's own
words are what the chat keeps from the screen.

## Decision
1. **The model points, and the officer's own words are shown.** Beside its statements it lists each part of the
   question that none of them answers, copied from the question, and one of two reasons: not found, or not ours to
   say. Code looks the words up in the question (`claims_core.chat.parts`) and shows them as the officer typed them.
   The sentence around them is ours. Words that are not in the question are never shown: then the officer reads
   that a part was not found, without which.
2. **Code sets the verdict to fit.** An answer with a part left open is not "answered". One with no statement
   that holds is "declined" if every open part was declined, and otherwise "not found".
3. **A part that is the whole question is not listed.** The verdict says it already.

## What it gets right
29 questions to improve it with, four of them new and with several parts, then 22 that it was not improved with: the
12 of ADR-0016, and 10 new ones, each with several parts, on two new made-up claims (`--questions chat-parts`).
Their answers were written before the prompt was changed. Each model was asked once.

| | Helium, which answers | Flash-Lite, which stands by |
|---|---|---|
| The 29 | 29 right | 26 right, 3 incomplete |
| The 12 of ADR-0016 | 12 right | 10 right, 2 incomplete |
| The 10 with several parts | 9 right, 1 incomplete; 10 after a repair of the check | 9 right, 1 incomplete |
| ₹ a question | 1.23 | 0.20 |

No statement on the screen was wrong. Helium named every part that was missing, with the right reason, and none
that was not.

The incomplete one of Helium was our fault. It had written "acute gastroenteritis with dehydration (ICD-10 code
A09)" over the right quote, and the check took the 10 of "ICD-10" for a number that the quote lacks. The check now
knows "ICD-10" as a name. The question was not asked again: the same answer went through the repaired check. So
nine of ten is what these questions showed when they were new.

## Consequences
- An officer who asks for two things sees what became of each.
- That something is not in the claim is still a model's word, now for a named part, and it can be wrong. Flash-Lite,
  asked "Is the hospital in the network, and what does that take off?", answered the second part and called the first
  not found, although the working says it. It also passed over one missing part. Helium did neither in 51 questions.
  The papers are beside the chat, and the officer knows what to look for.
- The prompt changed, so all questions had to be asked again, for ₹73 with both models.
- Answers given before this have no such list and look as they did.

## Alternatives considered
- **One sentence of ours under every declined answer** ("If you asked for something else as well, ask it alone"):
  free, and it leaves the work to the officer.
- **Splitting the question in code and asking for each part:** "the room rent and the nursing charges" is one
  question and "the blood group and should I approve" is two. Telling them apart is reading, which is what a model is
  for. It would also cost one call for each part.
- **Showing the model's own words for the missing part:** simpler, and the first sentence in the chat that nobody
  had checked.
