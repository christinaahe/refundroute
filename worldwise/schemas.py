"""Validated shapes: what the agent may propose, and what the calculator returns."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Provenance = Literal["user", "inferred", "default", "price_search"]
PRICE_BASES = ["price_search", "brand_website", "sales_associate_quote", "other"]
PriceBasis = Literal["price_search", "brand_website", "sales_associate_quote", "other"]
CountryCode = Literal["fr", "it", "es", "nl", "de", "jp", "kr", "th"]
COUNTRY_CODES = ["fr", "it", "es", "nl", "de", "jp", "kr", "th"]

BASIS_SYNONYMS = {"user": "other", "user_stated": "other", "user_provided": "other", "stated_by_user": "other",
                  "website": "brand_website", "official_website": "brand_website", "sales_associate": "sales_associate_quote",
                  "search": "price_search", "search_prices": "price_search"}
PROVENANCE_SYNONYMS = {"user_stated": "user", "user_provided": "user", "stated": "user", "search_prices": "price_search",
                       "deduced": "inferred", "assumed": "default"}


def _by_keyword(value: str, keywords: dict[str, str], fallback: str) -> str:
    lowered = value.lower()
    return next((target for word, target in keywords.items() if word in lowered), fallback)


def _basis(v):
    """Models naturally say 'user' for a price the user typed; that's what 'other' means."""
    if not isinstance(v, str) or v in PRICE_BASES:
        return v
    return BASIS_SYNONYMS.get(v) or _by_keyword(v, {"sales": "sales_associate_quote", "associate": "sales_associate_quote",
                                                     "search": "price_search", "web": "brand_website"}, "other")


def _provenance(val):
    """Map whatever label the model invents onto the four we use, by keyword; unknown labels become 'inferred'."""
    if not isinstance(val, str):
        return val
    canonical = {"user", "inferred", "default", "price_search"}
    keywords = {"user": "user", "stated": "user", "search": "price_search", "default": "default"}
    return val if val in canonical else (PROVENANCE_SYNONYMS.get(val) or _by_keyword(val, keywords, "inferred"))


# Shared fields the review card shows, in order. Used for provenance checks and the UI.
PROPOSAL_FIELDS = [
    "product_name",
    "us_price_usd",
    "us_price_basis",
    "us_price_url",
    "item_category",
    "us_tax_mode",
    "us_tax_location",
    "us_tax_rate_percent",
    "other_purchases_usd",
]


class DestinationQuote(BaseModel):
    """One destination's price and shop details. Prices are in the destination's own currency, tax included."""

    country: CountryCode
    price_local: Decimal = Field(gt=0, le=1_000_000_000, description="List price in the destination's currency, tax included.")
    price_basis: PriceBasis | None = Field(None, description="Where the price came from.")
    price_url: str | None = Field(None, max_length=600, description="Listing link, when the price came from search_prices.")
    # Filled by the server from the search results, never by the model: seller, kind, found date.
    price_listing: dict | None = None
    # Set only by the user on the review card: they opened this row's listing and it is the same item.
    listing_confirmed: bool | None = None
    price_provenance: Provenance = "inferred"
    same_store_total_local: Decimal | None = Field(None, gt=0, le=1_000_000_000, description="Total in the same shop (the same day, where the country requires it), including this item. Null means just this item.")
    quoted_refund_local: Decimal | None = Field(None, ge=0, le=1_000_000_000, description="Refund the shop quoted, if the user knows it.")
    # Assumed yes: people use Worldwise to plan tax-free purchases; not asked on the review card.
    shop_offers_tax_free: Literal["yes", "no", "unknown"] = "yes"
    usd_per_unit: Decimal | None = Field(None, gt=0, le=10, description="Only if the user gave their own exchange rate for this currency.")

    @field_validator("price_basis", mode="before")
    @classmethod
    def _basis_synonyms(cls, v):
        return _basis(v)

    @field_validator("price_provenance", mode="before")
    @classmethod
    def _prov_synonyms(cls, v):
        return _provenance(v)

    @model_validator(mode="after")
    def _consistent(self) -> "DestinationQuote":
        if self.same_store_total_local is not None and self.same_store_total_local < self.price_local:
            raise ValueError(f"{self.country}: same_store_total_local must include this item, so it cannot be less than price_local")
        if self.quoted_refund_local is not None and self.quoted_refund_local >= self.price_local:
            raise ValueError(f"{self.country}: quoted_refund_local must be less than price_local")
        if self.price_basis == "price_search" and not self.price_url:
            raise ValueError(f"{self.country}: price_basis is 'price_search' but price_url is empty")
        return self


