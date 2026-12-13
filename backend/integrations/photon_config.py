"""Private, opt-in Photon configuration for the dedicated messaging listener."""

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parents[2] / ".recoup" / "sponsors" / "photon.json"
FIELDS = {
    "api_key": "PHOTON_API_KEY",
    "project_id": "PHOTON_PROJECT_ID",
    "peer_id": "PHOTON_PEER_ID",
    "agent_id": "PHOTON_AGENT_ID",
    "space_id": "PHOTON_SPACE_ID",
    "signing_secret": "PHOTON_WEBHOOK_SECRET",
}


@dataclass(frozen=True, slots=True, repr=False)
class PhotonConfig:
    api_key: str
    project_id: str
    peer_id: str
    agent_id: str
    space_id: str
    signing_secret: str


def _read_profile():
    try:
        fd = os.open(CONFIG_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, encoding="utf-8") as handle:
        mode = os.fstat(handle.fileno()).st_mode
        if not stat.S_ISREG(mode) or mode & 0o077:
            raise ValueError("A private regular file is required.")
        profile = json.load(handle)
        if not isinstance(profile, dict):
            raise ValueError("Expected a JSON object.")
        return profile


def _settings():
    enabled = os.environ.get("RECOUP_PHOTON_ENABLED") == "1"
    report = {"enabled": enabled, "configured": False, "missing_fields": [], "error": None}
    if not enabled:
        return None, report

    try:
        stored = {} if all(key in os.environ for key in FIELDS.values()) else _read_profile()
    except (ValueError, OSError):
        report["error"] = "Unable to read the private Photon profile. Check its JSON and file permissions."
        return None, report

    values = {}
    for field, env in FIELDS.items():
        value = os.environ.get(env, stored.get(env))
        if not isinstance(value, str) or not value.strip():
            report["missing_fields"].append(env)
        elif not re.fullmatch(r"[A-Za-z0-9_-]+" if field.endswith("_id") else r"[!-~]+", value):
            report["error"] = f"Invalid value for {env}."
        else:
            values[field] = value
    if report["missing_fields"] or report["error"]:
        return None, report
    if values["peer_id"] == values["agent_id"]:
        report["error"] = "PHOTON_PEER_ID and PHOTON_AGENT_ID must identify distinct users."
        return None, report
    report["configured"] = True
    return PhotonConfig(**values), report


def load_config() -> PhotonConfig | None:
    return _settings()[0]


def status() -> dict:
    """Report local configuration readiness without returning credentials or IDs."""
    return _settings()[1]
