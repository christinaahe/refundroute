"""Curated product catalog: search with variant-ambiguity detection, and suggestions by category.

Prices live per market (markets.<code>) and are shown only where a human verified them.
"""

import json
import re
from pathlib import Path

from refundroute import DATA_DIR
from refundroute.schemas import COUNTRY_CODES

STOPWORDS = {"the", "a", "an", "bag", "in", "of", "and", "price", "how", "much", "is"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9.]+", text.lower()) if t not in STOPWORDS}


class Catalog:
    def __init__(self, products: list[dict]):
        self.products = products

    @classmethod
    def load(cls, path: Path = DATA_DIR / "products.json") -> "Catalog":
        return cls(json.loads(path.read_text())["products"])

    def get(self, product_id: str) -> dict | None:
        return next((p for p in self.products if p["id"] == product_id), None)

    def find(self, query: str) -> dict:
        """Products matching query, plus whether the match is ambiguous between variants."""
        q = _tokens(query)
        scored = []
        for p in self.products:
            haystack = _tokens(" ".join([p["brand"], p["name"], p["variant"], *p.get("aliases", [])]))
            alias_hit = any(a in query.lower() for a in p.get("aliases", []))
            score = len(q & haystack) + (2 if alias_hit else 0)
            if score:
                scored.append((score, p))
        if not scored:
            return {"matches": [], "ambiguous": False, "note": "No catalog product matches. Ask the user for the exact item, or search prices."}

        best = max(s for s, _ in scored)
        top = [p for s, p in scored if s == best]
        families = {p["family"] for p in top}
        ambiguous = len(top) > 1
        if ambiguous and len(families) == 1:
            note = "Several variants match equally. Ask the user which variant before proposing a comparison."
        elif ambiguous:
            note = "Several different products match. Ask the user which one they mean."
        else:
            note = "One exact match."
        return {"matches": [_public(p) for p in top], "ambiguous": ambiguous, "note": note}

    def suggest(self, category: str) -> dict:
        """Catalog items in a category with a verified US price and at least one verified destination price."""
        usable, skipped = [], 0
        for p in self.products:
            if p.get("suggest_category") != category:
                continue
            if market_price(p, "us") is not None and verified_destinations(p):
                usable.append(_public(p))
            else:
                skipped += 1
        note = ("Propose these ids with propose_suggestions; prices are filled from the catalog, so do not type any."
                if usable else "No item in this category has checked prices yet. Tell the user suggestions aren't available for it yet.")
        if usable and len(usable) < 3:
            note += f" Only {len(usable)} item(s) have checked prices; say so rather than padding the list."
        return {"category": category, "items": usable, "items_without_checked_prices": skipped, "note": note}


def market_price(product: dict, market: str):
    """The checked price for one market ('us', 'fr', 'it', ...), or None if missing or unverified."""
    info = (product.get("markets") or {}).get(market) or {}
    return info.get("price") if info.get("verified") and info.get("price") is not None else None


def verified_destinations(product: dict) -> list[str]:
    return [c for c in COUNTRY_CODES if market_price(product, c) is not None]


def _public(p: dict) -> dict:
    """What the model sees. Unverified prices are withheld, not shown as data. Each market stands alone."""
    out = {"id": p["id"], "brand": p["brand"], "name": p["name"], "variant": p["variant"],
           "item_category": p.get("category", "other"), "suggest_category": p.get("suggest_category")}
    prices = {}
    for market in ("us", *COUNTRY_CODES):
        price = market_price(p, market)
        if price is not None:
            info = p["markets"][market]
            prices[market] = {"price": price, "currency": info["currency"], "checked": info["checked"]}
    out["checked_prices"] = prices
    if "us" not in prices:
        out["note"] = "No checked US price on file. Ask the user for it (a sales associate's quote is fine) or search prices."
    return out
