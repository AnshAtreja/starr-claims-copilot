# ADR-0011: The server keeps the session and checks every decision

- Status: accepted
- Date: 2026-12-22

## Context
Officers sign in from office computers, some of them shared, and what they decide pays money. We
must know who did what, be able to end a session at once, and refuse a decision that breaks a rule
(no reason, a fraud flag nobody looked at, a large payment by someone who may not make it), whatever
the browser sends. Two officers may have the same claim on their screens. The pilot has five
officers and one API process.

## Decision
1. **A session is a row in the database.** Signing in makes a random 256-bit token. The browser
   keeps it in a cookie that scripts cannot read (`HttpOnly`), that other sites cannot send
   (`SameSite=Strict`) and that travels only over https (`Secure`, everywhere but on a developer's
   machine). The database keeps only its SHA-256. The session ends after 10 hours, a working day, or
   at once on signing out, which deletes the row.
2. **Passwords are hashed with scrypt** from Python's standard library, at a cost that OWASP
   recommends; the cost is stored with each hash, so it can be raised later. An unknown name takes
   as long as a wrong password. After 10 wrong passwords in five minutes, that name has to wait.
3. **Two roles.** An officer decides claims. A supervisor may also pay more than ₹1,00,000
   (`OFFICER_LIMIT_INR`) against the draft, and check the whole audit trail. Accepting a draft of
   any size needs no supervisor: the amount is the rules', not the officer's.
4. **The officer picks one of three things: pay an amount, reject, or query.** The rest follows from
   rules, so `claims_core.review` works it out: whether paying is `approve` or `partial`; whether
   the decision accepts the draft, settles a query or overrides an answer; and what it needs. Every
   fraud flag has to be ticked off. Anything but accepting the draft needs a kind of reason, which
   can be counted, and a few words, which go to the core with the decision.
5. **The browser checks nothing.** The server names every rule a decision breaks and the form field
   it is about, and the page shows each beside its control. The rules exist once, are tested without
   a browser, and hold for any client.
6. **A decision names the one it replaces.** It is checked and saved under a lock on the claim, and
   refused when somebody else decided in the meantime; the officer then sees that decision.
7. **Opening a claim is recorded and shown to colleagues, and locks nothing.** Somebody who goes
   home with a claim open must not hold it up.

## Consequences
- Every request looks up its session: one indexed read, nothing at this volume.
- Everything an officer decides or changes writes an audit event in the same transaction: uploading,
  starting a review, deciding, asking for a failed claim to be read again. Signing in and out and looking at a
  claim were audit events too, and have a log of their own since ADR-0023.
- Wrong passwords are counted in the API's memory. A second API process would need the count in the
  database. Somebody who knows a username can make it wait five minutes at a time.
- There is no screen for managing people and no "forgot password". A command on the server adds
  somebody, sets a new password, blocks or unblocks (`./starr people`, in development `make user`), and
  each change is an audit event (ADR-0013). In production the insurer's own sign-in should take this
  place; only `current_user` would change.
- The demo accounts are public (README), so `SEED_DEMO_USERS` belongs only where the claims are
  made up.

## Alternatives considered
- **Signed tokens (JWT)**, our first design: a token cannot be withdrawn before it expires, unless
  the server keeps a list of them, which is the lookup they are meant to save. In a page's own
  storage a script could also read them.
- **A hosted identity provider:** one more account, bill and place for staff data, for five people.
  The insurer's own is the right one, once there is an insurer.
- **The same checks in the browser too:** an answer a moment sooner, for two copies of the rules
  that can differ. A check in the browser protects nothing anyway.
- **Locking a claim while it is open:** it needs a timeout, a way to break the lock and an
  explanation for both. Naming the replaced decision gives the same safety without any of them.
