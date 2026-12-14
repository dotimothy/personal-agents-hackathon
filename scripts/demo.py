"""Launch the messaging demo and invite the linked participant to start a savings run."""
import argparse
import http.client
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from backend import auto_mode, card_chat, discovery, free_trials, savings_activity, store
from backend.integrations import openai_chat, photon_config, photon_gateway, photon_protocol
from scripts.serve import LOCAL_HTTP, ROOT, fresh_demo_environment, stop, wait_ready


def photon_read(config, resource):
    conn = http.client.HTTPSConnection("api.photon.codes", timeout=6)
    try:
        conn.request("GET", f"/v1/projects/{config.project_id}/{resource}", headers={
            "Authorization": "Bearer " + config.api_key, "Photon-Version": photon_protocol.VERSION})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Photon could not verify the recipient (HTTP {response.status}).")
        return json.loads(response.read(65536))
    finally:
        conn.close()


def verify_recipient(config, phone, read=photon_read):
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValueError("Use an international phone number including its country code.")
    space = read(config, f"spaces/{config.space_id}")
    peer = read(config, f"spaces/{config.space_id}/participants/{config.peer_id}")
    platform = space.get("platform")
    if (space.get("id") != config.space_id or space.get("projectId") != config.project_id
            or space.get("kind") != "direct" or platform not in {"sms", "imessage", "whatsapp", "whatsapp_business"}
            or (space.get("participantIds") and set(space["participantIds"]) != {config.agent_id, config.peer_id})
            or peer.get("id") != config.peer_id or peer.get("projectId") != config.project_id
            or peer.get("kind") != "human" or peer.get("platform") != platform or peer.get("handle") != phone):
        raise ValueError("The requested number does not match the linked Photon direct conversation. See PHOTON.md.")
    return platform


def transaction_message(rows, invitation=None, trials=()):
    by_id = {trial["source_id"]:trial for trial in trials}
    rows = discovery.largest_transactions(rows)
    heading = f"Hi, it’s Recoup. Here are your {len(rows)} largest demo charges."
    lines = []
    for row in rows:
        value = card_chat.money(row["amount_cents"])
        if row["currency"] != "USD":
            value = row["currency"] + " " + value.replace("$", "")
        line = f"{row['posted_on']} · {row['merchant']} · {value}"
        trial = by_id.get(row["source_id"]) if by_id else None
        if trial:
            line += f" · Free trial ends {trial['ends_on']}, then {card_chat.money(trial['monthly_cents'])}/month"
        lines.append(line)
    if invitation:
        return invitation.replace("[[LEDGER]]", "\n".join(lines) or "No transactions recorded.")
    return "\n".join([heading, *lines, "", "Reply “save me money” and I’ll start checking your bills. You can follow the run on the Saving Board. Moving today? Reply “San José” to review old home services for cancellation."])


def enqueue(config, message, *, auto_approve=None):
    binding = photon_gateway.identity(config)
    with store.database(write=True) as db:
        if (store.current(db)["status"] != "waiting" or savings_activity.latest(db) is not None
                or auto_mode.state(db)["enabled"]):
            raise RuntimeError("Start a fresh demo before sending the invitation.")
        pending = db.execute("""SELECT message_id FROM photon_replies WHERE binding=? AND message_id LIKE 'demo-start:%'
                                ORDER BY reply_id DESC LIMIT 1""", (binding,)).fetchone()
        store.set_demo_auto_approve(db, store.demo_auto_approve(db) if auto_approve is None else auto_approve)
        if pending:
            return pending[0]
        key = "demo-start:" + uuid4().hex
        message_id = store.message(db, "assistant", message)
        db.execute("INSERT INTO photon_replies(binding,event_id,message_id,reply_id) VALUES(?,?,?,?)",
                   (binding, key, key, message_id))
        store.event(db, "message.created", {"message_id": message_id, "channel": "photon"})
        return key


def compose(*, offline=False):
    with store.database() as db:
        rows = list(discovery.transactions(db, store.USER))
        trials = free_trials.snapshot(db)
    invitation = None if offline else openai_chat.demo_invitation(min(10, len(rows)))
    message = transaction_message(rows, invitation, trials)
    host_file = ROOT / ".recoup/dashboard-public-hostname"
    if not offline and host_file.is_file():
        host = host_file.read_text().strip()
        if re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", host):
            message += f"\n\nTransactions and example vendor sites: https://{host}/?view=transactions"
    return message


