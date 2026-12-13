"""Illustrative official vendors for the synthetic ledger's merchant descriptors."""

EXAMPLES = {
    "Neighborhood Market": ("Safeway", "https://www.safeway.com/"),
    "Maple Street Cafe": ("Starbucks", "https://www.starbucks.com/"),
    "Harbor Streaming": ("Netflix", "https://www.netflix.com/"),
    "River City Electric": ("PG&E", "https://www.pge.com/"),
    "Demo Fitness": ("Planet Fitness", "https://www.planetfitness.com/"),
    "Cedar Cloud Storage": ("Google One", "https://one.google.com/"),
    "Oak Street Diner": ("Denny’s", "https://dennys.com/"),
    "Demo Internet": ("Xfinity", "https://www.xfinity.com/"),
    "City Transit": ("Santa Clara VTA", "https://www.vta.org/"),
    "Demo Electronics": ("Best Buy", "https://www.bestbuy.com/"),
    "Corner Books": ("Barnes & Noble", "https://www.barnesandnoble.com/"),
}


def example(merchant):
    reference = EXAMPLES.get(merchant)
    return {"name": reference[0], "url": reference[1]} if reference else None
