"""Tester för JSON-loggningen (IFK8) och maskning av personuppgifter (IFK3)."""

import json
import logging
import sys

from app.logs import JsonFormatter, mask


def format_record(msg, *args, extra=None, exc_info=None):
    record = logging.getLogger("test").makeRecord("test", logging.INFO, __file__, 1, msg, args,
                                                  exc_info, extra=extra)
    return json.loads(JsonFormatter("worker").format(record))


def test_varje_rad_ar_json_med_grundfalt():
    entry = format_record("Order klar")
    assert entry["level"] == "INFO" and entry["service"] == "worker"
    assert entry["message"] == "Order klar"
    assert entry["time"].endswith("Z")


def test_extra_blir_egna_falt():
    entry = format_record("Order klar", extra={"correlation_id": "abc-123", "shopify_order_id": "5123"})
    assert entry["correlation_id"] == "abc-123"
    assert entry["shopify_order_id"] == "5123"


def test_epost_maskas_i_meddelandet():
    entry = format_record("Fel för %s", "anna.andersson@example.com")
    assert "anna" not in entry["message"]
    assert entry["message"] == "Fel för a***@example.com"


def test_kansliga_falt_maskas_helt():
    entry = format_record("x", extra={"email": "anna@example.com",
                                      "data": {"customer": {"first_name": "Anna"}, "sku": "SB-HOD-001"}})
    assert entry["email"] == "***"
    assert entry["data"] == {"customer": "***", "sku": "SB-HOD-001"}


def test_epost_maskas_aven_i_felmeddelanden():
    try:
        raise ValueError("ogiltig kund anna@example.com")
    except ValueError:
        entry = format_record("Kraschade", exc_info=sys.exc_info())
    assert "ValueError" in entry["error"]
    assert "anna@" not in entry["error"]


def test_order_id_och_sku_maskas_inte():
    assert mask("order 5123456789012 SB-TSH-001 #1001") == "order 5123456789012 SB-TSH-001 #1001"
