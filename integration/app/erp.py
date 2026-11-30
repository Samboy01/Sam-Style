"""Anrop till mini-ERP:t."""

from datetime import datetime

import httpx

from . import config


def get_changed_articles(since: datetime) -> list[dict]:
    """GET /articles/changed?since=… – artiklar vars saldo ändrats efter `since`."""
    r = httpx.get(
        f"{config.ERP_URL}/articles/changed",
        params={"since": since.isoformat()},
        headers={"X-API-Key": config.ERP_API_KEY},
        timeout=config.ERP_TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    return r.json()


def create_order(erp_order: dict) -> httpx.Response:
    """POST /orders. Kastar httpx.HTTPError (t.ex. timeout) om ERP:t inte går att nå."""
    return httpx.post(
        f"{config.ERP_URL}/orders",
        json=erp_order,
        headers={"X-API-Key": config.ERP_API_KEY},
        timeout=config.ERP_TIMEOUT_SECONDS,
    )
