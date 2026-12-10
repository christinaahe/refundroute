"""Trip cart: several approved items bought in one country, grouped by shop.

A cart is not just single comparisons added up, because two rules work across items:
- the country's refund minimum (France: over €100 per shop per day; Italy: over €70 per invoice; ...)
  counts items bought together in one shop. The cart assumes everything from one shop is bought in a
  single visit on one receipt, so it groups by shop only (the calculator applies each country's rule);
- the US duty-free exemption ($800) and the 3% flat-rate band cover the whole trip.

The plan decides, for each item, whether to buy it in the cart's country or at home, to maximize the
expected saving (the midpoint of every range, as in the single-item verdict and the ranking;
changed 2026-12-09, Gaby, was the low end). A refund with no known upper end counts at its low end. Moving an
item home can drop its shop below the minimum, so moves are tried one at a time and the best
one is kept until no move helps (greedy; carts are small).

One country per cart (any of the eight; France only until 2026-12-10): each item's proposal is cut down
to its destination for that country. Pure Decimal math on top of calculator.calculate; nothing is
stored (CLAUDE.md rule 3).
"""

from dataclasses import dataclass
from decimal import Decimal

from pydantic import ValidationError

from worldwise.calculator import ZERO, CalculationError, calculate, flat_rate_duty, midpoint, money, round_nice, usd, local, _verdict
from worldwise.fx import FxQuote
from worldwise.fx import fallback as fx_fallback
from worldwise.policy import Policy
from worldwise.schemas import (
    CartBrand,
    CartCustoms,
    CartItemResult,
    CartRequest,
    CartResult,
    CartStore,
    Citation,
    ComparisonProposal,
    DestinationQuote,
    Verdict,
)

CENT = Decimal("0.01")


@dataclass
class _Item:
    index: int
    proposal: ComparisonProposal
    brand: str
    store: str
    us_total: Decimal
    fx: Decimal

    @property
    def shop_key(self) -> str:
        return " ".join(self.store.casefold().split())

    @property
    def dest(self) -> DestinationQuote:
        return self.proposal.destinations[0]

    @property
    def price_local(self) -> Decimal:
        return self.dest.price_local

    @property
    def extra_local(self) -> Decimal:
        """Spending in the same shop that isn't in the cart, from a same-shop total the user entered."""
        d = self.dest
        return d.same_store_total_local - d.price_local if d.same_store_total_local is not None else ZERO

    @property
    def value_usd(self) -> Decimal:
        """Customs value: the VAT-inclusive French price (19 CFR 148.101), unrounded as in calculator._customs."""
        return self.price_local * self.fx

    def priced(self, store_total: Decimal, tax_free: str) -> ComparisonProposal:
        """This item with its shop's total and tax-free answer filled in."""
        d = self.dest.model_copy(update={"same_store_total_local": store_total, "shop_offers_tax_free": tax_free})
        return self.proposal.model_copy(update={"destinations": [d]})


@dataclass
class _Line:
    """One item bought in the cart's country, priced inside a given plan."""

    price_usd: Decimal
    refund_low: Decimal
    refund_high: Decimal | None

    @property
    def refund_mid(self) -> Decimal:
        """The refund the plan counts on: the midpoint, or the low end if the top is unknown."""
        return self.refund_low if self.refund_high is None else (self.refund_low + self.refund_high) / 2


def validate(request: CartRequest, policy: Policy) -> tuple[list[ComparisonProposal], list[str]]:
    """Re-validate every item the browser sends back, as /api/approve does for one item.
    Returns each proposal cut down to its destination for the cart's country (one country per cart)."""
    errors = []
    proposals = []
    country = request.items[0].country if request.items else "fr"
    if country not in policy.countries:
        return [], [f"Unknown country '{country}'."]
    name_of = policy.country(country).name
    for item in request.items:
        name = str(item.proposal.get("product_name") or "an item")
        if item.country != country:
            errors.append(f"{name} is for {policy.country(item.country).name if item.country in policy.countries else item.country}, "
                          f"but this trip cart is for {name_of}. A cart holds one country: empty it to start another.")
            continue
        try:
            p = ComparisonProposal.model_validate(item.proposal)
        except ValidationError:
            errors.append(f"The details for {name} are no longer valid. Remove it and add it again from a new comparison.")
            continue
        fr = next((d for d in p.destinations if d.country == country), None)
        if fr is None:
            errors.append(f"{name} wasn't compared in {name_of}. Add it from a comparison that includes {name_of}.")
            continue
        if (p.us_price_basis == "price_search" and p.us_listing_confirmed is not True) or (
                fr.price_basis == "price_search" and fr.listing_confirmed is not True):
            errors.append(f"{name} uses a price found online that wasn't confirmed as the same item. Remove it and add it again.")
        proposals.append(p.model_copy(update={"destinations": [fr]}))
    return proposals, errors


