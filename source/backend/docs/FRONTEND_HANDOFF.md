# Developer B handoff — backend integration

## API base URL

Set the frontend's API base URL to the deployed backend origin only, e.g. `https://your-api-host.example` (no trailing path).

## Current frontend endpoints

- `GET /api/orders?limit=50` returns `{ contract_version, generated_at, orders: [] }`.
- `GET /api/inventory` returns `{ contract_version, as_of, data_notice, items: [] }`.
- `POST /api/feedback` accepts `{ order_id, action: "approve" | "review" | "reject", note? }`.

## New extraction endpoint

- `POST /api/extract` accepts `{ message, sender_name?, channel?, group?, screenshot_phash? }`.
- Response contains `{ contract_version, order, trace_id, cache_mode }`.
- After successful/fallback extraction, the order is stored and appears in the next `GET /api/orders` response.

The current live frontend reads orders but does not yet submit a pasted message to `/api/extract`. Developer B needs to connect the input form to this endpoint and refresh the order feed after a successful response.

## Contract sync required before integration freeze

The backend reports contract version 1.1. Review `contracts/order_contract_v1.1.json`. Update frontend `data/order_schema.json` in coordination with Developer A, especially:

- Add item `unit` and `sku` fields.
- Add `extraction.claimed_payment` and `extraction.calculated_total`.
- Add `meta.trace_id`, `cache_mode`, `injection_detected`, `risk_score`.
- Add risk IDs `URGENCY_PRESSURE`, `OFF_PLATFORM`, and `VERBAL_ABUSE`.
- Ensure the `Send to review` button sends action `review`, not `approve`.

The current JavaScript card renderer can display generic `risk.hits[].rule_id` values, but the checked-in v1.0 JSON Schema enum does not list all handbook categories.
