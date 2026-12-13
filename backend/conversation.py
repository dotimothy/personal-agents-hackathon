"""The local demo conversation shared by the dashboard and verified Photon ingress."""

import hashlib
import json
import re

from backend import auto_mode, card_chat, engine, store
from backend.integrations import local_mail

DECISION = re.compile(r"(Approve|Reject) Gym ([1-9][0-9]{0,17})", re.IGNORECASE)


def scan(db):
    row = store.current(db)
    if row["status"] == "paused":
        if row["attempt_count"] > 0:
            store.transition(db, "verifying", "mission.verifying")
        else:
            db.execute("UPDATE mission SET approval_id=NULL,terms=NULL WHERE id=?", (store.MISSION,))
            store.transition(db, "discovered", "mission.retried")
    return store.mission(db)


def scope(item):
    return json.dumps({
        "user": item["user_id"], "mission": item["id"], "account": store.ACCOUNT,
        "action": item["mission_type"], "merchant": item["merchant"],
        "environment": item["merchant_environment"], "currency": item["currency"],
        "terms": item["terms"],
    }, sort_keys=True)


def photon_binding(identity):
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError("Verified Photon identity required.")
    return hashlib.sha256(identity.encode()).hexdigest()


def initialize_prompts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS photon_consent_prompts (
        binding TEXT PRIMARY KEY, revision INTEGER NOT NULL, scope TEXT NOT NULL,
        message_id INTEGER NOT NULL REFERENCES messages(id), expires_at INTEGER NOT NULL
    )""")
    db.execute("DELETE FROM photon_consent_prompts WHERE expires_at <= unixepoch()")


def gym_reply(db, binding):
    item = scan(db)
    text = f"Demo Fitness • {item['current_action']}."
    if item["status"] != "awaiting_approval":
        return text + (" " + item["error"] if item["error"] else ""), None
    terms = item["terms"]
    text += (f" Cancel the {card_chat.money(terms['monthly_price_cents'])} monthly membership "
             f"effective {terms['effective_date']} with a {card_chat.money(terms['fee_cents'])} cancellation fee.")
    if not binding:
        return text + " Use the approval controls on the mission to confirm or decline.", None
    revision = item["revision"]
    return (text + f' Within 10 minutes reply “Approve Gym {revision}” or “Reject Gym {revision}”.',
            item)


def answer(db, content, binding):
    card_response = card_chat.reply(db, store.USER, content)
    if card_response is not None:
        return card_response, None
    words = content.lower()
    if re.search(r"\b(auto[- ]?mode|better deals?|cheaper (?:internet|plans?))\b", words):
        settings = auto_mode.state(db)
        if not settings["enabled"]:
            return "Auto Mode is off. Open Auto Mode on the dashboard to enable scheduled scans.", None
        if settings["deals"]:
            deal = settings["deals"][0]
            estimate = card_chat.money(deal["estimated_annual_savings_cents"])
            return (f"The latest demo scan found {deal['title']} from {deal['merchant']} "
                    f"with potential savings of {estimate} per year. Review the comparison in Auto Mode."), None
        return "Automatic scans are on. The latest results and permissions are in Auto Mode.", None
    if re.search(r"\b(refund|inbox|receipt|price adjustment)\b", words):
        case = local_mail.state(db, store.USER)["refund"]
        amount = card_chat.money(case["potential_recovery_cents"])
        if case["status"] == "awaiting_approval":
            return f"Your demo laptop receipt qualifies for a {amount} price adjustment. Review and approve the simulated email in Inbox.", None
        if case["status"] == "awaiting_merchant":
            return "Your request is in the local outbox. The demo merchant reply is pending.", None
        return f"The demo merchant promised a {amount} price adjustment. Settlement is pending and recovered cash is $0.00.", None
    if any(word in words for word in ("saved", "saving", "recovered")):
        dashboard = store.dashboard(db)
        annual = card_chat.money(dashboard["estimated_annual_savings_cents"])
        cash = card_chat.money(dashboard["verified_recovery_cents"])
        return f"Verified demo cancellations project {annual} in annual savings. Recovered cash is {cash}.", None
    if any(word in words for word in ("gym", "fitness", "membership", "rescan")):
        return gym_reply(db, binding)
    return "I can check the gym membership, summarize savings, or compare your demo cards for a planned purchase.", None


def decide(db, binding, match):
    revision = int(match.group(2))
    item = store.mission(db)
    if item["status"] != "awaiting_approval" or revision != item["revision"]:
        return None
    consumed = db.execute("""DELETE FROM photon_consent_prompts
        WHERE binding=? AND revision=? AND scope=? AND expires_at > unixepoch()""",
        (binding, revision, scope(item))).rowcount
    if not consumed:
        return None
    engine.decide(db, revision, approve=match.group(1).lower() == "approve")
    # decide() appends its acknowledgment inside this same write transaction.
    return db.execute("SELECT id, role, content FROM messages WHERE role='assistant' ORDER BY id DESC LIMIT 1").fetchone()


def respond(db, content, *, channel="web", photon_identity=None):
    """The caller owns the write transaction and authenticates the Photon identity."""
    if channel not in {"web", "photon"}:
        raise ValueError("Unknown message channel.")
    binding = photon_binding(photon_identity) if channel == "photon" else None
    content = content.strip()
    if not 1 <= len(content) <= 2000:
        raise ValueError("Enter a message between 1 and 2000 characters.")
    if binding:
        initialize_prompts(db)
    inbound_id = store.message(db, "user", content)
    store.event(db, "message.created", {"message_id": inbound_id, "channel": channel})
    prompt = None
    reply_id = None
    decision = DECISION.fullmatch(content)
    if binding and decision:
        result = decide(db, binding, decision)
        if result:
            reply_id = result["id"]
            text = result["content"]
        else:
            text = "Ask for the current gym membership terms, then reply with the decision and revision shown."
    elif re.match(r"^(approve|reject)\b", content, re.IGNORECASE):
        text = ("Ask for the gym membership terms and use the exact decision shown." if binding else
                "Use the approval controls on the gym mission to confirm or decline.")
    else:
        text, prompt = answer(db, content, binding)
    if binding:
        text = "Simulation · " + text
    if reply_id is None:
        reply_id = store.message(db, "assistant", text)
    else:
        db.execute("UPDATE messages SET content=? WHERE id=?", (text, reply_id))
    if prompt:
        db.execute("""INSERT INTO photon_consent_prompts VALUES (?,?,?,?,unixepoch()+600)
            ON CONFLICT(binding) DO UPDATE SET revision=excluded.revision, scope=excluded.scope,
            message_id=excluded.message_id, expires_at=excluded.expires_at""",
            (binding, prompt["revision"], scope(prompt), reply_id))
    store.event(db, "message.created", {"message_id": reply_id, "channel": channel})
    return {"id": reply_id, "role": "assistant", "content": text}
