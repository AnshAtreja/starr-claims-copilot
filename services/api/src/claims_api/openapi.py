"""The API's schema as a file. The web app's types are generated from it, so a change here that the
web app does not know about fails its type check, not an officer's screen.

    uv run python -m claims_api.openapi        (part of `make web-types`)
"""

import json
from pathlib import Path

from claims_api.main import create_app

SCHEMA = Path(__file__).resolve().parents[4] / "apps" / "web" / "openapi.json"


def schema() -> str:
    return json.dumps(create_app().openapi(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    SCHEMA.write_text(schema(), encoding="utf-8")
