"""Print a policy wording's clause index, for pasting into its ruleset under `clauses:`.

uv run python scripts/clause_index.py data/raw/starr_claims_v1/policies/smart_policy_wording.pdf
"""

import hashlib
import json
import sys
from pathlib import Path

from claims_infra.documents.wording import clause_index, wording_lines


def main(pdf: Path) -> None:
    print(f"# {wording_lines(pdf)[0]}")
    print(f"# source: {pdf.name}, sha256 {hashlib.sha256(pdf.read_bytes()).hexdigest()}")
    print("clauses:")
    for clause_id, text in clause_index(pdf).items():
        print(f'  "{clause_id}": {json.dumps(text, ensure_ascii=False)}')


if __name__ == "__main__":
    main(Path(sys.argv[1]))
