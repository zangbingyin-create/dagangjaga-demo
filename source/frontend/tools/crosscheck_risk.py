#!/usr/bin/env python3
"""跨组联调：用 Member 4 的 risk_engine 跑 Member 3(前端) 的 8 条演示订单。

目的：在"两个人都说自己做完了"之前，先证明两边的数据与契约真的能对上。
用法：python tools/crosscheck_risk.py --engine <risk_engine.py 所在目录>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_engine(folder: pathlib.Path):
    spec = importlib.util.spec_from_file_location("risk_engine", folder / "risk_engine.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["risk_engine"] = mod
    spec.loader.exec_module(mod)
    return mod


def to_llm_order(order: dict) -> dict:
    ex = order.get("extraction") or {}
    items = [{
        "raw_name": it.get("name"),
        "qty": it.get("qty"),
        "unit": it.get("unit") or "unit",
        "sku": it.get("sku"),
        "unit_price": it.get("unit_price"),
        "line_total": it.get("line_total"),
    } for it in ex.get("items") or []]
    claimed = ex.get("total")
    return {
        "order_id": order.get("id"),
        "language": order.get("lang") or "mixed",
        "customer_name": (order.get("sender") or {}).get("name"),
        "items": items,
        "delivery": {"address": (ex.get("delivery") or {}).get("address"),
                     "method": (ex.get("delivery") or {}).get("method")},
        "claimed_payment": {"amount": claimed, "channel": "unknown", "claimed": claimed is not None},
        "confidence": ex.get("confidence", 0),
        "needs_human": False,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(pathlib.Path.home() / "Documents/.hermes/desktop-attachments/a_extract/a"))
    ap.add_argument("--prices", default="", help="用自家价目表（SKU→price）而不是 A 的演示价目表")
    args = ap.parse_args()

    eng = load_engine(pathlib.Path(args.engine))
    samples = json.loads((ROOT / "data/samples.json").read_text(encoding="utf-8"))["orders"]

    if args.prices:
        raw = json.loads(pathlib.Path(args.prices).read_text(encoding="utf-8"))
        prices = {k: ({"name": k, "price": v, "aliases": []} if isinstance(v, (int, float)) else v)
                  for k, v in raw.items()}
    else:
        prices = eng.DEMO_PRICE_LIST
    stock = json.loads((ROOT / "data/inventory.json").read_text(encoding="utf-8"))
    stock = {i["sku"]: i.get("on_hand", 0) for i in stock.get("items", [])}

    print(f"engine   : {args.engine}")
    print(f"prices   : {'A 的演示价目表(' + str(len(prices)) + ' SKU)' if not args.prices else args.prices}")
    print(f"stock    : 本家 inventory.json ({len(stock)} SKU)")
    print()
    print(f"{'order':10} {'前端判定':9} {'A引擎判定':10} {'分数':4} {'需人工':5} 风险码")
    print("-" * 96)
    diffs = 0
    for o in samples:
        res = eng.run_checks(to_llm_order(o), o.get("raw_text") or "", price_list=prices, inventory=stock)
        codes = ",".join(f["code"] for f in res["order"]["flags"]) or "-"
        front = (o.get("risk") or {}).get("level", "?")
        same = front == res["risk_level"]
        diffs += 0 if same else 1
        print(f"{o['id']:10} {front:9} {res['risk_level']:10} {res['risk_score']:<4} "
              f"{str(res['order']['needs_human']):5} {codes}"
              f"{'' if same else '   <-- 不一致'}")
    print("-" * 96)
    print(f"结论：{len(samples) - diffs}/{len(samples)} 条两边判定一致；{diffs} 条不一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
