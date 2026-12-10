# Reuse fixtures

- `wikidata/holon.json`: a real `wbsearchentities` response for "holon" (English, items), recorded 2026-12-10 and cut to three results.
- `lov/*.json`: synthetic, written to the documented shape of the LOV term search API (`/dataset/lov/api/v2/term/search`). On 2026-12-10 that endpoint answered HTTP 404, so no live response could be recorded. Replace these with a recorded response once the endpoint is confirmed (`python -m pytest -m live`).
- `index.json`, `floor-labels.json`: small hand-written examples of the two files ontology-hub publishes under `/reuse/`.
- `vocab/*.ttl`, `registry.json`: a tiny vocabulary, a tiny hub ontology and a hub registry for the floor label builder.
- `normalize-cases.json`: label normalization cases, shared with the lookup server.
