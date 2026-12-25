# The live link on AWS (free plan, Mumbai)

The live link runs in a personal AWS account on the **free plan**, in `ap-south-1` (Mumbai) for
data residency. This page says how it is put together, how to deploy, what it costs against the
credits, and how access works. Why it is built this way: [ADR-0013](../adr/0013-one-server-one-compose-file-secrets-outside-it.md),
and for the releases [ADR-0014](../adr/0014-every-push-to-main-goes-live-after-the-tests.md).
Account details (ids, emails) stay out of the repo.

## What there is

Everything is described by `infra/aws/stack.yaml` and made by CloudFormation as one stack, `starr-live`:

| Part | What it is for |
|---|---|
| One t4g.small server, Amazon Linux 2023 | Runs `infra/compose.yaml`, like an insurer's own server |
| A data disk of 18 GB, encrypted | Database, documents, nightly dumps, the web server's certificate. It outlives the server, and it holds about 500 claims of 25 pages |
| A fixed address and a firewall | Web traffic only (ports 80 and 443). No SSH |
| Two image registries | The versions of the application; the last five are kept |
| Four small roles | One job each: set up, deploy, run, copy the disk. No access keys |
| GitHub as a sign-in | A job on GitHub may take the deploy role for an hour, if it runs for the branch `main` of this repository |
| A copy of the data disk every night at 03:00 | The last five are kept |
| An alarm | Restarts the server when its own check has failed for three minutes |
| A monthly budget of $20 | Mails the owner at 80%, and when the forecast is above it |

Outside the stack are the secrets in Parameter Store (`/starr/live/...`) and the role that CloudFormation
works with (`starr-live-setup`), because both have to be there before it.

## How to deploy

**Push to `main`.** GitHub runs all tests. When every one has passed, its job `deploy` puts that commit on the
live link ([ci.yml](../../.github/workflows/ci.yml)). When one fails, nothing changes and GitHub mails whoever pushed.
A pull request runs the tests and never deploys. After a change to rules, prompts or fraud checks run `make eval`
before the push: the claims pack is not on GitHub, so nothing there can see a loss of accuracy on it.

On 25 Dec a push was live after seven minutes: five for the checks, which run side by side, and two for the
deployment. The link itself was away for 15 seconds.

| When you want to | Do this |
|---|---|
| Keep the link as it is, for example while others test it | `gh variable set DEPLOY_ON_PUSH --body false`. The tests still run. `true` switches it on again. On the website: Settings, Secrets and variables, Actions, Variables |
| Go back to an older version | Revert the commit and push. Quicker: open the older run on GitHub and run its job `deploy` again: two minutes, without the tests. GitHub allows that for 30 days |
| Find out why a version did not come up | Read the job `deploy` on GitHub: it ends with what the server said. The version before is running again by then |

**From a laptop.** Sign in once with `aws login --profile personal/ansh`. Then:

| Step | Command | When |
|---|---|---|
| Make or change the AWS resources | `uv run python infra/aws/live.py create --alert-email <address>` | once, and after a change of `stack.yaml` |
| Build this folder and switch the server to it | `make deploy` | when GitHub is down, or to try a version that is not on `main` |
| Copy the Gemini key and the core's login from `.env` to AWS | `make live-secrets` | the owner, once and when one changes |
| Ask the running copy to score itself on the claims pack | `make eval-live URL=https://...` | after a change; costs about ₹0.45 a claim when models are on |

`make deploy` builds both images, uploads them, sends the Compose file, the scripts and the settings
(`infra/aws/live.env`) to the server and starts them. It ends when the address answers. If the new version
does not come up, the one before is started again and the command says so. GitHub runs the same command.

**To connect GitHub** (done once, on 24 Dec): `live.py create` makes AWS accept the passes that GitHub signs for this
repository. The address of the deploy role, an output of the stack, goes to GitHub as the secret
`AWS_DEPLOY_ROLE`, and the variable `DEPLOY_ON_PUSH` is set to `true`. The address is no key: without a pass for `main`
nobody can use it.

**Looking after it:** `uv run python infra/aws/live.py run status` runs a command of `./starr` on the
server (`status`, `logs worker`, `backup`, `restore <file>`, `people list`). `live.py shell` opens a
session there, for commands that ask something: `sudo /opt/starr/current/starr people add ...`.

