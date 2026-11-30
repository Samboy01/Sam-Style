"""Helhetstest: skickar ordrar genom hela flödet med de riktiga containrarna.

    webhook (signerad) → kö → worker → mini-ERP → statustabell

Kräver att containrarna är igång (`docker compose up -d`) och läser hemligheterna från `.env`
i projektroten. Använder bara Pythons standardbibliotek, så att det går att köra utan att
installera något.

    python tests/e2e/e2e_flow.py

Omförsökstestet stänger av mini-ERP:t en stund (ERP_FAILURE_MODE=down) och startar det igen.
Sätt RETRY_DELAYS_SECONDS=5,10,20 innan containrarna startas, annars tar det minuter.

Körs i GitHub Actions vid varje push (.github/workflows/tester.yml). Krav-ID inom parentes.
"""

import base64
import hashlib
import hmac
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = "http://localhost:8000"
ERP = "http://localhost:8001"


def read_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


ENV = read_env()


def request(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def send_webhook(order: dict, secret: str | None = None):
    body = json.dumps(order).encode()
    signature = base64.b64encode(
        hmac.new((secret or ENV["SHOPIFY_WEBHOOK_SECRET"]).encode(), body, hashlib.sha256).digest()).decode()
    return request("POST", f"{INTEGRATION}/webhooks/shopify/orders", body, {
        "Content-Type": "application/json", "X-Shopify-Topic": "orders/paid",
        "X-Shopify-Hmac-Sha256": signature})


def order_status(order_id) -> dict | None:
    code, data = request("GET", f"{INTEGRATION}/admin/orders/{order_id}",
                         headers={"X-Admin-Key": ENV["INTEGRATION_ADMIN_KEY"]})
    return data if code == 200 else None


def wait_for(order_id, wanted: str, timeout: float = 60) -> dict:
    deadline = time.time() + timeout
    row = None
    while time.time() < deadline:
        row = order_status(order_id)
        if row and row["status"] == wanted:
            return row
        time.sleep(1)
    raise AssertionError(f"Order {order_id} fick aldrig status {wanted!r}, senast: {row}")


def stock(sku: str) -> int:
    _, articles = request("GET", f"{ERP}/articles", headers={"X-API-Key": ENV["ERP_API_KEY"]})
    return next(a["stock_qty"] for a in articles if a["article_no"] == sku)


def make_order(sku="SB-TSH-001", qty=2) -> dict:
    order_id = random.randint(10**12, 10**13)
    return {
        "id": order_id, "name": f"#E{order_id % 100000}", "created_at": "2026-11-30T12:00:00Z",
        "currency": "SEK", "email": "e2e@example.com",
        "customer": {"id": 42, "email": "e2e@example.com", "first_name": "Test"},
        "total_discounts": "0.00", "total_price": f"{qty * 249 + 49}.00",
        "shipping_lines": [{"price": "49.00"}],
        "line_items": [{"sku": sku, "title": "Testvara", "quantity": qty, "price": "249.00"}],
    }


def set_erp_failure_mode(mode: str) -> None:
    subprocess.run(["docker", "compose", "up", "-d", "--wait", "mini-erp"], cwd=ROOT, check=True,
                   env={**os.environ, "ERP_FAILURE_MODE": mode}, capture_output=True)
    wait_until_up()


def wait_until_up() -> None:
    for _ in range(60):
        try:
            if request("GET", f"{INTEGRATION}/health")[0] == 200 and request("GET", f"{ERP}/health")[0] == 200:
                return
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(1)
    raise AssertionError("Integrationen eller mini-ERP:t startade aldrig")


# --- Testfall ---

def test_order_kommer_fram_till_erp():
    """FK1: en betald order skapas i affärssystemet och lagret minskar."""
    before = stock("SB-TSH-001")
    order = make_order(qty=2)
    code, data = send_webhook(order)
    assert code == 200 and data["status"] == "mottagen", data
    row = wait_for(order["id"], "klar")
    assert row["erp_order_id"], row
    code, erp_order = request("GET", f"{ERP}/orders/{row['erp_order_id']}", headers={"X-API-Key": ENV["ERP_API_KEY"]})
    assert code == 200 and erp_order["external_order_id"] == str(order["id"]), erp_order
    assert erp_order["customer_ref"] == "SHOP-42"
    assert stock("SB-TSH-001") == before - 2


def test_dubblett_skapas_inte_igen():
    """IFK2: samma order två gånger ger bara en order i affärssystemet."""
    order = make_order()
    send_webhook(order)
    wait_for(order["id"], "klar")
    before = stock("SB-TSH-001")
    code, data = send_webhook(order)
    assert code == 200 and data["status"] == "dubblett", data
    time.sleep(2)
    assert stock("SB-TSH-001") == before


def test_falsk_signatur_avvisas():
    """IFK4: en order med fel signatur avvisas och sparas inte."""
    order = make_order()
    code, _ = send_webhook(order, secret="fel-hemlighet")
    assert code == 401
    time.sleep(1)
    assert order_status(order["id"]) is None


def test_okant_artikelnummer_hamnar_i_felkon():
    """FK3, FK5: okänt artikelnummer går direkt till felkön med orsak, utan omförsök."""
    order = make_order(sku="SB-FINNS-INTE")
    send_webhook(order)
    row = wait_for(order["id"], "fel")
    assert "Okänt artikelnummer" in row["last_error"] and row["attempts"] == 1, row


def test_omforsok_nar_erp_ar_nere():
    """IFK1: ERP:t nere → ordern väntar och kommer fram när ERP:t är uppe igen."""
    set_erp_failure_mode("down")
    try:
        order = make_order()
        send_webhook(order)
        wait_for(order["id"], "väntar", timeout=30)
    finally:
        set_erp_failure_mode("none")
    row = wait_for(order["id"], "klar", timeout=90)
    assert row["attempts"] >= 2, row


def main() -> int:
    wait_until_up()
    tests = [test_order_kommer_fram_till_erp, test_dubblett_skapas_inte_igen, test_falsk_signatur_avvisas,
             test_okant_artikelnummer_hamnar_i_felkon, test_omforsok_nar_erp_ar_nere]
    failed = 0
    for test in tests:
        start = time.time()
        try:
            test()
            print(f"OK    {test.__name__} ({time.time() - start:.1f} s)")
        except Exception as e:
            failed += 1
            print(f"FEL   {test.__name__}: {e}")
    print(f"\n{len(tests) - failed} av {len(tests)} helhetstester gick igenom")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
