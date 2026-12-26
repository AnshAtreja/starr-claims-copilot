# Installing the copilot on an insurer's own server

The same Compose file runs the live link and an insurer's own server (ADR-0013). This page is for the
person who installs and looks after it. It takes about ten minutes.

## What you need

- A Linux server with 2 processor cores and 4 GB of memory. 2 GB is enough for a trial.
- Disk for the documents: a page takes about 1.4 MB. 150 claims a day with 25 pages each take 5 GB a day, so
  120 GB hold a pilot of a month. 30 GB are enough for a trial.
- Docker Engine 25 or newer with the Compose plugin.
- The address of the core system, with a user name and password for the copilot.
- A host name for the workbench, for example `claims.example.in`.
- Only if a model shall read the pages: a key for Google's Gemini API.

## Install

On a server that can reach the internet, from a copy of this repo:

```bash
make images
```

```bash
cd infra && ./starr install
```

`install` makes `settings.env`, a random database password and the folders, asks for the Gemini key and
the core's login (what you type is not shown), and starts everything. Then add the first person; it
asks for a password of at least 12 characters:

```bash
./starr people add meera "Meera Rao" --role supervisor
```

A server without internet access gets the images as a file. Build them on another machine with the same
kind of processor, and copy the file and the folder `infra/` to the server:

```bash
docker save starr-copilot-app starr-copilot-web postgres:17.12-alpine | gzip > starr-images.tar.gz
```

```bash
docker load --input starr-images.tar.gz
```

## Settings to look at first

They are in `infra/settings.env`, each with its explanation. Change them there, then run `./starr up`.

| Setting | What to put |
|---|---|
| `SITE_ADDRESS` | The host name, and the web server gets a certificate by itself. Or `:80` when your load balancer does TLS |
| `PUBLIC_BASE_URL` | The address as people type it, with `https://` |
| `CORE_SOAP_URL` | The core system's address |
| `EXTRACT_WITH_MODEL` | `false`: no page leaves the building. `true`: Gemini reads the pages and answers officers' questions about a claim |
| `CHAT_QUESTIONS_PER_DAY` | How many questions one person may ask in 24 hours. `0`: the pages are read by Gemini, but nobody can ask |
| `DATA_DIR` | Where the database, the documents and the backups are kept |

To try it without your core system, set `CORE_USE_MOCK=true` and `COMPOSE_PROFILES=mock`.

**What leaves the server.** With `EXTRACT_WITH_MODEL=false`, only the questions to your core system. OCR
then reads the pages on the server, and officers settle more claims by hand: on the client's 20 gold
claims it decides 16 the way the client did and sends the other 4 to an officer. With a model, page
images also go to Google, once when a claim is read and again with each question about it; ADR-0004 says
what has to be settled first for real claims.

## Looking after it

| Task | Command |
|---|---|
| What is running | `./starr status` |
| Follow the logs, of all parts or of one | `./starr logs`, `./starr logs worker` |
| People: new password, no more access, access again | `./starr people password meera`, `block`, `unblock`, `list` |
| Save the database now | `./starr backup` |
| Put a saved database back | `./starr restore starr-2026-12-23-0230.dump` |
| A new secret | write it into its file in `secrets/`, then `./starr restart` |
| A new version | load or build the new images, then `./starr up` |

- **Backups:** the database is saved every night at 02:30 into `DATA_DIR/backups`, and a week is kept.
  They are on the same disk, so **copy `DATA_DIR` to another machine every night** with your own backup
  tool. The documents are files in `DATA_DIR/documents`.
- **A restore** loads the saved database beside the present one and swaps them at the end. If loading
  fails, nothing has changed. The replaced database stays as `starr_replaced` until the next restore.
- **Is it well?** `GET /healthz` answers 200 while the API runs, and `GET /api/eval/claims/` with a UUID that no claim has
  answers 404 while it can also reach the database (with the test hook switched on). Point your monitoring
  at them. Docker starts a part that stops again. A part that runs but no longer answers shows as
  `unhealthy` in `./starr status`; to have such a part restarted too, run this every minute (cron):
  `docker ps -q --filter health=unhealthy | xargs -r docker restart -t 10`.
- **Watch the free disk space** with your monitoring. With less than 2 GB free the copilot takes no new claims, so
  that the database, which is on the same disk, does not stop. An upload is then refused with the reason,
  `./starr logs worker` says `disk_nearly_full_jobs_wait`, and officers can go on deciding. Make room or enlarge the
  disk, and the claims that wait are read by themselves. `STORAGE_KEEP_FREE_MB` in `settings.env` changes the limit.
- **Every night at 01:30** the copilot compares the last week's decisions with the core and logs what
  differs.
- **Accounts:** there is no admin screen. Whoever may run commands on the server may add people, and
  every change is in the audit log (ADR-0013). Your own sign-in can take over later.

## When an officer needs your help

The page tells an officer what they can do themselves, for example ask for a new copy of a damaged file. The
program's own error is not on the page. It is here:

| The officer reads | Where the cause is | After it is fixed |
|---|---|---|
| "Something went wrong while this claim was being read" | the claim's error (first command below) | The officer presses "Read it again" |
| "The core system did not take it, and we have stopped trying" | the claim's error, and `./starr logs core-sync` | Nothing to do: the comparison at 01:30 sends the last week's decisions that the core does not have. The second command does it at once |
| "The AI service did not answer" | how the last calls ended (third command). Often it is the key, or the spending limit at the provider | Officers can have the claims read again that were read without it |
| "The server does not answer" | `./starr status` | The page fills itself in |

```bash
docker compose --env-file settings.env exec db psql --username starr --command "select created_at, status, error from claims where external_id = 'CLM-1042'"
```

```bash
docker compose --env-file settings.env exec reconcile python -m claims_worker.reconcile
```

```bash
docker compose --env-file settings.env exec db psql --username starr --command "select created_at, task, model, outcome, detail from llm_calls order by id desc limit 10"
```

## Who has looked at a claim

The claim's history says who decided and changed what. Who only looked at it is in a log of its own:

```bash
docker compose --env-file settings.env exec db psql --username starr --command "select l.at, u.name from access_log l join users u on u.id = l.user_id join claims c on c.id = l.claim_id where c.external_id = 'CLM-1042' order by l.at"
```

## How it is protected

- Only the web server can be reached, on ports 80 and 443. Close all others in your firewall.
- The API and the database are on a network without a way out. Only the worker, the core sync and the
  nightly comparison may call other systems.
- Each part gets only the secrets it needs, as files. None is in a setting, an image or a log.
- Our containers run without root rights and cannot change their own files.
