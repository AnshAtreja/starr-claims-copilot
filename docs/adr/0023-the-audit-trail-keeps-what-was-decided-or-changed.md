# ADR-0023: Keep in the audit trail only what was decided or changed

- Status: accepted
- Date: 2026-12-27
- Changes what ADR-0011 and ADR-0016 put on record, and where

## Context
The brief asks for "an audit trail of every automated and human decision". Ours held more: every look at a
claim, every sign-in, every question in the chat and its answer, and two entries for one calculation. That
costs something each time:

- **Nothing ever leaves the trail.** Each entry is sealed with the one before it, so an old one cannot be
  deleted without breaking the chain. A record of who looked at what is about people, and has to go once nobody
  has to keep it.
- **It hides the decisions.** In our test copy more than four in ten of 323 entries were looks, sign-ins,
  questions, or the second entry for a calculation. Six were decisions by officers.
- **Entries are written one at a time.** The chain needs that, so every look waited for every decision.

Who looked at a claim must still be known: a claim is somebody's medical papers.

## Decision
1. **The trail has what was decided or changed**, by the copilot or by a person: a claim received, a draft,
   flags, the start of a review, a decision, its delivery to the core, a deletion, an answer about a hospital, a
   change to somebody's account.
2. **Signing in, signing out and looking at a claim go into a table of their own**, `access_log`. It is not
   chained, so it can be emptied when its time is over. One look per person and claim is kept in 12 hours.
3. **The chat has its own record already.** The table `questions` says who asked what and when, what was shown,
   and by which model and prompt. The trail does not repeat it, because an answer changes nothing.
4. **One entry for one calculation.** The draft's entry also names the calculation, the ruleset and the
   wording of the policy that it rests on, the kind of claim and the network status.
5. **A claim's history is asked for when somebody opens it**, the latest ten entries first
   (`GET /api/claims/{id}/audit`, then `?before=<id>`), in a tab beside the claim.

## Consequences
- Opening a claim writes to the trail only the first time, when its review starts.
- What is in the trail already stays there. A claim's history leaves out the old entries about the chat, because
  the chat has them all; the check of the whole chain still covers them. Any other entry of a kind that is not
  written any more is shown under its own name.
- Nothing empties `access_log` yet. How long it is kept is the insurer's to say, and then it is one `DELETE`.
- Who has looked at a claim is a question for operators (`docs/deployment/on-prem.md`). There is no page for it.
- Somebody with full rights to the database can change `access_log` without a trace. That is the price of being
  able to delete from it. A decision cannot be changed that way.

## Alternatives considered
- **Leave everything in one trail and filter it on the page:** the officer would see less, but it would still grow
  for ever and never let go of who looked at what.
- **Do not record looks at all:** simpler, but after a leak nobody could say who had seen a claim.
- **A chain for each claim:** entries would not wait for each other, but a claim whose whole chain is gone would
  not be missed. One chain shows that.
- **Load the whole history and unfold it on the page:** what we had. It asks for every entry each time a claim is
  opened, and most officers never look at them.
