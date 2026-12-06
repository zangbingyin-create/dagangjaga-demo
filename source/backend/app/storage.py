from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from app.config import settings
from app.schemas import OrderOut
from app.services.risk_engine import DEFAULT_CATALOG

_lock = RLock()
_orders: list[OrderOut] = []
_feedback: list[dict[str, Any]] = []


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    return default


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def load_orders() -> list[OrderOut]:
    raw = _read_json(settings.orders_file, [])
    result = []
    for item in raw if isinstance(raw, list) else []:
        try:
            result.append(OrderOut.model_validate(item))
        except Exception:
            continue
    return result


def load_inventory() -> dict[str, Any]:
    raw = _read_json(settings.inventory_file, {"contract_version": settings.contract_version, "items": []})
    if not isinstance(raw, dict):
        raw = {"items": []}
    items = raw.get("items", [])
    return {"as_of": raw.get("as_of"), "items": items if isinstance(items, list) else [], "data_notice": raw.get("data_notice")}


def load_catalog() -> dict[str, dict[str, Any]]:
    raw = _read_json(settings.product_catalog_file, None)
    if isinstance(raw, list):
        result = {}
        for product in raw:
            if isinstance(product, dict) and product.get("sku"):
                result[str(product["sku"])] = product
        return result
    return DEFAULT_CATALOG


def initialise() -> None:
    global _orders, _feedback
    with _lock:
        _orders = load_orders()
        raw_feedback = _read_json(settings.feedback_file, [])
        _feedback = raw_feedback if isinstance(raw_feedback, list) else []


def list_orders(limit: int = 50) -> list[OrderOut]:
    with _lock:
        return list(reversed(_orders[-limit:]))


def add_order(order: OrderOut) -> None:
    with _lock:
        _orders.append(order)
        _write_json(settings.orders_file, [o.model_dump(mode="json") for o in _orders])


def add_feedback(order_id: str, action: str, note: str | None) -> bool:
    with _lock:
        exists = any(o.id == order_id for o in _orders)
        record = {
            "order_id": order_id,
            "action": action,
            "note": note,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        _feedback.append(record)
        _write_json(settings.feedback_file, _feedback)
        return exists
