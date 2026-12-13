"""Read a provider key only when its server-side adapter is enabled."""
import json
import os
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[2] / ".recoup" / "sponsors"


def provider_key(provider):
    field = provider.upper() + "_API_KEY"
    if key := os.getenv(field):
        return key
    profile = DIRECTORY / (provider + ".json")
    if profile.is_symlink() or not profile.is_file() or profile.stat().st_mode & 0o077:
        return None
    values = json.loads(profile.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        return None
    value = values.get(field)
    return value if isinstance(value, str) and value.strip() else None
