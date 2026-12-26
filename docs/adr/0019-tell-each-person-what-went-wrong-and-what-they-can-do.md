# ADR-0019: Tell each person what went wrong and what they can do about it

- Status: accepted
- Date: 2026-12-26

## Context
We made every part fail on purpose, on a laptop: the AI service down, over its spending limit or silent, files that
are damaged, locked, too long or cut off, a link that leads nowhere, our own server away, and a core system that never
takes a decision. Nothing was lost, and no draft claimed to be surer than it was. But what people read did not help
them:

- "DocumentError: unreadable PDF: Failed to load document", with the button "Read it again", for a file that fails in
  the same way every time;
- while the server was away, an empty page or "Loading" without an end, and no sign that a page was out of date;
- "We keep trying" for a decision that we had stopped trying to deliver;
- after an outage of the AI service, drafts that were made without it, and no way to have the claim read properly.

## Decision
1. **An error has two readers.** The program's own words are for operators: they stand with the claim (`claims.error`)
   and in its audit trail, the log names their kind, and the API sends them to nobody. An officer gets a cause from a
   fixed list, and the web app has the words for each: what happened, and what they can do.
2. **What is offered depends on who can do something.**

   | What fails | What happens by itself | What the officer reads, and can do |
   |---|---|---|
   | A file: damaged, locked, too long, too large, of another type | Nothing: the same file fails in the same way | Which file, and what is wrong with it. "Upload it again", with the claim's id and policy number filled in |
   | The link to a file | Five tries, unless the answer was a clear no | Which file. "Read it again", or "Upload it again" |
   | The AI service, while a claim is read | The second model is asked, then OCR reads alone | Which pages that concerns, next to the amount. "Read it again" for a new draft, until the claim is decided |
   | The AI service, in the chat | Two tries of at most two minutes each. After 20 seconds the chat says that it takes longer | The question is kept. "Ask again" |
   | Our server | The page asks again, at most 10 seconds apart, and fills itself in | A line at the top: what is on the screen may be out of date |
   | A decision that does not get to our server | Nothing | It says at once that it was not sent, and the button can be pressed again |
   | The core system | Tried again for a day, and by the nightly comparison for a week | "We keep trying", then "we have stopped trying. Tell IT support." |
   | Anything else | Five tries | "Read it again". If that does not help, IT support needs the claim's id |

3. **A claim does not wait for the AI service.** It gets a draft from what could be read without it, and the draft says
   so. The test hook and the officers would otherwise wait for an outage of unknown length. Reading it again costs only
   what is missing, because every answer that did come is in the reply cache.
4. **Reading again is a person's choice.** An officer who has seen a draft should not find another one without having
   asked for it. The claim then goes ahead of all that wait, and the audit trail says who asked.

## Consequences
- Someone in IT needs to find the cause from the claim's id. The guide for operators says where to look
  ([on-prem guide](../deployment/on-prem.md)).
- A new kind of problem with a file needs a value in `claims_infra.errors.FileProblem` and its words in the web app
  (`fileProblems.ts`). The type check fails when the words are missing.
- After a long outage each claim that was read without a model needs a press of its own.
- A claim that is uploaded again has the same claim id. The failed one then leaves the queue, and is kept with its
  history.

## Alternatives considered
- **Keep claims waiting until the AI service is back:** most of what an officer needs can be read without it, and they
  can compare the rest with the page.
- **Read such claims again automatically:** it could change a draft under an officer's eyes, and an outage that comes
  and goes would do so several times.
- **Send a decision again from the browser automatically:** the officer may have closed the page or changed their mind.
  A second press is safe, because a decision names the draft and the earlier decision it was made on (ADR-0011).
