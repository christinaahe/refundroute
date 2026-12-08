"""Deterministic price math. The model never does arithmetic (CLAUDE.md §5).

Every line item is rounded to cents, and totals are sums of rounded line items, so the
numbers a user sees always add up.
"""

from decimal import ROUND_HALF_UP, Decimal

from refundroute.fx import FxQuote
from refundroute.fx import fallback as fx_fallback
from refundroute.policy import Policy, Sourced
from refundroute.schemas import (
    ChecklistStage,
    Citation,
    ComparisonProposal,
    ComparisonResult,
    EligibilityCheck,
    LineItem,
    Verdict,
)

CENT = Decimal("0.01")
ZERO = Decimal("0")

PABLO_URL = "https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo"
CBP_RETURN_URL = "https://www.cbp.gov/travel/us-citizens/know-before-you-go/what-expect-when-you-return"


class CalculationError(ValueError):
    """The approved proposal cannot be calculated (e.g. no exchange rate)."""


def money(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def usd(amount: Decimal) -> str:
    return f"${money(amount):,.2f}"


def eur(amount: Decimal) -> str:
    return f"€{money(amount):,.2f}"


def pct(share: Decimal) -> str:
    """0.08875 -> '8.875%'."""
    text = f"{(share * 100).normalize():f}"
    return f"{text}%"


def span(low: Decimal | None, high: Decimal | None) -> str:
    if low is None and high is None:
        return "unknown"
    if low is None:
        return f"up to {usd(high)}"
    if high is None:
        return f"at least {usd(low)}"
    return usd(low) if money(low) == money(high) else f"{usd(low)}–{usd(high)}"


def flat_rate_duty(value: Decimal, exemption: Decimal, band: Decimal, rate: Decimal) -> Decimal:
    """Duty at the flat rate on value above the exemption, up to the band (19 CFR 148.101–102)."""
    return min(max(ZERO, value - exemption), band) * rate


def calculate(p: ComparisonProposal, policy: Policy, fx_quote: FxQuote | None = None) -> ComparisonResult:
    """fx_quote: the rate to use (live or fallback). Omitted, the stored policy rate is used, which keeps tests reproducible."""
    citations: dict[str, Citation] = {}

    def cite(s: Sourced) -> str:
        citations.setdefault(s.source, Citation(title=s.source_title, url=s.source, checked=s.checked))
        return s.source

    not_included: list[str] = []
    assumptions: list[str] = []

    # --- Exchange rate ---
    quote = fx_quote if fx_quote is not None else fx_fallback(policy)
    if p.usd_per_eur is not None:
        fx = p.usd_per_eur
        assumptions.append(f"Exchange rate you entered: 1 EUR = {fx} USD.")
    elif quote is not None:
        fx = quote.usd_per_eur
        citations.setdefault(quote.source, Citation(title=quote.source_title, url=quote.source, checked=quote.as_of))
        where = "latest ECB reference rate" if quote.live else "stored ECB reference rate; the live rate was unavailable"
        assumptions.append(f"Exchange rate: 1 EUR = {fx} USD ({where}, {quote.as_of}). This is a mid-market reference rate: what you actually pay depends on your card's conversion rate and any foreign transaction fee (often up to 3%), which are not included. If the shop offers to charge you in dollars, paying in euros is usually cheaper.")
    else:
        raise CalculationError("No checked exchange rate is on file. Enter the EUR→USD rate.")

    # --- US side ---
    us_lines = [LineItem(label="US list price", low=money(p.us_price_usd), high=money(p.us_price_usd), kind=_kind(p, "us"), note=_basis_note(p, "us"), source_url=_listing_url(p, "us"))]
    us_tax = ZERO
    if p.us_tax_mode == "included":
        assumptions.append("The US price already includes sales tax.")
    elif p.us_tax_mode == "omitted":
        not_included.append("US sales tax (you chose to leave it out)")
    elif p.us_tax_mode == "rate":
        us_tax = money(p.us_price_usd * p.us_tax_rate_percent / 100)
        us_lines.append(LineItem(label=f"Sales tax ({p.us_tax_rate_percent}%, your rate)", low=us_tax, high=us_tax, kind="user"))
    else:
        found = policy.sales_tax(p.us_tax_location or "")
        exemption = policy.clothing_exemption(p.us_tax_location or "")
        if found and p.item_category == "clothing_footwear" and exemption and p.us_price_usd < exemption.value:
            label, _ = found
            us_lines.append(LineItem(
                label=f"Sales tax ({label}): exempt", low=ZERO, high=ZERO, kind="sourced", source_url=cite(exemption),
                note=f"Clothing and footwear under {usd(exemption.value)} per item or pair are exempt from sales tax here.",
            ))
        elif found:
            label, rate = found
            us_tax = money(p.us_price_usd * rate.value)
            note = ""
            if p.item_category == "clothing_footwear" and exemption:
                note = f"Clothing and footwear are exempt only under {usd(exemption.value)}; this item is above that."
            us_lines.append(LineItem(label=f"Sales tax ({label}, {pct(rate.value)})", low=us_tax, high=us_tax, kind="sourced", source_url=cite(rate), note=note))
        else:
            us_lines.append(LineItem(label=f"Sales tax ({p.us_tax_location})", low=None, high=None, kind="not_calculated", note="No checked rate on file for this location."))
            not_included.append(f"US sales tax for {p.us_tax_location} (no checked rate on file; enter the rate to include it)")
    us_total = money(p.us_price_usd) + us_tax

    # --- France: price ---
    fr_price_usd = money(p.fr_price_eur * fx)
    fr_lines = [
        LineItem(
            label=f"France list price ({eur(p.fr_price_eur)}, VAT included)",
            low=fr_price_usd,
            high=fr_price_usd,
            kind=_kind(p, "fr"),
            note=_basis_note(p, "fr"),
            source_url=_listing_url(p, "fr"),
        )
    ]
    assumptions.append("The French list price already includes VAT; VAT is not added again.")

    # --- France: VAT refund ---
    refund_low, refund_high, refund_status, refund_line = _refund(p, policy, fx, cite, assumptions)
    fr_lines.append(refund_line)
    if refund_status == "not_calculated":
        not_included.append("VAT refund (the French VAT rate is not verified yet)")

    # --- US customs on return ---
    customs_low, customs_high, customs_status, customs_line = _customs(p, policy, p.fr_price_eur * fx, cite, assumptions)
    fr_lines.append(customs_line)
    if customs_status == "not_calculated":
        not_included.append("US customs duty (the exemption or duty rate is not verified yet)")
    elif customs_status == "partial":
        not_included.append("Duty on value above the flat-rate band (depends on the product's tariff classification)")

    # --- Totals (sums of rounded lines) ---
    fr_net_high = None if customs_high is None else fr_price_usd - refund_low + customs_high
    fr_net_low = None if refund_high is None else fr_price_usd - refund_high + customs_low
    savings_low = None if fr_net_high is None else us_total - fr_net_high
    savings_high = None if fr_net_low is None else us_total - fr_net_low

    timeline = _timeline(refund_status, policy)
    return ComparisonResult(
        product_name=p.product_name,
        headline=_headline(us_total, fr_net_low, fr_net_high, fr_price_usd + customs_low),
        verdict=_verdict(savings_low, savings_high),
        eligibility=_eligibility(p, policy),
        timeline=timeline,
        us_total_usd=us_total,
        fr_net_low_usd=fr_net_low,
        fr_net_high_usd=fr_net_high,
        savings_low_usd=savings_low,
        savings_high_usd=savings_high,
        refund_status=refund_status,
        customs_status=customs_status,
        us_lines=us_lines,
        fr_lines=fr_lines,
        not_included=not_included,
        assumptions=assumptions,
        checklist=[f"{stage.title}: {item}" for stage in timeline for item in stage.items],
        citations=list(citations.values()),
    )


BASIS_NOTES = {
    "catalog": "From RefundRoute's catalog (official brand site, checked date on file).",
    "brand_website": "From the brand's website (entered by you).",
    "sales_associate_quote": "Quoted by a sales associate (entered by you).",
    "other": "Entered by you.",
}


def _basis_note(p: ComparisonProposal, side: str) -> str:
    basis = getattr(p, f"{side}_price_basis")
    if basis == "price_search":
        listing = getattr(p, f"{side}_price_listing") or {}
        store = "the brand's own store" if listing.get("kind") == "official" else "a retailer"
        found = f", found {listing['found_at']}" if listing.get("found_at") else ""
        return f"Online listing from {listing.get('seller') or 'a seller'} ({store}{found}). Prices change: open the link to check it's the same item."
    return BASIS_NOTES.get(basis, "")


def _kind(p: ComparisonProposal, side: str) -> str:
    basis = getattr(p, f"{side}_price_basis")
    if basis == "price_search":
        return "found_online"
    field = "us_price_usd" if side == "us" else "fr_price_eur"
    return "sourced" if p.provenance.get(field) == "catalog" or basis == "catalog" else "user"


def _listing_url(p: ComparisonProposal, side: str) -> str | None:
    return getattr(p, f"{side}_price_url") if getattr(p, f"{side}_price_basis") == "price_search" else None


def _refund(p, policy, fx, cite, assumptions):
    """Returns (low_usd, high_usd or None, status, line). low is always known (a refund is never negative)."""
    label = "VAT refund (détaxe)"
    minimum = policy.get("fr_detaxe_min_purchase_eur")
    min_age = policy.get("fr_detaxe_min_age")
    max_stay = policy.get("fr_detaxe_max_stay_months")

    reasons = []
    if p.age_16_or_over is False and min_age:
        cite(min_age)
        reasons.append(f"travelers must be {min_age.value} or older")
    if p.stay_under_6_months is False and max_stay:
        cite(max_stay)
        reasons.append(f"the stay in France must be under {max_stay.value} months")
    if p.shop_offers_tax_free == "no":
        reasons.append("the shop does not offer tax-free sales")
    store_total = p.same_store_total_eur or p.fr_price_eur
    if minimum and store_total <= minimum.value:
        cite(minimum)
        reasons.append(f"the same-shop, same-day total ({eur(store_total)}) must be over {eur(minimum.value)}")
    if reasons:
        line = LineItem(label=label, low=ZERO, high=ZERO, kind="sourced", note="Not eligible: " + "; ".join(reasons) + ".", source_url=PABLO_URL)
        return ZERO, ZERO, "not_eligible", line

    unconfirmed = []
    if p.age_16_or_over is None:
        unconfirmed.append("age 16 or over")
    if p.stay_under_6_months is None:
        unconfirmed.append("stay under 6 months")
    if p.shop_offers_tax_free == "unknown":
        unconfirmed.append("the shop offers tax-free sales")
    if minimum is None:
        unconfirmed.append("the minimum purchase rule")
    uncertain = bool(unconfirmed)
    if uncertain:
        assumptions.append("Not confirmed: " + ", ".join(unconfirmed) + ". The low end of the refund assumes you get nothing back.")

    rate = policy.get("fr_standard_vat_rate")
    fees = policy.fee_share()

    if p.quoted_refund_eur is not None:
        amount = money(p.quoted_refund_eur * fx)
        low = ZERO if uncertain else amount
        note = f"Refund the shop quoted: {eur(p.quoted_refund_eur)}."
        return low, amount, "user_quoted", LineItem(label=label, low=-amount, high=-low, kind="user", note=note)

    if rate is None:
        line = LineItem(label=label, low=None, high=None, kind="not_calculated", note="The French VAT rate is not verified yet, so the refund is not estimated. Enter the refund the shop quotes to include it.")
        return ZERO, None, "not_calculated", line

    cite(rate)
    vat_eur = p.fr_price_eur * rate.value / (1 + rate.value)
    vat_usd = money(vat_eur * fx)
    if fees:
        fee_low, fee_high = fees
        cite(fee_low)
        high = money(vat_eur * (1 - fee_low.value) * fx)
        low = ZERO if uncertain else money(vat_eur * (1 - fee_high.value) * fx)
        fees_text = f"{pct(fee_low.value)}–{pct(fee_high.value)}"
        if fee_low.basis == "assumption":
            note = (
                f"VAT in the price is {eur(vat_eur)} ({pct(rate.value)}). Assumes the shop or refund operator keeps {fees_text} of it: "
                "operators don't publish their fees, so this is an estimate. Ask the shop what it will refund."
            )
            assumptions.append(
                f"Refund fees are an assumption ({fees_text} of the VAT kept by the shop or operator). Operators don't publish fees; "
                "if the shop quotes a refund, enter it on the review card."
            )
            kind = "assumption"
        else:
            note = f"VAT in the price is {eur(vat_eur)} ({pct(rate.value)}); shops and refund operators keep {fees_text} of it."
            kind = "calculated"
        return low, high, "estimated", LineItem(label=label, low=-high, high=-low, kind=kind, note=note, source_url=rate.source)

    note = f"VAT in the price is {eur(vat_eur)} ({pct(rate.value)}). Shops and refund operators keep a fee that is not on file, so the refund is shown from nothing up to the full VAT. Ask the shop what it will refund."
    assumptions.append("Refund range runs from no refund to the full VAT with no fees; the real payout is in between.")
    return ZERO, vat_usd, "bounded", LineItem(label=label, low=-vat_usd, high=ZERO, kind="calculated", note=note, source_url=rate.source)


def _customs(p, policy, item_value_usd, cite, assumptions):
    """Returns (low_usd, high_usd or None, status, line) for the duty this item adds."""
    label = "US customs duty on return"
    exemption = policy.get("us_returning_resident_exemption_usd")
    band = policy.get("us_flat_duty_band_usd")
    rate = policy.get("us_flat_duty_rate")
    if not (exemption and band and rate):
        line = LineItem(label=label, low=None, high=None, kind="not_calculated", note="Exemption or duty rate not verified.", source_url=CBP_RETURN_URL)
        return ZERO, None, "not_calculated", line

    for s in (exemption, band, rate):
        cite(s)
    other = p.other_purchases_usd
    total = other + item_value_usd
    added = money(
        flat_rate_duty(total, exemption.value, band.value, rate.value)
        - flat_rate_duty(other, exemption.value, band.value, rate.value)
    )
    ceiling = exemption.value + band.value
    above_band = max(ZERO, total - ceiling) - max(ZERO, other - ceiling)

    assumptions.append(
        "Customs value is the French retail price including VAT (19 CFR 148.101 \"fair retail value\"), even if VAT is refunded."
    )
    assumptions.append(
        f"Duty shown is what this item adds on top of {usd(other)} of other purchases. CBP applies the "
        f"{usd(exemption.value)} exemption to the highest-duty items first, so the real split may differ."
    )

    if total > exemption.value:
        assumptions.append(
            "Duty uses the 3% flat rate from 19 CFR 148.102. A 2026 tariff excluded travelers' personal baggage, but we have not "
            "confirmed how tariffs in force after July 24, 2026 treat it. Check CBP before relying on the duty estimate."
        )

    if above_band > 0:
        note = (
            f"{usd(exemption.value)} exemption, then {pct(rate.value)} on the next {usd(band.value)}. "
            f"{usd(above_band)} of this item is above that band and is dutied at the product's own tariff rate, which is not estimated."
        )
        return added, None, "partial", LineItem(label=label, low=added, high=None, kind="calculated", note=note, source_url=rate.source)
    if added == 0:
        note = f"Covered by the {usd(exemption.value)} personal exemption (with your other purchases)."
        return ZERO, ZERO, "none_due", LineItem(label=label, low=ZERO, high=ZERO, kind="calculated", note=note, source_url=exemption.source)
    note = f"{usd(exemption.value)} exemption, then a flat {pct(rate.value)} on the next {usd(band.value)}."
    return added, added, "estimated", LineItem(label=label, low=added, high=added, kind="calculated", note=note, source_url=rate.source)


def _headline(us_total: Decimal, low: Decimal | None, high: Decimal | None, before_refund: Decimal) -> str:
    us = f"{usd(us_total)} in the US"
    if low is None and high is None:
        # Neither bound is known: report the one solid number, the France cost before any refund.
        return (
            f"Before any VAT refund, France costs at least {usd(before_refund)} (price plus the duty we can estimate), vs {us}. "
            "The refund and part of the duty are not calculated, so the final comparison is open."
        )
    if low is not None and high is not None:
        cost = f"France costs about {span(low, high)} after refund and customs, vs {us}"
        if high < us_total:
            return f"France is cheaper by {span(us_total - high, us_total - low)}. {cost}."
        if low > us_total:
            return f"The US is cheaper by {span(low - us_total, high - us_total)}. {cost}."
        return f"It could go either way. {cost}."
    if high is None:  # only a floor on the France cost
        if low > us_total:
            return f"The US is cheaper by at least {usd(low - us_total)}. France costs at least {usd(low)} after refund and customs, vs {us}."
        return f"France could save you up to {usd(us_total - low)}, but its full cost is unknown (at least {usd(low)}, vs {us})."
    # only a ceiling on the France cost
    if high < us_total:
        return f"France is cheaper by at least {usd(us_total - high)}. France costs at most {usd(high)} after customs, vs {us}."
    return f"It could go either way. France costs up to {usd(high)} before any VAT refund, vs {us}."


def round_down_nice(amount: Decimal) -> Decimal:
    """Round down to two significant figures, for a headline people can take in at a glance:
    906.40 -> 900, 948 -> 940, 1234 -> 1200, 57 -> 57. Never rounds up, so "over $X" stays true."""
    whole = int(amount)
    if whole < 100:
        return Decimal(whole)
    step = 10 ** (len(str(whole)) - 2)
    return Decimal(whole // step * step)


# Below this, a difference isn't worth a trip's worth of paperwork; the verdict calls it even.
EVEN_USD = Decimal("10")


def _verdict(savings_low: Decimal | None, savings_high: Decimal | None, where: str = "in Paris") -> Verdict:
    """The guaranteed part of the saving (or extra cost), rounded down. The exact range stays in the headline."""

    def over(amount: Decimal) -> str:
        nice = round_down_nice(amount)
        return f"over ${nice:,.0f}" if nice < money(amount) else f"${nice:,.0f}"

    if savings_low is not None and savings_low >= EVEN_USD:
        return Verdict(tone="save", text=f"Save {over(savings_low)} {where}")
    if savings_high is not None and savings_high <= -EVEN_USD:
        return Verdict(tone="more", text=f"Costs {over(-savings_high)} more {where}")
    if savings_low is not None and savings_high is not None:
        if savings_low > -EVEN_USD and savings_high < EVEN_USD:
            return Verdict(tone="even", text=f"About the same price {where}")
        return Verdict(tone="even", text=f"Could go either way {where}")
    if savings_high is not None and savings_high >= EVEN_USD:
        return Verdict(tone="unknown", text=f"Could save up to ${round_down_nice(savings_high):,.0f} {where}")
    return Verdict(tone="unknown", text="Not enough information to compare yet")


def _eligibility(p: ComparisonProposal, policy: Policy) -> list[EligibilityCheck]:
    """The détaxe conditions, one per row. Mirrors the checks in _refund (tested to agree)."""
    minimum = policy.get("fr_detaxe_min_purchase_eur")
    min_age = policy.get("fr_detaxe_min_age")
    max_stay = policy.get("fr_detaxe_max_stay_months")

    def yes_no(answer: bool | None) -> str:
        return "unknown" if answer is None else ("pass" if answer else "fail")

    checks = [EligibilityCheck(label="You live outside the EU (US resident)", status="pass", note="RefundRoute covers US residents only.")]
    checks.append(EligibilityCheck(
        label=f"You're {min_age.value} or older" if min_age else "You meet the minimum age",
        status=yes_no(p.age_16_or_over) if min_age else "unknown",
    ))
    checks.append(EligibilityCheck(
        label=f"Your stay in France is under {max_stay.value} months" if max_stay else "Your stay is short enough",
        status=yes_no(p.stay_under_6_months) if max_stay else "unknown",
    ))
    store_total = p.same_store_total_eur or p.fr_price_eur
    what = "your same-day total in that shop" if p.same_store_total_eur else "this item alone"
    if minimum:
        checks.append(EligibilityCheck(
            label=f"Over {eur(minimum.value)} in one shop on one day",
            status="pass" if store_total > minimum.value else "fail",
            note=f"{eur(store_total)}: {what}.",
        ))
    else:
        checks.append(EligibilityCheck(label="Minimum purchase in one shop", status="unknown", note="The minimum is not verified yet."))
    checks.append(EligibilityCheck(
        label="The shop offers tax-free (détaxe) sales",
        status={"yes": "pass", "no": "fail"}.get(p.shop_offers_tax_free, "unknown"),
        note="Assumed. Not every shop takes part, so ask before you buy." if p.shop_offers_tax_free != "no" else "",
    ))
    return checks


def _timeline(refund_status: str, policy: Policy) -> list[ChecklistStage]:
    """The to-do list in travel order. The France steps are dropped when the refund doesn't apply."""
    minimum = policy.get("fr_detaxe_min_purchase_eur")
    exemption = policy.get("us_returning_resident_exemption_usd")
    stages = []
    if refund_status != "not_eligible":
        stages += [
            ChecklistStage(stage="shop", title="In the shop", items=[
                "Ask the shop before buying whether it offers tax-free (détaxe) sales, show your passport, and get the tax-free sales slip (bordereau) with the PABLO barcode, signed by you and the seller.",
                (f"The same-shop, same-day total must be over {eur(minimum.value)}. " if minimum else "There is a minimum same-shop, same-day total. ")
                + "Purchases in different shops can't be combined.",
            ]),
            ChecklistStage(stage="leaving_france", title="Leaving France", items=[
                "Before checking your bags, scan the slip at the PABLO kiosk near the customs desk, and keep the item with you in case customs asks to see it.",
                "Deadline: validate the slip before the end of the third month after the month you bought the item.",
            ]),
        ]
    stages.append(ChecklistStage(stage="arriving_us", title="Arriving in the US", items=[
        "Declare everything you bought (Form 6059B or Mobile Passport Control) and keep receipts together in your carry-on.",
        (f"The {usd(exemption.value)} duty-free exemption" if exemption else "The duty-free exemption")
        + " requires at least 48 hours abroad, items that travel with you, and no exemption used in the past 30 days.",
    ]))
    return stages
