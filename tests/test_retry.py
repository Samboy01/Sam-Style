"""Tester för vart workern skickar en order: klar, väntkö eller felkö (#14)."""

import json
from types import SimpleNamespace

import pytest

from app import broker, config, worker
from app import status as order_status
from app.db import SessionLocal
from app.worker import Outcome
from test_mapping import SHOPIFY_ORDER

BODY = json.dumps(SHOPIFY_ORDER).encode()
ORDER_ID = "5123456789012"


class FakeChannel:
    def __init__(self):
        self.acked = []

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)


@pytest.fixture
def published(monkeypatch):
    """Fångar allt workern publicerar i stället för att skicka till RabbitMQ."""
    sent = []
    monkeypatch.setattr(broker, "publish",
                        lambda channel, queue, body, headers, expiration_ms=None:
                        sent.append(SimpleNamespace(queue=queue, headers=dict(headers),
                                                    expiration_ms=expiration_ms)))
    monkeypatch.setattr(config, "RETRY_DELAYS_SECONDS", [60, 300, 900])
    return sent


def run(monkeypatch, outcome: Outcome, retry_count: int = 0) -> FakeChannel:
    monkeypatch.setattr(worker, "handle_order", lambda body: outcome)
    channel = FakeChannel()
    headers = {"shopify_order_id": ORDER_ID, "shopify_order_no": "#1001",
               "correlation_id": "abc", "retry_count": retry_count}
    worker.on_message(channel, SimpleNamespace(delivery_tag=7),
                      SimpleNamespace(headers=headers), BODY)
    return channel


def current_status():
    with SessionLocal() as db:
        return order_status.get(db, ORDER_ID)


def test_tillfalligt_fel_gar_till_forsta_vantkon(monkeypatch, published):
    channel = run(monkeypatch, Outcome(False, "ERP svarade 503: nere", temporary=True))
    assert published[0].queue == "orders.retry.1"
    assert published[0].expiration_ms == 60_000
    assert published[0].headers["retry_count"] == 1
    assert current_status().status == "väntar"
    assert channel.acked == [7]


def test_andra_omforsoket_vantar_fem_minuter(monkeypatch, published):
    run(monkeypatch, Outcome(False, "nere", temporary=True), retry_count=1)
    assert published[0].queue == "orders.retry.2"
    assert published[0].expiration_ms == 300_000


def test_efter_sista_omforsoket_till_felkon(monkeypatch, published):
    run(monkeypatch, Outcome(False, "ERP svarar inte: ConnectError", temporary=True), retry_count=3)
    assert published[0].queue == "orders.dead"
    assert "gav upp efter 3 omförsök" in published[0].headers["error_reason"]
    row = current_status()
    assert row.status == "fel" and "ConnectError" in row.last_error


def test_permanent_fel_direkt_till_felkon(monkeypatch, published):
    run(monkeypatch, Outcome(False, "ERP svarade 422: Okänt artikelnummer: X"))
    assert [p.queue for p in published] == ["orders.dead"]
    assert current_status().status == "fel"


def test_lyckad_order_publiceras_ingenstans(monkeypatch, published):
    run(monkeypatch, Outcome(True, erp_order_id=5), retry_count=2)
    assert published == []
    row = current_status()
    assert row.status == "klar" and row.erp_order_id == 5


# --- Omkörning från felkön (FK4) ---

def test_omkorning_kraver_nyckel():
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).post("/admin/dead-letters/rerun").status_code == 401


def test_omkorning_satter_status_mottagen(monkeypatch, published):
    from fastapi.testclient import TestClient
    from app import main
    run(monkeypatch, Outcome(False, "ERP svarade 422: Okänt artikelnummer: X"))
    asked = []
    monkeypatch.setattr(main, "rerun_dead", lambda order_id=None: asked.append(order_id) or [ORDER_ID])

    r = TestClient(main.app).post(f"/admin/dead-letters/rerun?shopify_order_id={ORDER_ID}",
                                  headers={"X-Admin-Key": "test-admin"})
    assert r.status_code == 200
    assert r.json() == {"moved": 1, "shopify_order_ids": [ORDER_ID]}
    assert asked == [ORDER_ID]
    assert current_status().status == "mottagen"