def build(request: CartRequest, proposals: list[ComparisonProposal], policy: Policy, fx_quote: FxQuote | None) -> CartResult:
    """The cart analysis. `proposals` are the validated items, in request order."""
    trip = {"other_purchases_usd": ZERO}
    proposals = [p.model_copy(update=trip) for p in proposals]
    code = proposals[0].destinations[0].country
    cp = policy.country(code)
    name, cur = cp.name, cp.currency
    money_local = lambda x: local(x, cur)  # noqa: E731
    fx_quote = fx_quote if fx_quote is not None and fx_quote.currency == cur else fx_fallback(policy, cur)
    citations: dict[str, Citation] = {}
    assumptions: list[str] = []

    def run(p: ComparisonProposal):
        r = calculate(p, policy, fx_quote)
        for c in r.citations:
            citations.setdefault(c.url, c)
        for a in r.assumptions:
            # The per-item duty notes don't apply: the cart computes duty for the whole trip.
            if not a.startswith(("Duty shown is what this item adds", "Duty uses the 3% flat rate")) and a not in assumptions:
                assumptions.append(a)
        return r

    items = []
    for i, (p, raw) in enumerate(zip(proposals, request.items)):
        r = run(p)
        fx = p.destinations[0].usd_per_unit or fx_quote.usd_per_unit
        items.append(_Item(index=i, proposal=p, brand=raw.brand.strip(), store=raw.store.strip(), us_total=r.us_total_usd, fx=fx))

    minimum = cp.min_purchase()
    before_tax = cp.min_purchase_before_tax() and cp.get("vat_rate") is not None
    vat = cp.get("vat_rate").value if before_tax else ZERO

    def measured(total: Decimal) -> Decimal:
        """The shop total as the minimum measures it (Japan: before tax; listed prices include it)."""
        return total / (1 + vat) if before_tax else total
    exemption = policy.get("us_returning_resident_exemption_usd")
    band = policy.get("us_flat_duty_band_usd")
    rate = policy.get("us_flat_duty_rate")
    customs_known = bool(exemption and band and rate)
    if customs_known:
        for s in (exemption, band, rate):
            citations.setdefault(s.source, Citation(title=s.source_title, url=s.source, checked=s.checked))

    def shop_answer(group: list[_Item]) -> str:
        answers = {it.dest.shop_offers_tax_free for it in group}
        return "no" if "no" in answers else "yes" if answers == {"yes"} else "unknown"

    def price_abroad(group: list[_Item], store_total: Decimal) -> dict[int, _Line]:
        tax_free = shop_answer(group)
        out = {}
        for it in group:
            r = run(it.priced(store_total, tax_free))
            refund = next(line for line in r.dest_lines if "refund" in line.label.lower())  # "VAT refund", "Consumption tax refund", ...
            refund_high = None if refund.low is None else -refund.low
            refund_low = ZERO if refund.high is None else -refund.high
            out[it.index] = _Line(price_usd=r.dest_lines[0].low, refund_low=refund_low, refund_high=refund_high)
        return out

    def shop_total(group: list[_Item]) -> Decimal:
        # Cart items, plus the largest non-cart spend the user mentioned for this shop
        # (several items' same-shop totals likely describe the same other purchases).
        return sum((it.price_local for it in group), ZERO) + max((it.extra_local for it in group), default=ZERO)

    def customs(abroad: list[_Item]) -> CartCustoms:
        other = request.other_purchases_usd
        value = other + sum((it.value_usd for it in abroad), ZERO)
        if not customs_known:
            return CartCustoms(status="not_calculated", value_usd=money(value), other_purchases_usd=other, exemption_usd=None,
                               band_ceiling_usd=None, duty_low_usd=ZERO, duty_high_usd=None)
        ceiling = exemption.value + band.value
        added = money(flat_rate_duty(value, exemption.value, band.value, rate.value) - flat_rate_duty(other, exemption.value, band.value, rate.value))
        above = max(ZERO, value - ceiling) - max(ZERO, other - ceiling)
        status = "partial" if above > 0 else ("none_due" if added == 0 else "estimated")
        return CartCustoms(status=status, value_usd=money(value), other_purchases_usd=other, exemption_usd=exemption.value,
                           band_ceiling_usd=ceiling, duty_low_usd=added, duty_high_usd=None if status == "partial" else added,
                           above_band_usd=money(max(ZERO, above)))

    def evaluate(plan: set[int]):
        """Price the plan: (lines per item, customs, expected (midpoint) saving used to compare plans)."""
        abroad = [it for it in items if it.index in plan]
        groups: dict[str, list[_Item]] = {}
        for it in abroad:
            groups.setdefault(it.shop_key, []).append(it)
        lines: dict[int, _Line] = {}
        for group in groups.values():
            lines |= price_abroad(group, shop_total(group))
        duty = customs(abroad)
        expected = sum((it.us_total - lines[it.index].price_usd + lines[it.index].refund_mid for it in abroad), ZERO)
        expected -= duty.duty_high_usd if duty.duty_high_usd is not None else duty.duty_low_usd
        return lines, duty, expected

    # Greedy plan: start with everything bought abroad; move home whichever item helps most.
    plan = {it.index for it in items}
    _, _, best = evaluate(plan)
    while plan:
        moves = [(evaluate(plan - {i})[2], i) for i in sorted(plan)]
        gain, move = max(moves, key=lambda m: (m[0], -m[1]))
        if gain <= best + CENT:
            break
        plan.discard(move)
        best = gain
    lines, duty, _ = evaluate(plan)
    everything, everything_duty, _ = evaluate({it.index for it in items})

    # Duty for the trip, split across the items bought abroad by value (shares add up to the total).
    # Duty above the flat-rate band (or unverified duty) can't be estimated; savings are shown
    # before it, and the verdict and headline say so, rather than every saving turning open-ended.
    shares = _split(duty.duty_low_usd, [it for it in items if it.index in plan])

    results = []
    for it in items:
        if it.index in plan:
            line, d_low = lines[it.index], shares[it.index]
        else:  # shown as if added to the full cart, so the reason has numbers behind it
            line, d_low = everything[it.index], _split(everything_duty.duty_low_usd, items)[it.index]
        d_high = d_low
        s_low = it.us_total - (line.price_usd - line.refund_low + d_high)
        s_high = None if line.refund_high is None else it.us_total - (line.price_usd - line.refund_high + d_low)
        results.append(CartItemResult(
            index=it.index, product_name=it.proposal.product_name, brand=it.brand, store=it.store,
            price_local=it.price_local, price_usd=line.price_usd, us_total_usd=it.us_total,
            refund_low_usd=line.refund_low, refund_high_usd=line.refund_high, duty_low_usd=d_low, duty_high_usd=d_high,
            savings_low_usd=s_low, savings_high_usd=s_high, savings_mid_usd=_mid(s_low, s_high), buy_abroad=it.index in plan,
            reason=_reason(it.index in plan, s_low, s_high, name),
        ))

    stores = _stores(items, plan, lines, minimum, price_abroad, shop_answer, shop_total, measured, money_local)
    brands = _brands(results)

    in_plan = [r for r in results if r.buy_abroad]
    plan_us = sum((r.us_total_usd for r in in_plan), ZERO)
    refunds_high = [r.refund_high_usd for r in in_plan]
    plan_abroad_low = None if None in refunds_high else sum((r.price_usd - r.refund_high_usd for r in in_plan), ZERO) + duty.duty_low_usd
    plan_abroad_high = sum((r.price_usd - r.refund_low_usd for r in in_plan), ZERO) + duty.duty_low_usd
    savings_low = None if plan_abroad_high is None else plan_us - plan_abroad_high
    savings_high = None if plan_abroad_low is None else plan_us - plan_abroad_low

    not_included = []
    if duty.status == "partial":
        not_included.append(
            f"Duty on the {usd(duty.above_band_usd)} of your {name} purchases above the {usd(duty.band_ceiling_usd)} flat-rate band: "
            "it depends on each product's tariff rate, so savings are shown before it"
        )
    if duty.status == "not_calculated":
        not_included.append("US customs duty (the exemption or duty rate is not verified yet)")
    if any(r.refund_high_usd is None for r in in_plan):
        not_included.append("VAT refund for some items (not calculated)")

    if customs_known:
        assumptions.append(
            f"Customs covers the whole trip: one {usd(exemption.value)} duty-free exemption, then {rate.value * 100:.0f}% on the next "
            f"{usd(band.value)}, applied to everything you bring home from {name} (tax-inclusive prices) plus {usd(request.other_purchases_usd)} "
            "of other purchases. Each item's duty is its share by value; CBP applies the exemption to the highest-duty items first, so the real split may differ."
        )
        if duty.duty_low_usd > 0:
            assumptions.append(
                "Duty uses the 3% flat rate from 19 CFR 148.102. A 2026 tariff excluded travelers' personal baggage, but we have not "
                "confirmed how tariffs in force after July 24, 2026 treat it. Check CBP before relying on the duty estimate."
            )
    assumptions.append(
        f"The plan buys an item in {name} only if that raises your expected saving (the middle of each range), "
        "counting each shop's minimum and the shared customs exemption. Everything from one shop is assumed to be bought in a single visit, "
        f"on one receipt" + (f" ({name}'s minimum: {minimum[2]})." if minimum else ".")
    )

    if not plan:
        verdict = Verdict(tone="more", text="Buy everything at home")
        headline = f"None of your {len(items)} item(s) is cheaper in {name} once refunds and customs are counted."
    else:
        where = {"partial": "before extra duty", "not_calculated": "before customs duty"}.get(duty.status, f"by shopping in {name}")
        verdict = _verdict(savings_low, savings_high, where=where)
        home = len(items) - len(plan)
        cost = f"about {_about(midpoint(plan_abroad_low, plan_abroad_high))}" if plan_abroad_low is not None else f"at most {usd(plan_abroad_high)}"
        headline = (
            f"Buy {len(plan)} of {len(items)} item(s) in {name}" + (f" and {home} at home" if home else "")
            + f". In {name} they cost {cost} after refunds and the duty we can estimate, vs {usd(plan_us)} at home."
        )
        if duty.status == "partial":
            headline += f" Duty on the {usd(duty.above_band_usd)} above {usd(duty.band_ceiling_usd)} is not included."
        elif duty.status == "not_calculated":
            headline += " US customs duty is not included (not verified yet)."
        else:
            headline = headline.replace("after refunds and the duty we can estimate", "after refunds and customs")

    return CartResult(
        country=code, country_name=name, currency=cur,
        verdict=verdict, headline=headline, items=results, stores=stores, brands=brands, customs=duty,
        plan_us_total_usd=plan_us, plan_abroad_low_usd=plan_abroad_low, plan_abroad_high_usd=plan_abroad_high,
        savings_low_usd=savings_low, savings_high_usd=savings_high, savings_mid_usd=_mid(savings_low, savings_high),
        not_included=not_included, assumptions=assumptions, citations=list(citations.values()),
    )


