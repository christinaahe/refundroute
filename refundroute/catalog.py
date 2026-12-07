"""Curated product catalog with variant-ambiguity detection."""

import json
import re
from pathlib import Path

from refundroute import DATA_DIR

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
            return {"matches": [], "ambiguous": False, "note": "No catalog product matches. Ask the user for the exact item and both prices."}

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


def side_price(product: dict, side: str):
    """The checked price for one side ('us' or 'fr'), or None if missing or unverified."""
    info = product.get(side) or {}
    key = "price_usd" if side == "us" else "price_eur"
    return info.get(key) if info.get("verified") else None


def _public(p: dict) -> dict:
    """What the model sees. Unverified prices are withheld, not shown as data. Each side stands alone."""
    out = {"id": p["id"], "brand": p["brand"], "name": p["name"], "variant": p["variant"], "item_category": p.get("category", "other")}
    missing = []
    for side, key, label in (("us", "us_price_usd", "US"), ("fr", "fr_price_eur_vat_included", "France")):
        price = side_price(p, side)
        if price is None:
            missing.append(label)
        else:
            out[key] = price
            out[f"{side}_checked"] = p[side]["checked"]
    if missing:
        out["prices"] = f"No checked {' or '.join(missing)} price on file. Ask the user for it (a sales associate's quote is fine)."
    return out
