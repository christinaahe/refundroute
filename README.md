# Worldwise

**Should you buy it abroad or at home?** For clothes, shoes, bags and accessories from international brands (Zara and Nike to Louis Vuitton and Hermès), Worldwise compares what an item really costs a US resident abroad vs in the US: the listed price, the tourist tax refund and its fees, and US customs duty on the way home. It covers eight destinations: France, Italy, Spain, the Netherlands, Germany, Japan, South Korea and Thailand. It uses official rules, cites them, and never guesses a number.

You describe what you want in a sentence, and the agent works out which of two things you're asking:

- **Trip check:** one item in one country you name. *"I live in NYC and I'm going to Paris. Is this bag cheaper there?"*
- **Cheapest places:** one item across all eight countries, or just the ones you list (*"cheapest: Paris, Milan or Tokyo?"*), top 5 ranked. *"Where is the Longchamp Le Pliage Original L handbag cheapest?"*

The agent pins down the exact item and gets prices: yours, or a live search of shops in the countries involved. It asks when the variant, price or destination is unclear (if you don't say where in the US you'd buy, it assumes New York City, shown as a default you can change), then proposes a comparison. If you name only a brand and a kind of item (*"I want Louis Vuitton heels"*), it first lists a few current models from a live US search for you to pick. **You review and approve the comparison before anything is calculated.** A deterministic calculator then gives a verdict such as **"Save about $470 in France"** (the middle of the estimated range, with the exact range in small print under it), a chart of the costs colored by where each number came from (official source, calculated, you, assumption, found online), the country's refund conditions, and a short checklist of official steps: in the shop, leaving the country, and arriving in the US. The full tables and assumptions are under **Show the math**.

After a trip check, or from any country's row in a cheapest-places ranking, you can add the item to a **trip cart** for that country (one country per cart). The cart counts items from the same shop together toward that country's refund minimum, shares the $800 US exemption across the whole trip, and suggests which items to buy there and which at home. It lives only in your browser tab.

**Live app:** <https://worldwise-727379569786.us-central1.run.app>

Scope: US residents buying in one of the eight countries and returning to the US. This is a planning aid, not tax, customs, or legal advice.

## Grader tasks

Open the live app in a fresh browser window. Type each task (the start page has similar one-click examples). Click **New conversation** between tasks. These tasks use prices you type, so the results don't depend on live price search; the figures below are at the ECB rate of 2026-12-10 (1 EUR = 1.0855 USD) and move a little with the day's rate.

| # | Do this | You should see |
|---|---|---|
| 1 | Type: *How much is the Louis Vuitton Neverfull in Paris vs New York City?* The agent asks which size; reply: *The MM. It's $2,240 at the NYC store and €1,550 in Paris. I live in NYC.* When the review card appears, click **Approve and calculate**. | First the agent does **not** guess: it says the Neverfull comes in several sizes (PM, MM, GM) and asks which one, with no review card. After your reply, a **review card** (nothing calculated yet) with both prices tagged **you** and New York City sales tax (8.875%). After you approve: **"Save about $920 in France"**, with the range *save $898 to $940* in small print, and under **Show the math**: *France is cheaper by $898.04–$940.11. France costs about $1,498.69–$1,540.76 after refund and customs, vs $2,438.80 in the US.* A chart shows the costs after France's 20% VAT refund (colored as an **assumption**: refund operator fees of 25–40%) and US customs (3% on the part over the $800 exemption). Then France's refund conditions and a checklist (in the shop → leaving France → arriving in the US). Sources and tables are under **Show the math**. |
| 2 | Type: *I live in NYC. Where is the Longchamp Le Pliage Original L handbag cheapest? I have seen it for $185 in New York, €135 in Paris, €130 in Madrid, €140 in Munich, ¥24,200 in Tokyo and ₩210,000 in Seoul.* Approve the review card. | A review card with one row per country (5 countries, prices tagged **you**). After you approve: **"Save about $77 in Spain"** (range $75 to $79), then a ranked table: **1 Spain**, **2 France**, **3 Germany**, **4 Japan**, **5 South Korea**, then the US row ($201.42 with NYC tax) below them, since every country is cheaper than home. Each row shows what you pay there after the refund and customs, and opens into its own chart and refund conditions. Japan's yen and Korea's won are converted at the day's ECB rate. |
| 3 | Type: *Can I get the VAT back if I buy two things in different shops in Paris for €60 each?* | **No**, with the reason: in France the total must be over €100 in the same shop on the same day, and purchases from different shops can't be combined. The French Customs (PABLO) page is cited as the source under the answer. |

