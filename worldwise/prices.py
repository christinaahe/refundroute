"""Live price search via PricesAPI (https://pricesapi.io), cleaned up for the agent.

PricesAPI returns shopping offers from many sellers. Raw results are noisy (resale listings,
different variants, different products per country), so this module:
- marks each offer as the brand's own store ('official'), a 'retailer', or 'resale';
- drops resale offers (used goods are not comparable), rentals, and prices far from the
  market's median (data errors), and reports how many of each were dropped;
- puts official offers first;
- caches results for 24 hours; a daily cap on live searches applies only if PRICESAPI_DAILY_CAP
  is set (none by default since 2026-12-10);
- throttles live searches to the plan's limit (6 per minute; a 7th parallel call gets HTTP 429),
  so a nine-market search waits for the window instead of failing.

Prices found here are online listings, not verified facts: the agent proposes them with the
seller and link, and the user approves them on the review card (CLAUDE.md rule 4).
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from worldwise import ROOT

API_URL = "https://api.pricesapi.io/api/v1/products/search"
TIMEOUT_SECONDS = 90  # live searches take 15-40 s; a cold one can take longer
CACHE_SECONDS = 24 * 3600
# No daily cap unless PRICESAPI_DAILY_CAP is set (removed 2026-12-10, Christina: the 40/day default ran out during
# demo testing). The plan's own limits still apply: 6 searches a minute (throttled below) and its credits.
DAILY_CAP = int(os.environ["PRICESAPI_DAILY_CAP"]) if os.environ.get("PRICESAPI_DAILY_CAP") else None
MAX_OFFERS = 8
MARKETS = {"us": "USD", "fr": "EUR", "it": "EUR", "es": "EUR", "nl": "EUR", "de": "EUR", "jp": "JPY", "kr": "KRW", "th": "THB"}
RATE_LIMIT = int(os.environ.get("PRICESAPI_PER_MINUTE", "6"))
RATE_WINDOW_SECONDS = 61  # a second of margin over the plan's one-minute window

RESALE_SELLERS = {
    "fashionphile", "rebag", "therealreal", "the realreal", "vestiaire", "stockx", "goat", "flight club",
    "leboncoin", "jolicloset", "labels designer resale", "luxspace", "the reservery", "stylecycle",
    "baggy vintage", "collector square", "unclaimed baggage", "coproom", "global sneakers",
    "dallas designer handbags", "madonnina resell", "ebay", "poshmark", "depop", "vinted", "grailed",
    "tradesy", "reebonz", "what goes around comes around", "luxe du jour", "brandco", "whatnot",
    "luxe collective", "trenbe", "dokodemo", "mercari", "farfetch pre-owned",
    "kream", "culture circle", "mine & yours",  # resale marketplaces seen in the 2026-12-07 market probe
    # Secondhand dealers and auction houses whose listings don't say "pre-owned" (found in a
    # Chanel Classic Flap search, 2026-12-07). Chanel and Hermès don't sell these bags online,
    # so almost every non-official listing for them is secondhand.
    "madison avenue couture", "designer revival", "redeluxe", "luv luxe", "folies d'eugenie",
    "soline", "the luxury closet", "redo luxury", "the collector edit", "lux lair", "myzah",
    "sotheby", "christie", "luxbags", "known source", "lovintage", "dearluxe", "ann's fabulous finds",
    "royal bag spa", "the luxury exchange", "brand street tokyo", "elady", "brandville", "mine & yours",
    "hewi", "shopshops", "urban exchange", "goods luxury", "keeks designer", "lost designer",
    # Pre-owned luxury dealers seen in a US "Chanel bag" search, 2026-12-10.
    "the rare look", "luxedh", "lola saratoga", "affordable luxury", "madison and 5th", "shopmadisonand5th", "poshbag", "bam luxury", "allu公式",
    "lyst",  # aggregator, not a shop: its prices were about twice the shops' for the same bag (2026-12-10)
    "etsy",  # vintage and handmade: a luxury item there is secondhand (seen in an Italy Le Pliage search, 2026-12-10)
    "959 deluxe", "atoutluxe", "a retro tale", "reloved again", "luxclusif", "joli closet", "jebwa",
}
RESALE_WORDS = re.compile(
    r"pre-?owned|preloved|pre-loved|second[- ]hand|seconde main|d'occasion|\bused\b|vintage|resell|resale|consignment|authentic\)|by rebag",
    re.I,
)
# Rentals and subscriptions quote a monthly fee, not a price.
RENTAL_SELLERS = {"vivrelle", "bag borrow or steal", "rent the runway", "armarium"}
RENTAL_WORDS = re.compile(r"\brental\b|\brent\b|subscription|monthly|per month|location mensuelle", re.I)
# An offer more than this many times above or below the median of the market's other offers
# is a data error (e.g. a $7.9-quintillion listing) or a different product, not a price.
OUTLIER_FACTOR = 5
MIN_OFFERS_FOR_OUTLIERS = 3

_cache: dict[tuple[str, str], tuple[float, dict]] = {}
_daily: dict[str, int] = {}
_lock = threading.Lock()


class RateLimiter:
    """At most `limit` acquisitions per `window` seconds, across threads. acquire() blocks until a slot is free."""

    def __init__(self, limit: int, window: float, clock=time.monotonic, sleep=time.sleep):
        self.limit, self.window, self.clock, self.sleep = limit, window, clock, sleep
        self.starts: list[float] = []
        self.lock = threading.Lock()

    def acquire(self) -> float:
        """Returns the seconds waited."""
        waited = 0.0
        while True:
            with self.lock:
                now = self.clock()
                self.starts = [t for t in self.starts if now - t < self.window]
                if len(self.starts) < self.limit:
                    self.starts.append(now)
                    return waited
                wait = self.window - (now - self.starts[0])
            self.sleep(max(wait, 0.05))
            waited += max(wait, 0.05)


_limiter = RateLimiter(RATE_LIMIT, RATE_WINDOW_SECONDS)


class PriceSearchUnavailable(Exception):
    """No key, daily cap reached, or the API failed. The agent should ask the user for prices."""


def api_key() -> str | None:
    key = os.environ.get("PRICESAPI_KEY")
    if key:
        return key.strip()
    env = ROOT / ".env"  # local development; production sets the variable from Secret Manager
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("PRICESAPI_KEY="):
                return line.split("=", 1)[1].strip() or None
    return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


# Dealers that put their name in the listing title rather than the seller field.
RESALE_TITLE_NAMES = ("trésor privé", "tresor prive", "the collector edit")


def classify(offer: dict, brand: str) -> str:
    """'official' if sold by the brand's own store, 'resale' for used/resale, 'rental' for
    rentals and subscriptions, else 'retailer'."""
    seller = (offer.get("seller") or "").lower()
    domain = urllib.parse.urlparse(offer.get("seller_url") or offer.get("url") or "").netloc.lower()
    title = offer.get("product_title") or offer.get("title") or ""
    brand_slug = _slug(brand)
    if (any(r in seller for r in RESALE_SELLERS) or RESALE_WORDS.search(title) or RESALE_WORDS.search(seller)
            or any(d in title.lower() for d in RESALE_TITLE_NAMES)):
        return "resale"
    if any(r in seller for r in RENTAL_SELLERS) or RENTAL_WORDS.search(title):
        return "rental"
    if brand_slug and (brand_slug in _slug(domain) or _slug(seller).startswith(brand_slug)):
        return "official"
    return "retailer"


def _drop_outliers(offers: list[dict]) -> tuple[list[dict], int]:
    """Drop retailer offers far from the median price. The brand's own store is always kept."""
    if len(offers) < MIN_OFFERS_FOR_OUTLIERS:
        return offers, 0
    ordered = sorted(o["price"] for o in offers)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    kept = [o for o in offers if o["kind"] == "official" or median / OUTLIER_FACTOR <= o["price"] <= median * OUTLIER_FACTOR]
    return kept, len(offers) - len(kept)


