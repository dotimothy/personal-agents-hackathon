"""The local demo conversation shared by the dashboard and verified Photon ingress."""

import hashlib
import json
import os
import re
from datetime import date

from backend import auto_mode, card_chat, card_quotes, deal_scan, discovery, engine, moving, savings_activity, store
from backend import concert
from backend.integrations import local_mail, openai_chat

DECISION = re.compile(r"(Approve|Reject) Gym ([1-9][0-9]{0,17})", re.IGNORECASE)
GYM_STATUS = re.compile(
    r"\b(?:(?:is|was) (?:it|my (?:gym )?membership) cancell?ed|"
    r"did you cancel (?:it|my (?:gym )?membership)|"
    r"(?:gym|membership|cancellation) status)\b"
)
GYM_PROGRESS = {
    "discovered": "I found your Demo Fitness membership and still need to check the cancellation terms.",
    "researching": "I’m checking what it would take to cancel your Demo Fitness membership.",
    "awaiting_approval": "I’ve checked the terms. I’m waiting for your approval before I cancel.",
    "queued": "You’ve approved the cancellation. I’ll check the terms again before I send it.",
    "executing": "I’m submitting your cancellation to Demo Fitness.",
    "verifying": "I’m checking with Demo Fitness to confirm it went through.",
    "completed": "Yes, Demo Fitness confirmed your cancellation.",
    "paused": "I’ve paused the cancellation for review.",
    "rejected": "You declined the cancellation, so I haven’t submitted it.",
}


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
    return gym_terms(scan(db), binding)


def gym_terms(item, binding):
    if item["status"] != "awaiting_approval":
        return gym_progress(item), None
    terms = item["terms"]
    text = (f"I can cancel your {card_chat.money(terms['monthly_price_cents'])} monthly Demo Fitness membership. "
            f"It would end on {terms['effective_date']} with a "
            f"{card_chat.money(terms['fee_cents'])} cancellation fee.")
    if not binding:
        return text + " Use the approval controls on the mission to confirm or decline.", None
    revision = item["revision"]
    return (text + f'\n\nWant me to go ahead? Within 10 minutes, reply “Approve Gym {revision}” or “Reject Gym {revision}”.',
            item)


def gym_progress(item):
    text = GYM_PROGRESS[item["status"]]
    if item["status"] == "completed" and item["terms"]:
        text += f" It takes effect on {item['terms']['effective_date']}."
    if item["error"]:
        text += " " + item["error"]
    return text


SAVINGS_REQUEST = re.compile(
    r"\b(?:save (?:me |us )?(?:some )?money|cut (?:my |our )?(?:bills|spending|costs)|"
    r"(?:find|look for) (?:me |us )?(?:some )?(?:savings|ways to save)|"
    r"where can (?:i|we) save|help (?:me|us) save)\b"
)
TRANSACTION_REQUEST = re.compile(r"\b(?:transactions?|transcations?|transations?|recent (?:charges|purchases))\b")


def transaction_reply(db):
    rows = list(discovery.transactions(db, store.USER, limit=5))
    if not rows:
        return "Your transaction history is empty."
    lines = ["Your latest transactions:"]
    for row in rows:
        day = date.fromisoformat(row["posted_on"])
        amount = card_chat.money(row["amount_cents"])
        if row["currency"] != "USD":
            amount = f"{row['currency']} {amount.replace('$', '')}"
        lines.append(f"{day:%b} {day.day} · {row['merchant']} · {amount}")
    return "\n".join(lines) + "\n\nReply “save me money” to check these bills for savings."


