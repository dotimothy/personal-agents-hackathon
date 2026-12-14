"""Run the three loopback services together, stopping the group on failure."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from tempfile import TemporaryDirectory, mkdtemp
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
LOCAL_HTTP = build_opener(ProxyHandler({}))


class SessionStartupError(RuntimeError):
    pass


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


def fresh_demo_environment(base=None):
    base = Path(base or os.getenv("RECOUP_DATA_DIR", ROOT / ".recoup" / "demos")).expanduser().resolve()
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="demo-", dir=base))
    return {
        "RECOUP_DATA_DIR": str(directory),
        "RECOUP_DB_PATH": str(directory / "recoup.sqlite3"),
        "RECOUP_MERCHANT_DB_PATH": str(directory / "merchant.sqlite3"),
        "RECOUP_DEMO_WAIT": "1",
    }


def demo_frontend(source, directory):
    """Keep a running demo's pages and assets on the same production build."""
    build_id = (source / ".next" / "BUILD_ID").read_text()
    # A host restart may reuse the database after a newer dashboard is built.
    version = hashlib.sha256(build_id.encode()).hexdigest()[:16]
    destination = directory / ("frontend-" + version)
    manifest = Path(".next/server/preview-props.json")
    if (destination / manifest).is_file() and (destination / ".next/BUILD_ID").is_file():
        return destination
    with TemporaryDirectory(prefix=".frontend-", dir=directory) as temp:
        staged = Path(temp) / "frontend"
        staged.mkdir()
        shutil.copytree(source / ".next", staged / ".next",
                        ignore=shutil.ignore_patterns("cache", "dev", "trace", "diagnostics"))
        shutil.copytree(source / "public", staged / "public")
        for name in ("next.config.mjs", "package.json"):
            shutil.copyfile(source / name, staged / name)
        (staged / "node_modules").symlink_to((source / "node_modules").resolve(), target_is_directory=True)
        if not (staged / manifest).is_file() or (source / ".next" / "BUILD_ID").read_text() != build_id:
            raise RuntimeError("The dashboard build changed during setup. Restart the demo after the build finishes.")
        if destination.exists():
            # Preserve an incomplete snapshot if a previous copy overlapped a build.
            destination.rename(directory / (destination.name + "-incomplete-" + str(time.time_ns())))
        staged.replace(destination)
    return destination


def serve():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--photon", action="store_true", help="Enable Photon messaging for the synthetic demo")
    modes.add_argument("--offline", action="store_true", help="Run the local fixture demo (default)")
    parser.add_argument("--demo", action="store_true", help="Start a fresh session and wait for a savings request")
    parser.add_argument("--providers", action="store_true", help="Enable configured Notte and TraceRoot scan adapters")
    args = parser.parse_args()
    if args.offline and args.providers:
        parser.error("--offline and --providers cannot be used together")
    binding = ""
    os.chdir(ROOT)
    if args.demo:
        os.environ.update(fresh_demo_environment())
    directory = Path(os.environ.get("RECOUP_DATA_DIR", ROOT / ".recoup")).resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    ports = [int(os.environ.get(key, default)) for key, default in [
        ("RECOUP_MERCHANT_PORT", 8001), ("RECOUP_API_PORT", 8000), ("RECOUP_WEB_PORT", 3000)
    ]]
    merchant_port, api_port, web_port = map(str, ports)
    if args.photon:
        sys.path.insert(0, str(ROOT))
        from backend.integrations.photon_config import load_config, status
        os.environ["RECOUP_PHOTON_ENABLED"] = "1"
        config = load_config()
        if not config:
            details = status()
            missing = ", ".join(details["missing_fields"])
            raise ValueError("Photon configuration incomplete. " + (missing or details["error"] or "Check the profile.") + " See PHOTON.md.")
        from backend.integrations.photon_gateway import identity
        binding = identity(config)
        ports.append(int(os.environ.get("RECOUP_PHOTON_PORT", 8002)))
    if len(set(ports)) != len(ports) or any(not 1 <= port <= 65535 for port in ports):
        raise ValueError("Choose distinct service ports between 1 and 65535.")
    for port in ports:
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))
    source = ROOT / "frontend"
    if not (source / ".next/BUILD_ID").is_file():
        raise RuntimeError("Frontend build missing. Run ./setup.sh --offline.")
    env = dict(os.environ, NEXT_TELEMETRY_DISABLED="1", RECOUP_API_PORT=api_port,
               RECOUP_MERCHANT_PORT=merchant_port, RECOUP_WEB_PORT=web_port, RECOUP_PHOTON_ENABLED="1" if args.photon else "0")
    env.update(RECOUP_PHOTON_SYNC_HISTORY="1" if args.photon else "0",
               RECOUP_OPENAI_ENABLED="1" if args.photon or args.providers else "0",
               RECOUP_PROVIDERS="1" if args.providers else "0", RECOUP_PHOTON_BINDING=binding)
    env.setdefault("RECOUP_DB_PATH", str(directory / "recoup.sqlite3"))
    env.setdefault("RECOUP_MERCHANT_DB_PATH", str(directory / "merchant.sqlite3"))
    frontend = demo_frontend(source, directory) if env.get("RECOUP_DEMO_WAIT") == "1" else source
    if env.get("RECOUP_DEMO_WAIT") != "1":
        run_session(args, ports, env, directory, frontend)
        return

    previous = None
    # The demo.sh parent handles its first invitation and waits for acceptance.
    # Direct launches and dashboard restarts initialize their own session.
    invite_on_ready = env.get("RECOUP_PARENT_INVITES") != "1"
    while True:
        try:
            run_session(args, ports, env, directory, frontend, invite_on_ready=invite_on_ready)
        except SessionStartupError:
            if previous is None:
                raise
            print("The fresh demo could not start. Restoring the preceding session.", file=sys.stderr, flush=True)
            env, directory, frontend = previous
            previous = None
            invite_on_ready = False
            continue
        invite_on_ready = False
        previous = env, directory, frontend
        try:
            fresh = fresh_demo_environment(directory.parent)
            new_directory = Path(fresh["RECOUP_DATA_DIR"])
            new_frontend = demo_frontend(source, new_directory)
        except (RuntimeError, OSError):
            print("The fresh demo could not be prepared. Restoring the preceding session.", file=sys.stderr, flush=True)
            previous = None
        else:
            env, directory, frontend = dict(env, **fresh), new_directory, new_frontend
            invite_on_ready = True


