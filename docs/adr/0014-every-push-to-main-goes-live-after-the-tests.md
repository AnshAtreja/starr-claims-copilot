# ADR-0014: Every push to main goes live once all tests have passed

- Status: accepted
- Date: 2026-12-24

## Context
Until now a new version reached the live link by a command on a laptop, from a folder that nobody had to
commit or test first. What ran there could be something that is not on GitHub at all. A client who changes
the scope in the middle of the week needs small releases that are quick and safe.

## Decision
1. **A push to `main` runs all tests, and then goes live** (`.github/workflows/ci.yml`). Four jobs run side
   by side: the Python tests, the web tests, the whole system started from its containers as on a new server,
   and, since 25 Dec, the evals on made-up claims, whose reports must come out as they are in the repo. The job
   `deploy` starts when all four have passed. A pull request runs the tests and never deploys.
2. **GitHub runs `make deploy`, the same command as on a laptop.** It builds the images on the same kind of
   processor as the server's, uploads them, switches the server over, and undoes a version that does not
   come up. The laptop stays the second way, for a day when GitHub is down.
3. **No AWS key is stored on GitHub.** GitHub signs a pass for each job. AWS exchanges it for an hour in the
   deploy role, and only when the pass names this repository, by its number and not only by its name, and
   the branch `main`. That role can upload our two images and run commands on this one server. The Gemini
   key and the core's login stay in Parameter Store; GitHub never sees them.
4. **A switch.** Nothing is deployed unless the repository's variable `DEPLOY_ON_PUSH` is `true`. It will be
   off while other people rely on the link, from the day we hand in.
5. **In order, and with limits.** On a branch one run waits for the other, so an older version cannot
   overtake a newer one. Every job has a time limit, and every action we use is named by its commit, because
   a version's tag can be moved to other code.

## Consequences
- What is live is a commit on `main` that passed its tests, and GitHub shows which one.
- Each deployment takes the link away for some seconds, also when only a document has changed. A claim in
  progress is taken up again.
- Whoever can push to `main` can run code on the server, and with it reach the server's secrets. Today that is
  the owner alone. With a second developer, `main` gets a required review.
- The jobs see a loss of accuracy on made-up claims, but not on the client's: the claims pack is not on GitHub,
  and Gemini costs money. `make eval` before the push stays the rule after a change to rules, prompts or fraud
  checks (AGENTS.md, section 7).
- It costs nothing more. GitHub gives a private repository about 2,000 free minutes a month and does not count
  them for a public one. In AWS only the stored images cost something: five versions, at most $0.08 a month.

## Alternatives considered
- **AWS CodePipeline and CodeBuild:** they can do the same. The tests would have to be written again in their
  format, and 100 build minutes a month are free instead of 2,000. They are the better choice for a client who
  does not let an outside service deploy into its AWS account.
- **A button instead of every push:** the link would change less often, but `main` and the live link would
  drift apart. The switch covers the weeks in which the link has to stay as it is.
- **A runner of our own, on the server or a laptop:** once the repository is public, a stranger's pull request
  could run code on that machine. The server also has only 2 GB of memory.
- **The server looks for new versions by itself:** no outside service would need any access. But it is one more
  program to look after, and GitHub would not show whether a version came up.
