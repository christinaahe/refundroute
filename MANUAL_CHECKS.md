# Manual checks

Things a person on the team must check in a browser, because automated fetching failed or because the answer needs human judgment. When you confirm something, update the data file it points to (set `verified: true`, fill the source URL and today's date), then tick it here.

Last updated: 2026-12-07.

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
| 1.6 | ~~EUR→USD rate~~ ✅ **Replaced by live rate 2026-12-06** | — | The app now fetches the latest ECB reference rate from Frankfurter (`api.frankfurter.dev`, same ECB data) and caches it for an hour. The stored rate in `policy.json` (1.0801, 2026-12-04) is only a fallback for API outages; refreshing it before the demo is optional. On demo day, check that the review card says "latest ECB rate", not "stored rate". | `refundroute/fx.py` |
| 1.7 | Other US cities | **Deferred (decided 2026-12-06, Christina)**: not for this deadline | Planned list: New York City (✅ done), Los Angeles, Miami, Las Vegas, Chicago, Dallas, Honolulu, San Francisco, Houston, Atlanta, Boston, Palm Beach. When added, verify each combined rate on the state's official publication (as for NYC), and record any exemptions that affect luxury goods like NYC's clothing rule. Watch for: Honolulu (Hawaii has a general excise tax, not a sales tax, usually passed on to buyers; confirm how to model it), and Palm Beach (the town and county; confirm which rate applies). | `us_sales_tax` in `policy.json` + aliases (e.g. "LA", "SF", "Vegas") in `refundroute/policy.py` |

## 2. Catalog prices (`data/products.json`)

Each side (US, France) is verified separately: set `us.verified` / `fr.verified` to `true` after checking. A side without a checked price makes the agent ask the user, who can enter a sales associate's quote (the review card has a "Sales associate quote" option). **Decision (2026-12-06, Christina + Claude): catalog prices come only from official brand pages (live or Wayback-archived), never from blogs or price trackers**, which disagree by up to €250 on the same bag.

| Product id | Variant | US price | FR price | To do |
|---|---|---|---|---|
| hermes-oran-sandal | Beige/Natural, ref. H202272Z AE | $900 (official listing, 2026-12-06) | €635 (official listing, 2026-12-06) | ✅ Both sides verified (Christina, 2026-12-06) |
| lv-neverfull-mm | MM, Monogram canvas, ref. M46975 | $2,240 (official page via [Wayback, 2026-08-11](https://web.archive.org/web/20260811140802/https://us.louisvuitton.com/eng-us/products/neverfull-mm-monogram-nvprod5350101v/M46975)) | €1,550 ([official French product page](https://fr.louisvuitton.com/fra-fr/produits/sac-neverfull-mm-monogram-nvprod5350101v/M46975), checked in a browser 2026-12-06) | ✅ Both sides verified (Christina, 2026-12-06) |
| lv-neverfull-gm | GM, Monogram canvas | — | — | Optional; fine price-less |
| chanel-classic-flap-small / medium / large | lambskin | — | — | Leave price-less (Chanel doesn't sell the Classic Flap online; price search finds only secondhand listings, 2026-12-07). Kept for the `ambiguous-chanel-size` eval case. Grader task 2 now uses the Neverfull (MM / GM) |

**Automated attempt (2026-12-06):** Louis Vuitton and Chanel return 403 to scripts (US and FR). Hermès listing pages loaded and gave the Oran prices above; Hermès product pages then returned a Cloudflare challenge, so material is unconfirmed. No further automated requests should be sent to these sites.

**Sources for any new catalog price, best first:** (1) the official product page opened in a normal browser; (2) a Wayback Machine snapshot of it (record the snapshot date as `checked`); (3) an in-store quote, which is reliable but not citable, so enter it on the review card as a sales associate quote instead. Price trackers and blogs are not used (decision above). Keep at least one product family with 2+ variants that has prices, so grader task 2 (the size question) can finish: today that's the Neverfull MM.

**Live price search (added 2026-12-06):** prices for anything not in the catalog now come from PricesAPI (licensed API, no scraping). They are not human-verified: the review card tags them "found online" with seller and link, and the user approves. Nothing to check here beyond rehearsing a search in the demo (e.g. a Zara or Nike item) to see what it returns that day.

**Search filters (added 2026-12-07):** a live Chanel Classic Flap search returned only secondhand listings (Chanel doesn't sell it online), and some got through as "retailer": dealers whose titles don't say "pre-owned", a $239/month rental, and a $7.9-quintillion data error. `prices.py` now also hides known secondhand dealers (list in `RESALE_SELLERS`, from that search), rentals, and any non-official price more than 5× above or below the market's median. These are heuristics, not verified facts; the same-item checkbox on the review card stays the final check. For Chanel and Hermès bags, enter prices yourself (sales associate quote) or use the catalog.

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
- ✅ **NYC clothing/footwear under $110 is now modeled (2026-12-06).** New `item_category` field (clothing_footwear / other), set by the catalog or the agent and editable on the review card; the exemption threshold is in `policy.json` from Pub 718-C (NYC 0%). Handbags are "other" (taxable per TB-ST-530). Remaining limit: the agent decides what counts as clothing; NY's detailed list (TB-ST-530) has edge cases (e.g. hats exempt, hair clips taxable) that the agent may misjudge, but the user sees and can change the item type.
- **Card conversion rates and fees are out of scope.** Results use the ECB mid-market rate (Frankfurter's ECB-only endpoint) and warn that the card's rate and foreign transaction fees (often up to 3%) aren't included. On a €10,000 bag, 3% is about $300, so worth one line in DESIGN.md Risks.
- **Searched prices can mismatch items across countries.** In testing, US and French results were often different products (Le Pliage One tote vs travel bag; Air Force 1 '07 vs '07 LV8), and the model paired them anyway, once renaming the product to fit. Now handled by a model-word guard plus a required "same item" checkbox on the review card, but the guard is a keyword heuristic, so the human check is the real safeguard. Worth a line in DESIGN.md Risks.
- **The verdict rounds down (added 2026-12-07).** The big line on the result ("Save over $900 in Paris") is the *guaranteed* saving (the low end of the range) rounded down to two significant figures, so "over" is always true; the exact range is right under it. Differences under $10 read "About the same price". If France's full cost is open-ended (duty above the flat-rate band), it reads "Could save up to $X". Christina chose the "Save over $X" wording.
- **Trip cart rules (added 2026-12-07).** Agree or tell Claude to change:
  - **One visit per shop (decided 2026-12-07, Christina).** The rule is €100 per shop, per day; the cart assumes everything from one shop is bought on the same day, so it groups by shop only. Stated in the cart's assumptions.
  - A shop is the name the user types, matched ignoring case and extra spaces: "Zara Rivoli" and "zara rivoli" are one shop, but "Zara" and "Zara Rivoli" are two.
  - **The shop is assumed to offer tax-free sales (decided 2026-12-07, Christina):** people use RefundRoute to plan tax-free purchases, so the review card no longer asks. The result's refund conditions mark it "Assumed" and the checklist says to ask the shop before buying.
  - A same-shop total typed on a review card (spending outside the cart) is added to that shop's cart total; with several, the largest is used (they probably describe the same other purchases).
  - The trip's duty is split across items by value. CBP applies the exemption to the highest-duty items first, so the real split may differ (stated in the cart's assumptions).
  - The plan maximizes the **guaranteed** saving (low end of each range), consistent with the verdict. It's greedy (moves one item home at a time), which is fine for carts this size but not guaranteed optimal.
  - Above the $1,800 flat-rate band, duty isn't estimated: the cart shows savings before it and says how much value is above the band, instead of making every saving open-ended. Worth a line in DESIGN.md Risks.
  - The trip answers (age, stay) come from the most recent review card.
- **Provenance tags come from the model** and can be wrong. Evals caught Gemini marking its own choice ("leave sales tax out") as the user's. The harness now blocks the cases we found, but please eyeball the tags on the review card during rehearsal.

## 4b. Grader task numbers

- Grader task 1 in `README.md` quotes the result at the stored rate (1 EUR = 1.0801 USD): $2,438.80 in NYC, about $1,491–$1,533 in Paris, $26.22 duty, France cheaper by about $906–$948, verdict "Save over $900 in Paris". The deployed app uses the live ECB rate, so on the day the figures move a little (on 2026-12-07 the verdict read "Save over $890"). The README says so; recheck the wording after any change to `policy.json` or the catalog.
- Grader task 2 changed on 2026-12-07 from the Chanel Classic Flap to the LV Neverfull (asks MM or GM; answering MM gives the task 1 review card). Checked against the model twice.

## 5. Deployment and submission

- [x] GCP project and region: course project, us-central1 (2026-12-06).
- [x] Vertex AI, Cloud Run, Cloud Build, Artifact Registry, Secret Manager enabled; runtime service account has Vertex AI User.
- [x] `pricesapi-key` secret created and readable by the runtime service account. PricesAPI free credits: 3,000 at signup, about 2,950 left after testing (2026-12-06).
- [ ] Both authors' IDs for `submission.json`.
- [ ] Redeploy: the live site still runs the 2026-12-06 version (without Gaby's review-card messages, the search filters, the new examples or the visual results page).
- [ ] Rehearse the three grader tasks on the deployed URL in a fresh browser, after the redeploy (task 2 changed on 2026-12-07).