def run_session(args, ports, env, directory, frontend, *, invite_on_ready=False):
    merchant_port, api_port, web_port = map(str, ports[:3])
    restart = None
    if env.get("RECOUP_DEMO_WAIT") == "1":
        restart = directory / "restart.request"
        restart.unlink(missing_ok=True)
        env = dict(env, RECOUP_DEMO_RESTART_FILE=str(restart))
    uvicorn = [sys.executable, "-m", "uvicorn", "--host", "127.0.0.1", "--port"]
    services = [
        ("merchant", uvicorn + [merchant_port, "mock_merchants.app:app"], ROOT, merchant_port, "/health"),
        ("api", uvicorn + [api_port, "backend.api:app"], ROOT, api_port, "/ready"),
        ("dashboard", ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1",
                       "-p", web_port], frontend, web_port, "/"),
    ]
    if args.photon:
        port = str(ports[-1])
        services.append(("photon", uvicorn + [port, "backend.integrations.photon_gateway:app"],
                         ROOT, port, "/health"))
    local_env = {key: value for key, value in env.items() if not key.startswith("PHOTON_")}
    with ExitStack() as stack:
        processes = []
        try:
            for name, command, cwd, port, path in services:
                log_path = directory / f"{name}.log"
                log = stack.enter_context(log_path.open("a"))
                child_env = env if name == "photon" else local_env
                if name not in {"api", "photon"} or env["RECOUP_OPENAI_ENABLED"] != "1":
                    child_env = {k: v for k, v in child_env.items() if not k.startswith("OPENAI_")}
                if name != "api" or not args.providers:
                    child_env = {k: v for k, v in child_env.items() if not k.startswith(("NOTTE_", "TRACEROOT_"))}
                process = subprocess.Popen(command, cwd=cwd, env=child_env, stdout=log, stderr=log)
                stack.callback(stop, process)
                wait_ready(process, f"http://127.0.0.1:{port}{path}", log_path)
                processes.append((name, process, log_path))
        except (OSError, RuntimeError) as error:
            raise SessionStartupError(str(error)) from error
        mode = "Photon messaging with synthetic merchants" if args.photon else ("Provider-enabled simulation" if args.providers else "Offline simulation")
        print(f"{mode} ready at http://127.0.0.1:{web_port}\nLogs and demo state in {directory}", flush=True)
        if invite_on_ready:
            log = stack.enter_context((directory / "intro.log").open("a"))
            introduction = subprocess.Popen([sys.executable, "-m", "scripts.demo", "--queue-intro"],
                                            cwd=ROOT, env=env, stdout=log, stderr=log)
            stack.callback(stop, introduction)
        while True:
            if restart and restart.exists():
                time.sleep(0.4)  # Let the dashboard receive its restart acknowledgment.
                return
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
