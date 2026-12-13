"""Run recurring-payment discovery in an ephemeral, networkless smol machine."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from backend import discovery


def analyze(rows, as_of):
    if os.getenv("RECOUP_PROVIDERS") == "1":
        try:
            with TemporaryDirectory(prefix="recoup-smol-") as temp:
                workspace = Path(temp)
                shutil.copyfile(discovery.__file__, workspace / "discovery.py")
                (workspace / "input.json").write_text(json.dumps({"as_of": as_of.isoformat(), "rows": rows}))
                run = subprocess.run([
                    "smolvm", "machine", "run", "--timeout", "25s", "--no-workspace", "--seed-digest-ttl", "86400",
                    "-I", "docker.io/library/python:3.12-alpine", "-v", f"{workspace}:/scan:ro",
                    "--", "python", "/scan/discovery.py", "/scan/input.json",
                ], capture_output=True, text=True, check=True, timeout=40)
                result = json.loads(run.stdout)
                if isinstance(result, list) and all(isinstance(s, dict) and
                        {"account_id", "merchant", "monthly_cents"} <= s.keys() for s in result):
                    return result, "Recurring Payments Checked In smol"
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
        executor = "smol Unavailable · Local Analysis"
    else:
        executor = "Local Analysis"
    return discovery.monthly_payments(rows, as_of), executor
