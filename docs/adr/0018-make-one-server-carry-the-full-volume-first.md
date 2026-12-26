# ADR-0018: Make one server carry the full volume before adding a second

- Status: accepted
- Date: 2026-12-26

## Context
Starr gets 40,000 claims a month, with 10 to 40 pages each. The pilot has five officers, and the live link holds
62 claims. The architecture document said that the API and the workers "scale out", and nobody had tried it. So we
did, on a laptop with made-up claims: a database with a month at full volume and one with a year (480,000 claims),
up to 400 officers who open, read and decide claims, long scans, workers that are killed, and a disk that fills up.

The design held. Taking a job out of the queue takes 1 ms with 952,000 old ones in the table. Three workers read 24
claims in 11 seconds and one in 21, each claim once. What did not hold were details that nobody notices with 62
claims:

| Under load | Before | Now |
|---|---|---|
| The queue page after a month, after a year | 6 s, about 2 minutes | 10 ms |
| The list of decided claims after a year | over 6 s | 20 ms |
| All metrics of 30 days after a year | about 8 s | 0.3 s |
| 400 officers at once: 95% of the answers come within | 3.3 s | 10 ms, at 161 requests a second |
| Memory of a worker that reads a scan of 40 pages, of the 1,000 MB it may use | 1,023 MB | 379 MB |
| A claim that takes its worker down every time | tried for ever | given up after five tries |
| 50 people sign in at once: the longest that somebody else waits | 2.6 s | 0.2 s |
| The disk fills up | new claims, until the database stops as well | no new claims while less than 2 GB are free |

## Decision
1. **A list reads only what it shows.** Claims and decisions are kept, so the tables only grow. Each order that a
   list or a metric needs has its index (migrations `0012` and `0014`). A page picks its 50 claims first and looks up
   what belongs to them afterwards. A test counts the rows that are read, because a slow query is not slow in a small
   database.
2. **A PDF is drawn page by page,** so its length does not matter for the memory. The images are the same, byte for
   byte.
3. **A try counts even if nobody could report it.** A worker that is killed cannot say that its job failed. So the
   next worker that gets the job looks whether that was the last of its tries, and then gives it up as after any other
   failure: the claim says that it could not be read, and an officer can have it read again.
4. **A password check holds nothing that others need.** It is slow on purpose. It has two threads of its own and no
   database connection. The number of wrong passwords is looked at again after each check, because a hundred guesses
   that come at once all passed the look before it.
5. **The last 2 GB of the disk are not for claims** (`STORAGE_KEEP_FREE_MB`). The database lies on the same disk. While
   less is free, an upload and the test hook answer 503 and say why, and the worker begins no claim, so those that wait
   stay in the queue instead of failing. Officers can go on deciding.
6. **More than this is not built now.** We know what gives out next, and that each step has one place in the code:

   | What gives out | The step | What it touches |
   |---|---|---|
   | Time to read. The live server takes 3.5 s a page, so 40,000 claims with 25 pages take 970 hours a month: five such servers in office hours, two around the clock | More workers, first on a larger server. The queue gives each claim to one of them | settings |
   | Disk. A page takes 1.4 MB, so such a month takes 1.4 TB | Documents in object storage, in Mumbai or at the insurer. A worker on a second server needs this too | one class beside `LocalStorage` |
   | One machine for the database and the workers | PostgreSQL on its own, for example Amazon RDS (ADR-0013) | its address |
   | One API process. This is far off: a hundred officers send a few requests a second | A second one | wrong passwords are counted in the database, not in memory (ADR-0011) |
   | The core. One delivery at a time, 4 s each, makes over 6,000 in a working day, three times the need | Several at once, the decisions of one claim still in order | the core sync |

## Consequences
- The numbers in the table are from a laptop. The server in Mumbai is slower. They show what grows with the number of
  claims and what does not.
- The hours for reading are an estimate from claims with five pages on average. The pilot will show the real number:
  `stage_runs` has the time of every step.
- The new indexes take 88 MB beside a year of claims (937 MB), and every new claim and decision has to keep them.
- A claim that takes its worker down is given up after about ten minutes, because each time its lease of two minutes
  has to end first.
- If a worker reads several claims at a time (the live one reads one), a claim that is read beside such a claim loses
  its tries as well. Then an officer has to press "Read it again".
- Of 50 people who sign in at the same moment, the last one waits longer than before: 8 seconds instead of 3 on the
  laptop, because two passwords are checked at a time and not ten. The live server has two cores and could not do more
  at a time anyway. Everybody else goes on working.
- A nearly full disk needs a person. The log says so, and the guide for operators says what to do.

## Alternatives considered
- **Build all the steps now:** object storage, RDS and a second server cost money every month, for a volume that a
  pilot with five officers does not have, and an insurer's own server would not have them.
- **Kafka, Kubernetes, one service for each task:** nothing that we measured asks for them, and a small team has to run
  the system.
- **Keep the lists in a cache, or in a table of their own:** it would hide a missing index. An officer would see a claim
  that a colleague has just decided, or we would have to keep a second truth in step with the first.
- **Give the worker more memory:** the server would have to be twice as large, only to hold pages that nobody looks at
  yet.
- **Delete old claims:** the insurer has to keep them, and the check for bills presented twice needs them.
