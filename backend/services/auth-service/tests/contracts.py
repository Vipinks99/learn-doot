"""Validate emitted events against backend/shared/event-contracts schemas."""

import json
from functools import cache
from pathlib import Path

import jsonschema

SCHEMAS = Path(__file__).resolve().parents[2].parent / "shared" / "event-contracts" / "schemas"


@cache
def _schema(relative: str) -> dict:
    return json.loads((SCHEMAS / relative).read_text())


def assert_valid_event(envelope: dict) -> None:
    checker = jsonschema.FormatChecker()
    jsonschema.validate(envelope, _schema("envelope.v1.schema.json"), format_checker=checker)
    domain, name = envelope["event_type"].split(".", 1)
    data_schema = _schema(f"{domain}/{name}.v{envelope['event_version']}.schema.json")
    jsonschema.validate(envelope["data"], data_schema, format_checker=checker)
