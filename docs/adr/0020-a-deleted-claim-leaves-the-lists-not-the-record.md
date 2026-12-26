# ADR-0020: A deleted claim leaves the lists, not the record

- Status: accepted
- Date: 2026-12-26

## Context
Officers want to be able to delete a claim: one that was uploaded twice, with the wrong papers, or as a trial. Until now
it stayed in the queue for good, and counted as waiting and later as late.

Really erasing it would break promises that the system makes elsewhere. Every automated and human decision is audited,
and audit rows are never deleted. The core system has the decided claims. Whoever sent a claim through the hook asks for
its result later. And the check for repeated bills needs the bills of all claims: if deleting removed them, it would be
a way to hide a bill that is presented twice.

## Decision
1. **Deleting is a status.** The claim keeps its files, pages, draft, flags, questions and history. The row remembers
   the status it had, and restoring gives it back. It leaves the open list, the next claim to hand out and the
   metrics, except the number of claims received.
2. **Only before a decision.** A claim can be deleted while it waits for an officer or after it failed. While it is
   being read it cannot, and once it is decided it never can: the way to correct a decision is another decision.
3. **A reason is required.** Both steps append an audit event with who did it. The reason is on the claim, for the
   colleague who looks for it.
4. **Every officer may do it, and undo it.** Nothing is lost, so it needs no supervisor.
5. **The same files can be uploaded again** after an uploaded claim was deleted. Otherwise the upload would lead back
   to the deleted claim.
6. **The hook does not notice.** The sender still gets the result as it was.
7. **Its bill still counts** for the check for repeated bills.

Questions, decisions, audit entries and what was said about a hospital cannot be deleted at all.

## Consequences
- This does not answer a request to erase somebody's personal data. How long papers are kept, and who erases them, is
  for the insurer to say, and needs a procedure of its own.
- A claim that was uploaded twice under different ids raises `duplicate_bill` on the later one. When the first is
  deleted, the flag stays, and the officer sees which claim it means.

## Alternatives considered
- **Erase the rows and files:** the audit trail would speak of a claim that nobody can look up.
- **Reject the claim instead:** the core would get a decision, and the patient a refusal, for a mistake of ours.
- **Only supervisors:** a pilot has five officers, and each deletion can be seen and undone.
