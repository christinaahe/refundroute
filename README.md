# Worldwise

**Should you buy it abroad or at home?** For clothes, shoes, bags and accessories from international brands (Zara and Nike to Louis Vuitton and Hermès), Worldwise compares what an item really costs a US resident abroad vs in the US: the listed price, the tourist tax refund and its fees, and US customs duty on the way home. It covers eight destinations: France, Italy, Spain, the Netherlands, Germany, Japan, South Korea and Thailand. It uses official rules, cites them, and never guesses a number.

You describe what you want in a sentence, and the agent works out which of two things you're asking:

- **Trip check:** one item in one country you name. *"I live in NYC and I'm going to Paris. Is this bag cheaper there?"*
- **Cheapest places:** one item across all eight countries, top 5 ranked. *"Where in the world is the Longchamp Le Pliage Original L handbag in black cheapest to buy?"*

The agent pins down the exact item and gets prices: yours, or a live search of shops in the countries involved. It asks when the variant, price, US location or destination is unclear, then proposes a comparison. **You review and approve it before anything is calculated.** A deterministic calculator then gives a verdict such as **"Save about $470 in France"** (the middle of the estimated range, with the exact range in small print under it), a chart of the costs colored by where each number came from (official source, calculated, you, assumption, found online), the country's refund conditions, and a short checklist of official steps: in the shop, leaving the country, and arriving in the US. The full tables and assumptions are under **Show the math**.

After a trip check in France you can add the item to a **trip cart**. The cart counts items from the same shop together toward France's €100 refund minimum, shares the $800 US exemption across the whole trip, and suggests which items to buy in Paris and which at home. It lives only in your browser tab.

**Live app:** <https://worldwise-727379569786.us-central1.run.app>

Scope: US residents buying in one of the eight countries and returning to the US. This is a planning aid, not tax, customs, or legal advice.

## Grader tasks

Open the live app in a fresh browser window. Tasks 1 and 3 are also on the start page as examples: clicking one puts the text in the box, then click **Send**. Type task 2 yourself. Click **New conversation** between tasks.

| # | Do this | You should see |
|---|---|---|
| 1 | Type: *I live in NYC and I'm going to Paris. Is the Louis Vuitton Neverfull MM M46975 cheaper there?* When the review card appears, open each listing, tick that it is the same bag, and click **Approve and calculate**. | The agent searches live listings in the US and France (about 15–40 s). Then either a **review card** (nothing is calculated yet) with the US and French prices tagged **found online**, each with its seller, link and date, and New York City sales tax (8.875%); or, if no listing is clearly the same bag (e.g. only a personalised version), a question asking you for that price. After you approve: a verdict in large type ("Save about $X in France" or "Costs about $X more in France") with the estimated range under it, and a chart of the costs after France's 20% VAT refund and US customs. The refund bar is colored as an **assumption** (refund operator fees). Then France's refund conditions, and a short checklist (in the shop → leaving France → arriving in the US) of official steps: the PABLO tax-free slip, scanning it at a customs kiosk by the end of the third month, and the US $800 exemption. Sources and tables are under **Show the math**. Prices are live, so no figures are given here. |
| 2 | Type: *How much is the Louis Vuitton Neverfull in Paris vs New York City?* Then reply **MM**. | The agent does **not** guess: it says the Neverfull comes in MM and GM and asks which one, and no review card appears. After you reply MM, it continues as in task 1. |
| 3 | Type: *Can I get the VAT back if I buy two things in different shops in Paris for €60 each?* | **No**, with the reason: in France the total must be over €100 in the same shop on the same day, and purchases from different shops can't be combined. The French Customs (PABLO) page is cited as the source under the answer. |

## Example prompts on the start page

The start page has four example prompts. Click one to put it in the box, then click **Send**. Two are grader tasks. The other two use live price search, so the prices change from day to day. For those two, this table describes what you should see but gives no figures.

