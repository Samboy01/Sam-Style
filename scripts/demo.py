"""Demo av orderflödet, t.ex. för att spela in demovideon (se docs/demo-manus.md).

    python scripts/demo.py order       skickar en signerad testorder, som om en kund handlat
    python scripts/demo.py erp-ner     stänger av affärssystemet (det svarar 503)
    python scripts/demo.py erp-upp     startar affärssystemet igen
    python scripts/demo.py status ID   visar status för en order

Kräver att containrarna är igång. Läser hemligheterna från .env. Bara standardbiblioteket.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "e2e"))
from e2e_flow import ERP, ENV, make_order, order_status, request, send_webhook, set_erp_failure_mode  # noqa: E402


def show_status(order_id) -> None:
    row = order_status(order_id)
    if row is None:
        print(f"Order {order_id} finns inte")
        return
    print(f"Order {row['shopify_order_no']} ({order_id}): {row['status']}, "
          f"försök {row['attempts']}, ERP-order {row['erp_order_id'] or '–'}")
    if row["last_error"]:
        print(f"  Senaste fel: {row['last_error']}")
    if row["erp_order_id"]:
        _, erp = request("GET", f"{ERP}/orders/{row['erp_order_id']}", headers={"X-API-Key": ENV["ERP_API_KEY"]})
        rows = ", ".join(f"{r['qty']} × {r['article_no']}" for r in erp["rows"])
        print(f"  I affärssystemet: {rows}, totalt {erp['total_amount']} kr, kund {erp['customer_ref']}")


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "order":
        order = make_order(sku="SB-HOD-001", qty=1)
        code, data = send_webhook(order)
        print(f"Kund betalade order {order['name']} (1 × Hoodie grå). Webhooken svarade {code}: {data['status']}")
        print(f"Följ den med:  python scripts/demo.py status {order['id']}")
    elif command == "erp-ner":
        set_erp_failure_mode("down")
        print("Affärssystemet är nere (svarar 503). Nya ordrar väntar på omförsök.")
    elif command == "erp-upp":
        set_erp_failure_mode("none")
        print("Affärssystemet är uppe igen. Väntande ordrar kommer fram vid nästa omförsök.")
    elif command == "status" and len(sys.argv) > 2:
        show_status(sys.argv[2])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
