# ADR-0013: One server and one Compose file, with the secrets kept outside it

- Status: accepted
- Date: 2026-12-23

## Context
The live link has to work without us until 31 Jan, on $120 of AWS credits, with the claims in India.
An insurer may want the same system on a machine of its own. The Gemini key costs money if it leaks,
and the test hook is open to the world, as the brief requires. So before deploying we had to settle
where the database runs, where secrets live, who may do what, and whether the system needs an admin.

## Decision
1. **One Compose file for both.** `infra/compose.yaml` runs the live link and an insurer's own server.
   They differ in `settings.env` and in where the secrets come from, not in code. There are two images:
   the application (API, worker, core sync, mock core) and the web server with the built workbench.
2. **PostgreSQL 17 on the same server, in a container.** Records, job queue and audit log are already
   one database (ADR-0002), so a decision and its message to the core are saved together or not at
   all. Its files are on a disk of their own. Every night the database is dumped (seven are kept) and
   the disk is copied (five are kept), and `./starr restore` has been practised.
3. **Secrets live in AWS Parameter Store, encrypted.** When the server starts it reads them with its
   own role into memory, never onto its disk. Each container gets only the secrets it needs, as files:
   the API gets the database's address and no key at all. On an insurer's machine the same files lie in
   a folder that only root can open. No secret is in git, in an image, in a setting or in a log.
4. **Each role has one job** (`infra/aws/`):

   | Role | Used by | May |
   |---|---|---|
   | setup | CloudFormation, for this stack only | make and change what the stack consists of |
   | deploy | the owner's sign-in, for an hour at a time | upload the two images, run commands on this server |
   | server | the server | read its secrets, fetch its images, be reached through Session Manager |
   | snapshots | AWS's snapshot service | copy the disk |

   There are no access keys and no SSH.
5. **As little as possible can be reached.** The firewall lets in web traffic only. Behind the web
   server, the API and the database are on a network without a way out, so even a hole in the API could
   not send claims away. Every container of ours runs without root rights and cannot change its files.
6. **No admin screen.** Accounts are made on the server: `./starr people add | password | block |
   unblock | list`. Each change is an audit event, and blocking somebody ends their session at once.
7. **A deployment that does not come up undoes itself.** Each version is a folder with its Compose
   file, settings and image versions. If the new one is not healthy, the one before is started again.
8. **It looks after itself.** Docker restarts what stops, a timer restarts what no longer answers, AWS
   restarts a server that hangs, and logs and memory have limits.

## Consequences
- One server is one point of failure. A deployment stops the link for some seconds. A broken server is
  replaced by one command, which keeps the data disk and the address (`live.py replace`).
- TLS ends on our server in Mumbai, with a certificate that Caddy gets and renews by itself. No other
  company sees a claim on its way.
- The address is a free name that contains the server's IP address (sslip.io). A domain of our own is
  one line in `live.py` and one DNS record.
- The system's own updates come with a new server from a newer image, by the same command, not by
  themselves.
- Whoever has root on the server can read everything on it. That is the owner alone, through
  Session Manager, and AWS logs each session.

## Alternatives considered
- **Amazon RDS for the database:** AWS would do backups and updates, for about $23 to 31 Jan, more than
  the server itself. It would also be something that an insurer's own server does not have. For
  production in the cloud it is the right step: only the database's address changes.
- **CloudFront in front of the server:** our first plan, and in the template at first. AWS refuses
  CloudFront to a new account until its support has verified it. Without it there is one part less.
- **Secrets Manager:** adds automatic rotation, for $0.40 a secret each month. Neither Gemini nor the
  core can rotate a key by itself, so we would pay for a feature that we cannot use.
- **A `.env` file on the server:** it would be in every disk copy, and all processes would see every
  secret.
- **An admin role in the workbench:** the brief does not ask for one, and an admin sign-in is the most
  valuable thing to attack on a public demo. Whoever creates accounts should also not be somebody who
  approves payments. In production the insurer's own sign-in replaces our accounts (ADR-0011).
- **Kubernetes, ECS:** made for many servers and many teams. We have one server, and an insurer's own
  team has to be able to run it.
