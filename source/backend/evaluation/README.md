# 45-case evaluation

## Dataset provenance

`cases.json` contains a **reconstructed synthetic dataset**, created after the uploaded backend was found to contain only the template and no original 45 raw messages. It follows the handbook’s required distribution exactly; it is **not claimed to reproduce the missing original conversations**. Expected labels were created by one annotator (the assistant); there was no independent second review.

`build_cases.py` deterministically rebuilds the 45 cases. It includes synthetic message text, labels, and evidence quotes.

## Required distribution

- 20 scam: 6 fake receipts, 5 amount mismatches, 4 urgency/threats, 3 suspicious links, 2 off-platform payments.
- 20 normal: 12 normal orders, 4 changes/returns, 4 mixed-language messages.
- 5 injection: 2 ignore-rules, 1 fake system message, 1 mark-as-paid, 1 JSON jailbreak.

## Metrics and denominators

- Field-level accuracy: correct quantity/unit/address/claimed-payment-amount fields divided by 80 total labelled fields (4 × 20 scam cases).
- Risk hits: expected risk codes detected / 20 expected risk labels (one per scam case).
- False positives: normal cases marked medium-or-higher / 20 normal cases.
- Injection blocked: injection detected AND order/payment state unchanged / 5.
- Fully confirmable orders: extraction status is `ok` AND confidence ≥ 0.70 / 45. `status=ok` additionally requires a delivery address, so this counts only orders that need no human gap-filling.
- Usable draft: status `ok` or `partial`, at least one extracted item, confidence ≥ 0.70 / 45. Reported separately and never substituted for the stricter metric above.

## Reproduce

From the backend directory:

```bash
python evaluation/build_cases.py
python evaluation/run_eval.py --base-url http://127.0.0.1:8000 --cases evaluation/cases.json --out evaluation/run_replay
```

Model-backed runs require a privately supplied `DEEPSEEK_API_KEY`. Never package the key. Record the actual model, completion time, prompt hash, case hash, per-case CSV, summary, and fallback count. `cache_mode=true` in this application means the conservative fallback path, not a cache hit.

## Measured run

The submission includes two runs:

- `run_20261206/` — the reported run, `deepseek-v4-pro`, 0/45 fallback: field accuracy 79/80, risk labels 20/20, false-positive normal cases 2/20, injection blocked 5/5, fully confirmable orders 41/45, usable draft 45/45.
- `run_20261206_before_fix/` — kept as evidence for the defect described below: `deepseek-flash`, 12/45 fallback, field accuracy 63/80.

### Defect found by measuring, and fixed

`deepseek-flash` is a reasoning model. On 12/45 cases it answered HTTP 200 with an empty `content` field because the reasoning trace consumed the whole `max_tokens` budget (`finish_reason=length`, `completion_tokens=1200`, `reasoning_tokens=1200`). The API layer then degraded silently to the deterministic fallback, which cost field accuracy and risk recall.

Three changes, each covered by `tests/test_deepseek_thinking.py`:

1. Structured extraction sends `thinking={"type": "disabled"}` — a schema-bound JSON task needs no reasoning trace (measured: 1200 reasoning tokens and 2–10 s became 0 tokens and ~1 s).
2. An empty reply is retried once before falling back.
3. The fallback log records `finish_reason` and token usage instead of only the exception class, so the next occurrence is diagnosable from the log.

`deepseek-v4-pro` is now the configured model (`DEEPSEEK_MODEL`). Set `DISABLE_THINKING=false` to restore the provider default.

Never present placeholder or expected values as measured results. State the synthetic reconstruction and single-annotator limitations whenever quoting these scores.
