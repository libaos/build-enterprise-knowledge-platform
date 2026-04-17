# Phase-One Cross-Domain Integration

`BEKP-07-03` closes phase one with an automated cross-domain validation run:

- `pytest -q tests/test_phase_one_cross_domain_integration.py`

The test exercises the ordered rollout contract from `platform_foundation` through `evaluation`, seeds the phase-one corpus through ingestion, validates a happy-path answer plus an authorization-scoped refusal, inspects persisted query and ingestion traces through operations APIs, and executes the evaluation dataset twice with a targeted retrieval repair in between.

Integration findings captured by the test:

- Environment isolation stayed intact: the seeded corpus exists only in `test`, while `dev` inventories remain empty.
- The source-of-truth document metadata remains queryable even when one FAQ document is missing retrieval units; backfilling those retrieval units raises `recall_at_5` from `0.75` to `1.0` without recreating ingestion records.
- The FAQ bad case improves after the retrieval repair, and evaluation history keeps the baseline and repaired runs as separate append-only records.
- The restricted payroll refusal still requires an explicit answer probe with a safety policy. The evaluation executor and bad-case replay flows do not yet carry access/safety context, so that gap is tracked as a follow-up change instead of being hidden in manual notes.

Follow-up change:

- `openspec/changes/add-evaluation-access-context`
