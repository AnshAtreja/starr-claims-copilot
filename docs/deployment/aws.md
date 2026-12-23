# Deployment on AWS (free plan, Mumbai)

The live link runs in a personal AWS account on the **free plan**, in `ap-south-1` (Mumbai) for
data residency. This page records what that plan allows, what the deployment costs against its
credits, and how access works. Account details (ids, emails) stay out of the repo.

## What the free plan allows (checked 22 Dec 2026)

- **Credits:** $100 at sign-up, and up to $100 more for trying five services ($20 each: EC2,
  RDS, Lambda, Bedrock and Budgets). Our deployment earns the EC2 and Budgets ones anyway.
- **Duration:** the free plan ends 6 months after the account was opened or when the credits run
  out, whichever comes first, and the account then closes unless it is upgraded to the paid plan.
  For us this is the main risk: **if the credits run out before 31 Jan, the live link dies.**
- **Services:** a subset is restricted on the free plan (anything that would use up the credits at
  once or needs hardware purchases); "always free" offers stay available.
- **Organizations trap:** enrolling a free-plan account in AWS Organizations moves it to the paid
  plan and forfeits the free-tier credits. So no Organizations, and no IAM Identity Center, which
  needs it.
- **EC2:** for accounts opened after 15 July 2025 the free-tier-eligible instance types are
  t3.micro, t3.small, t4g.micro, t4g.small, c7i-flex.large and m7i-flex.large; their usage is paid
  from the credits.
- **Bedrock (22 Dec):** listed as available on both plans, but this account's Bedrock inference
  quotas are 0 and every model call is refused ("Operation not allowed"); a support case is open
  (ADR-0004). EC2 is not affected: the account may run 8 vCPUs of on-demand standard instances in
  Mumbai (the default is 5).

Sources: [AWS Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/),
[Choosing a Free Tier plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html),
[Tracking EC2 Free Tier usage](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html).
Once signed in, `aws freetier get-account-plan-state` reports this account's plan, status,
remaining credits and expiry.

## Sizing and credit forecast

From 22 Dec to 31 Jan is about 41 days, roughly 1,000 instance-hours. Hourly prices for
ap-south-1 are approximate (third-party listings); confirm them with the AWS price list before
launch.

| Option | vCPU / RAM | ~$ per hour | Instance cost to 31 Jan | Verdict |
|---|---|---|---|---|
| t4g.small (Graviton, arm64) | 2 / 2 GiB | 0.011 | ~$11 | **Chosen:** the cheapest option that fits with a swap file; same CPU architecture as the development Mac, so locally built images run as they are |
| t3.small (x86) | 2 / 2 GiB | 0.022 | ~$22 | Fallback if an arm64 dependency fails |
| c7i-flex.large | 2 / 4 GiB | 0.085 | ~$85 | Too close to the credit limit |
| m7i-flex.large | 2 / 8 GiB | 0.10 | ~$100 | Would use up the credits and close the account |

Other costs over the period: a 30 GB gp3 volume (about $4), one public IPv4 address
($0.005 an hour, about $5) and EBS snapshots for backups (under $1). Data out stays within the
always-free allowance. **Total with t4g.small: about $21, roughly a fifth of the credits.**

Fitting in 2 GiB: one pipeline worker with OCR concurrency 1, the core sync (a small second process,
34 MB on the development Mac), a small Postgres (`shared_buffers=128MB`) and a 2 GiB swap file. We
measure memory under the eval load before deciding on anything bigger. `WORKER_CONCURRENCY=1` suits
two cores and also keeps claims in the order received, so of two copies of a bill the later claim is
the one flagged (ADR-0009).

## Access without long-lived keys

- The root user has MFA and is not used day to day.
- The owner signs in to the console as an IAM user with MFA.
- The CLI uses `aws login` (AWS CLI 2.32 or later): the console session issues temporary
  credentials that refresh automatically, so no access keys are stored on disk. Profile
  `personal/ansh`, region `ap-south-1`.
- Planned: the instance gets an IAM role for SSM Session Manager, so no SSH port is open.

## Guardrails

- A cost budget with email alerts at 50%, 80% and 100% of the forecast, counting usage before
  credits so the real burn rate is visible.
- Remaining credits checked with `aws freetier get-account-plan-state` before any phase adds
  resources.
- Never enrol in Organizations; never upgrade the plan without the owner's decision.
- Everything in `ap-south-1`.

## TLS (decided in Phase 7)

- **Caddy with Let's Encrypt** on a domain we control: TLS ends on our instance; needs a domain.
- **CloudFront in front of the instance:** a free `*.cloudfront.net` HTTPS address within
  CloudFront's free allowance, with the instance accepting traffic only from CloudFront; TLS ends
  at the CloudFront edge, and API responses are not cached.
