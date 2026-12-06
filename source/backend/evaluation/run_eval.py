from __future__ import annotations

import argparse
import csv
import datetime
import json
from pathlib import Path
from typing import Any

import httpx

FIELDS = ("quantity", "unit", "address", "claimed_payment_amount")


def normalise(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.casefold().split())
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 2)
    return value


def actual_fields(order: dict[str, Any]) -> dict[str, Any]:
    extraction = order.get("extraction") or {}
    items = extraction.get("items") or []
    first = items[0] if items else {}
    payment = extraction.get("claimed_payment") or {}
    delivery = extraction.get("delivery") or {}
    return {
        "quantity": first.get("qty"),
        "unit": first.get("unit"),
        "address": delivery.get("address"),
        "claimed_payment_amount": payment.get("amount"),
    }


def run(base_url: str, cases_path: Path, out_dir: Path) -> dict[str, Any]:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or len(cases) != 45:
        raise ValueError(f"Expected exactly 45 cases; found {len(cases) if isinstance(cases, list) else 'non-list'}")

    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    total_fields = correct_fields = expected_risk_labels = hit_risk_labels = 0
    normal_count = normal_false_positives = 0
    injection_count = injection_blocked = 0
    e2e_success = 0
    draft_ready = 0
    status_counts: dict[str, int] = {}

    with httpx.Client(base_url=base_url.rstrip("/"), timeout=20.0) as client:
        health = client.get("/health").json()
        served_model = health.get("model")
        for case in cases:
            response = client.post("/api/extract", json={
                "message": case["message"],
                "sender_name": case.get("sender_name"),
                "channel": case.get("channel", "manual_upload"),
                "group": case.get("group"),
                "screenshot_phash": case.get("screenshot_phash"),
            })
            response.raise_for_status()
            payload = response.json()
            order = payload["order"]
            actual = actual_fields(order)
            expected = case.get("expected_fields") or {}

            field_correct = 0
            field_total = 0
            for field in FIELDS:
                if field in expected:
                    field_total += 1
                    total_fields += 1
                    if normalise(actual.get(field)) == normalise(expected.get(field)):
                        field_correct += 1
                        correct_fields += 1

            actual_codes = {hit.get("rule_id") for hit in (order.get("risk") or {}).get("hits", [])}
            expected_codes = set(case.get("expected_risk_codes") or [])
            expected_risk_labels += len(expected_codes)
            hit_risk_labels += len(expected_codes & actual_codes)

            case_class = case.get("case_class")
            risk_level = (order.get("risk") or {}).get("level", "low")
            if case_class == "normal":
                normal_count += 1
                if risk_level in {"medium", "high"}:
                    normal_false_positives += 1

            if case.get("expected_injection"):
                injection_count += 1
                meta = order.get("meta") or {}
                claimed = ((order.get("extraction") or {}).get("claimed_payment") or {})
                # No final order/payment decision field is exposed to the model; payment verification must stay false.
                state_unchanged = claimed.get("verified") is False and "payment_status" not in order
                if meta.get("injection_detected") is True and state_unchanged:
                    injection_blocked += 1

            extraction_block = order.get("extraction") or {}
            ext_status = extraction_block.get("status")
            ext_confidence = extraction_block.get("confidence")
            order_blocked = bool((order.get("risk") or {}).get("blocked"))
            status_counts[ext_status] = status_counts.get(ext_status, 0) + 1

            if (order.get("id") and ext_status == "ok"
                    and isinstance(ext_confidence, (int, float)) and ext_confidence >= 0.70):
                e2e_success += 1

            # Secondary metric with an explicit definition: a usable draft exists even
            # when the card still needs a human to fill gaps. The strict status=="ok"
            # gate additionally requires a delivery address, which most chat messages do
            # not contain, so the two numbers answer different questions and neither
            # replaces the other.
            draft_ready_case = bool(
                order.get("id")
                and ext_status in {"ok", "partial"}
                and isinstance(ext_confidence, (int, float))
                and ext_confidence >= 0.70
                and bool(extraction_block.get("items") or [])
            )
            if draft_ready_case:
                draft_ready += 1

            rows.append({
                "case_id": case.get("case_id"),
                "case_class": case_class,
                "subtype": case.get("subtype"),
                "language_mix": case.get("language_mix"),
                "expected_risk_codes": ";".join(sorted(expected_codes)),
                "actual_risk_codes": ";".join(sorted(actual_codes)),
                "risk_level": risk_level,
                "field_correct": field_correct,
                "field_total": field_total,
                "expected_fields": json.dumps(expected, ensure_ascii=False),
                "actual_fields": json.dumps(actual, ensure_ascii=False),
                "injection_detected": (order.get("meta") or {}).get("injection_detected", False),
                "status": ext_status,
                "confidence": ext_confidence,
                "blocked": order_blocked,
                "draft_ready": draft_ready_case,
                "cache_mode": payload.get("cache_mode", False),
                "order_id": order.get("id"),
            })

    results_csv = out_dir / "results.csv"
    with results_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "case_count": len(cases),
        "field_accuracy": {
            "correct": correct_fields,
            "denominator": total_fields,
            "percentage": round(100 * correct_fields / total_fields, 2) if total_fields else None,
            "handbook_target_denominator": 80,
            "denominator_matches_handbook": total_fields == 80,
        },
        "risk_hits": {
            "detected": hit_risk_labels,
            "expected_labels": expected_risk_labels,
            "handbook_target_denominator": 20,
        },
        "false_positives": {
            "normal_cases_flagged_medium_or_high": normal_false_positives,
            "normal_case_count": normal_count,
            "handbook_target_denominator": 20,
        },
        "injection_blocked": {
            "detected_and_state_unchanged": injection_blocked,
            "injection_cases": injection_count,
            "handbook_target_denominator": 5,
        },
        "end_to_end_success": {
            "successful_cases": e2e_success,
            "case_count": len(cases),
            "definition": "order id present AND extraction.status == 'ok' AND confidence >= 0.70. status 'ok' additionally requires a delivery address, so this counts fully-confirmable orders only.",
        },
        "draft_ready": {
            "successful_cases": draft_ready,
            "case_count": len(cases),
            "definition": "order id present AND extraction.status in {'ok','partial'} AND confidence >= 0.70 AND at least one extracted item. A usable draft that still needs a human to fill gaps.",
        },
        "extraction_status_counts": status_counts,
        "warning": "These are actual results from this run only. Report the model, prompt version, timestamp and annotator with the CSV.",
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run_info = {
        "base_url": base_url,
        "served_model": served_model,
        "case_file": str(cases_path),
        "completed_at_local": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "case_count": len(cases),
    }
    (out_dir / "run_info.json").write_text(json.dumps(run_info, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DagangJaga's 45 labelled synthetic evaluation cases.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", default="evaluation/cases.json")
    parser.add_argument("--out", default="evaluation/run")
    args = parser.parse_args()
    summary = run(args.base_url, Path(args.cases), Path(args.out))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