def ready(url):
    try:
        with LOCAL_HTTP.open(url, timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--preview", action="store_true", help="Verify the recipient and print the message without sending")
    actions.add_argument("--queue-intro", action="store_true", help="Queue the introduction in the running fresh demo")
    args = parser.parse_args()
    if args.queue_intro and (os.getenv("RECOUP_DEMO_WAIT") != "1" or not os.getenv("RECOUP_DB_PATH")):
        raise RuntimeError("The launcher must select a fresh demo session before queuing the introduction.")
    try:
        run_demo(args)
    except (OSError, http.client.HTTPException, sqlite3.Error, ValueError, RuntimeError):
        if args.queue_intro:
            with store.database(write=True) as db:
                store.event(db, "demo.invitation_unavailable")
        raise


def run_demo(args):
    if args.queue_intro:
        # A launcher can resume the same database after either the intro or
        # the participant's first request. Neither requires another greeting.
        with store.database() as db:
            if db.execute("SELECT 1 FROM messages LIMIT 1").fetchone():
                return
        if os.getenv("RECOUP_PHOTON_ENABLED") == "0":
            message = compose(offline=True)
            with store.database(write=True) as db:
                if not db.execute("SELECT 1 FROM messages LIMIT 1").fetchone():
                    message_id = store.message(db, "assistant", message)
                    store.event(db, "message.created", {"message_id": message_id, "channel": "web"})
            print("Demo introduction added to dashboard chat.", flush=True)
            return
    os.environ["RECOUP_PHOTON_ENABLED"] = "1"
    config = photon_config.load_config()
    if not config:
        raise ValueError("Complete the private Photon configuration in PHOTON.md.")
    recipient_file = ROOT / ".recoup/demo-recipient"
    phone = os.getenv("RECOUP_DEMO_RECIPIENT") or (recipient_file.read_text().strip() if recipient_file.exists() else "")
    platform = verify_recipient(config, phone)
    if args.preview:
        directory = Path(os.getenv("RECOUP_DATA_DIR", ROOT / ".recoup"))
        os.environ.setdefault("RECOUP_DB_PATH", str(directory / "recoup.sqlite3"))
        print(compose())
        return

    web = "http://127.0.0.1:" + os.getenv("RECOUP_WEB_PORT", "3000")
    gateway = "http://127.0.0.1:" + os.getenv("RECOUP_PHOTON_PORT", "8002") + "/health"
    launcher = None
    try:
        if not ready(gateway):
            if args.queue_intro:
                raise RuntimeError("The fresh demo gateway is unavailable.")
            os.environ.update(fresh_demo_environment())
            directory = Path(os.environ["RECOUP_DATA_DIR"])
            launcher = subprocess.Popen([sys.executable, "scripts/serve.py", "--photon", "--providers"],
                                        env=dict(os.environ, RECOUP_PARENT_INVITES="1"))
            wait_ready(launcher, gateway, directory / "photon.log")
        else:
            directory = Path(os.getenv("RECOUP_DATA_DIR", ROOT / ".recoup"))
            os.environ.setdefault("RECOUP_DB_PATH", str(directory / "recoup.sqlite3"))
        with LOCAL_HTTP.open(gateway, timeout=3) as response:
            health = json.load(response)
        if health.get("runtime") != photon_gateway.runtime_id(config) or (not args.queue_intro and not health.get("providers")):
            raise RuntimeError("The running gateway uses another database, conversation, or launch mode. "
                               "Stop it to start a fresh demo, or set RECOUP_DATA_DIR to its fresh session directory.")
        if not ready(web):
            raise RuntimeError("The Saving Board is unavailable.")
        if args.queue_intro:
            enqueue(config, compose())
            print(f"Demo introduction queued for the linked {platform} conversation.", flush=True)
            return
        key = enqueue(config, compose(), auto_approve=os.getenv("RECOUP_DEMO_AUTO_APPROVE", "1") == "1")
        print(f"Saving Board: {web}\nWaiting for Photon to accept the {platform} message to …{phone[-4:]}.", flush=True)
        deadline = time.monotonic() + 30
        while True:
            with store.database() as db:
                state = db.execute("SELECT state FROM photon_replies WHERE binding=? AND message_id=?",
                                   (photon_gateway.identity(config), key)).fetchone()[0]
            if state == "accepted":
                print("Photon accepted the transaction list. Reply “save me money” from the linked phone to start the run.", flush=True)
                break
            if state == "paused":
                raise RuntimeError("Photon paused this send. Check project delivery activity for the channel and recipient.")
            if time.monotonic() >= deadline:
                print("The message is still queued. The gateway retries it using the same delivery key.", flush=True)
                break
            time.sleep(.3)
        if launcher:
            launcher.wait()
    finally:
        if launcher:
            stop(launcher)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, http.client.HTTPException, sqlite3.Error, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
