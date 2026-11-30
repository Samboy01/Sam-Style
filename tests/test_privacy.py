"""Tester för dataminimering (IFK6) och gallring (IFK7)."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import update

from app import broker, cleanup
from app import status as order_status
from app.db import SessionLocal
from app.mapping import map_order
from app.models import OrderStatus
from app.privacy import minimize_order
from test_mapping import SHOPIFY_ORDER


# --- Dataminimering ---

def test_personuppgifter_tas_bort():
    minimal = minimize_order(SHOPIFY_ORDER)
    text = str(minimal)
    assert "anna@example.com" not in text and "Anna" not in text and "Storgatan" not in text
    assert minimal["customer"] == {"id": SHOPIFY_ORDER["customer"]["id"]}


def test_mappningen_ger_samma_resultat_efter_minimering():
    assert map_order(minimize_order(SHOPIFY_ORDER)) == map_order(SHOPIFY_ORDER)


def test_gastorder_utan_kund():
    order = {k: v for k, v in SHOPIFY_ORDER.items() if k != "customer"}
    assert "customer" not in minimize_order(order)
    assert map_order(minimize_order(order))["customer_ref"] == "GUEST"


# --- Gallring ---

def add(order_id, days_old):
    with SessionLocal() as db:
        order_status.register_received(db, order_id, "#" + order_id, "cid")
        db.commit()
        db.execute(update(OrderStatus).where(OrderStatus.shopify_order_id == order_id)
                   .values(updated_at=datetime.now(timezone.utc) - timedelta(days=days_old)))
        db.commit()


def test_statusrader_aldre_an_30_dagar_rensas():
    add("gammal", 31)
    add("ny", 29)
    assert cleanup.purge_order_status(cleanup.cutoff()) == 1
    with SessionLocal() as db:
        assert order_status.get(db, "gammal") is None
        assert order_status.get(db, "ny") is not None


class FakeChannel:
    def __init__(self, messages):
        self.messages, self.acked = list(messages), []

    def queue_declare(self, **kwargs):
        pass

    def basic_get(self, queue, auto_ack):
        if not self.messages:
            return None, None, None
        tag, headers = self.messages.pop(0)
        return SimpleNamespace(delivery_tag=tag), SimpleNamespace(headers=headers), b"{}"

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)


def test_felko_meddelanden_aldre_an_30_dagar_rensas(monkeypatch):
    now = datetime.now(timezone.utc)
    channel = FakeChannel([
        (1, {"failed_at": (now - timedelta(days=40)).isoformat()}),  # gammal: tas bort
        (2, {"failed_at": (now - timedelta(days=2)).isoformat()}),   # ny: behålls
        (3, {}),                                                      # okänd ålder: behålls
    ])
    connection = SimpleNamespace(channel=lambda: channel, close=lambda: None)
    monkeypatch.setattr(broker, "connect", lambda: connection)
    assert cleanup.purge_dead_letters(cleanup.cutoff()) == 1
    assert channel.acked == [1]