**Known holes:** AWS scans both images at every upload. On 23 Dec its serious findings were all in Debian's own
packages inside the application image, and Debian had no fix for any of them yet (checked with Trivy). A new
`make deploy` after some weeks takes in what has been fixed: `docker pull python:3.12.16-slim-trixie` first.

**A new server,** for a newer system or because the old one is broken: name another Amazon Linux image in
`stack.yaml` (`ImageId`), then run `uv run python infra/aws/live.py replace`. It stops the old server, moves the
data disk and the address to a new one, and deploys this folder there.

**The end, after 31 Jan:** delete the stack in the console (take its termination protection off first),
then the last copy of the data disk under Snapshots, the four parameters under `/starr/live`, and the
role `starr-live-setup`.

## What happens when something breaks

Tried on the live server on 23 Dec, with nobody helping:

| What we broke | What happened |
|---|---|
| The worker is killed in the middle of a claim | Running again after 2 seconds. The claim is taken up again when its lease ends, and was finished after 131 seconds |
| The database is killed in the middle of a claim | Back within a second, nothing lost. The claim's second try finished after 19 seconds; the link never failed |
| The API and the worker freeze: they run, but do not answer | Noticed by their health checks and restarted. The link was away for 75 seconds, the claim finished after 128 |
| A version is deployed that cannot start (models on, no key) | Refused after half a minute; the version before was started again. The link was away for 35 seconds |
| AWS says that the server hangs (its alarm, set by hand) | AWS restarted the server; the link was back after 30 seconds |
| The whole server is replaced (`live.py replace`) | A new server with the same data, address and certificate; the link was away for 3 minutes |
| The database has to go back to its last backup (`run restore`) | Exactly the state of the backup, in 12 seconds |
| The core system is down when an officer decides (tried on the same containers on a laptop) | The decision is saved at once and was delivered 51 seconds after the core came back |
| A claim kills the worker every time (tried on a laptop on 26 Dec) | Given up after five tries: the workbench says that it could not be read. The next claim is read as usual |
| The disk is nearly full (tried on a laptop on 26 Dec, with a disk of 300 MB) | New claims are refused with the reason, and a claim that waited stayed in the queue. It was read 3 seconds after there was room again |

The first round was worse, and three things were changed because of it: a cut-off claim waited five minutes, a
frozen API was away for four and a half, and a worker that crashed at every start passed for a running one.

## What the free plan allows (checked 23 Dec 2026)

- **Credits:** $100 at sign-up, and up to $100 more for trying five services ($20 each: EC2,
  RDS, Lambda, Bedrock and Budgets). The account held $120 before the server was made, and holds $160
  since (23 Dec): starting the server and trying the budget brought $20 each.
- **No bill:** an account on the free plan isn't charged. When the credits or the period run out,
  AWS suspends it and keeps its data for 90 days.
- **Duration:** the free plan ends 6 months after the account was opened or when the credits run
  out, whichever comes first, and the account then closes unless it is upgraded to the paid plan.
  For us this is the main risk: **if the credits run out before 31 Jan, the live link dies.**
- **Services:** a subset is restricted on the free plan (anything that would use up the credits at
  once or needs hardware purchases); "always free" offers stay available.
- **Organizations trap:** enrolling a free-plan account in AWS Organizations moves it to the paid
  plan and forfeits the free-tier credits. So no Organizations, and no IAM Identity Center, which
  needs it.
- **EC2:** for accounts opened after 15 July 2025 the free-tier-eligible instance types are
  t3.micro, t3.small, t4g.micro, t4g.small, c7i-flex.large and m7i-flex.large (on 23 Dec our account
  also lists t8i.micro and t8i.small); their usage is paid from the credits.
- **Bedrock (22 Dec, the same on 23 Dec):** listed as available on both plans, but this account's Bedrock inference
  quotas are 0 and every model call is refused ("Operation not allowed"); a support case is open
  (ADR-0004). EC2 is not affected: the account may run 8 vCPUs of on-demand standard instances in
  Mumbai (the default is 5), and on 23 Dec AWS answered a dry run of starting our t4g.small with
  "Request would have succeeded".