## Example prompts on the start page

Click one to put it in the box, then click **Send**.

| Example | What it shows |
|---|---|
| **Check one trip:** *The Louis Vuitton Neverfull MM is $2,240 at the NYC store and €1,550 in Paris. Is it cheaper there?* | Grader task 1 without the size question: review card, then "Save about $920 in France". |
| **Find the cheapest places:** *Where is the Longchamp Le Pliage Original L handbag cheapest? I have seen it for $185 in New York, €135 in Paris, …* | Grader task 2. |
| **Check a VAT refund rule:** *Can I get the VAT back if I buy two things in different shops in Paris for €60 each?* | Grader task 3. |
| **Something we don't cover:** *Is the iPhone 17 Pro cheaper in Tokyo?* | Worldwise covers fashion only: it says so and doesn't search or propose. |

**Live price search.** If you don't give a price, the agent searches shops in the countries involved (PricesAPI) and shows each listing on the review card for you to confirm. For example: *I live in NYC. The Zara straight-fit blazer with shoulder pads in mid-green is €89.95 at Zara in Paris. Is it cheaper there? Look up the US price.* finds the blazer on Zara's US store ($99.90). Live results vary from day to day: when no listing is clearly the same item (a different model, size or version), the agent leaves that country out or asks you for the price rather than guessing.

## Course concepts

| Concept | Group | File(s) |
|---|---|---|
| Filesystem RAG | RAG | `worldwise/rules.py`, `worldwise/tools.py`, `data/rules/` |
| Structured output | Tools & Harnesses | `worldwise/schemas.py`, `worldwise/agent.py` |
| Human-in-the-loop approval | Tools & Harnesses | `worldwise/approval.py`, `index.html` |
| Evaluation suite (deterministic checks + model-as-judge) | Evaluation | `evals/cases.json`, `evals/run_evals.py`, `tests/` |

- **Filesystem RAG:** `data/rules/` holds one markdown file per official source, with one or more files per country. The agent lists, keyword-searches, and reads these files, answers rule questions only from files it has read, and the UI shows those files as sources. If no file covers the question, it says it can't verify the rule.
- **Structured output:** the agent ends a comparison turn by calling `propose_comparison` (one or more countries). The arguments are validated against the `ComparisonProposal` Pydantic model, and invalid ones go back to the model with the errors. After two rejected proposals in one message, the model must stop and ask. Extra checks in `worldwise/tools.py` reject a proposal that:
  - uses a price the user never typed and the search didn't return (a listing at the exact price the user typed stays tagged **you**);
  - uses a searched price that wasn't in the search results, or a listing for a different model;
  - uses a tax rate or location the user didn't give (New York City is the only default), or drops sales tax unprompted;
  - compares a model sold in several sizes (Neverfull, Classic Flap, Le Pliage) before the user said which size (a price search for one is refused too);
  - compares a country the user didn't name (unless they asked where it's cheapest).
