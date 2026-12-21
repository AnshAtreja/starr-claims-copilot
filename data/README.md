# Data

The claims pack (60 claims, 3 policy wordings, the 20-claim gold set) is **not committed**:
claim documents never go into git, even synthetic ones.

- `make data` downloads the pack from the URL in the brief into `data/raw/starr_claims_v1/` and
  verifies every file against `manifest.sha256`.
- `make data FROM=~/Downloads/starr_claims_v1` copies a copy you already downloaded instead.

`data/raw/` and `data/work/` are gitignored. Evals refuse to run when the manifest check fails,
so every reported number is tied to exactly these files.
