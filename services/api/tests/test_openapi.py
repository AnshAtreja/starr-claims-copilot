"""The web app and the API agree on the contract between them."""

from claims_api.openapi import SCHEMA, schema


def test_the_web_app_has_the_current_schema() -> None:
    assert SCHEMA.read_text(encoding="utf-8") == schema(), "run `make web-types`"
