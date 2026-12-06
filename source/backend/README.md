# DagangJaga Backend — Developer A starter v1.1

This backend is built against the DagangJaga v3 handbook and the existing Developer B frontend in `zangbingyin-create/dagangjaga-demo`.

## Included endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Backend and model configuration health |
| GET | `/api/orders?limit=50` | Frontend order feed (`{contract_version, generated_at, orders}`) |
| GET | `/api/inventory` | Frontend inventory view (`{contract_version, as_of, items}`) |
| POST | `/api/feedback` | Stores approve / review / reject actions |
| POST | `/api/extract` | New-message extraction pipeline; stores output for `/api/orders` |

Interactive API documentation: `http://127.0.0.1:8000/docs`.

## Setup (Windows / VS Code)

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and add your DeepSeek API key. Keep `.env` private; never commit or show it in screenshots.

Run:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/docs` and test `/health`, `/api/orders`, `/api/inventory`, and `/api/extract`.

## Example extraction request

```json
{
  "message": "Hi kak, nak order 2 bekas cookies almond tu. Total RM70 kan? Alamat: No 12, Jalan Melati 3, Taman Melati, 43300 Seri Kembangan.",
  "sender_name": "Demo Seller",
  "channel": "whatsapp_group",
  "group": "Bake & Co · Order Group"
}
```

The endpoint returns `{ "contract_version": "1.1", "order": {...}, "trace_id": "...", "cache_mode": false }`. It also persists the returned order in `data/orders.json`, which is served by `/api/orders`.

## Architecture and safety boundaries

1. DeepSeek handles multilingual free-text interpretation, structured extraction, reply drafting and semantic-risk explanations. If the generated reply claims that payment is verified, the backend discards it and uses a safe template.
2. Python handles schema validation, product catalogue matching, price arithmetic, postcode/address checks, URL-shortener checks, first-pass prompt-injection matching, screenshot-hash comparison and risk aggregation.
3. A human makes the final decision about accepting an order, shipping, payment and blocking a customer.
4. `claimed_payment.claimed=true` means only that the customer says they paid. `verified` is hard-coded to `false`; the backend never verifies bank settlement.
5. Logs contain a trace ID and error class, not the raw customer message. The order record stores `raw_text` because the current frontend has a “Show original message” display; use synthetic data for the hackathon and revisit retention before production.

## Failure handling

- L1: invalid JSON / invalid model fields -> one repair request.
- L2: repair still fails or API key is absent -> conservative regex fallback; no guessed product or price; marks extraction failed / human review.
- L3: request timeout (configured at 6 seconds), rate limit or upstream API error -> fallback mode and `meta.cache_mode=true`.
- L4: the frontend can continue using its own precomputed offline sample bundle. This backend does not pretend an unrelated cached sample is the answer to a new customer message.

## Important contract alignment notes

The handbook Appendix B uses `order_id`, `language`, `raw_name`, `claimed_payment`, `needs_human`, and `flags`. The current frontend's `data/order_schema.json` v1.0 uses `id`, `lang`, `name`, `risk.hits`, and `extraction.status`. This project keeps Appendix B as the internal DeepSeek shape and maps it to the frontend order object.

The current frontend JS renders generic `risk.hits[].rule_id` strings, but its v1.0 JSON Schema enum does not include the handbook's `URGENCY_PRESSURE`, `OFF_PLATFORM`, and `VERBAL_ABUSE` categories. The backend contract file in `contracts/order_contract_v1.1.json` records the extension. Developer B must update the frontend schema and confirm contract v1.1 before integration is considered complete.

The source handbook says `deepseek-chat` with JSON mode and temperature 0.2. The current public DeepSeek API docs list model IDs `deepseek-flash` and `deepseek-v4-pro`; this project therefore defaults to `deepseek-v4-pro`, which measured best on the 45-case set (see `evaluation/README.md`). `deepseek-flash` is a reasoning model: it spent the whole `max_tokens` budget on reasoning tokens and returned empty content on 12/45 cases, so structured extraction now also sends `thinking={"type": "disabled"}`. Set `DEEPSEEK_MODEL` to a model actually enabled for your API account. Confirm the model choice with the team and record the final model name in the disclosure.

The product prices in `data/product_catalog.json` are copied from the frontend's synthetic demo samples. They are demonstration fixtures, not a verified live merchant price list. Replace them with the approved project catalogue before claiming real-world reconciliation.

## Test

```powershell
pytest -q
```

The uploaded handbook’s Appendix D specifies the 45-case composition and labelling format but does not provide the original raw chat texts. `evaluation/cases.json` is therefore a reconstructed synthetic set created with user authorization; it is not claimed to reproduce the original messages. Expected labels were created by one annotator and have no independent second review. The reported run is recorded in `evaluation/run_20261206/` (deepseek-v4-pro: field accuracy 79/80, risk labels 20/20, false positives 2/20, 0/45 fallback) and the pre-fix run in `evaluation/run_20261206_before_fix/`; interpret both with the provenance and single-annotator limitations.

## Evaluation runner

With the reconstructed synthetic dataset in `evaluation/cases.json`, run:

```powershell
python evaluation/run_eval.py --base-url http://127.0.0.1:8000 --cases evaluation/cases.json --out evaluation/run
```

It writes `results.csv` and `summary.json`, reporting the handbook's field, risk-hit, false-positive, injection and end-to-end metrics. It checks whether the field denominator is exactly 80 and discloses if the dataset's labels do not match that target. `cases.template.json` shows the required record shape; it is not the completed 45-case set.
