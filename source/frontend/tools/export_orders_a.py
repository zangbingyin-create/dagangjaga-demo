#!/usr/bin/env python3
"""把 Member 4 的 risk_engine 真实输出导出成前端可直接消费的 fixture。

用途：A 的后端还没上线，但前端必须能**按 A 真实返回的形状**渲染。
做法：对 data/samples.json 每条订单跑一次 A 的 run_checks，把**未经改写的
A 输出**（order / risk_level / risk_score / advice / audit）整块塞进 `a` 字段，
前端 normalizeOrder 负责适配（形状一旦对上，A 真接口上线就是换 URL）。

用法：python tools/export_orders_a.py --engine <A 目录>
输出：data/orders_raw_a.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_ENGINE = pathlib.Path.home() / "Documents/.hermes/desktop-attachments/a_extract/a"


def load_engine(folder: pathlib.Path):
    spec = importlib.util.spec_from_file_location("risk_engine", folder / "risk_engine.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["risk_engine"] = mod
    spec.loader.exec_module(mod)
    return mod


def to_llm_order(order: dict) -> dict:
    ex = order.get("extraction") or {}
    return {
        "order_id": order.get("id"),
        "language": order.get("lang") or "mixed",
        "customer_name": (order.get("sender") or {}).get("name"),
        "items": [{
            "raw_name": it.get("name"), "qty": it.get("qty"),
            "unit": it.get("unit") or "unit", "sku": it.get("sku"),
            "unit_price": it.get("unit_price"), "line_total": it.get("line_total"),
        } for it in ex.get("items") or []],
        "delivery": {"address": (ex.get("delivery") or {}).get("address"),
                     "method": (ex.get("delivery") or {}).get("method")},
        "claimed_payment": {"amount": ex.get("total"), "channel": "unknown",
                            "claimed": ex.get("total") is not None},
        "confidence": ex.get("confidence", 0),
        "needs_human": False,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(DEFAULT_ENGINE))
    args = ap.parse_args()

    eng = load_engine(pathlib.Path(args.engine))
    doc = json.loads((ROOT / "data/samples.json").read_text(encoding="utf-8"))
    inv = json.loads((ROOT / "data/inventory.json").read_text(encoding="utf-8"))
    stock = {i["sku"]: i.get("on_hand", 0) for i in inv.get("items", [])}
    prices = {}
    for o in doc["orders"]:
        for it in (o.get("extraction") or {}).get("items") or []:
            if it.get("sku") and it.get("unit_price") is not None:
                prices[it["sku"]] = {"name": it.get("name"), "price": it["unit_price"], "aliases": []}

    out = []
    for o in doc["orders"]:
        res = eng.run_checks(to_llm_order(o), o.get("raw_text") or "",
                             price_list=prices, inventory=stock)
        out.append({
            "received_at": o.get("received_at"),
            "group": o.get("group"),
            "lang": o.get("lang"),
            "sender": o.get("sender"),
            "raw_text": o.get("raw_text"),
            "inventory_delta": o.get("inventory_delta") or [],
            "engine": "member4.risk_engine",
            "a": res,          # ← A 的原始返回，一个字段都不改
        })

    dump = {
        "contract_version": "1.0",
        "producer": "tools/export_orders_a.py — 真实跑 Member 4 risk_engine 得到的输出（demo data）",
        "note": "a 字段 = A 的 run_checks 原样返回；前端 normalizeOrder 负责适配成卡片形状",
        "orders": out,
    }
    path = ROOT / "data/orders_raw_a.json"
    path.write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")
    levels = [x["a"]["risk_level"] for x in out]
    print(f"wrote {path.name}: {len(out)} orders, levels={levels}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
