# ADR-0021: Show an answer sentence by sentence, once each is proven

- Status: accepted
- Date: 2026-12-26

## Context
An answer in the chat takes three to ten seconds, and until now an officer looked at grey bars for all of them.
They asked for a chat as they know it: question on the right, answer on the left, written out as it comes, and a
word on what the copilot is doing meanwhile.

ADR-0016 had decided against showing an answer while it is written, because an officer would read a sentence before
it is checked. That reason still holds. But the check works on one sentence at a time: its quotes, its numbers, and
nothing of the sentences around it. So it need not wait for the last one.

## Decision
1. **A sentence is shown as soon as it is proven.** The model's reply is read while it is written. When a statement
   is finished, to its last quote, it goes through the same check as before (`check` in `claims_core.chat.answer`),
   and only then to the screen. What fails is never there, not even for a moment.
2. **The whole reply is still validated and checked at the end.** That is the answer on record. What was shown
   before is the beginning of it.
3. **The steps are what code did or saw:** the pages it opened, that a model was asked, that another one had to be,
   where it found the words of a quote, that a sentence was left out. They stay with the answer, folded away.
4. **The model's own thoughts are not shown.** Gemini can send a summary of them. It would be text about a claim that
   nothing has proven, just what ADR-0016 keeps from the officer.
5. **When a model fails halfway, its sentences go** and the next model's take their place.
6. **The worker writes to the question's row, and the browser asks for it** every 0.4 seconds while it waits. The
   words of a sentence are then written out one after the other. Whoever has asked their computer for less motion
   sees each sentence at once.

## Consequences
- The prompt, the schema and the check are the same, so the evals of the chat hold as they are. They do not listen
  to the reply while it is written. That both ways end with the same answer is tested.
- Tried once with Gemini Helium on a claim of three pages: the steps stood there after 0.5 seconds, the first
  sentence after 6.3, and the whole answer after about 10. Most of the wait is the model reading and thinking, which
  this does not shorten. The officer now sees what is going on, and can read while the rest is written.
- A sentence can be shown and go again, when the model that wrote it fails afterwards. It was proven all the same.
- A question that waits costs two or three small requests a second, for some seconds.

## Alternatives considered
- **Show the words as the model writes them, and take back what fails:** faster by a second or two. An officer would
  have read a wrong amount before it is gone.
- **Push over an open connection (server-sent events):** the API would have to learn from the worker, a process of its
  own, that there is something new, and hold a connection for each officer. For one sentence a second nobody would
  see the difference.
- **Invented steps on a timer** ("Thinking", "Analysing"): they look busy and say nothing true.
