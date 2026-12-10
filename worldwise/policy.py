"""Policy numbers from data/policy.json. Only verified numbers are ever handed out (CLAUDE.md rule 7)."""

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from worldwise import DATA_DIR


@dataclass(frozen=True)
class Sourced:
    """A verified number with where it came from."""

    value: Decimal
    source: str
    source_title: str
    checked: str
    basis: str = "sourced"  # "assumption" = a team-approved estimate, labeled as such wherever it is used


COUNTRY_CODES = ("fr", "it", "es", "nl", "de", "jp", "kr", "th")


class CountryPolicy:
    """One destination's numbers (policy.json -> countries.<code>). Only verified values are handed out."""

    def __init__(self, code: str, raw: dict):
        self.code = code
        self.raw = raw
        self.name: str = raw["name"]
        self.currency: str = raw["currency"]
        self.market: str | None = raw.get("market")
        self.places: list[str] = raw.get("places", [])
        self.refund_rule_url: str | None = raw.get("refund_rule_url")

    def get(self, key: str) -> Sourced | None:
        return _sourced(self.raw.get(key))

    def flag(self, key: str) -> tuple[bool | str, Sourced] | None:
        """A verified non-numeric value (refund_available, refund_mechanism) with its source, or None."""
        entry = self.raw.get(key) or {}
        if not entry.get("verified") or entry.get("value") is None:
            return None
        return entry["value"], Sourced(Decimal(0), entry["source"], entry.get("source_title", ""), entry["checked"])

    def min_purchase(self) -> tuple[Sourced, str, str] | None:
        """(amount, comparison 'over'|'at_least', scope text), or None unless all three are verified."""
        entry = self.raw.get("min_purchase_local") or {}
        sourced = _sourced(entry)
        if sourced is None or entry.get("comparison") not in ("over", "at_least"):
            return None
        return sourced, entry["comparison"], entry.get("scope") or "same shop"

    def min_purchase_before_tax(self) -> bool:
        """True if the minimum is measured excluding tax (Japan); listed prices include tax, so the calculator converts."""
        return (self.raw.get("min_purchase_local") or {}).get("measured") == "excl_tax"

    def min_claim_total(self) -> Sourced | None:
        """A minimum for the whole refund claim, counting every shop (Thailand), or None."""
        return _sourced(self.raw.get("min_claim_total_local"))

    def refund_for(self, purchase_local: Decimal) -> Sourced | None:
        """The refund from an official refund table (Thailand), in local currency, or None if there is no verified table."""
        entry = self.raw.get("refund_schedule") or {}
        if not entry.get("verified") or not entry.get("tiers"):
            return None
        tiers = sorted((Decimal(t["from"]), Decimal(t["refund"])) for t in entry["tiers"])
        if purchase_local < tiers[0][0]:
            amount = Decimal(0)
        elif entry.get("above_from") and purchase_local >= Decimal(entry["above_from"]):
            amount = purchase_local * Decimal(entry["above_share_of_price"])
        else:
            amount = next(refund for start, refund in reversed(tiers) if purchase_local >= start)
        return Sourced(amount, entry["source"], entry.get("source_title", ""), entry["checked"])

    def fee_share(self) -> tuple[Sourced, Sourced] | None:
        entry = self.raw.get("fee_share") or {}
        if not entry.get("verified") or entry.get("low") is None or entry.get("high") is None:
            return None
        common = dict(source=entry["source"], source_title=entry.get("source_title", ""), checked=entry["checked"], basis=entry.get("basis", "sourced"))
        return Sourced(Decimal(str(entry["low"])), **common), Sourced(Decimal(str(entry["high"])), **common)


