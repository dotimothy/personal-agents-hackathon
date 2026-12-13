"""Configure and check the Recoup hackathon sponsor accounts."""

import argparse
import getpass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


CONFIG_DIR = Path(__file__).resolve().parents[1] / ".recoup" / "sponsors"
KEY_FIELDS = {
    "openai": ("OPENAI_API_KEY",),
    "notte": ("NOTTE_API_KEY",),
    "photon": ("PHOTON_API_KEY", "PHOTON_PROJECT_ID"),
    "traceroot": ("TRACEROOT_API_KEY",),
}
ENDPOINTS = {
    "openai": "https://api.openai.com/v1/models",
    "notte": "https://api.notte.cc/sessions?page=1&page_size=1",
    "photon": "https://api.photon.codes/v1/projects/{project}",
    "traceroot": "https://app.traceroot.ai/api/v1/public/whoami",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_credentials(provider):
    path = CONFIG_DIR / f"{provider}.json"
    stored = {}
    if path.exists():
        if path.stat().st_mode & 0o077:
            raise ValueError("Credential file permissions must be 0600.")
        stored = json.loads(path.read_text())
        if not isinstance(stored, dict):
            raise ValueError("Invalid credential file.")
    return {
        field: os.environ.get(field) or stored.get(field, "")
        for field in KEY_FIELDS[provider]
    }


def save_credentials(provider, credentials):
    CONFIG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=CONFIG_DIR, delete=False) as handle:
        temp_path = Path(handle.name)
    try:
        temp_path.write_text(json.dumps(credentials) + "\n")
        temp_path.replace(CONFIG_DIR / f"{provider}.json")
    finally:
        temp_path.unlink(missing_ok=True)


def check_api(provider, credentials):
    fields = KEY_FIELDS[provider]
    missing = [field for field in fields if not credentials.get(field)]
    if missing:
        status = "FAIL" if len(missing) < len(fields) else "SKIP"
        return status, f"Set {', '.join(missing)}."

    key = credentials[fields[0]]
    if not isinstance(key, str) or not re.fullmatch(r"[!-~]+", key):
        return "FAIL", "The API key must be a single ASCII token."
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    url = ENDPOINTS[provider]
    if provider == "photon":
        project = credentials["PHOTON_PROJECT_ID"]
        if not isinstance(project, str) or not re.fullmatch(r"pho_prj_[A-Za-z0-9_-]+", project):
            return "FAIL", "Use the pho_prj_ project ID from the Photon Beta dashboard."
        url = url.format(project=quote(project, safe=""))
        headers["Photon-Version"] = "2026-07-01"

    try:
        with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=8) as response:
            if response.headers.get_content_type() != "application/json":
                return "FAIL", "Provider returned a non-JSON response."
        return "PASS", "Read-only API access verified."
    except HTTPError as error:
        return "FAIL", f"Provider returned HTTP {error.code}."
    except (URLError, OSError):
        return "FAIL", "Network or TLS error reaching the provider."


def configure(provider):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        return "FAIL", "Run configure from an interactive terminal."
    fields = KEY_FIELDS[provider]
    key = getpass.getpass(f"{fields[0]} (Enter to skip): ").strip()
    if not key:
        return "SKIP", "Existing settings retained."
    credentials = {fields[0]: key}
    if provider == "photon":
        credentials["PHOTON_PROJECT_ID"] = input("PHOTON_PROJECT_ID: ").strip()
    status, detail = check_api(provider, credentials)
    if status == "PASS":
        save_credentials(provider, credentials)
        return status, f"{detail} Saved to .recoup/sponsors/{provider}.json."
    return status, f"{detail} Existing settings retained."


def check_smol():
    executable = shutil.which("smolvm")
    if not executable:
        return "SKIP", "Install smolvm using the steps in INTEGRATIONS.md."
    try:
        result = subprocess.run(
            [
                executable, "machine", "run", "--timeout", "30s",
                "-I", "docker.io/library/alpine:3.23", "--",
                "sh", "-c", 'test "$(uname -s)" = Linux',
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "FAIL", "Unable to complete the local microVM smoke test."
    if result.returncode:
        return "FAIL", "Local microVM smoke test failed. See INTEGRATIONS.md for the standalone command."
    return "PASS", "Booted a local Alpine microVM and verified its Linux kernel."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "check"))
    parser.add_argument("provider", nargs="?", choices=(*KEY_FIELDS, "smol"))
    args = parser.parse_args()
    if args.action == "configure" and args.provider == "smol":
        parser.error("smolvm runs locally without credentials. Use check smol.")

    providers = [args.provider] if args.provider else list(KEY_FIELDS)
    if args.action == "check" and args.provider is None:
        providers.append("smol")
    failed = False
    for provider in providers:
        try:
            if provider == "smol":
                status, detail = check_smol()
            elif args.action == "configure":
                status, detail = configure(provider)
            else:
                status, detail = check_api(provider, load_credentials(provider))
        except (OSError, ValueError, UnicodeError):
            status, detail = "FAIL", "Unable to read or write the private credential file."
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.", file=sys.stderr)
            return 130
        print(f"{status:4}  {provider:<10} {detail}", flush=True)
        failed |= status == "FAIL"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
