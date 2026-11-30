"""Tester för översiktssidan (FK3, FK4, FK7) och larmet (FK6)."""

from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from app import alerts, broker, config, overview
from app import status as order_status
from app.db import SessionLocal
from app.main import app

client = TestClient(app)
LOGIN = ("admin", "test-admin")


@pytest.fixture(autouse=True)
def fake_queues(monkeypatch):
    monkeypatch.setattr(broker, "queue_counts",
                        lambda: {"orders.incoming": 0, "orders.retry.1": 2, "orders.dead": 1})


def add_order(order_id, no, failed_reason=None):
    with SessionLocal() as db:
        order_status.register_received(db, order_id, no, "cid-" + order_id)
        db.commit()
        order_status.mark_sent(db, order_id, no, "cid-" + order_id)
        if failed_reason:
            order_status.mark_failed(db, order_id, failed_reason)
        else:
            order_status.mark_done(db, order_id, 99)


def test_oversikt_kraver_losenord():
    assert client.get("/oversikt").status_code == 401
    assert client.get("/oversikt", auth=("admin", "fel")).status_code == 401


def test_oversikt_visar_felko_och_siffror():
    add_order("1", "#1001")
    add_order("2", "#1002", "ERP svarade 422: Okänt artikelnummer: <SB-XXX>")
    page = client.get("/oversikt", auth=LOGIN).text
    assert "#1002" in page and "Kör om" in page
    assert "Okänt artikelnummer: &lt;SB-XXX&gt;" in page  # HTML escapas
    assert "orders.retry.1" in page


def test_oversikt_fungerar_nar_kon_ar_nere(monkeypatch):
    def down():
        raise ConnectionError
    monkeypatch.setattr(broker, "queue_counts", down)
    assert "svarar inte" in client.get("/oversikt", auth=LOGIN).text


def test_kor_om_kraver_formularnyckel(monkeypatch):
    monkeypatch.setattr(broker, "rerun_dead", lambda order_id=None: pytest.fail("ska inte köras"))
    r = client.post("/oversikt/kor-om", data={"token": "fel"}, auth=LOGIN)
    assert r.status_code == 403


def test_kor_om_fran_oversikten(monkeypatch):
    add_order("2", "#1002", "ERP svarade 503: nere")
    monkeypatch.setattr(broker, "rerun_dead", lambda order_id=None: [order_id])
    r = client.post("/oversikt/kor-om", data={"token": overview.form_token(), "shopify_order_id": "2"},
                    auth=LOGIN, follow_redirects=False)
    assert r.status_code == 303
    assert "1 order(s) skickades" in unquote(r.headers["location"])
    with SessionLocal() as db:
        assert order_status.get(db, "2").status == "mottagen"


# --- Larm ---

def test_inget_larm_utan_adress(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "")
    assert alerts.send_alert("Test", {}) is False


def test_larm_skickas_och_maskar_epost(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://chatt.example/hook")
    sent = {}

    def fake_post(url, json, timeout):
        sent.update(url=url, **json)
        return httpx.Response(204, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", fake_post)

    assert alerts.send_alert("Order hamnade i felkön", {"Order": "#1002", "Orsak": "kund anna@example.com"})
    assert "#1002" in sent["text"] and sent["text"] == sent["content"]
    assert "anna@" not in sent["text"]


def test_larm_som_misslyckas_stoppar_inget(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://chatt.example/hook")

    def broken(*args, **kwargs):
        raise httpx.ConnectError("nere")
    monkeypatch.setattr(httpx, "post", broken)
    assert alerts.send_alert("Test", {}) is False
