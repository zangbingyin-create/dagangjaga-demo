from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def _path_from_env(name: str, default: str) -> Path:
    candidate = Path(os.getenv(name, default))
    return candidate if candidate.is_absolute() else ROOT_DIR / candidate


@dataclass(frozen=True)
class Settings:
    app_name: str = "DagangJaga API"
    contract_version: str = "1.1"
    api_key: str = os.getenv("DEEPSEEK_API_KEY", "").strip()
    model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro").strip()
    base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    timeout_seconds: float = float(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "6"))
    # Structured JSON extraction does not need a reasoning trace. Reasoning models
    # (observed on deepseek-flash) can spend the whole max_tokens budget on
    # reasoning_content and return content="" with finish_reason="length", which
    # silently degraded extraction to the rule-based fallback. Disabled by default;
    # set DISABLE_THINKING=false to restore the provider's default behaviour.
    disable_thinking: bool = os.getenv("DISABLE_THINKING", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    backup_api_key: str = os.getenv("BACKUP_API_KEY", "").strip()
    backup_base_url: str = os.getenv("BACKUP_BASE_URL", "").strip()
    backup_model: str = os.getenv("BACKUP_MODEL", "").strip()
    cors_origins: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv(
            "CORS_ORIGINS",
            "http://127.0.0.1:8000,http://localhost:8000",
        ).split(",")
        if item.strip()
    )
    orders_file: Path = _path_from_env("ORDERS_FILE", "data/orders.json")
    inventory_file: Path = _path_from_env("INVENTORY_FILE", "data/inventory.json")
    product_catalog_file: Path = _path_from_env("PRODUCT_CATALOG_FILE", "data/product_catalog.json")
    feedback_file: Path = _path_from_env("FEEDBACK_FILE", "data/feedback.json")


settings = Settings()