def clean(raw: dict, brand: str, market: str) -> dict:
    """Flatten a PricesAPI response into the offers the agent should see."""
    offers, resale, rental = [], 0, 0
    seen = set()
    for product in (raw.get("data") or {}).get("products") or []:
        for o in product.get("offers") or []:
            price = o.get("price")
            if not isinstance(price, (int, float)) or price <= 0 or o.get("currency") != MARKETS[market]:
                continue
            kind = classify(o, brand)
            if kind == "resale":
                resale += 1
                continue
            if kind == "rental":
                rental += 1
                continue
            key = (o.get("url"), o.get("price"))
            if key in seen:
                continue
            seen.add(key)
            offers.append({
                "seller": o.get("seller"),
                "kind": kind,
                "price": o.get("price"),
                "currency": o.get("currency"),
                "title": o.get("product_title") or product.get("title"),
                "url": o.get("url"),
                "stock": o.get("stock_status"),
            })
    offers, outliers = _drop_outliers(offers)
    offers.sort(key=lambda o: (o["kind"] != "official",))
    scraped = ((raw.get("meta") or {}).get("scraped_at")) or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "market": market,
        "offers": offers[:MAX_OFFERS],
        "official_found": any(o["kind"] == "official" for o in offers),
        "resale_hidden": resale,
        "rental_hidden": rental,
        "outlier_prices_hidden": outliers,
        "found_at": scraped[:10],
    }


