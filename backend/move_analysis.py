"""Read-only job run in smol for the demo ledger."""
from collections import defaultdict
from datetime import date

# Each mapping describes a synthetic merchant, not a vendor contract.
SERVICES = {"Demo Internet": "internet", "River City Electric": "electricity", "Demo Fitness": "review",
            "Cedar Cloud Storage": "portable", "Harbor Streaming": "portable"}


def analyze(rows):
    as_of = max((date.fromisoformat(r["posted_on"]) for r in rows), default=None)
    groups = defaultdict(list)
    for row in rows:
        if row["currency"] == "USD" and row["amount_cents"] > 0:
            groups[row["account_id"], row["merchant"]].append(row)
    services = []
    for (account, merchant), charges in sorted(groups.items()):
        charges.sort(key=lambda r: r["posted_on"], reverse=True)
        dates = [date.fromisoformat(r["posted_on"]) for r in charges[:3]]
        if len(dates) < 3 or (as_of - dates[0]).days > 45 or not all(26 <= (a-b).days <= 33 for a,b in zip(dates, dates[1:])):
            continue
        kind = SERVICES.get(merchant)
        if not kind and len({r["amount_cents"] for r in charges[:3]}) != 1:
            continue
        services.append(dict(merchant=merchant, account=account, kind=kind or "review",
                             charges=len(charges), last_amount_cents=charges[0]["amount_cents"],
                             last_posted_on=charges[0]["posted_on"]))
    return services


if __name__ == "__main__":
    import json
    import sys
    with open(sys.argv[1]) as source:
        print(json.dumps(analyze(json.load(source))))
