# Member 4 security integration 安全部分整合说明

Nothing was removed. Every endpoint and field the frontend uses is unchanged; the contract is still 1.1.
没有删除任何东西。前端用到的接口和字段都没变，契约版本仍是 1.1。

## What was added 新增内容

| Where 位置 | What 内容 |
| --- | --- |
| `app/services/member4_engine.py` | Member 4 risk engine (unchanged copy) 风险引擎 |
| `app/services/member4_adapter.py` | Converts its flags to `risk.hits` and merges them (same rule_id → keep the more severe) 转换成 `risk.hits` 并合并 |
| `app/services/risk_engine.py` | 2 hooks: `code_injection_evidence` and end of `deterministic_checks` 两处接入 |
| `app/main.py` | Rate limit, `POST /api/phash`, `meta.blocked_fields`, duplicate upgrade 限流、截图哈希、拦截记录、重复截图升级 |

## New risk rule IDs 新风险码 (frontend renders any `rule_id` string)

`POSTCODE_MISMATCH` (medium) · `UNKNOWN_NUMBER` (medium / low) · `SHIP_BEFORE_PAY` (medium) · `STOCK_INSUFFICIENT` (medium)
Existing IDs now catch more: `PROMPT_INJECTION` (BM / 中文 / hidden / encoded), `SUSPICIOUS_LINK` (look-alike, IP, punycode → high), `OFF_PLATFORM`, `URGENCY_PRESSURE` (code hint, low).

## Frontend: one image, many orders 前端："一图多单"

1. `POST /api/phash` (multipart `file`) → `{"screenshot_phash": "3c1e..."}`
2. `POST /api/extract` with `"screenshot_phash"` → second use by another sender gives `DUPLICATE_SCREENSHOT` **high** and `media.duplicate_of`.

## Settings `.env` 设置

| Key | Default | Meaning |
| --- | --- | --- |
| `SHOP_PHONES` | empty | shop's own numbers, comma-separated 本店号码 |
| `PAY_FIRST` | `true` | set `false` if the demo shop accepts COD 接受货到付款就设 false |
| `RATE_LIMIT_PER_MIN` | `20` | per IP 每个 IP 每分钟 |

## Before submitting 提交前

`python scan_secrets.py` → must print `OK: no secrets found`. `pytest -q` → 44 passed.
