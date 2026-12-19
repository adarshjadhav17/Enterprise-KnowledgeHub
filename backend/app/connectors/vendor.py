"""Shared checks for offline vendor adapter preparation. No network calls."""
from collections.abc import Mapping

from pydantic import SecretStr


def require_fields(**fields: str | SecretStr) -> None:
    missing = []
    for name, value in fields.items():
        text = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not text.strip():
            missing.append(name.upper())
    if missing:
        raise ValueError("Missing " + ", ".join(missing))


def ids(raw: str, field: str) -> tuple[str, ...]:
    values = tuple(value.strip() for value in raw.split(","))
    if any(not value or any(c.isspace() for c in value) for value in values):
        raise ValueError(f"Expected comma-separated IDs in {field}")
    return tuple(dict.fromkeys(values))


def require_scope(scope: str, configured: tuple[str, ...]) -> None:
    if scope not in configured:
        raise ValueError("Record outside configured source scope")


def text_field(data: Mapping[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid vendor field {key}")
    return value