def _split(total: Decimal, group: list[_Item]) -> dict[int, Decimal]:
    """Split a duty total across items by customs value, in cents, adding up exactly."""
    out = {it.index: ZERO for it in group}
    value = sum((it.value_usd for it in group), ZERO)
    if not group or total == 0 or value == 0:
        return out
    running = ZERO
    for it in group[:-1]:
        out[it.index] = money(total * it.value_usd / value)
        running += out[it.index]
    out[group[-1].index] = total - running
    return out


def _mid(low: Decimal | None, high: Decimal | None) -> Decimal | None:
    """Midpoint of a saving range; a saving with no known top counts at its low end (as in the plan)."""
    return low if high is None else midpoint(low, high)


def _about(amount: Decimal) -> str:
    return f"${round_nice(amount):,.0f}"


def _reason(abroad: bool, low: Decimal | None, high: Decimal | None, name: str = "France") -> str:
    mid = _mid(low, high)
    if abroad:
        if mid is not None and mid > 0:
            return f"Saves about {_about(mid)} in {name}."
        return f"Worth buying in {name} as part of the cart (it helps a shop reach the minimum)."
    if mid is not None and mid <= 0:
        return f"Cheaper at home by about {_about(-mid)}."
    return "Buying it at home leaves you better off overall (it adds duty for the rest of the trip)."