class TripAnswers(BaseModel):
    """Shared US-side and traveler fields used by both proposal kinds."""

    item_category: Literal["clothing_footwear", "other"] = Field(
        "other", description="clothing_footwear for clothes and shoes (some US places exempt them below a price); other for bags, accessories, jewelry, watches, everything else."
    )
    us_tax_mode: Literal["location", "rate", "included", "omitted"] = Field(
        description="location: look up the rate for us_tax_location; rate: use us_tax_rate_percent; included: US price already includes tax; omitted: leave sales tax out."
    )
    us_tax_location: str | None = Field(None, max_length=80, description="Where the user would buy in the US, e.g. 'New York City'.")
    us_tax_rate_percent: Decimal | None = Field(None, ge=0, le=20, description="Sales tax rate the user stated, in percent.")
    other_purchases_usd: Decimal = Field(Decimal("0"), ge=0, le=1_000_000, description="Value of other goods the user will bring home from the trip, in USD.")
    duty_rate_percent: Decimal | None = Field(
        None, ge=0, le=100,
        description="Only if the user stated it: the US duty rate (percent) for this item's tariff code, applied to value above the "
                    "flat-rate band. Never fill this yourself; leave null.",
    )
    provenance: dict[str, Provenance] = Field(
        default_factory=dict,
        description="For each field you set: user (the user said it), inferred (you deduced it), or default.",
    )
    uncertainties: list[str] = Field(default_factory=list, max_length=10, description="Anything the user should double-check.")

    @field_validator("provenance", mode="before")
    @classmethod
    def _provenance_synonyms(cls, v):
        if not isinstance(v, dict):
            return v
        return {k: _provenance(val) for k, val in v.items() if isinstance(val, str)}

    def _check_tax(self) -> None:
        if self.us_tax_mode == "location" and not self.us_tax_location:
            raise ValueError("us_tax_mode is 'location' but us_tax_location is empty")
        if self.us_tax_mode == "rate" and self.us_tax_rate_percent is None:
            raise ValueError("us_tax_mode is 'rate' but us_tax_rate_percent is empty")


class ComparisonProposal(TripAnswers):
    """What the agent proposes and the user approves or edits: one item, one or more destinations.

    One destination = trip check; several = cheapest places (ranked). No arithmetic happens until approval."""

    product_name: str = Field(min_length=2, max_length=160, description="Exact product, including variant (size, material).")
    brand: str | None = Field(None, max_length=80, description="The brand, e.g. 'Zara'.")
    us_price_usd: Decimal = Field(gt=0, le=1_000_000, description="US list price in USD.")
    us_price_basis: PriceBasis | None = Field(None, description="Where the US price came from.")
    us_price_url: str | None = Field(None, max_length=600, description="Link to the listing, when the US price came from search_prices.")
    us_price_listing: dict | None = None  # filled by the server
    us_listing_confirmed: bool | None = None  # set only by the user on the review card
    destinations: list[DestinationQuote] = Field(min_length=1, max_length=8)

    @field_validator("us_price_basis", mode="before")
    @classmethod
    def _basis_synonyms(cls, v):
        return _basis(v)

    @model_validator(mode="after")
    def _consistent(self) -> "ComparisonProposal":
        self._check_tax()
        codes = [d.country for d in self.destinations]
        if len(set(codes)) != len(codes):
            raise ValueError("each country may appear only once in destinations")
        if self.us_price_basis == "price_search" and not self.us_price_url:
            raise ValueError("us_price_basis is 'price_search' but us_price_url is empty")
        # Labels for fields that don't exist (e.g. offer ids) carry no meaning: drop them rather than reject.
        self.provenance = {k: v for k, v in self.provenance.items() if k in PROPOSAL_FIELDS}
        return self


Kind = Literal["calculated", "sourced", "user", "assumption", "not_calculated", "found_online"]


class LineItem(BaseModel):
    """One row of the breakdown. low == high for an exact amount; both None when not calculated."""

    label: str
    low: Decimal | None
    high: Decimal | None
    kind: Kind
    note: str = ""
    source_url: str | None = None


class Citation(BaseModel):
    title: str
    url: str
    checked: str


class Verdict(BaseModel):
    """The one-glance answer at the top of the result: the midpoint of the saving, rounded, with the range in small print."""

    tone: Literal["save", "more", "even", "unknown"]
    text: str  # e.g. "Save about $470 in Paris"
    range_text: str = ""  # e.g. "Estimated range: save $452 to $484"


class EligibilityCheck(BaseModel):
    """One détaxe condition and whether this traveler meets it."""

    label: str
    status: Literal["pass", "fail", "unknown"]
    note: str = ""


class ChecklistStage(BaseModel):
    stage: Literal["shop", "leaving", "arriving_us"]
    title: str
    items: list[str]


