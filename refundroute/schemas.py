"""Validated shapes: what the agent may propose, and what the calculator returns."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Provenance = Literal["catalog", "user", "inferred", "default", "price_search"]
PRICE_BASES = ["catalog", "price_search", "brand_website", "sales_associate_quote", "other"]
PriceBasis = Literal["catalog", "price_search", "brand_website", "sales_associate_quote", "other"]

BASIS_SYNONYMS = {"user": "other", "user_stated": "other", "user_provided": "other", "stated_by_user": "other",
                  "website": "brand_website", "official_website": "brand_website", "sales_associate": "sales_associate_quote",
                  "search": "price_search", "search_prices": "price_search"}
PROVENANCE_SYNONYMS = {"user_stated": "user", "user_provided": "user", "stated": "user", "search_prices": "price_search",
                       "deduced": "inferred", "assumed": "default"}

def _by_keyword(value: str, keywords: dict[str, str], fallback: str) -> str:
    lowered = value.lower()
    return next((target for word, target in keywords.items() if word in lowered), fallback)


# Fields the review card shows, in order. Used for provenance checks and the UI.
PROPOSAL_FIELDS = [
    "product_name",
    "product_id",
    "us_price_usd",
    "fr_price_eur",
    "us_price_basis",
    "fr_price_basis",
    "us_price_url",
    "fr_price_url",
    "item_category",
    "us_tax_mode",
    "us_tax_location",
    "us_tax_rate_percent",
    "usd_per_eur",
    "other_purchases_usd",
    "same_store_total_eur",
    "age_16_or_over",
    "stay_under_6_months",
    "shop_offers_tax_free",
    "quoted_refund_eur",
]


class ComparisonProposal(BaseModel):
    """What the agent proposes and the user approves or edits. No arithmetic happens until approval."""

    product_name: str = Field(min_length=2, max_length=160, description="Exact product, including variant (size, material).")
    product_id: str | None = Field(None, description="Catalog id if the product came from find_products; null for a user-described item.")
    brand: str | None = Field(None, max_length=80, description="The brand, e.g. 'Zara'. Filled from the catalog when product_id is set.")
    us_price_usd: Decimal = Field(gt=0, le=1_000_000, description="US list price in USD.")
    fr_price_eur: Decimal = Field(gt=0, le=1_000_000, description="France list price in EUR, VAT included.")
    us_price_basis: PriceBasis | None = Field(None, description="Where the US price came from.")
    fr_price_basis: PriceBasis | None = Field(None, description="Where the France price came from (e.g. a sales associate's quote).")
    us_price_url: str | None = Field(None, max_length=600, description="Link to the listing, when the US price came from search_prices.")
    fr_price_url: str | None = Field(None, max_length=600, description="Link to the listing, when the France price came from search_prices.")
    # Filled by the server from the search results, never by the model: seller, kind, found date.
    us_price_listing: dict | None = None
    fr_price_listing: dict | None = None
    # Set only by the user on the review card: they opened the searched listings and they are the same item.
    listings_confirmed: bool | None = None
    item_category: Literal["clothing_footwear", "other"] = Field(
        "other", description="clothing_footwear for clothes and shoes (some US places exempt them below a price); other for bags, accessories, jewelry, watches, everything else."
    )
    us_tax_mode: Literal["location", "rate", "included", "omitted"] = Field(
        description="location: look up the rate for us_tax_location; rate: use us_tax_rate_percent; included: US price already includes tax; omitted: leave sales tax out."
    )
    us_tax_location: str | None = Field(None, max_length=80, description="Where the user would buy in the US, e.g. 'New York City'.")
    us_tax_rate_percent: Decimal | None = Field(None, ge=0, le=20, description="Sales tax rate the user stated, in percent.")
    usd_per_eur: Decimal | None = Field(None, gt=0, le=10, description="Only if the user gave their own exchange rate; otherwise null to use the checked reference rate.")
    other_purchases_usd: Decimal = Field(Decimal("0"), ge=0, le=1_000_000, description="Value of other goods the user will bring home from the trip, in USD.")
    same_store_total_eur: Decimal | None = Field(None, gt=0, le=1_000_000, description="Total spent in the same French shop on the same day, including this item. Null means just this item.")
    age_16_or_over: bool | None = Field(None, description="Only if the user said so; otherwise null.")
    stay_under_6_months: bool | None = Field(None, description="Only if the user said so; otherwise null.")
    shop_offers_tax_free: Literal["yes", "no", "unknown"] = Field("yes", description="Whether the French shop offers tax-free (détaxe) sales. Assumed yes: people use RefundRoute to plan tax-free purchases; not asked on the review card.")
    quoted_refund_eur: Decimal | None = Field(None, ge=0, le=1_000_000, description="Refund amount the shop quoted, if the user knows it.")
    provenance: dict[str, Provenance] = Field(
        default_factory=dict,
        description="For each field you set: catalog (from find_products), user (the user said it), inferred (you deduced it), or default.",
    )
    uncertainties: list[str] = Field(default_factory=list, max_length=10, description="Anything the user should double-check.")

    @field_validator("us_price_basis", "fr_price_basis", mode="before")
    @classmethod
    def _basis_synonyms(cls, v):
        """Models naturally say 'user' for a price the user typed; that's what 'other' means."""
        if not isinstance(v, str) or v in PRICE_BASES:
            return v
        return BASIS_SYNONYMS.get(v) or _by_keyword(v, {"sales": "sales_associate_quote", "associate": "sales_associate_quote",
                                                         "search": "price_search", "catalog": "catalog", "web": "brand_website"}, "other")

    @field_validator("provenance", mode="before")
    @classmethod
    def _provenance_synonyms(cls, v):
        """Map whatever label the model invents onto the five we use, by keyword; unknown labels become 'inferred'."""
        if not isinstance(v, dict):
            return v
        canonical = {"catalog", "user", "inferred", "default", "price_search"}
        keywords = {"user": "user", "stated": "user", "search": "price_search", "catalog": "catalog", "default": "default"}
        return {k: val if val in canonical else (PROVENANCE_SYNONYMS.get(val) or _by_keyword(val, keywords, "inferred"))
                for k, val in v.items() if isinstance(val, str)}

    @model_validator(mode="after")
    def _consistent(self) -> "ComparisonProposal":
        if self.us_tax_mode == "location" and not self.us_tax_location:
            raise ValueError("us_tax_mode is 'location' but us_tax_location is empty")
        if self.us_tax_mode == "rate" and self.us_tax_rate_percent is None:
            raise ValueError("us_tax_mode is 'rate' but us_tax_rate_percent is empty")
        if self.same_store_total_eur is not None and self.same_store_total_eur < self.fr_price_eur:
            raise ValueError("same_store_total_eur must include this item, so it cannot be less than fr_price_eur")
        if self.quoted_refund_eur is not None and self.quoted_refund_eur >= self.fr_price_eur:
            raise ValueError("quoted_refund_eur must be less than fr_price_eur")
        for side in ("us", "fr"):
            if getattr(self, f"{side}_price_basis") == "price_search" and not getattr(self, f"{side}_price_url"):
                raise ValueError(f"{side}_price_basis is 'price_search' but {side}_price_url is empty")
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
    """The one-glance answer at the top of the result: a rounded-down guaranteed saving."""

    tone: Literal["save", "more", "even", "unknown"]
    text: str  # e.g. "Save over $900 in Paris"