class Policy:
    def __init__(self, raw: dict):
        self.raw = raw
        self.countries = {code: CountryPolicy(code, c) for code, c in (raw.get("countries") or {}).items()}

    @classmethod
    def load(cls, path: Path = DATA_DIR / "policy.json") -> "Policy":
        return cls(json.loads(path.read_text()))

    def get(self, key: str) -> Sourced | None:
        """The verified value for a top-level key (shared US numbers, FX fallbacks), or None if missing or unverified."""
        entry = self.raw.get(key)
        return _sourced(entry)

    def country(self, code: str) -> CountryPolicy:
        return self.countries[code]

    def countries_named_in(self, text: str) -> list[str]:
        """Codes of supported destinations whose country or city names appear in text."""
        lowered = text.lower()
        return [code for code, c in self.countries.items()
                if any(re.search(rf"(?<![\w]){re.escape(place)}(?![\w])", lowered) for place in c.places)]

    def fx_entry(self, currency: str) -> dict:
        return self.raw.get(f"fx_usd_per_{currency.lower()}") or {}

    def _entry_for(self, location: str) -> dict | None:
        """The us_sales_tax entry for a location, matched by name or alias, or None."""
        for key in _candidates(location):
            for name, entry in self.raw.get("us_sales_tax", {}).items():
                if key == name or key in _aliases(name):
                    return entry
        return None

    def mentioned_in(self, location: str, text: str) -> bool:
        """Does text use any known name for the place `location` resolves to? ("NYC" for New York City.)"""
        for name, entry in self.raw.get("us_sales_tax", {}).items():
            if entry is self._entry_for(location):
                names = {name, *_aliases(name)}
                lowered = " " + _normalize_location(re.sub(r"[^\w,. ]", " ", text)) + " "
                return any(re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", lowered) for n in names)
        return False

    def sales_tax(self, location: str) -> tuple[str, Sourced] | None:
        """(label, rate) for a known, verified location, matched loosely by name."""
        entry = self._entry_for(location)
        sourced = _sourced(entry)
        return (entry["label"], sourced) if sourced else None

    def clothing_exemption(self, location: str) -> Sourced | None:
        """Verified price threshold below which clothing/footwear is tax-exempt at this location, if any."""
        rule = (self._entry_for(location) or {}).get("clothing_footwear_exemption")
        if not rule or not rule.get("verified"):
            return None
        return Sourced(Decimal(str(rule["below_usd"])), rule["source"], rule.get("source_title", ""), rule["checked"])

    def known_tax_locations(self) -> list[str]:
        return [e["label"] for e in self.raw.get("us_sales_tax", {}).values() if e.get("verified")]

    def fx_as_of(self, currency: str = "EUR") -> str | None:
        entry = self.fx_entry(currency)
        return entry.get("as_of") if entry.get("verified") else None


def _sourced(entry: dict | None) -> Sourced | None:
    if not entry or not entry.get("verified") or entry.get("value") is None:
        return None
    return Sourced(
        value=Decimal(str(entry["value"])),
        source=entry["source"],
        source_title=entry.get("source_title", ""),
        checked=entry["checked"],
    )


_LOCATION_ALIASES = {
    # Bare "new york" is deliberately absent: it may mean the state, where rates differ by county.
    "new york city": {"nyc", "new york", "new york, ny", "manhattan", "brooklyn", "queens", "bronx", "staten island", "new york city, ny"},
}


def _aliases(name: str) -> set[str]:
    return _LOCATION_ALIASES.get(name, set())


def _normalize_location(location: str) -> str:
    return " ".join(location.lower().replace(".", "").split())


def _candidates(location: str) -> list[str]:
    """The location as written, then without a trailing state ("NYC, NY" -> "nyc").

    A bare "new york" left after stripping is not an alias, so it stays ambiguous (city or state).
    """
    key = _normalize_location(location)
    stripped = key
    while True:  # peel trailing state/country words: "nyc, new york, usa" -> "nyc"
        shorter = re.sub(r",?\s*(ny|new york|new york state|usa|us|united states)$", "", stripped).strip(" ,")
        if shorter == stripped or not shorter:
            break
        stripped = shorter
    return [key] + ([stripped] if stripped != key else [])
