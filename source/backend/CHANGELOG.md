# Changelog

## 1.1 — Developer A initial backend

- Added FastAPI endpoints: `/health`, `/api/orders`, `/api/inventory`, `/api/feedback`, `/api/extract`.
- Kept the handbook Appendix B structure as the internal model-extraction contract.
- Added a response adapter for the existing Developer B order-card structure.
- Added model-generated reply drafts with a conservative safe-template fallback.
- Added code-level injection matching, price reconciliation, postcode/address checks, URL-shortener warnings, screenshot-hash comparison and risk aggregation.
- Added JSON repair-once and optional secondary OpenAI-compatible API failover.
- Added feedback persistence and local JSON order persistence.
- Added initial tests and an evaluation runner template.
- Added visible fallback warning codes when extraction or semantic-risk processing is unavailable; a valid extraction is preserved if only the risk call fails.
- LLM duplicate-proof flags are ignored unless a duplicate perceptual-hash match is confirmed by code.

## Contract notes

- Current frontend `data/order_schema.json` is v1.0. Backend response is tagged v1.1 to disclose fields/risk codes from the handbook not present in the frontend's v1.0 enum.
- Developer B must review `contracts/order_contract_v1.1.json` and update the frontend schema/version before the team freezes the integration contract.

## 1.1 + Member 4 security integration (contract unchanged)

- Kept every Developer A endpoint, field and existing risk hit. Member 4 checks are added on top in `app/services/member4_adapter.py` (engine: `app/services/member4_engine.py`).
- New code checks: Malay/Chinese/hidden/encoded prompt injection, look-alike bank links, IP/punycode links, postcode-state mismatch, payment to an unknown phone number, ship-before-pay (COD) against shop policy, stock above on-hand, code-level urgency/off-platform hints.
- New risk rule IDs: `POSTCODE_MISMATCH`, `UNKNOWN_NUMBER`, `SHIP_BEFORE_PAY`, `STOCK_INSUFFICIENT` (added to the contract file).
- `POST /api/phash`: upload a payment screenshot, get a 16-hex dHash for `screenshot_phash`. Same screenshot from another sender → `DUPLICATE_SCREENSHOT` high, `media.duplicate_of` set.
- `meta.blocked_fields`: model output keys outside the contract (e.g. `status`, `risk_score`) are dropped and listed.
- Per-IP rate limit (default 20/min) on `/api/extract` and `/api/phash` for the public link.
- Tests: 44 passing (11 Developer A + 26 Member 4 engine + 7 integration).