class EligibilityCheck(BaseModel):
    """One détaxe condition and whether this traveler meets it."""

    label: str
    status: Literal["pass", "fail", "unknown"]
    note: str = ""


class ChecklistStage(BaseModel):
    stage: Literal["shop", "leaving_france", "arriving_us"]
    title: str
    items: list[str]


class ComparisonResult(BaseModel):
    product_name: str
    headline: str
    verdict: Verdict
    eligibility: list[EligibilityCheck]
    timeline: list[ChecklistStage]
    us_total_usd: Decimal
    fr_net_low_usd: Decimal | None
    fr_net_high_usd: Decimal | None
    savings_low_usd: Decimal | None
    savings_high_usd: Decimal | None
    refund_status: Literal["user_quoted", "estimated", "bounded", "not_eligible", "not_calculated"]
    customs_status: Literal["estimated", "partial", "not_calculated", "none_due"]
    us_lines: list[LineItem]
    fr_lines: list[LineItem]
    not_included: list[str]
    assumptions: list[str]
    checklist: list[str]
    citations: list[Citation]


# ---------- Trip cart ----------

class CartItemIn(BaseModel):
    """An item the user approved on a review card, plus where they plan to buy it in France."""

    proposal: dict
    brand: str = Field(min_length=1, max_length=80)
    store: str = Field(min_length=1, max_length=80, description="The French shop. Items from the same shop count together toward the détaxe minimum (assumed bought in one visit).")


class CartRequest(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=25)
    age_16_or_over: bool | None = None
    stay_under_6_months: bool | None = None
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