class ComparisonResult(BaseModel):
    """One item in one destination vs the US."""

    product_name: str
    country: str
    country_name: str
    currency: str
    headline: str
    verdict: Verdict
    eligibility: list[EligibilityCheck]
    timeline: list[ChecklistStage]
    us_total_usd: Decimal
    dest_net_low_usd: Decimal | None
    dest_net_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    refund_status: Literal["user_quoted", "estimated", "bounded", "not_eligible", "not_calculated", "no_scheme"]
    customs_status: Literal["estimated", "partial", "user_rate", "not_calculated", "none_due"]
    # Value above the exemption + flat-rate band, dutied at the item's own tariff rate (None if there is none).
    above_band_usd: Decimal | None = None
    # Savings leaving out only that above-band duty (equal to the full savings when there is none). Used for ranking.
    savings_before_duty_low_usd: Decimal | None = None
    savings_before_duty_high_usd: Decimal | None = None
    us_lines: list[LineItem]
    dest_lines: list[LineItem]
    not_included: list[str]
    assumptions: list[str]
    checklist: list[str]
    citations: list[Citation]


class RankedRow(BaseModel):
    rank: int | None  # None = not rankable (something not calculated)
    country: str
    country_name: str
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    savings_mid_usd: Decimal | None = None  # midpoint of the range: what the UI shows and the ranking orders by
    percent_low: Decimal | None
    percent_high: Decimal | None
    reason: str = ""  # why a row is not ranked
    before_duty: bool = False  # ranked on savings that leave out the duty above the flat-rate band
    above_band_usd: Decimal | None = None
    result: ComparisonResult | None  # None when the row could not be calculated at all (e.g. no exchange rate)


class RankingResult(BaseModel):
    """Cheapest places: one item across several destinations, ordered by midpoint saving."""

    product_name: str
    us_total_usd: Decimal
    headline: str
    verdict: Verdict
    top_n: int
    ranked: list[RankedRow]
    unranked: list[RankedRow]


# ---------- Trip cart ----------

class CartItemIn(BaseModel):
    """An item the user approved on a review card, plus the country and shop where they plan to buy it."""

    proposal: dict
    country: str = Field("fr", description="Which of the proposal's destinations this item is bought in. A cart holds one country.")
    brand: str = Field(min_length=1, max_length=80)
    store: str = Field(min_length=1, max_length=80, description="The shop. Items from the same shop count together toward the country's refund minimum (assumed bought in one visit).")


class CartRequest(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=25)
    other_purchases_usd: Decimal = Field(Decimal("0"), ge=0, le=1_000_000)


class CartItemResult(BaseModel):
    index: int
    product_name: str
    brand: str
    store: str
    price_local: Decimal
    price_usd: Decimal
    us_total_usd: Decimal
    refund_low_usd: Decimal
    refund_high_usd: Decimal | None
    duty_low_usd: Decimal
    duty_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    savings_mid_usd: Decimal | None = None
    buy_abroad: bool
    reason: str


class CartStore(BaseModel):
    store: str
    items: list[int]
    planned_total_local: Decimal  # what the plan buys here; counts toward the minimum
    minimum_local: Decimal | None
    meets_minimum: bool | None
    short_by_local: Decimal | None
    tax_free: Literal["yes", "no", "unknown"]
    refund_low_usd: Decimal
    refund_high_usd: Decimal | None
    refund_if_qualified_low_usd: Decimal | None = None
    refund_if_qualified_high_usd: Decimal | None = None
    note: str = ""


class CartBrand(BaseModel):
    brand: str
    items: int
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    savings_mid_usd: Decimal | None = None


class CartCustoms(BaseModel):
    status: Literal["estimated", "partial", "not_calculated", "none_due"]
    value_usd: Decimal  # France purchases in the plan + other purchases
    other_purchases_usd: Decimal
    exemption_usd: Decimal | None
    band_ceiling_usd: Decimal | None
    duty_low_usd: Decimal
    duty_high_usd: Decimal | None
    above_band_usd: Decimal = Decimal("0")  # value dutied at each product's own tariff rate: not estimated


class CartResult(BaseModel):
    # Field names say fr/eur/france from when the cart was France-only; the amounts are in the cart country's
    # currency and "buy_abroad" means "buy in the cart's country".
    country: str = "fr"
    country_name: str = "France"
    currency: str = "EUR"
    verdict: Verdict
    headline: str
    items: list[CartItemResult]
    stores: list[CartStore]
    brands: list[CartBrand]
    customs: CartCustoms
    plan_us_total_usd: Decimal
    plan_abroad_low_usd: Decimal | None
    plan_abroad_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    savings_mid_usd: Decimal | None = None
    not_included: list[str]
    assumptions: list[str]
    citations: list[Citation]
