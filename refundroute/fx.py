"""EUR→USD rate: the latest ECB reference rate via Frankfurter, with a dated fallback.

This is a mid-market reference rate ("for information purposes only", per the ECB), not the
rate a card issuer charges. Card conversion rates and fees are out of scope (CLAUDE.md §2).

Frankfurter (https://frankfurter.dev) republishes the ECB's daily reference rates, the same
source policy.json cites, so going live adds freshness, not a new source to trust.
If the API is down or returns something implausible, the verified, dated rate in policy.json
is used and the result says so. Rates are cached briefly; the ECB publishes once per working day.
"""

import json
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from refundroute.policy import Policy

# The ECB-only endpoint. Frankfurter's default v2 rates blend many central banks; v1 is deprecated.
FRANKFURTER_URL = "https://api.frankfurter.dev/v2/providers/ecb/rate/eur/usd"
CACHE_SECONDS = 3600
TIMEOUT_SECONDS = 3
MAX_AGE_DAYS = 7  # ECB skips weekends and holidays; older than this is suspicious
PLAUSIBLE = (Decimal("0.5"), Decimal("2.0"))


@dataclass(frozen=True)
class FxQuote:
    usd_per_eur: Decimal
    as_of: str  # date the ECB published the rate
    source: str
    source_title: str
    live: bool  # False = fallback from policy.json


_cache: tuple[float, FxQuote] | None = None


def fetch_live(today: date | None = None) -> FxQuote | None:
    """The latest rate from Frankfurter, or None on any failure or implausible answer."""
    try:
        with urllib.request.urlopen(FRANKFURTER_URL, timeout=TIMEOUT_SECONDS) as response:
            data = json.load(response)
        rate = Decimal(str(data["rate"]))
        as_of = date.fromisoformat(data["date"])
    except Exception:
        return None
    today = today or date.today()
    if not (PLAUSIBLE[0] < rate < PLAUSIBLE[1]) or not (today - timedelta(days=MAX_AGE_DAYS) <= as_of <= today):
        return None
    return FxQuote(rate, as_of.isoformat(), FRANKFURTER_URL, f"ECB reference rate via Frankfurter ({as_of.isoformat()})", live=True)


def fallback(policy: Policy) -> FxQuote | None:
    entry = policy.get("fx_usd_per_eur")
    if entry is None:
        return None
    as_of = policy.fx_as_of() or entry.checked
    return FxQuote(entry.value, as_of, entry.source, f"{entry.source_title} ({as_of}, stored rate)", live=False)


def current_rate(policy: Policy) -> FxQuote | None:
    """Live rate if available (cached), else the stored dated rate, else None."""
    global _cache
    if _cache and time.monotonic() - _cache[0] < CACHE_SECONDS:
        return _cache[1]
    quote = fetch_live()
    if quote:
        _cache = (time.monotonic(), quote)
        return quote
    return fallback(policy)  # not cached, so the next request retries the API
