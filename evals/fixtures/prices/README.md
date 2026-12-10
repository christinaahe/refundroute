Recorded PricesAPI live-search responses (2026-12-06/07), replayed by `worldwise.prices.fixture_fetch` so evals never call the API or spend credits.
Named `<brandslug>-<market>.json`; a search query containing the brand gets that file. Listings are third-party data as returned by the API.
- `longchamp-{it,es,nl,jp,kr}.json`: query "Longchamp Le Pliage", recorded 2026-12-07 (market coverage probe for the multi-destination expansion).
- `longchamp-{de,th}.json`: same query, recorded 2026-12-08 when Germany and Thailand replaced the UK and Switzerland.
- `louisvuitton+heel-us.json`: query "Louis Vuitton women's heels", recorded 2026-12-10 for the brand-and-category case (the agent offers models to pick from). A `+keyword` file is served only when the query also contains the keyword (here 'heel'), and is tried before the brand's plain file.
- `zara+blazer-us.json`, `nike+sneaker-us.json`, `chanel+bag-us.json`: queries "Zara blazer", "Nike sneakers", "Chanel bag", recorded 2026-12-10 for the `browse_models` cases. Nike returned one model from several retailers (none from Nike); Chanel returned only other sellers.
