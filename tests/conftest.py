import copy
import json

import pytest

from refundroute import DATA_DIR
from refundroute.catalog import Catalog
from refundroute.policy import Policy


def _entry(value, **extra):
    return {"value": value, "source": f"https://example.test/{value}", "source_title": "fixture", "checked": "2026-12-06", "verified": True, **extra}


FULL_POLICY = {
    "fx_usd_per_eur": _entry("1.08", as_of="2026-12-04"),
    "fr_standard_vat_rate": _entry("0.20"),
    "fr_detaxe_min_purchase_eur": _entry("100"),
    "fr_detaxe_min_age": _entry("16"),
    "fr_detaxe_max_stay_months": _entry("6"),
    "fr_refund_operator_fee_share": {"low": "0.25", "high": "0.40", "source": "https://example.test/fees", "checked": "2026-12-06", "verified": True},
    "us_returning_resident_exemption_usd": _entry("800"),
    "us_flat_duty_rate": _entry("0.03"),
    "us_flat_duty_band_usd": _entry("1000"),
    "us_sales_tax": {"new york city": {**_entry("0.08875"), "label": "New York City, NY",
                                       "clothing_footwear_exemption": {"below_usd": "110", "source": "https://example.test/718c", "checked": "2026-12-06", "verified": True}}},
}


@pytest.fixture(autouse=True)
def no_live_fx(monkeypatch):
    """Unit tests never call the FX API: the live fetch 'fails', so the stored policy rate is used."""
    import refundroute.fx as fx

    monkeypatch.setattr(fx, "fetch_live", lambda today=None: None)
    monkeypatch.setattr(fx, "_cache", None)


@pytest.fixture
def policy_raw():
    """A policy where every number is verified, with round fixture values. Tests mutate their own copy."""
    return copy.deepcopy(FULL_POLICY)


@pytest.fixture
def policy(policy_raw):
    return Policy(policy_raw)


@pytest.fixture
def real_policy():
    return Policy.load()


@pytest.fixture
def catalog():
    data = json.loads((DATA_DIR / "products.json").read_text())["products"]
    data = copy.deepcopy(data)
    # One verified product so catalog-price paths are testable.
    data[1]["us"].update(price_usd=10000, url="https://example.test/us", checked="2026-12-06", verified=True)
    data[1]["fr"].update(price_eur=9000, url="https://example.test/fr", checked="2026-12-06", verified=True)
    # One product with only a checked US price.
    data[2]["us"].update(price_usd=12000, url="https://example.test/us2", checked="2026-12-06", verified=True)
    return Catalog(data)


def make_proposal(**overrides) -> dict:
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
    }
    return values | overrides