def _meets(total: Decimal, minimum) -> bool:
    amount, comparison, _ = minimum
    return total > amount.value if comparison == "over" else total >= amount.value


def _stores(items, plan, lines, minimum, price_abroad, shop_answer, shop_total, measured=lambda t: t, money_local=None) -> list[CartStore]:
    money_local = money_local or (lambda x: local(x, "EUR"))
    # The listed (tax-inclusive) total that just reaches the minimum; for a before-tax minimum (Japan), scale it up.
    raw_lowest = None if minimum is None else (minimum[0].value + CENT if minimum[1] == "over" else minimum[0].value)
    lowest = None if raw_lowest is None else (raw_lowest if measured(Decimal(100)) == 100 else
                                              (raw_lowest * Decimal(100) / measured(Decimal(100))).quantize(CENT))
    groups: dict[str, list[_Item]] = {}
    for it in items:
        groups.setdefault(it.shop_key, []).append(it)
    out = []
    for group in groups.values():
        bought = [it for it in group if it.index in plan]
        total = shop_total(bought) if bought else ZERO
        refunds_high = [lines[it.index].refund_high for it in bought]
        store = CartStore(
            store=group[0].store, items=[it.index for it in group], planned_total_local=total,
            minimum_local=minimum[0].value if minimum else None,
            meets_minimum=None if minimum is None or not bought else _meets(measured(total), minimum),
            short_by_local=None, tax_free=shop_answer(group),
            refund_low_usd=sum((lines[it.index].refund_low for it in bought), ZERO),
            refund_high_usd=None if None in refunds_high else sum(refunds_high, ZERO),
        )
        if not bought:
            store.note = "The plan buys nothing here."
        elif store.meets_minimum is False:
            store.short_by_local = lowest - total
            # What the same items would get back if the shop's total cleared the minimum.
            would = price_abroad(bought, lowest)  # same items, shop total just reaching the minimum
            highs = [would[it.index].refund_high for it in bought]
            store.refund_if_qualified_low_usd = sum((would[it.index].refund_low for it in bought), ZERO)
            store.refund_if_qualified_high_usd = None if None in highs else sum(highs, ZERO)
            store.note = (
                f"{money_local(store.short_by_local)} short of the {money_local(minimum[0].value)} minimum"
                + (" (before tax)" if lowest != raw_lowest else "") + ". Spending that much more here in the same visit "
                f"would get about {_about(_mid(store.refund_if_qualified_low_usd, store.refund_if_qualified_high_usd))} back on these items."
            )
        out.append(store)
    return out


def _brands(results: list[CartItemResult]) -> list[CartBrand]:
    groups: dict[str, list[CartItemResult]] = {}
    for r in results:
        if r.buy_abroad:
            groups.setdefault(r.brand.strip(), []).append(r)
    out = []
    for brand, rs in groups.items():
        lows, highs = [r.savings_low_usd for r in rs], [r.savings_high_usd for r in rs]
        low, high = None if None in lows else sum(lows, ZERO), None if None in highs else sum(highs, ZERO)
        out.append(CartBrand(brand=brand, items=len(rs), savings_low_usd=low, savings_high_usd=high, savings_mid_usd=_mid(low, high)))
    return sorted(out, key=lambda b: -(b.savings_mid_usd if b.savings_mid_usd is not None else Decimal("-1e9")))


def analyze(request: CartRequest, policy: Policy, fx_quote: FxQuote | None) -> tuple[CartResult | None, list[str]]:
    proposals, errors = validate(request, policy)
    if errors:
        return None, errors
    try:
        return build(request, proposals, policy, fx_quote), []
    except CalculationError as e:
        return None, [str(e)]