| Example | What it shows | What you should see |
|---|---|---|
| **Check one trip:** *I live in NYC and I'm going to Paris. Is the Louis Vuitton Neverfull MM M46975 cheaper there?* | Trip check with a live search | Grader task 1 above. |
| **Look up a price abroad:** *I live in NYC and I'm going to Milan. Are Hermès Oran sandals cheaper there?* | Trip check outside France, with a live search | The agent searches the US and Italy. The review card shows the listings it found, with seller, link and date, tagged **found online**. Before you approve, tick that each is the same sandal or type in a price you have. The result uses Italy's VAT rate (22%) and its over-€70-per-invoice minimum, both from official Italian sources. US sales tax is NYC's 8.875%, because footwear over $110 is taxed. The refund is shown as an **assumption** (refund operator fees). If no listing is clearly the same sandal, the agent asks you for that price instead of guessing. |
| **Check a VAT refund rule:** *Can I get the VAT back if I buy two things in different shops in Paris for €60 each?* | Answers from official rule files, with citations | Grader task 3 above. |
| **Find the cheapest places:** *I live in NYC. Where in the world is the Longchamp Le Pliage Original L handbag in black cheapest to buy? Give me the top places.* | Cheapest places: one item across all eight countries | The agent searches the US and all eight countries. The price search allows 6 searches a minute, so this takes about 1–2 minutes. Countries with no listing that clearly matches are left out of the card. The review card has one row per country with its listing: tick each row or exclude it. If no US listing matches, the agent says so and asks for the US price; reply with one (e.g. a price from the Longchamp website) and it continues. The result opens with the same large verdict as a trip check for the best country, then ranks the top 5 countries by the expected saving (the middle of each range). Each row shows what you pay there after the refund and US customs, and what you save compared with buying at home, as one number with the range in small print; click a row for its chart and refund conditions. The US sits where it falls in the order. Thailand is listed below the ranking as **not calculated**, because its VAT rate is not verified yet. One question uses 9 to 18 of the app's 40 searches a day (markets with no listing are searched once more). |

## Course concepts

| Concept | Group | File(s) |
|---|---|---|
| Filesystem RAG | RAG | `worldwise/rules.py`, `worldwise/tools.py`, `data/rules/` |
| Structured output | Tools & Harnesses | `worldwise/schemas.py`, `worldwise/agent.py` |
| Human-in-the-loop approval | Tools & Harnesses | `worldwise/approval.py`, `index.html` |
| Evaluation suite (deterministic checks + model-as-judge) | Evaluation | `evals/cases.json`, `evals/run_evals.py`, `tests/` |

- **Filesystem RAG:** `data/rules/` holds one markdown file per official source, with one or more files per country. The agent lists, keyword-searches, and reads these files, answers rule questions only from files it has read, and the UI shows those files as sources. If no file covers the question, it says it can't verify the rule.
- **Structured output:** the agent ends a comparison turn by calling `propose_comparison` (one or more countries). The arguments are validated against the `ComparisonProposal` Pydantic model, and invalid ones go back to the model with the errors. After two rejected proposals in one message, the model must stop and ask. Extra checks in `worldwise/tools.py` reject a proposal that:
  - uses a price the user never typed and the search didn't return;
  - uses a searched price that wasn't in the search results, or a listing for a different model;
  - uses a tax rate or location the user didn't give, or drops sales tax unprompted;
  - compares a country the user didn't name (unless they asked where it's cheapest).