def _fetch(query: str, market: str) -> dict:
    key = api_key()
    if not key:
        raise PriceSearchUnavailable("Price search is not configured (no PRICESAPI_KEY).")
    url = f"{API_URL}?{urllib.parse.urlencode({'q': query, 'market': market, 'limit': 3})}"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise PriceSearchUnavailable(f"Price search failed: {type(e).__name__}") from e


def search_market(query: str, brand: str, market: str, fetch=_fetch) -> dict:
    """One market, with caching and the daily cap. Raises PriceSearchUnavailable."""
    cache_key = (query.strip().lower(), market)
    with _lock:
        hit = _cache.get(cache_key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return {**clean(hit[1], brand, market), "cached": True}
        today = datetime.now(timezone.utc).date().isoformat()
        if DAILY_CAP is not None and _daily.get(today, 0) >= DAILY_CAP:
            raise PriceSearchUnavailable("Daily price-search limit reached.")
        _daily[today] = _daily.get(today, 0) + 1
    if fetch is _fetch:  # only live calls count against the per-minute plan limit
        _limiter.acquire()
    raw = fetch(query, market)
    with _lock:
        _cache[cache_key] = (time.time(), raw)
    return {**clean(raw, brand, market), "cached": False}


def search_many(brand: str, queries: dict[str, str], fetch=_fetch) -> dict:
    """Several markets in parallel (each live search takes 15-40 s; beyond 6 per minute, the rest wait)."""
    jobs = {m: q for m, q in queries.items() if m in MARKETS and q}
    results = {}
    if not jobs:
        return results
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {m: pool.submit(search_market, q, brand, m, fetch) for m, q in jobs.items()}
        for market, future in futures.items():
            try:
                results[market] = future.result()
            except PriceSearchUnavailable as e:
                results[market] = {"market": market, "error": str(e), "offers": []}
    return results


def search_both(brand: str, query_us: str, query_fr: str, fetch=_fetch) -> dict:
    """US and France in parallel (kept for callers of the original two-market search)."""
    return search_many(brand, {"us": query_us, "fr": query_fr}, fetch)


def fixture_fetch(directory: Path):
    """For evals: serve recorded live responses instead of calling the API.

    Files are named <brandslug>-<market>.json (e.g. zara-fr.json); a query containing the brand gets that file.
    <brandslug>+<keyword>-<market>.json (e.g. louisvuitton+heel-us.json) is a browse search: used only when the query
    ends with the keyword (or its plural), e.g. "Louis Vuitton women's heels", and tried before the brand's plain file.
    """
    def fetch(query: str, market: str) -> dict:
        q = _slug(query)
        paths = sorted(directory.glob(f"*-{market}.json"), key=lambda p: ("+" not in p.stem, p.stem))
        for path in paths:
            brand, _, keyword = path.stem.rsplit("-", 1)[0].partition("+")
            k = _slug(keyword)
            if _slug(brand) in q and (not k or q.endswith(k) or q.endswith(k + "s")):
                return json.loads(path.read_text())
        return {"data": {"products": []}}
    return fetch
