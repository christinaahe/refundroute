# Manual checks

Things a person on the team must check in a browser, because automated fetching failed or because the answer needs human judgment. When you confirm something, update the data file it points to (set `verified: true`, fill the source URL and today's date), then tick it here.

Last updated: 2026-12-08 (§6: Germany and Thailand replace the UK and Switzerland).

Status key: **Blocking** = the result shows "not calculated" (or the demo can't run) until it's done. **Recommended** = the app works without it, but a number or claim rests on an older or indirect source.

---

## 1. Rates and policy numbers (`data/policy.json`)

| # | Item | Status | What to check | Where to update |
|---|---|---|---|---|
| 1.1 | ~~French standard VAT rate (20%)~~ ✅ **Done 2026-12-06 (Christina)** | — | Verified on [economie.gouv.fr](https://www.economie.gouv.fr/particuliers/impots-et-fiscalite/gerer-mes-autres-impots-et-taxes/tva-quels-sont-les-taux-de-votre-quotidien) (Ministry of the Economy, 11/12/2025): 20% standard rate for all goods not given a reduced rate; handbags/clothing/leather goods aren't on any reduced list. Same in Corsica; overseas regions differ (out of scope). Added as rule file `fr-vat-rates.md`. | `fr_standard_vat_rate` updated |
| 1.2 | ~~Refund operator fee share~~ ✅ **Decided 2026-12-06 (Christina): team assumption 25–40%** | — | No citable fee source exists; operators don't publish fees. [GoodVAT's France guide](https://goodvat.com/guides/eu-vat/vat-refund-france/) estimates 30%, and travelers' reported refunds online fit 25–40%. Stored with `basis: assumption`; every result tags the refund line as an assumption and says so in the assumptions list. Users can override it with the shop's quoted refund. | `fr_refund_operator_fee_share` updated |
| 1.3 | ~~US $800 exemption, 3% flat rate, $1,000 band~~ ✅ **Done 2026-12-06 (Christina)** | — | Current eCFR ([Part 148](https://www.ecfr.gov/current/title-19/chapter-I/part-148), up to date as of **2026-12-03**) matches the 2025 annual edition word for word on everything we use: $800 for articles that accompany you, the $1,000 flat-rate band, 3%, the "fair retail value" definition, and highest-duty-first. The amendment history shows no change to §148.101/102 since 2001. | `also_checked` + `current_as_of` added to the three entries |
| 1.4 | ~~2025–2026 tariff actions~~ ✅ **Mostly resolved 2026-12-06 (Christina)** | — | The 2026 Section 122 surcharge excluded "products for personal use included in accompanied baggage" ([White House Annex I](https://www.whitehouse.gov/wp-content/uploads/2026/02/2026Section122.prc_.ANNEX1_.FINAL_.pdf), note 2(aa)(i)), and [CBP's e-commerce FAQ](https://www.cbp.gov/trade/basic-import-export/e-commerce/faqs) confirms the $800 personal exemption is unchanged. That measure ended July 24, 2026; treatment of any tariff in force after that date was **not confirmed**. Results keep the 3% flat rate and add a caveat when duty is owed. List this as an open risk in DESIGN.md. | Rule file `us-cfr-148-33-exemption.md` section added; calculator caveat added |
| 1.5 | ~~NYC sales tax 8.875%~~ ✅ **Done 2026-12-06 (Christina)** | — | Confirmed by [NYC Finance](https://www.nyc.gov/site/finance/business/business-nys-sales-tax.page): 4.5% city + 4% state + 0.375% MCTD = 8.875%. **New finding:** clothing and footwear under $110 are exempt (see §4). | `us_sales_tax["new york city"]` updated; rule file updated |
| 1.6 | ~~EUR→USD rate~~ ✅ **Replaced by live rate 2026-12-06** | — | The app now fetches the latest ECB reference rate from Frankfurter (`api.frankfurter.dev`, same ECB data) and caches it for an hour. The stored rate in `policy.json` (1.0801, 2026-12-04) is only a fallback for API outages; refreshing it before the demo is optional. On demo day, check that the review card says "latest ECB rate", not "stored rate". | `worldwise/fx.py` |
| 1.7 | Other US cities | **Deferred (decided 2026-12-06, Christina)**: not for this deadline | Planned list: New York City (✅ done), Los Angeles, Miami, Las Vegas, Chicago, Dallas, Honolulu, San Francisco, Houston, Atlanta, Boston, Palm Beach. When added, verify each combined rate on the state's official publication (as for NYC), and record any exemptions that affect luxury goods like NYC's clothing rule. Watch for: Honolulu (Hawaii has a general excise tax, not a sales tax, usually passed on to buyers; confirm how to model it), and Palm Beach (the town and county; confirm which rate applies). | `us_sales_tax` in `policy.json` + aliases (e.g. "LA", "SF", "Vegas") in `worldwise/policy.py` |

## 2. Product prices

**Catalog removed (2026-12-09, Gaby).** `data/products.json` (the hand-checked Neverfull MM and Hermès Oran prices) and suggestions mode are gone; every price now comes from the user or live price search. Nothing in this section needs checking any more.

- [ ] **Christina:** agree to removing the catalog (it was your 12/6 decision to keep hand-checked official prices), or say so and Gaby can restore it from git (commit before the removal).

**Live price search (added 2026-12-06):** prices the user doesn't give come from PricesAPI (licensed API, no scraping). They are not human-verified: the review card tags them "found online" with seller and link, and the user approves. Nothing to check here beyond rehearsing a search in the demo (e.g. a Zara or Nike item) to see what it returns that day.

**Search filters (added 2026-12-07):** a live Chanel Classic Flap search returned only secondhand listings (Chanel doesn't sell it online), and some got through as "retailer": dealers whose titles don't say "pre-owned", a $239/month rental, and a $7.9-quintillion data error. `prices.py` now also hides known secondhand dealers (list in `RESALE_SELLERS`, from that search), rentals, and any non-official price more than 5× above or below the market's median. These are heuristics, not verified facts; the same-item checkbox on the review card stays the final check. For Chanel and Hermès bags, enter prices yourself (sales associate quote).

## 3. Rule corpus (`data/rules/`) ✅ Done 2026-12-06 (Claude, at Christina's request)

Claude re-checked each file against its source:

| File | Checked against | Result |
|---|---|---|
| `fr-detaxe-pablo.md` | French PABLO page (updated 2026-06-04) | Fixed 3 errors: the slip is a **paper** bordereau signed by both (not "electronic"); removed "go to the customs desk" (page says contact the operator); added that the shop may refund at purchase. Added the 2021 date for the €100 rule, train/ship exits, and the late-validation conditions. The checklist wording in `calculator.py` was fixed to match. |
| `fr-vat-rates.md` | economie.gouv.fr text pasted by Christina | Matches. |
| `us-cfr-148-33-exemption.md` | current eCFR text pasted by Christina | Matches. |
| `us-cfr-148-101-flat-rate.md` | current eCFR text pasted by Christina | Matches. |
| `us-cbp-returning-travelers.md` | CBP "What to expect when you return" (last modified 2026-01-07) | Matches (48 hours, 30 days, accompanying, declare, Form 6059B, receipts). |
| `us-ny-sales-tax.md` | NY Pub 718, NYC Finance, Pub 718-C, TB-ST-530 | Matches. Handbags confirmed taxable: TB-ST-530 lists "Handbags and purses: taxable" (updated 2026-10-16); citation added. |

## 4. Interpretation calls (judgment, not lookup)

These are assumptions built into the calculator. Agree with them or tell me to change them:

- **Customs value includes French VAT.** 19 CFR 148.101 defines value as the retail price in the country of acquisition, so the calculator uses the VAT-inclusive price even if you later get the VAT back. If CBP guidance says otherwise, the calculator changes.
- **Exemption order.** The regulation applies the $800 exemption to the highest-duty items first. The calculator simplifies by computing how much duty *this item adds* on top of the user's other purchases. Probably fine for a demo; worth one line in DESIGN.md Risks.
- **Above the $1,000 flat-rate band**, duty depends on tariff classification and is "not calculated." The result then says France costs "at least" the shown amount.
- ✅ **NYC clothing/footwear under $110 is now modeled (2026-12-06).** New `item_category` field (clothing_footwear / other), set by the agent and editable on the review card; the exemption threshold is in `policy.json` from Pub 718-C (NYC 0%). Handbags are "other" (taxable per TB-ST-530). Remaining limit: the agent decides what counts as clothing; NY's detailed list (TB-ST-530) has edge cases (e.g. hats exempt, hair clips taxable) that the agent may misjudge, but the user sees and can change the item type.
- **Card conversion rates and fees are out of scope.** Results use the ECB mid-market rate (Frankfurter's ECB-only endpoint) and warn that the card's rate and foreign transaction fees (often up to 3%) aren't included. On a €10,000 bag, 3% is about $300, so worth one line in DESIGN.md Risks.
- **Searched prices can mismatch items across countries.** In testing, US and French results were often different products (Le Pliage One tote vs travel bag; Air Force 1 '07 vs '07 LV8), and the model paired them anyway, once renaming the product to fit. Now handled by a model-word guard plus a required "same item" checkbox on the review card, but the guard is a keyword heuristic, so the human check is the real safeguard. Worth a line in DESIGN.md Risks.
- **Superseded 2026-12-09 (Gaby): the verdict now shows the midpoint of the range, "Save about $X", rounded to two significant figures, with the exact range in small print under it; cheapest places ranks by the midpoint too. Christina to confirm.** Previously: **The verdict rounds down (added 2026-12-07).** The big line on the result ("Save over $900 in Paris") is the *guaranteed* saving (the low end of the range) rounded down to two significant figures, so "over" is always true; the exact range is right under it. Differences under $10 read "About the same price". If France's full cost is open-ended (duty above the flat-rate band), it reads "Could save up to $X". Christina chose the "Save over $X" wording.
- **Trip cart rules (added 2026-12-07).** Agree or tell Claude to change:
  - **One visit per shop (decided 2026-12-07, Christina).** The rule is €100 per shop, per day; the cart assumes everything from one shop is bought on the same day, so it groups by shop only. Stated in the cart's assumptions.
  - A shop is the name the user types, matched ignoring case and extra spaces: "Zara Rivoli" and "zara rivoli" are one shop, but "Zara" and "Zara Rivoli" are two.
  - **The shop is assumed to offer tax-free sales (decided 2026-12-07, Christina):** people use Worldwise to plan tax-free purchases, so the review card no longer asks. The result's refund conditions mark it "Assumed" and the checklist says to ask the shop before buying.
  - A same-shop total typed on a review card (spending outside the cart) is added to that shop's cart total; with several, the largest is used (they probably describe the same other purchases).
  - The trip's duty is split across items by value. CBP applies the exemption to the highest-duty items first, so the real split may differ (stated in the cart's assumptions).
  - The plan maximizes the **expected** saving (midpoint of each range; a refund with no known top counts at its low end), consistent with the verdict and the ranking (changed 2026-12-09, Gaby, was the low end; Christina to confirm). It's greedy (moves one item home at a time), which is fine for carts this size but not guaranteed optimal.
  - Above the $1,800 flat-rate band, duty isn't estimated: the cart shows savings before it and says how much value is above the band, instead of making every saving open-ended. Worth a line in DESIGN.md Risks.
- **Provenance tags come from the model** and can be wrong. Evals caught Gemini marking its own choice ("leave sales tax out") as the user's. The harness now blocks the cases we found, but please eyeball the tags on the review card during rehearsal.

## 4b. Grader task numbers

- Grader task 1 no longer has expected figures: without the catalog, both Neverfull prices come from live search (2026-12-09). The recorded search results show only a personalisable "Mon Monogram" Neverfull as the official US listing, which the variant check rejects, so the agent may ask for the US price instead of reaching a review card. **Decide whether to keep task 1 or switch to an item whose search finds the same product in both countries; rehearse it on the deployed URL.**
- Grader task 2 (Neverfull: asks MM or GM) now depends on the model knowing the sizes itself (no catalog). Re-check it after the redeploy.

## 5. Deployment and submission

- [x] GCP project and region: course project, us-central1 (2026-12-06).
- [x] Vertex AI, Cloud Run, Cloud Build, Artifact Registry, Secret Manager enabled; runtime service account has Vertex AI User.
- [x] `pricesapi-key` secret created and readable by the runtime service account. PricesAPI free credits: 3,000 at signup, about 2,950 left after testing (2026-12-06).
- [ ] Both authors' IDs for `submission.json`.
- [x] Redeployed 2026-12-08 as the new `worldwise` service (https://worldwise-727379569786.us-central1.run.app; the old `refundroute` service was deleted). Smoke-tested: health, a rule question, an Italy trip check through approval.
- [ ] Rehearse the three grader tasks on the deployed URL in a fresh browser, after the redeploy (task 2 changed on 2026-12-07).
- [ ] Try the two live-search examples on the start page (changed 2026-12-09) on the deployed URL: *Hermès Oran sandals in Milan* (both prices are searched now: does it find the same sandal in the US and Italy, or ask for prices?) and *Longchamp Le Pliage Original L handbag in black cheapest places* (does it find the same bag in most countries; does it finish in about 2 minutes; is Thailand listed as not calculated?). README → "Example prompts on the start page" describes what they should do without figures, because their prices are live. Correct the README if what you see differs.

---

## 6. Expansion to eight destinations (branch `expand-multi-country`, added 2026-12-07)

Every number below starts as `null` with `verified: false` in `policy.json` → `countries.<code>`. Until a person fills it from the official source and flips `verified`, that destination's refund (or the whole destination, if its VAT rate is missing) shows "not calculated" and is listed below the ranking. **Claude must not fill these from memory (rule 7).** The "leads" column only says where to look; it is not a number to copy.

### 6.1 Policy numbers per destination (`policy.json` → `countries.<code>`)

For each destination, check and fill: `vat_rate` (standard rate that applies to clothing, shoes and bags), `refund.available` (does a tourist refund for non-EU / non-resident visitors exist today?), `refund.mechanism` (refund after export / tax-free at the till / immediate refund in store), `refund.min_purchase_local` (and whether it is per shop, per day, per receipt), `refund.min_age`, `refund.max_stay_months` (or days), `refund.same_day_required`, `refund.fee_share` (source, or a team assumption with `basis: assumption` and a `rationale`, as for France in 1.2), and `fx_fallback` (one ECB rate with its date).

| # | Destination | Status | Leads (to check, not to copy) |
|---|---|---|---|
| 6.1.1 | Italy (it) | **✅ Verified (Christina, 2026-12-08)** | VAT 0.22 (Your Europe); refund after export; over €70 per invoice ([ADM](https://www.adm.gov.it/portale/en/rimborso-iva), found by Christina). Whether €70 includes VAT isn't stated: treated as the price paid |
| 6.1.2 | Spain (es) | **✅ Verified (Christina, 2026-12-08)** | VAT 0.21; refund after export (DIVA); no minimum, stored as €0 ([AEAT](https://sede.agenciatributaria.gob.es/Sede/viajeros-trabajadores-desplazados-fronterizos/devoluciones-iva-compras-viajeros/informacion-general-sobre-devolucion-iva-viajeros.html)) |
| 6.1.3 | Netherlands (nl) | **✅ Verified (Christina, 2026-12-08)** | VAT 0.21; at least €50 per shop, same day ([Schiphol](https://www.schiphol.nl/en/at-schiphol/services/tax-refund/), read by Christina; airport operator, not government). Optional: the decree Staatscourant 2025-42286 |
| 6.1.4 | Japan (jp) | **✅ Verified (Christina, 2026-12-08)** | VAT 0.10 (NTA); refund after export since 1 Nov 2026; at least ¥5,000 **before tax**, same shop same day (JTA); `measured: excl_tax` makes the calculator compare the price minus tax |
| 6.1.5 | Germany (de) (replaced the UK, 2026-12-08) | **✅ Verified (Christina, 2026-12-08)** | Claude filled `countries.de` on 2026-12-08 from the official pages: VAT 0.19 ([Your Europe](https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm)), refund available, refund after export, minimum over €50 incl. VAT ([Zoll](https://zoll.de/EN/Private-individuals/Travel/Leaving-Germany/Tax-free-shopping/tax-free-shopping.html)). Open both, compare, flip `verified` per number. **Interpretation:** Zoll says "the total value of the delivery"; the scope is recorded as "same delivery (one purchase)". Min age / max stay: not stated (left empty). Details: `docs/expansion/VAT_SOURCES.md` §2, §5 |
| 6.1.6 | South Korea (kr) | **✅ Verified (Christina, 2026-12-08)** | VAT 0.10 ([NTS 2015 Q&A](https://www.nts.go.kr/english/na/ntt/selectNttInfo.do?nttSn=78077&mi=10788), found by Christina; weak); at least ₩15,000 per receipt (VisitKorea). Refund mechanism left empty |
| 6.1.7 | Thailand (th) (replaced Switzerland, 2026-12-08) | **Check and flip `verified` (filled; Thailand only)** | Official refund table (`refund_schedule`, 79 tiers; applied per receipt; doesn't need the VAT rate), refund exists, at least ฿2,000 per shop per day ([RD conditions](https://vrtmap.rd.go.th/gps/en/Conditions.aspx)), and **at least ฿5,000 per claim** (`min_claim_total_local`, from Christina 2026-12-08; needs an official link: the RD [Reasons page](https://vrtmap.rd.go.th/gps/en/Reasons.aspx) says 2,000 baht) |
| 6.1.8 | Refund fee share for each new destination | **Decided (Christina, 2026-12-08)** | 25–40% (France's range) as a labeled assumption for it, es, nl, de, jp, kr (`verified: true`, `basis: assumption`). Thailand uses its official refund table (`countries.th.refund_schedule`, 79 tiers transcribed by Claude from the table image Christina supplied): **a person compares the tiers and flips `verified`** |

| 6.1.9 | France `refund_available` / `refund_mechanism` | **Confirm (Christina)** | New fields created when France moved into `countries.fr`. Claude marked them `verified: true` from the PABLO page Christina already verified on 12/6 ("non-EU residents can get VAT back on goods they take home"; refund after export validation). They are yes/no and mechanism flags, not numbers, but a person should confirm them and tick here |
| 6.1.10 | FX fallbacks for JPY, KRW, THB (`fx_usd_per_jpy` etc.; THB added 2026-12-08) | **Blocking only if Frankfurter is down** | Fetched from ECB data via Frankfurter on 2026-12-07 (THB 2026-12-08) and stored `verified: false`. Check each against the ECB reference-rate page (cross rate via EUR), fill `checked`, flip `verified`. Until then a destination in that currency is skipped (with a reason) whenever the live API fails |

| 6.1.11 | One receipt per shop | **Decided (Christina, 2026-12-08)** | Italy, Germany and South Korea apply the minimum per receipt/invoice; Worldwise assumes everything from one shop is on one receipt and lists that in the result's assumptions |
| 6.1.12 | Minimum age / maximum stay | **Decided (Christina, 2026-12-08)** | Not checked for any country (France included): the review card no longer asks, and each result's assumptions and checklist tell the traveler to check the destination's rules |

### 6.2 Rule files (`data/rules/`)

One file per official source per destination, same format as the France files (front matter: title, jurisdiction, url, checked; summary in our own words with brief quotes). Claude can draft each from the official page you point it to (or text you paste), as it did for France; **a person proofreads each against the source before it is merged** (as Christina did on 12/6). Missing files mean the agent says it cannot verify that country's rules.

**Drafted by Claude on 2026-12-08 (at Gaby's request) from the official pages, read by automated fetch. Each needs a person to open the source and proofread before ticking.** One file per destination; the VAT rate source is cited in the same file. Grader task 3 now says "in Paris" (README, CLAUDE.md, the example prompt in `index.html`): with these files, a €60 purchase qualifies in Germany, the Netherlands and Spain, so the question must name the country.

- [ ] `it-vat-refund-adm.md` ([ADM](https://www.adm.gov.it/portale/en/rimborso-iva)): the page is Italian only and undated. **VAT 22% is cited from Your Europe, not ADM**: the Agenzia delle Entrate page in `policy.json` only states 22% for telecom/electronic services (MOSS), so a better Italian source for goods would help. The Your Europe table was read from a summary, not verbatim: confirm Italy 22 / Spain 21 in a browser.
- [ ] `es-vat-refund-aeat.md` ([AEAT](https://sede.agenciatributaria.gob.es/Sede/viajeros-trabajadores-desplazados-fronterizos/devoluciones-iva-compras-viajeros/informacion-general-sobre-devolucion-iva-viajeros.html), updated 24/11/2026): VAT 21% cited from Your Europe; the AEAT rates PDF couldn't be read automatically.
- [ ] `nl-vat-export-decree.md` ([Staatscourant 2025-42286](https://zoek.officielebekendmakingen.nl/stcrt-2025-42286.html), in force 1 Jan 2026): the government decree, now read (Schiphol's page refused automated access). **Finding:** the decree says at least €50 incl. VAT **per invoice**, combining supplies on one document only from the same supplier on the same day; `policy.json` has Schiphol's "same shop, same day". The calculator treats these the same (one-receipt assumption), but the policy source could move to the decree.
- [ ] `de-tax-free-zoll.md` ([Zoll](https://zoll.de/EN/Private-individuals/Travel/Leaving-Germany/Tax-free-shopping/tax-free-shopping.html) + [German Missions in the US](https://www.germany.info/us-en/service/09-taxes/vat-refund-906296)).
- [ ] `jp-tax-free-jta.md` ([Japan Tourism Agency](https://www.mlit.go.jp/kankocho/tax-free/page01_000001_00028.html) and its FAQs; [NTA](https://www.nta.go.jp/english/taxes/consumption_tax/01.htm) for 10%): English pages only; the NTA rate table was flattened in extraction, so check 10% / 8% on the page.
- [ ] `kr-tax-refund-visitkorea.md` ([VisitKorea](https://english.visitkorea.or.kr/svc/contents/infoBscView.do?vcontsId=140736), updated 19 Oct 2026): a tourism agency, not the tax service. VAT 10% rests only on the 2015 NTS Q&A for companies (the file says so); a current NTS or customs page would be better.
- [ ] `th-vat-refund-rd.md` ([Revenue Department](https://vrtmap.rd.go.th/gps/en/Conditions.aspx) conditions, who can claim, reasons; [VAT 7%](https://www.rd.go.th/english/6043.html), updated 2020): the fee notification PDF is a scan and wasn't read, so the file only says the refund is set per purchase band (the table is in `policy.json`). **No 5,000-baht claim total appears on these pages**; the only total is 2,000 baht (see §6.1 Thailand).

- [ ] **Result checklist lines (added 2026-12-09, Claude, at Gaby's request).** `calculator.DESTINATION_STEPS` gives each destination 2–3 short steps (document, place, deadline), written from its rule file (named in a comment beside each entry); the US lines use the verified exemption, flat rate and band from `policy.json`. Proofread each line against its rule file: Claude paraphrased them, and a wrong deadline here would be shown as fact.

### 6.3 Price search coverage

- [x] PricesAPI market probe (2026-12-07, Claude, one "Longchamp Le Pliage" search each): IT 12 offers (EUR), ES 10 (EUR), NL 17 (EUR), JP 29 (JPY), GB 43 (GBP), KR 122 (KRW), CH 9 (CHF); 14–32 s each. GB and CH were dropped on 2026-12-08; DE (8 EUR offers after filtering, 19 s) and TH (8 THB offers incl. longchamp.co.th, 33 s) probed and saved as fixtures that day. Mostly retailers and marketplaces (Farfetch, Cettire, Lyst, Qoo10, G마켓…), **no Longchamp official store** in this sample, several resale sellers not yet on the resale list (e.g. Vestiaire Collective variants, KREAM, trenbe). Saved as eval fixtures in `evals/fixtures/prices/`.
- [ ] **Plan limit found:** the Personal plan allows **6 live searches per minute** (a 7th parallel call got HTTP 429). Cheapest places needs 9 → throttled in code (~1–1.5 min uncached). About 2,950 free credits were left on 12/6 (§5). Team: decide the daily cap (`PRICESAPI_DAILY_CAP`, now 40); each uncached cheapest-places question uses ~9.
- [ ] Extend the resale seller list from the probe results (Korean and Japanese resale marketplaces).

### 6.4 Catalog prices for suggestions

Not needed: the catalog and suggestions mode were removed on 2026-12-09.

### 6.5 Interpretation calls for the expansion (agree or tell Claude to change)

- **Listed prices include tax in every destination** (as in France). The calculator extracts the tax from the list price. Confirm for Japan and South Korea, where both tax-inclusive and tax-exclusive prices can appear.
- **One destination per comparison.** Visiting two countries means two comparisons; the US $800 exemption is shared across the whole trip and is modeled only through "other goods you'll bring home".
- **Ranking by midpoint saving** (changed 2026-12-09, Gaby; was the low end of the range, decided 2026-12-07). Destinations with anything "not calculated" are never ranked.
- **Age and length of stay aren't checked** (decided 2026-12-08, Christina). The result and checklist tell the traveler to check the destination's rules (France: 16+, under 6 months). Before this, the card asked them, and a country with no official numbers had its refund's low end set to zero.
- **Customs is the same for every destination** (US rules); the value is the tax-inclusive price in USD.
- **Items above $1,800: ranked "before duty" (decided 2026-12-07, Gaby).** Duty on value above the $800 exemption + $1,000 flat-rate band depends on the item's HTS code, which Worldwise doesn't classify. Such items are ranked and summarised on savings *before* that duty, labelled "before duty" with the amount it applies to; a user who knows the rate can enter it on the review card ("your rate"). Check the wording reads clearly on the card and result.
- [ ] **Extra tariffs on travelers' goods.** Confirm with CBP how tariffs in force after 2026-07-24 treat returning travelers' personal purchases (the calculator already carries an assumption saying this is unconfirmed). If they apply by country of manufacture, the "same rate at every destination" reasoning still holds, but the full duty would be higher.
- **Harness guards added from the 2026-12-07 evals** (all return an error to the model, which must then ask the user): a comparison needs a destination the user named or a "where is it cheapest" request; a searched price is refused when the catalog has a checked price for that market, or (in a trip check) when the user typed a price in that country's currency; a tax rate must be one the user typed; a tax location must be one the user named; "tax omitted / included" needs the user to have mentioned tax; LV's personalisable "Mon Monogram" counts as a different model; a reply that tells the user to approve a card that was rejected is replaced with an honest "nothing to approve yet". Agree, or say which to loosen.
- **Merging `main` into this branch (2026-12-07, Claude; agree or tell Claude to change):** (a) the shop is assumed to offer tax-free sales in **every** destination, not just France (main's decision for France was extended); (b) the verdict names the country ("Save over $900 in France", was "in Paris"); (c) the trip cart stays **France only**: other destinations' per-shop rules aren't verified, so a cart item must have a France destination; (d) the refund-condition rows follow each country's verified numbers and show "not verified yet" rows otherwise.
