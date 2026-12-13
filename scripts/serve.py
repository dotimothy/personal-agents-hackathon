"""Run the three loopback services together, stopping the group on failure."""

import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
LOCAL_HTTP = build_opener(ProxyHandler({}))


def wait_ready(process, url, log_path):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            with LOCAL_HTTP.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(0.2)
    raise RuntimeError(f"Service failed to become ready at {url}. See {log_path}")


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def serve():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Run the local fixture demo (default)")
    parser.add_argument("--demo", action="store_true", help="Use synthetic demo data (default)")
    parser.parse_args()
    os.chdir(ROOT)
    directory = Path(os.environ.get("RECOUP_DATA_DIR", ROOT / ".recoup")).resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    ports = [int(os.environ.get(key, default)) for key, default in [
        ("RECOUP_MERCHANT_PORT", 8001), ("RECOUP_API_PORT", 8000), ("RECOUP_WEB_PORT", 3000)
    ]]
    merchant_port, api_port, web_port = map(str, ports)
    if len(set(ports)) != 3 or any(not 1 <= port <= 65535 for port in ports):
        raise ValueError("Choose three distinct ports between 1 and 65535.")
    for port in ports:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    frontend = ROOT / "frontend"
    if not (frontend / ".next/BUILD_ID").is_file():
        raise RuntimeError("Frontend build missing. Run ./setup.sh --offline.")
    env = dict(os.environ, NEXT_TELEMETRY_DISABLED="1", RECOUP_API_PORT=api_port,
               RECOUP_MERCHANT_PORT=merchant_port, RECOUP_WEB_PORT=web_port)
    env.setdefault("RECOUP_DB_PATH", str(directory / "recoup.sqlite3"))
    env.setdefault("RECOUP_MERCHANT_DB_PATH", str(directory / "merchant.sqlite3"))
    uvicorn = [sys.executable, "-m", "uvicorn", "--host", "127.0.0.1", "--port"]
    services = [
        ("merchant", uvicorn + [merchant_port, "mock_merchants.app:app"], ROOT, merchant_port, "/health"),
        ("api", uvicorn + [api_port, "backend.api:app"], ROOT, api_port, "/ready"),
        ("dashboard", ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1",
                       "-p", web_port], frontend, web_port, "/"),
    ]
    with ExitStack() as stack:
        processes = []
        for name, command, cwd, port, path in services:
            log_path = directory / f"{name}.log"
            log = stack.enter_context(log_path.open("a"))
            process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=log)
            stack.callback(stop, process)
            wait_ready(process, f"http://127.0.0.1:{port}{path}", log_path)
            processes.append((name, process, log_path))
        print(f"Offline simulation ready at http://127.0.0.1:{web_port}\nLogs and demo state in {directory}", flush=True)
        while True:
            for name, process, log_path in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} stopped. See {log_path}")
            time.sleep(0.4)


def terminate(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, terminate)
    try:
        serve()
    except KeyboardInterrupt:
        pass
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(str(exc))