Sources: [AWS Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/),
[Choosing a Free Tier plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html),
[Tracking EC2 Free Tier usage](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html).
Once signed in, `aws freetier get-account-plan-state` reports this account's plan, status,
remaining credits and expiry.

## Sizing and credit forecast

From 23 Dec to 31 Jan is about 940 hours. The hourly prices are from the AWS price list for
ap-south-1, read on 23 Dec. The totals include a 30 GB gp3 disk ($3.50) and one public IPv4 address
($0.005 an hour, $4.70).

| Option | vCPU / RAM | $ per hour | Total to 31 Jan | Verdict |
|---|---|---|---|---|
| t4g.small (Graviton, arm64) | 2 / 2 GiB | 0.0112 | $19 | **Chosen:** the cheapest option that fits with a swap file; same CPU architecture as the development Mac, so locally built images run as they are |
| t3.small (x86) | 2 / 2 GiB | 0.0224 | $29 | Fallback if an arm64 dependency fails |
| c7i-flex.large (x86) | 2 / 4 GiB | 0.0848 | $88 | The way out if 2 GiB proves too small: still within the credits |
| m7i-flex.large (x86) | 2 / 8 GiB | 0.1008 | $103 | Within the credits too, with little left |

Snapshots for backups add less than $1, and data out stays within the always-free allowance. **With
t4g.small that is about an eighth of the credits, then $14.60 a month if the server stays on.**

A t4g server is made for work that comes and goes. Its price covers 20% of each core on average; more than
that costs $0.04 per core and hour. Even if somebody kept both cores busy day and night until 31 Jan, that
would be $60 more, so $79 in all: the link cannot run out of credits before then.

Fitting in 2 GiB: one pipeline worker that reads two pages at a time, the core sync (a small second process,
34 MB on the development Mac), a small Postgres (`shared_buffers=128MB`) and a 2 GiB swap file.
Reading the pack's largest claims (6 pages) one at a time took at most about 620 MB on the
development Mac, Tesseract included. `WORKER_CONCURRENCY=1` suits two cores and also keeps claims in
the order received, so of two copies of a bill the later claim is the one flagged (ADR-0009).

**Measured on the server on 23 Dec,** with all 60 claims of the pack sent through the link one after another.
None failed, and both runs gave the same scores as on the development Mac:

| | OCR only, mock core | Gemini and the insurer's sandbox |
|---|---|---|
| Gold decisions, amounts | 16 of 20, 18 of 20 | 20 of 20, 20 of 20 |
| Fraud flags found, false alarms | 5 of 7, none | 7 of 7, none |
| Seconds a claim: average, slowest | 12.4, 20.4 | 17.2, 25.5 |
| Paid to Google | nothing | ₹26.90, ₹0.45 a claim |
| Most memory of the worker | 597 MB | 641 MB |

With Gemini, reading the pages takes 4.7 of the 17 seconds and the sandbox's answer 4.4; the rest is
downloading, drawing the pages and OCR. All parts together took about 900 MB, and the swap file was never
used. So 2 GiB is enough.

## Other places we looked at (23 Dec 2026)

Bedrock being blocked is no reason to leave: Bedrock serves models, EC2 serves the application, and
the pages are read by Gemini. The question was only where the server costs least. It has to be in
India (ADR-0004), have 2 GiB, and stay up until 31 Jan with nobody looking after it.

| Place | Server in India | Cost to 31 Jan | Verdict |
|---|---|---|---|
| **AWS free plan, t4g.small** | Mumbai | $0 ($19 of the credits) | **Stay:** nothing to pay, and no bill is possible |
| DigitalOcean, 2 GiB | Bangalore | about $16 ($12 a month with disk and address) | **Second choice**, if AWS ever refuses the server: the simplest to set up. We found no trial credit on its own price pages today |
| Oracle Cloud Always Free, 2 cores and 12 GB | Mumbai or Hyderabad, fixed at sign-up | $0 | No cheaper than the credits, and riskier: Oracle may take back a server whose processor, network and memory all stay under 20% for 7 days, as they would on a quiet demo, and its free servers can be out of stock |
| Google Cloud, e2-small, 2 GB | Mumbai | $0 with the $300 trial, else about $19 for the server alone | The trial is only for people who never paid Google Cloud, lasts 90 days and can't pay for Gemini. The always-free server is only in the US |
| Azure | Pune | $0 for 30 days, then paid | The $200 credit ends on day 30, before 31 Jan. The sizes that are free for a year have 1 GiB, too little for our stack |
| Hostinger, 4 GB | Not confirmed | ₹14,376 | The advertised ₹599 a month means paying two years upfront |
| Fly.io, 2 GB | Mumbai | at least $18 ($13.39 a month is the price in its cheapest regions) | Not cheaper; disk and address come on top |
| Render, Railway | None | | No Indian region |

