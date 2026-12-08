"""Validated shapes: what the agent may propose, and what the calculator returns."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Provenance = Literal["catalog", "user", "inferred", "default", "price_search"]
PRICE_BASES = ["catalog", "price_search", "brand_website", "sales_associate_quote", "other"]
PriceBasis = Literal["catalog", "price_search", "brand_website", "sales_associate_quote", "other"]
CountryCode = Literal["fr", "it", "es", "nl", "jp", "gb", "kr", "ch"]
COUNTRY_CODES = ["fr", "it", "es", "nl", "jp", "gb", "kr", "ch"]
SuggestCategory = Literal["handbags", "shoes", "small_leather_goods", "clothing"]
SUGGEST_CATEGORIES = ["handbags", "shoes", "small_leather_goods", "clothing"]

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
                                                     "search": "price_search", "catalog": "catalog", "web": "brand_website"}, "other")


def _provenance(val):
    """Map whatever label the model invents onto the five we use, by keyword; unknown labels become 'inferred'."""
    if not isinstance(val, str):
        return val
    canonical = {"catalog", "user", "inferred", "default", "price_search"}
    keywords = {"user": "user", "stated": "user", "search": "price_search", "catalog": "catalog", "default": "default"}
    return val if val in canonical else (PROVENANCE_SYNONYMS.get(val) or _by_keyword(val, keywords, "inferred"))


# Shared fields the review card shows, in order. Used for provenance checks and the UI.
PROPOSAL_FIELDS = [
    "product_name",
    "product_id",
    "us_price_usd",
    "us_price_basis",
    "us_price_url",
    "item_category",
    "us_tax_mode",
    "us_tax_location",
    "us_tax_rate_percent",
    "other_purchases_usd",
    "stay_days",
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
    # Assumed yes: people use RefundRoute to plan tax-free purchases; not asked on the review card.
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
    # Set only by the user on the review card: "Are you N or older?", one answer per minimum age (N) of the
    # destinations being compared. Keyed by N; a missing key means not answered.
    age_at_least: dict[int, bool] = Field(default_factory=dict)
    stay_days: int | None = Field(None, ge=0, le=3650, description="Length of stay abroad in days, only if the user said so; otherwise null.")
    provenance: dict[str, Provenance] = Field(
        default_factory=dict,
        description="For each field you set: catalog (from find_products), user (the user said it), inferred (you deduced it), or default.",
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
    product_id: str | None = Field(None, description="Catalog id if the product came from find_products; null for a user-described item.")
    brand: str | None = Field(None, max_length=80, description="The brand, e.g. 'Zara'. Filled from the catalog when product_id is set.")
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


class SuggestionProposal(TripAnswers):
    """Suggestions mode: the agent picks catalog items for a category; every price comes from the verified catalog."""

    category: SuggestCategory
    product_ids: list[str] = Field(min_length=1, max_length=12, description="Catalog ids returned by suggest_items.")

    @model_validator(mode="after")
    def _consistent(self) -> "SuggestionProposal":
        self._check_tax()
        if len(set(self.product_ids)) != len(self.product_ids):
            raise ValueError("each product id may appear only once")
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
    """The one-glance answer at the top of the result: a rounded-down guaranteed saving."""

    tone: Literal["save", "more", "even", "unknown"]
    text: str  # e.g. "Save over $900 in Paris"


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
    percent_low: Decimal | None
    percent_high: Decimal | None
    reason: str = ""  # why a row is not ranked
    before_duty: bool = False  # ranked on savings that leave out the duty above the flat-rate band
    above_band_usd: Decimal | None = None
    result: ComparisonResult | None  # None when the row could not be calculated at all (e.g. no exchange rate)


class RankingResult(BaseModel):
    """Cheapest places: one item across several destinations, ordered by guaranteed saving."""

    product_name: str
    us_total_usd: Decimal
    headline: str
    top_n: int
    ranked: list[RankedRow]
    unranked: list[RankedRow]


class SuggestionRow(BaseModel):
    rank: int | None
    product_id: str
    product_name: str
    best: RankedRow | None  # the item's best destination, if any is rankable
    reason: str = ""


class SuggestionResult(BaseModel):
    category: str
    headline: str
    top_n: int
    ranked: list[SuggestionRow]
    unranked: list[SuggestionRow]


# ---------- Trip cart ----------

class CartItemIn(BaseModel):
    """An item the user approved on a review card, plus where they plan to buy it in France."""

    proposal: dict
    brand: str = Field(min_length=1, max_length=80)
    store: str = Field(min_length=1, max_length=80, description="The French shop. Items from the same shop count together toward the détaxe minimum (assumed bought in one visit).")


class CartRequest(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=25)
    age_at_least: dict[int, bool] = Field(default_factory=dict)  # "Are you N or older?" keyed by France's minimum age
    stay_days: int | None = Field(None, ge=0, le=3650)
    other_purchases_usd: Decimal = Field(Decimal("0"), ge=0, le=1_000_000)


class CartItemResult(BaseModel):
    index: int
    product_name: str
    brand: str
    store: str
    fr_price_eur: Decimal
    fr_price_usd: Decimal
    us_total_usd: Decimal
    refund_low_usd: Decimal
    refund_high_usd: Decimal | None
    duty_low_usd: Decimal
    duty_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    buy_in_france: bool
    reason: str


class CartStore(BaseModel):
    store: str
    items: list[int]
    planned_total_eur: Decimal  # what the plan buys here; counts toward the minimum
    minimum_eur: Decimal | None
    meets_minimum: bool | None
    short_by_eur: Decimal | None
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
    verdict: Verdict
    headline: str
    items: list[CartItemResult]
    stores: list[CartStore]
    brands: list[CartBrand]
    customs: CartCustoms
    plan_us_total_usd: Decimal
    plan_fr_low_usd: Decimal | None
    plan_fr_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    not_included: list[str]
    assumptions: list[str]
    citations: list[Citation]
