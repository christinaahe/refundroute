"""Currency → USD rates: the latest ECB reference rate via Frankfurter, with a dated fallback per currency.

This is a mid-market reference rate ("for information purposes only", per the ECB), not the
rate a card issuer charges. Card conversion rates and fees are out of scope (CLAUDE.md §2).

Frankfurter (https://frankfurter.dev) republishes the ECB's daily reference rates (and cross
rates computed from them, e.g. JPY→USD), the same source policy.json cites, so going live adds
freshness, not a new source to trust. If the API is down or returns something implausible, the
verified, dated rate in policy.json (fx_usd_per_<currency>) is used and the result says so.
Rates are cached briefly; the ECB publishes once per working day.
"""

import json
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from worldwise.policy import Policy

# The ECB-only endpoint. Frankfurter's default v2 rates blend many central banks; v1 is deprecated.
FRANKFURTER_BASE = "https://api.frankfurter.dev/v2/providers/ecb/rate/{currency}/usd"
FRANKFURTER_URL = FRANKFURTER_BASE.format(currency="eur")
CACHE_SECONDS = 3600
STALE_OK_SECONDS = 24 * 3600  # if a refresh fails, a live rate fetched this recently is still used
TIMEOUT_SECONDS = 3
MAX_AGE_DAYS = 7  # ECB skips weekends and holidays; older than this is suspicious
# Sanity bounds only (reject garbage like a rate quoted the wrong way round); never used in a calculation.
PLAUSIBLE = {
    "EUR": (Decimal("0.5"), Decimal("2.0")),
    "JPY": (Decimal("0.002"), Decimal("0.02")),
    "KRW": (Decimal("0.0002"), Decimal("0.003")),
    "THB": (Decimal("0.01"), Decimal("0.06")),
}
CURRENCIES = tuple(PLAUSIBLE)


@dataclass(frozen=True)
class FxQuote:
    usd_per_unit: Decimal  # USD for one unit of `currency`
    as_of: str  # date the ECB published the rate
    source: str
    source_title: str
    live: bool  # False = fallback from policy.json
    currency: str = "EUR"


_cache: dict[str, tuple[float, FxQuote]] = {}


def fetch_live(currency: str = "EUR", today: date | None = None) -> FxQuote | None:
    """The latest rate from Frankfurter, or None on any failure or implausible answer."""
    currency = currency.upper()
    url = FRANKFURTER_BASE.format(currency=currency.lower())
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            data = json.load(response)
        rate = Decimal(str(data["rate"]))
        as_of = date.fromisoformat(data["date"])
    except Exception:
        return None
    today = today or date.today()
    low, high = PLAUSIBLE.get(currency, (Decimal(0), Decimal(0)))
    if not (low < rate < high) or not (today - timedelta(days=MAX_AGE_DAYS) <= as_of <= today):
        return None
    return FxQuote(rate, as_of.isoformat(), url, f"ECB reference rate via Frankfurter ({as_of.isoformat()})", live=True, currency=currency)


def fallback(policy: Policy, currency: str = "EUR") -> FxQuote | None:
    currency = currency.upper()
    entry = policy.get(f"fx_usd_per_{currency.lower()}")
    if entry is None:
        return None
    as_of = policy.fx_as_of(currency) or entry.checked
    return FxQuote(entry.value, as_of, entry.source, f"{entry.source_title} ({as_of}, stored rate)", live=False, currency=currency)


def current_rate(policy: Policy, currency: str = "EUR") -> FxQuote | None:
    """Live rate if available (cached), else the last live rate from the past day, else the stored dated
    rate, else None.

    The API is tried twice: one dropped request shouldn't leave a destination unranked (seen for KRW,
    whose stored rate is unverified and so can't be used)."""
    currency = currency.upper()
    hit = _cache.get(currency)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    quote = fetch_live(currency) or fetch_live(currency)
    if quote:
        _cache[currency] = (time.monotonic(), quote)
        return quote
    if hit and time.monotonic() - hit[0] < STALE_OK_SECONDS:
        return hit[1]  # still an ECB rate, dated by as_of; fetch_live already rejected anything over a week old
    return fallback(policy, currency)  # not cached, so the next request retries the API
