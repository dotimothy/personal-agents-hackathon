"""Local fictional product catalog and user-owned wallet metadata."""
import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"


def fixture(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def timestamp():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def products():
    catalog = fixture("card_rewards.json")
    return [dict(product, as_of=catalog["as_of"], rules_version=catalog["rules_version"],
                 source=catalog["source"]) for product in catalog["products"]]


def initialize(db, user_id):
    # Keep DDL inside the caller's transaction (executescript would implicitly commit).
    statements = (
        "CREATE TABLE IF NOT EXISTS wallets (user_id TEXT PRIMARY KEY)",
        """CREATE TABLE IF NOT EXISTS user_cards (
            user_id TEXT NOT NULL, id TEXT NOT NULL, product_id TEXT NOT NULL, alias TEXT NOT NULL,
            is_default INTEGER NOT NULL CHECK (is_default IN (0,1)), updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id,id), FOREIGN KEY(user_id) REFERENCES wallets(user_id))""",
        "CREATE UNIQUE INDEX IF NOT EXISTS wallet_default ON user_cards(user_id) WHERE is_default=1",
        """CREATE TABLE IF NOT EXISTS reward_quotes (
            id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES wallets(user_id),
            quote_json TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS reward_postings (
            posting_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES wallets(user_id),
            quote_id TEXT NOT NULL REFERENCES reward_quotes(id), total_reward_cents INTEGER NOT NULL,
            incremental_reward_cents INTEGER NOT NULL, posted_at TEXT NOT NULL)""",
    )
    for statement in statements:
        db.execute(statement)
    if db.execute("INSERT OR IGNORE INTO wallets VALUES(?)", (user_id,)).rowcount:
        for card in fixture("demo_wallet.json")["cards"]:
            db.execute("INSERT INTO user_cards VALUES(?,?,?,?,?,?)",
                       (user_id, card["id"], card["product_id"], card["alias"], card["is_default"], timestamp()))


def cards(db, user_id):
    catalog = {p["id"]: p for p in products()}
    result = []
    for row in db.execute("SELECT * FROM user_cards WHERE user_id=? ORDER BY rowid", (user_id,)):
        product = catalog[row["product_id"]]
        result.append(dict(product, id=row["id"], product_id=product["id"], alias=row["alias"],
                           is_default=bool(row["is_default"]), updated_at=row["updated_at"]))
    return result


def _validate(values, allowed):
    if not isinstance(values, dict) or set(values) - allowed:
        raise ValueError("Wallet fields are limited to a product, alias and default selection.")
    if "is_default" in values and type(values["is_default"]) is not bool:
        raise ValueError("Default selection must be true or false.")
    if "alias" in values:
        alias = values["alias"]
        if not isinstance(alias, str) or not 1 <= len(alias.strip()) <= 48:
            raise ValueError("Choose an alias with 1–48 characters.")
        if re.search(r"(?:\d[ -]?){12}", alias) or any(not c.isprintable() for c in alias):
            raise ValueError("Use a short nickname without payment credentials.")


def _get(db, user_id, card_id):
    for card in cards(db, user_id):
        if card["id"] == card_id:
            return card
    raise ValueError("The selected card is missing from your wallet.")


def add_card(db, user_id, values):
    _validate(values, {"product_id", "alias", "is_default"})
    product = next((p for p in products() if p["id"] == values.get("product_id")), None)
    if product is None:
        raise ValueError("Choose a known demo card product.")
    existing = cards(db, user_id)
    is_default = not existing or values.get("is_default", False)
    if is_default:
        db.execute("UPDATE user_cards SET is_default=0 WHERE user_id=?", (user_id,))
    card_id = f"card_{uuid.uuid4().hex}"
    db.execute("INSERT INTO user_cards VALUES(?,?,?,?,?,?)",
               (user_id, card_id, product["id"], values.get("alias", product["name"]).strip(), is_default, timestamp()))
    return _get(db, user_id, card_id)


def update_card(db, user_id, card_id, values):
    _validate(values, {"alias", "is_default"})
    card = _get(db, user_id, card_id)
    if card["is_default"] and values.get("is_default") is False:
        raise ValueError("Select another default card before clearing this one.")
    default = values.get("is_default", card["is_default"])
    if default:
        db.execute("UPDATE user_cards SET is_default=0 WHERE user_id=?", (user_id,))
    db.execute("UPDATE user_cards SET alias=?,is_default=?,updated_at=? WHERE user_id=? AND id=?",
               (values.get("alias", card["alias"]).strip(), default, timestamp(), user_id, card_id))
    return _get(db, user_id, card_id)


def delete_card(db, user_id, card_id):
    card = _get(db, user_id, card_id)
    db.execute("DELETE FROM user_cards WHERE user_id=? AND id=?", (user_id, card_id))
    if card["is_default"]:
        db.execute("""UPDATE user_cards SET is_default=1,updated_at=? WHERE rowid=(
                      SELECT rowid FROM user_cards WHERE user_id=? ORDER BY rowid LIMIT 1)""",
                   (timestamp(), user_id))
    return {"id": card_id}
