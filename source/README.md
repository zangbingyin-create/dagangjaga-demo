# DagangJaga — integrated source (frontend + backend, same origin)

This folder is the **full working source** submitted for the ATOX × TAMAPUSC Malaysia AI Hackathon 2026
(12.04–12.06). The published site at the repository root is the offline-capable frontend;
this folder is the complete product: FastAPI backend, risk engine, security layer, tests, and the
frontend served by the same process.

## Run it (about 30 seconds)

```bash
cd source
pip install -r backend/requirements.txt
python run_demo.py            # or double-click run_demo.cmd on Windows
```

Open <http://127.0.0.1:8000>. The backend mounts the frontend at `/`, so the page and `/api/*`
are same-origin — nothing else to start.

## Run the tests

```bash
cd source/backend
python -m pytest -q           # 46 passed
```

## Use a real model (optional)

Copy `backend/.env.example` to `backend/.env`, set `DEEPSEEK_API_KEY`, then open `/?mode=live`.
Without a key the app degrades conservatively and stays usable — that is the demo default.

## What is where

| Path | Contents |
|---|---|
| `backend/app/main.py` | FastAPI app, `/api/extract`, `/api/orders`, `/api/inventory`, static mount |
| `backend/app/services/member4_engine.py` | deterministic risk/security engine (amount, stock, links, injection, dHash) |
| `backend/app/services/deepseek.py` | model client, JSON mode, timeout, conservative fallback |
| `backend/contracts/order_contract_v1.1.json` | the order contract shared by both sides |
| `backend/tests/` | 46 tests, including 2 same-origin integration tests |
| `frontend/` | zero-dependency SPA (no build step) |
| `deliverables/INTEGRATION_NOTES.md` | how the two halves were merged |

## Honest limitations

- The 45-case evaluation dataset (`backend/evaluation/cases.json`) is **not** in this repository —
  only a 1-case template and the evaluator. The evaluation report's figures therefore cannot be
  reproduced from this repo alone; `backend/evaluation/README.md` states this explicitly.
- The public URL serves the static frontend with offline samples; there is no public backend deployment.
- No API keys, tokens, or real customer data are included. `backend/.env.example` is an empty template.