The whole system is one Compose file on one Linux server. Changing our mind later
means building the images for the other server's processor and copying the database and the
documents, not changing code.

Sources: AWS price list API (`aws pricing get-products`);
[DigitalOcean Droplet pricing](https://www.digitalocean.com/pricing/droplets) and
[regions](https://docs.digitalocean.com/platform/regional-availability/);
[Oracle Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm);
[Google Cloud free trial](https://docs.cloud.google.com/free/docs/free-cloud-features) and a
[third-party price page for Mumbai](https://gcloud-compute.com/e2-small.html);
[Azure free services](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/create-free-services)
and [sizes](https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/general-purpose/bpsv2-series);
[Hostinger](https://www.hostinger.com/in/vps-hosting);
[Fly.io](https://docs.fly.io/about/pricing); [Render](https://render.com/docs/regions) and
[Railway](https://docs.railway.com/reference/regions) regions.

## Access without long-lived keys

- The root user has MFA and is not used day to day.
- The CLI uses `aws login` (AWS CLI 2.32 or later): the console session issues temporary
  credentials that refresh automatically, so no access keys are stored on disk. Profile
  `personal/ansh`, region `ap-south-1`. `live.py` names this profile in every call.
- AWS services do not accept this kind of sign-in when they act on its behalf (seen on 23 Dec with
  CloudFormation and Run Command). So CloudFormation has a role of its own, and a deployment takes on
  the deploy role for an hour. Both may do less than the owner.
- GitHub holds no AWS key either. It signs a pass for each job, and AWS exchanges it for an hour in the deploy
  role only if the pass names this repository, by its number, and the branch `main`. A pull request or another
  branch is refused. Tried on 24 Dec from another branch: the pass was genuine, and AWS turned it down.
- Nobody signs in to the server from outside: commands and sessions go through Systems Manager, and AWS
  logs each of them.
- The server answers questions about its role only to itself, with a session token (IMDSv2, one hop), so
  a container cannot get at the role. The test hook already refuses links to internal addresses; this
  also covers the gap its code names, a host name that changes its address between the check and the
  download.

## Guardrails

- A monthly budget of $20, counted before credits so that the real use is visible. AWS mails the owner at
  80% of it, and when it expects the month to end above it. It exists once `create` was given an address.
- Remaining credits checked with `aws freetier get-account-plan-state` before any phase adds
  resources.
- A monthly spend cap on the Gemini project (AI Studio, Spend). The test hook is open, as the brief
  requires, so anyone who finds the address can make us read pages, and Gemini is the one service
  that is paid in cash (₹0.45 a claim). Each of the three test logins can also ask 20 questions a day
  about claims (`CHAT_QUESTIONS_PER_DAY`). At ₹1.24 each on a claim of three or four pages (ADR-0016)
  that is about ₹75 a day if all three do, and more on long claims, because a question sends every page.
  Google says the cap can react about ten minutes late. Once it does, Gemini refuses the calls and the
  claims go on with OCR and the rules alone (ADR-0008).
- Never enrol in Organizations; never upgrade the plan without the owner's decision.
- Everything in `ap-south-1`.

## TLS

TLS ends on our own server: Caddy gets a certificate from Let's Encrypt for the server's name and
renews it by itself. The name is a free one from sslip.io that contains the server's fixed address, so
nobody has to look after a domain until 31 Jan. With a domain of our own, the name in `live.py` changes
and one DNS record is added.

The first plan was CloudFront in front of the server. On 23 Dec AWS refused: "Your account must be verified
before you can add new CloudFront resources", which only its support can do. Our own certificate has an
advantage besides: nobody between the officer and our server in Mumbai can read a claim.