def savings_workflow(db, binding, model_used=False):
    recurring = discovery.recurring_charges(db, store.USER, deal_scan.DEMO_DATE)
    result = deal_scan.scan(db, store.USER, subscriptions=recurring)
    findings = []
    for deal in result["deals"]:
        findings.append(f"{deal['merchant']} offers the same service for "
                        f"{card_chat.money(deal['offer_monthly_cents'])}/month. "
                        f"Switching could save {card_chat.money(deal['estimated_annual_savings_cents'])} a year.")
    usage = result["usage"]
    mission = store.mission(db)
    prompt = None
    if (usage["eligible"] and any(s["merchant"] == usage["merchant"] for s in recurring)
            and mission["status"] in {"discovered", "researching", "awaiting_approval"}):
        proposal, prompt = gym_reply(db, binding)
        findings.append(f"Your last gym visit was {usage['unused_days']} days ago. {proposal}")
    if not findings:
        findings.append("I checked your recurring payments and found no new savings opportunity."
                        if recurring else "I couldn’t find a recurring monthly charge in your transactions.")
    db.execute("UPDATE auto_settings SET last_scan_at=? WHERE user_id=?", (store.now(), store.USER))
    store.event(db, "savings.scanned", dict(deals_found=len(result["deals"]), subscriptions=recurring,
                                            notte="Local offer catalog", notice=findings[0]))
    providers = os.getenv("RECOUP_PROVIDERS") == "1"
    pending = db.execute("SELECT run_id FROM requested_scans WHERE user_id=?", (store.USER,)).fetchone()
    if not pending or pending["run_id"] is None:
        run_id = savings_activity.start(db, "photon" if binding else "web", model_used)
        if providers:
            db.execute("""INSERT INTO requested_scans(user_id,requested_at,run_id) VALUES(?,?,?)
                          ON CONFLICT(user_id) DO UPDATE SET run_id=excluded.run_id""", (store.USER, store.now(), run_id))
        else:
            savings_activity.analysis(db, run_id, recurring, "Local analysis")
            savings_activity.finish(db, run_id, result["deals"], "Local offer catalog", None)
    store.event(db, "savings.requested", {"channel": "photon" if binding else "web"})
    if providers and result["deals"]:
        findings[0] += " I’m checking the current offer. The result will appear on your board."
    return "\n\n".join(findings), prompt


def answer(db, content, binding, route=None):
    if route is not None:
        if route.intent == "savings_scan":
            _, prompt = savings_workflow(db, binding, model_used=True)
            if prompt:
                receipt, _ = gym_terms(prompt, binding)
                return route.reply + "\n\n" + receipt, prompt
        elif route.intent == "gym_terms":
            item = store.mission(db)
            if item["status"] == "awaiting_approval":
                receipt, prompt = gym_terms(item, binding)
                return route.reply + "\n\n" + receipt, prompt
        elif route.intent == "card" and route.purchase:
            try:
                quote = card_quotes.recommend(db, store.USER, route.purchase.model_dump())
                evidence = card_chat.format_quote(quote, route.purchase.amount_cents, compact=True)
            except ValueError as error:
                evidence = str(error)
            if evidence != route._quote_evidence:
                # Wallet terms changed while the model was composing the recommendation.
                return evidence, None
        return route.reply, None
    return offline_answer(db, content, binding)


