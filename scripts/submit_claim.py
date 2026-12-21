"""Send one claim from the local claims pack to the eval hook and wait for its result.

    uv run python scripts/submit_claim.py CLM001 [--api http://localhost:8080]

Files are sent inline as base64: the hook downloads only from public addresses, so a local file
cannot be sent as a URL. Prints the final status JSON, and the gold fields when the claim is one
of the 20 gold claims. Needs the API (`make api`) and a worker (`make worker`) running.
"""

import argparse
import base64
import json
import sys
import time
from pathlib import Path

import httpx2

PACK = Path(__file__).resolve().parents[1] / "data" / "raw" / "starr_claims_v1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("claim_id")
    parser.add_argument("--api", default="http://localhost:8080")
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()

    index = {c["claim_id"]: c for c in json.loads((PACK / "claims_index.json").read_text())}
    claim = index.get(args.claim_id)
    if claim is None:
        print(f"{args.claim_id} is not in the claims pack", file=sys.stderr)
        return 2
    folder = PACK / "claims" / args.claim_id
    files = [
        {"name": name, "content": base64.b64encode((folder / name).read_bytes()).decode()}
        for name in claim["files"]
    ]
    body = {"claim_id": args.claim_id, "policy_number": claim["policy_number"],
            "files": files, "network": True}  # fmt: skip
    started = time.monotonic()
    with httpx2.Client(timeout=60, trust_env=False) as client:
        response = client.post(f"{args.api}/api/eval/claims", json=body)
        response.raise_for_status()
        status_url = response.json()["status_url"]
        print(f"queued: {status_url}")
        while True:
            status = client.get(status_url).json()
            if status["status"] in ("ready", "failed"):
                break
            if time.monotonic() - started > args.timeout:
                print("timed out waiting for the claim", file=sys.stderr)
                return 1
            time.sleep(1)
    print(f"{status['status']} after {time.monotonic() - started:.1f} s")
    print(json.dumps(status, indent=2, ensure_ascii=False))
    gold = {g["claim_id"]: g for g in json.loads((PACK / "gold_set_20.json").read_text())}
    if args.claim_id in gold:
        print("gold:", json.dumps(gold[args.claim_id], indent=2, ensure_ascii=False))
    return 0 if status["status"] == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
