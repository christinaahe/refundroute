import copy
import json

import pytest

from refundroute import DATA_DIR
from refundroute.catalog import Catalog
from refundroute.policy import Policy


def _entry(value, **extra):
    return {"value": value, "source": f"https://example.test/{value}", "source_title": "fixture", "checked": "2026-12-06", "verified": True, **extra}


def _country(name, currency, places, vat=None, minimum=None, comparison="over", min_age=None, max_stay=None, fees=None, available=True, url=None):
    """A test-only destination block. None = unverified (the real policy.json starts that way for new countries)."""
    unverified = {"value": None, "verified": False}
    return {
        "name": name, "currency": currency, "market": name[:2].lower(), "places": places, "refund_rule_url": url,
        "vat_rate": _entry(vat) if vat else unverified,
        "refund_available": _entry(available) if available is not None else unverified,
        "refund_mechanism": _entry("refund_after_export"),
        "min_purchase_local": {**_entry(minimum), "comparison": comparison, "scope": "same-shop, same-day"} if minimum else unverified,
        "min_age": _entry(min_age) if min_age else unverified,
        "max_stay_months": _entry(max_stay) if max_stay else unverified,
        "fee_share": {"low": fees[0], "high": fees[1], "source": "https://example.test/fees", "checked": "2026-12-06", "verified": True} if fees else {"verified": False},
    }


FULL_POLICY = {
    "fx_usd_per_eur": _entry("1.08", as_of="2026-12-04"),
    "fx_usd_per_jpy": _entry("0.0065", as_of="2026-12-04"),
    "fx_usd_per_gbp": _entry("1.30", as_of="2026-12-04"),
    "us_returning_resident_exemption_usd": _entry("800"),
    "us_flat_duty_rate": _entry("0.03"),
    "us_flat_duty_band_usd": _entry("1000"),
    "us_sales_tax": {"new york city": {**_entry("0.08875"), "label": "New York City, NY",
                                       "clothing_footwear_exemption": {"below_usd": "110", "source": "https://example.test/718c", "checked": "2026-12-06", "verified": True}}},
    "countries": {
        "fr": _country("France", "EUR", ["france", "paris", "french", "nice", "lyon"], vat="0.20", minimum="100", min_age="16", max_stay="6",
                       fees=("0.25", "0.40"), url="https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo"),
        # Test-only numbers for a second euro country and a non-euro one; NOT real policy values.
        "it": _country("Italy", "EUR", ["italy", "milan", "rome"], vat="0.10", minimum="50", comparison="at_least", min_age="18", max_stay="3"),
        "jp": _country("Japan", "JPY", ["japan", "tokyo"], vat="0.10", minimum="5000", comparison="at_least", fees=("0.10", "0.10")),
        "gb": _country("United Kingdom", "GBP", ["uk", "london", "united kingdom"], available=False),
        "es": _country("Spain", "EUR", ["spain", "madrid"], available=None),  # nothing verified yet
    },
}

# Old France-only test arguments -> the destination shape.
_DEST_KEYS = {"fr_price_eur": "price_local", "fr_price_basis": "price_basis", "fr_price_url": "price_url",
              "same_store_total_eur": "same_store_total_local", "quoted_refund_eur": "quoted_refund_local",
              "shop_offers_tax_free": "shop_offers_tax_free", "usd_per_eur": "usd_per_unit", "fr_offer_id": "offer_id"}


@pytest.fixture(autouse=True)
def no_live_fx(monkeypatch):
    """Unit tests never call the FX API: the live fetch 'fails', so the stored policy rate is used."""
    import refundroute.fx as fx

    monkeypatch.setattr(fx, "fetch_live", lambda currency="EUR", today=None: None)
    monkeypatch.setattr(fx, "_cache", {})


@pytest.fixture
def policy_raw():
    """A policy where France's numbers are verified, with round fixture values. Tests mutate their own copy."""
    return copy.deepcopy(FULL_POLICY)


@pytest.fixture
def policy(policy_raw):
    return Policy(policy_raw)


@pytest.fixture
def real_policy():
    return Policy.load()


def _set(product, market, price, url):
    product["markets"][market] = {"price": price, "currency": {"us": "USD", "jp": "JPY"}.get(market, "EUR"),
                                  "url": url, "checked": "2026-12-06", "basis": "official", "verified": True}


@pytest.fixture
def catalog():
    data = json.loads((DATA_DIR / "products.json").read_text())["products"]
    data = copy.deepcopy(data)
    # One verified product so catalog-price paths are testable.
    _set(data[1], "us", 10000, "https://example.test/us")
    _set(data[1], "fr", 9000, "https://example.test/fr")
    # One product with only a checked US price.
    _set(data[2], "us", 12000, "https://example.test/us2")
    return Catalog(data)


def make_proposal(**overrides) -> dict:
    """A valid one-destination (France) proposal. Accepts the old France-only argument names for brevity."""
    values = {
        "product_name": "Sample handbag, medium",
        "us_price_usd": "3000.00",
        "fr_price_eur": "2500.00",
        "us_tax_mode": "location",
        "us_tax_location": "New York City",
        "age_16_or_over": True,
        "stay_under_6_months": True,
        "shop_offers_tax_free": "yes",
        "provenance": {"us_price_usd": "user", "fr_price_eur": "user"},
    } | overrides
    return to_new(values)


def to_new(values: dict) -> dict:
    values = dict(values)
    if "destinations" in values:
        return values
    dest = {"country": values.pop("country", "fr")}
    for old, new in _DEST_KEYS.items():
        if old in values:
            dest[new] = values.pop(old)
    prov = dict(values.get("provenance") or {})
    if "fr_price_eur" in prov:
        dest["price_provenance"] = prov.pop("fr_price_eur")
    values["provenance"] = prov
    age = values.pop("age_16_or_over", "unset")
    if age != "unset" and "age_at_least" not in values:
        # Yes/no answers to "Are you N or older?" for the minimum ages used in tests (FR 16; test-only IT 18).
        values["age_at_least"] = {True: {16: True, 18: True}, False: {16: False, 18: False}, None: {}}[age]
    stay = values.pop("stay_under_6_months", "unset")
    if stay != "unset":
        values["stay_days"] = {True: 10, False: 200, None: None}[stay]
    values["destinations"] = [dest]
    return values