- **Human-in-the-loop:** a valid proposal pauses the agent and is shown as one editable review card. It has the shared fields (item, US price, home location) plus a row per country with its price, currency and where it came from (*you*, *found online*, *inferred*). A searched price shows its seller, title and a link to the listing. Each searched row needs its own "I opened the listing and it is the same item" tick, or must be excluded, before anything is calculated. The server re-validates everything before calculating.
- **Evaluation:** `evals/cases.json` has 25 cases covering complete requests, ambiguous variants, missing inputs, unsupported scope (including non-fashion items), rule questions, a planted prompt injection, live price search, a trip check outside France, cheapest places, a category question ("which handbags save the most?", where the agent asks which item), and a question with no destination. Price searches are replayed from recorded API responses, so evals never spend credits. Deterministic checks score each trace: turn type, tool calls, proposal fields, markets searched, files read, required and forbidden phrases. A model-as-judge compares rule answers to a golden reference and the cited text. The report also gives tokens, latency, and how many proposals the checks rejected.
  - Latest full run, 2026-12-09 (after the search-retry and size-wording prompt changes): 75/75 case-runs passed over 3 runs (100%), judge 100%, about 10k prompt tokens and 4 s per case. In 19 of the 75 case-runs a check rejected the model's first proposal and the model recovered by fixing it or asking.
  - The committed sample is the last of those runs: `evals/results/sample-run.json` (25/25).
  - `tests/` has 166 unit tests (no model) for the calculator, ranking, approval, tools, rules, FX and price search.

## How numbers are sourced

Every policy number is in `data/policy.json` with its source URL, checked date, and a `verified` flag. Unverified numbers are never used; the result says "not calculated" instead. `MANUAL_CHECKS.md` lists what still needs checking by hand.

**US side (applies to every country):**

