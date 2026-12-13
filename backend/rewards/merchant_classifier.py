"""Only exact fixture merchant names have a locally known category."""
MERCHANT_CATEGORIES = {
    "demo electronics": "electronics",
    "demo fitness": "fitness",
    "demo internet": "utilities",
}


def classify(merchant, category):
    if category:
        return category.strip().casefold()
    return MERCHANT_CATEGORIES.get((merchant or "").strip().casefold())
