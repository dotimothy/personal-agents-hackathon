"""Offline cash-back recommendations for user-owned, fictional card products."""
from .card_registry import add_card, cards, delete_card, initialize, products, update_card
from .optimizer import history, recommend
from .verification import totals, verify_posting

__all__ = ["initialize", "products", "cards", "add_card", "update_card", "delete_card",
           "recommend", "history", "verify_posting", "totals"]