- **Human-in-the-loop:** a valid proposal pauses the agent and is shown as one editable review card. It has the shared fields (item, US price, home location, tagged *default* when the agent assumed New York City) plus a row per country with its price, currency and where it came from (*you*, *found online*, *inferred*). A searched price shows its seller, title and a link to the listing. Each searched row needs its own "I opened the listing and it is the same item" tick, or must be excluded, before anything is calculated. On a cheapest-places card you can add a country back; it is searched for the same item and its listing needs the same tick. The server re-validates everything before calculating.
- **Evaluation:** `evals/cases.json` has 29 cases covering complete requests, ambiguous variants (sizes), a missing home location (New York City is assumed), unsupported scope (other countries, residencies, non-fashion items), rule questions, a planted prompt injection, live price search, a trip check outside France, cheapest places, a brand and kind of item with no model (Louis Vuitton heels, a Zara blazer, Nike sneakers, a Chanel bag: the agent lists models from a search), a category with no brand ("which handbags save the most?", where it asks which brand or item), and a question with no destination. Price searches are replayed from recorded API responses, so evals never spend credits. Deterministic checks score each trace: turn type, tool calls, proposal fields, markets searched, files read, required and forbidden phrases. A model-as-judge compares rule answers to a golden reference and the cited text. The report also gives tokens, latency, and how many proposals the checks rejected.
  - Latest full run, 2026-12-10 on the current code: 29/29, judge 100%, about 10k prompt tokens and 2.6 s per case. In 6 cases a check rejected the model's first proposal and the model recovered by fixing it or asking. Two earlier runs that day (27/29 each) found the gaps fixed since: the home-location check told the model to ask instead of assuming New York City, and a rejected unsupported country got a generic reply. The Chanel bag case is the least stable (the model sometimes names Chanel models from memory instead of searching).
  - The committed sample, `evals/results/sample-run.json`, is that 29/29 run.
  - `tests/` has 187 unit tests (no model) for the calculator, ranking, approval, trip cart, tools, rules, FX and price search.

## How numbers are sourced

Every policy number is in `data/policy.json` with its source URL, checked date, and a `verified` flag. Unverified numbers are never used; the result says "not calculated" instead.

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
| Thailand | not used: the refund comes from the official tiered refund table (per receipt) | ฿2,000, same shop, same day | [Thai Revenue Department: conditions](https://vrtmap.rd.go.th/gps/en/Conditions.aspx), [refund table](https://vrtmap.rd.go.th/gps/en/NewFee.aspx), [VAT refund for tourists](https://vrtweb.rd.go.th/81.html) (checked 2026-12-10) |

- **Refund operator fees, 25–40% of the tax, every verified country.** This is a **team assumption**: refund operators don't publish their fees. It's informed by [GoodVAT's 30% estimate for France](https://goodvat.com/guides/eu-vat/vat-refund-france/) and traveler reports. Every result labels it as an assumption, and you can enter the shop's quoted refund instead.
- **Rules that apply per receipt or per invoice** (Italy, South Korea): Worldwise assumes everything from one shop is on one receipt, and says so in the result.
- **Minimum age and length of stay are not checked.** Most countries' official pages don't state them, so every result tells you to check that country's rules. France's verified rules are quoted: 16 or older, staying under 6 months.
- **Listed prices are assumed to include tax** in every country, and the shop is assumed to offer tax-free sales. Both are listed under the result's assumptions.
- **Exchange rates:** the latest ECB reference rate for EUR, JPY, KRW and THB via [Frankfurter](https://frankfurter.dev), cached for 1 hour. If the service is unavailable (it is tried twice), a live rate fetched in the past day is reused; failing that, the euro falls back to the stored ECB rate (1.0801, 2026-12-04). The yen, won and baht fallbacks aren't verified yet, so those countries show as not calculated until the service is back. A rate you enter on the review card overrides both.

The exchange rate is the ECB's mid-market reference rate. What you actually pay depends on your card's conversion rate and any foreign transaction fee, which Worldwise doesn't include; each result says so.

**Product prices**, in order of preference:
1. **Yours**, e.g. a quote from a sales associate (pick "Sales associate quote" on the review card).
2. **Live price search** via [PricesAPI](https://pricesapi.io), a licensed API (no scraping). A trip check searches the US and the country you named. Cheapest places searches the US and all eight countries in parallel. The plan allows 6 searches a minute, so a search of all nine markets takes about 1–2 minutes. Resale listings, rentals and outlier prices are removed, and the brand's own store is listed first. Every searched price is tagged **found online** with its seller, link and date, and you must confirm it's the same item. If a market returns no usable listing, the agent searches it once more in your own words. Results are cached for 24 hours. The app allows 2 search calls per message; there is no daily limit of its own (set `PRICESAPI_DAILY_CAP` to add one), so the plan's per-minute limit and credits are the only caps.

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