| Number | Source | Checked |
|---|---|---|
| $800 exemption (accompanying articles) | [19 CFR 148.33](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-33.xml) | 2026-12-06 |
| 3% flat rate on the next $1,000 | [19 CFR 148.101](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-101.xml), [148.102](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-102.xml) | 2026-12-06 |
| NYC sales tax 8.875%; clothing and footwear under $110 exempt | [NY Publication 718](https://www.tax.ny.gov/pdf/publications/sales/pub718.pdf), Publication 718-C | 2026-12-06 |

Above $1,800 of goods, duty is at the item's own tariff rate, which Worldwise doesn't look up. You can enter it on the review card; otherwise the result shows the saving before that duty and says so.

**Destinations:**

| Country | VAT / consumption tax | Minimum purchase for a refund | Sources (checked 2026-12-08 unless noted) |
|---|---|---|---|
| France | 20% | over €100, same shop, same day | [Ministry of the Economy](https://www.economie.gouv.fr/particuliers/impots-et-fiscalite/gerer-mes-autres-impots-et-taxes/tva-quels-sont-les-taux-de-votre-quotidien), [French Customs (PABLO)](https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo) (2026-12-06) |
| Italy | 22% | over €70, per invoice | [Agenzia delle Entrate](https://www.agenziaentrate.gov.it/portale/web/english/nse/services/vat-mini-one-stop-shop/faq/vat-rates), [Italian Customs (ADM)](https://www.adm.gov.it/portale/en/rimborso-iva) |
| Spain | 21% | no minimum | [Spanish Tax Agency: rates](https://sede.agenciatributaria.gob.es/static_files/Sede/Tema/IVA/IVA_reperc/Tipos_IVA_2026.pdf), [refunds](https://sede.agenciatributaria.gob.es/Sede/viajeros-trabajadores-desplazados-fronterizos/devoluciones-iva-compras-viajeros/informacion-general-sobre-devolucion-iva-viajeros.html) |
| Netherlands | 21% | €50, same shop, same day | [Government of the Netherlands](https://www.government.nl/themes/taxes-benefits-and-allowances/vat/vat-rates-and-exemptions), [Schiphol Airport](https://www.schiphol.nl/en/at-schiphol/services/tax-refund/) (airport operator, not a government page) |
| Germany | 19% | €50, one purchase | [German Missions in the US](https://www.germany.info/us-en/service/09-taxes/vat-refund-906296), [German Customs](https://zoll.de/EN/Private-individuals/Travel/Leaving-Germany/Tax-free-shopping/tax-free-shopping.html) |
| Japan | 10% | ¥5,000 before tax, same shop, same day | [National Tax Agency](https://www.nta.go.jp/english/taxes/consumption_tax/01.htm), [Japan Tourism Agency](https://www.mlit.go.jp/kankocho/tax-free/page01_000001_00028.html) |
| South Korea | 10% | ₩15,000, per receipt | [National Tax Service](https://www.nts.go.kr/english/na/ntt/selectNttInfo.do?nttSn=78077&mi=10788), [VisitKorea](https://english.visitkorea.or.kr/svc/contents/infoBscView.do?vcontsId=140736) |
| Thailand | not verified yet: shown as **not calculated** | not verified yet | [Thai Revenue Department](https://vrtmap.rd.go.th/gps/en/Conditions.aspx) (to check) |

- **Refund operator fees, 25–40% of the tax, every verified country.** This is a **team assumption**: refund operators don't publish their fees. It's informed by [GoodVAT's 30% estimate for France](https://goodvat.com/guides/eu-vat/vat-refund-france/) and traveler reports. Every result labels it as an assumption, and you can enter the shop's quoted refund instead.
- **Rules that apply per receipt or per invoice** (Italy, South Korea): Worldwise assumes everything from one shop is on one receipt, and says so in the result.
- **Minimum age and length of stay are not checked.** Most countries' official pages don't state them, so every result tells you to check that country's rules. France's verified rules are quoted: 16 or older, staying under 6 months.
- **Listed prices are assumed to include tax** in every country (an interpretation call listed in `MANUAL_CHECKS.md`), and the shop is assumed to offer tax-free sales. Both are listed under the result's assumptions.
- **Exchange rates:** the latest ECB reference rate for EUR, JPY, KRW and THB via [Frankfurter](https://frankfurter.dev), cached for 1 hour. If the service is unavailable, the euro falls back to the stored ECB rate (1.0801, 2026-12-04). The yen, won and baht fallbacks aren't verified yet, so those countries show as not calculated until the service is back. A rate you enter on the review card overrides both.

The exchange rate is the ECB's mid-market reference rate. What you actually pay depends on your card's conversion rate and any foreign transaction fee, which Worldwise doesn't include; each result says so.

**Product prices**, in order of preference:
1. **Yours**, e.g. a quote from a sales associate (pick "Sales associate quote" on the review card).
2. **Live price search** via [PricesAPI](https://pricesapi.io), a licensed API (no scraping). A trip check searches the US and the country you named. Cheapest places searches the US and all eight countries in parallel. The plan allows 6 searches a minute, so a search of all nine markets takes about 1–2 minutes. Resale listings, rentals and outlier prices are removed, and the brand's own store is listed first. Every searched price is tagged **found online** with its seller, link and date, and you must confirm it's the same item. If a market returns no usable listing, the agent searches it once more in your own words. Results are cached for 24 hours. The app allows 2 search calls per message and 40 market searches a day.

Worldwise keeps no product catalog: prices are never stored, and none are checked by hand. A product's price is always either yours or a dated listing you confirmed.

## Run locally

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/), and a GCP project with Vertex AI (Agent Platform API) enabled.

```bash
gcloud auth application-default login
uv sync
uv run python main.py            # http://localhost:8080
uv run pytest                    # unit tests, no model needed
uv run python -m evals.run_evals # agent evals against Gemini, writes evals/results/
```

Model: `vertex_ai/gemini-3.5-flash-lite` (override with `WORLDWISE_MODEL`); Vertex uses your gcloud credentials. For live price search, copy `.env.example` to `.env` and set `PRICESAPI_KEY` (free account at pricesapi.io). Without it the app still works and asks for prices.

## Deploy

```bash
printf '%s' "$PRICESAPI_KEY" | gcloud secrets create pricesapi-key --data-file=-   # once
gcloud run deploy worldwise --source . --region us-central1 --max-instances 1 --memory 1Gi --allow-unauthenticated \
  --set-secrets PRICESAPI_KEY=pricesapi-key:latest
```

The Cloud Run service account needs the Secret Manager Secret Accessor role on that secret.

`--max-instances 1` keeps each chat session on the one in-memory instance. No user data is stored.