def offline_answer(db, content, binding):
    card_response = card_chat.reply(db, store.USER, content, compact=bool(binding))
    if card_response is not None:
        return card_response, None
    words = content.lower()
    if SAVINGS_REQUEST.search(words) and not re.search(r"\b(?:don’t|don't|do not|stop|never)\b", words):
        return savings_workflow(db, binding)
    if TRANSACTION_REQUEST.search(words):
        return transaction_reply(db), None
    if re.search(r"\b(auto[- ]?mode|better deals?|cheaper (?:internet|plans?))\b", words):
        settings = auto_mode.state(db)
        if not settings["enabled"]:
            return "I’m not looking for deals automatically right now. You can turn them on in Settings → Auto Mode.", None
        if settings["deals"]:
            deal = settings["deals"][0]
            estimate = card_chat.money(deal["estimated_annual_savings_cents"])
            return (f"{deal['merchant']} has a plan for {card_chat.money(deal['offer_monthly_cents'])}/month. "
                    f"You’re paying {card_chat.money(deal['current_monthly_cents'])}/month. "
                    f"It could save you {estimate} a year. The comparison is in Settings → Auto Mode."), None
        return "I’m scanning for deals automatically. You can see the latest results in Settings → Auto Mode.", None
    if re.search(r"\b(refund|inbox|receipt|price adjustment)\b", words):
        case = local_mail.state(db, store.USER)["refund"]
        amount = card_chat.money(case["potential_recovery_cents"])
        if case["status"] == "awaiting_approval":
            return f"Your laptop qualifies for a {amount} price adjustment. You can review and approve the request in Inbox.", None
        if case["status"] == "awaiting_merchant":
            return "Your request is in the outbox. I’m waiting for the store’s reply.", None
        return f"The store agreed to refund {amount}. The credit is still pending.", None
    if any(word in words for word in ("saved", "saving", "recovered")):
        dashboard = store.dashboard(db)
        annual = card_chat.money(dashboard["estimated_annual_savings_cents"])
        cash = card_chat.money(dashboard["verified_recovery_cents"])
        if dashboard["estimated_annual_savings_cents"]:
            return f"Your gym cancellation should save you {annual} a year. Cash recovered so far is {cash}.", None
        return f"So far, annual savings are {annual} and cash recovered is {cash}. I’ll count savings once a cancellation is confirmed.", None
    if GYM_STATUS.search(words):
        return gym_progress(store.mission(db)), None
    if any(word in words for word in ("gym", "fitness", "membership", "rescan")):
        return gym_reply(db, binding)
    if re.fullmatch(r"(?:hi|hey|hello|good (?:morning|afternoon|evening))[.!?\s]*", words):
        return "Hi! What would you like me to look into?", None
    return "What would you like to check? I can look up your gym cancellation, see how much you’ve saved, or compare your cards for a purchase.", None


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


def route_message(content, channel="web"):
    # Only the user's verbatim decision can consume a consent prompt.
    if DECISION.fullmatch(content.strip()) or moving.DECIDE.fullmatch(content.strip()):
        return None
    return openai_chat.route(content, channel)


def respond(db, content, *, channel="web", photon_identity=None, route=None):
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
    savings_cursor = db.execute("SELECT COALESCE(MAX(event_id),0) FROM events").fetchone()[0]
    decision = DECISION.fullmatch(content)
    ticket_mentioned = concert.MENTION.search(content)
    move_reply = None if ticket_mentioned else moving.message(db, content, photon_identity if binding else "web",
                                intent=(route.intent == "moving" if route else bool(moving.REQUEST.search(content))
                                        and not re.search(r"\b(?:not|never|if)\b", content, re.I)))
    if ticket_mentioned:
        text = concert.request(db, photon_identity) if concert.CANCEL.fullmatch(content) else concert.status(db)
    elif move_reply is not None:
        text = move_reply
    elif binding and decision:
        result = decide(db, binding, decision)
        if result:
            reply_id = result["id"]
            text = result["content"]
        else:
            text = "Ask for the current gym membership terms, then reply with the decision and revision shown."
    elif decision or (not route and re.match(r"^(approve|reject)\b", content, re.IGNORECASE)):
        text = ("Ask for the gym membership terms and use the exact decision shown." if binding else
                "Use the approval controls on the gym mission to confirm or decline.")
    else:
        text, prompt = answer(db, content, binding, route)
    if os.getenv("RECOUP_DEMO_AUTO_APPROVE", "1") == "1" and db.execute(
        "SELECT 1 FROM events WHERE event_id>? AND type='savings.requested' LIMIT 1",
        (savings_cursor,),
    ).fetchone():
        concert.request(db, photon_identity)
    if reply_id is None:
        reply_id = store.message(db, "assistant", text)
    if prompt:
        db.execute("""INSERT INTO photon_consent_prompts VALUES (?,?,?,?,unixepoch()+600)
            ON CONFLICT(binding) DO UPDATE SET revision=excluded.revision, scope=excluded.scope,
            message_id=excluded.message_id, expires_at=excluded.expires_at""",
            (binding, prompt["revision"], scope(prompt), reply_id))
    store.event(db, "message.created", {"message_id": reply_id, "channel": channel,
                                       "provider": "openai" if route else "local"})
    return {"id": reply_id, "role": "assistant", "content": text}
