"""Worker: hämtar ordrar från kön, mappar dem och skickar dem till mini-ERP:t.

Startas som en egen process: python -m app.worker
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
import pika.exceptions

from . import alerts, broker, config, erp
from . import status as order_status
from .db import SessionLocal, create_tables
from .logs import setup_logging
from .mapping import MappingError, map_order

log = setup_logging("worker")


@dataclass
class Outcome:
    ok: bool              # True = klar (eller fanns redan). False = misslyckades.
    reason: str = ""      # felorsak som visas i felkön
    erp_order_id: int | None = None
    temporary: bool = False  # True = kan gå bättre om en stund (nytt försök). False = permanent.


def is_temporary(status_code: int) -> bool:
    """5xx = fel hos ERP:t (nere, överbelastat) och 429 = för många anrop: värt att försöka igen.
    Övriga 4xx = något är fel i själva ordern: blir aldrig rätt av att försöka igen."""
    return status_code >= 500 or status_code == 429


def _detail(response: httpx.Response) -> str:
    try:
        return str(response.json().get("detail"))
    except ValueError:
        return response.text[:200]


def _existing_order_id(response: httpx.Response) -> int | None:
    """ERP:t skickar med ID:t på den order som redan finns, så att statustabellen kan visa det."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        return None
    return detail.get("order_id") if isinstance(detail, dict) else None


def handle_order(body: bytes, create_order=erp.create_order) -> Outcome:
    """Behandlar en order från kön (flöde 1, steg 5–6). Pratar inte med kön själv,
    så att den går att testa utan RabbitMQ."""
    try:
        erp_order = map_order(json.loads(body))
    except ValueError as e:  # ogiltig JSON
        return Outcome(False, f"Ogiltig JSON: {e}")
    except MappingError as e:
        return Outcome(False, str(e))

    try:
        response = create_order(erp_order)
    except httpx.HTTPError as e:
        # Timeout eller nätverksfel: ERP:t är nere eller långsamt. Tillfälligt.
        return Outcome(False, f"ERP svarar inte: {type(e).__name__}", temporary=True)

    if response.status_code == 201:
        return Outcome(True, erp_order_id=response.json().get("id"))
    if response.status_code == 409:
        # Ordern finns redan i ERP:t: behandlas som lyckat (IFK2). Händer t.ex. om ERP:t
        # skapade ordern men svaret aldrig kom fram (timeout), och ordern sedan försöktes igen.
        return Outcome(True, "Fanns redan i ERP", erp_order_id=_existing_order_id(response))
    return Outcome(False, f"ERP svarade {response.status_code}: {_detail(response)}",
                   temporary=is_temporary(response.status_code))


def on_message(channel, method, properties, body: bytes) -> None:
    headers = dict(properties.headers or {})
    order_id = headers.get("shopify_order_id")
    retry_count = int(headers.get("retry_count") or 0)  # antal omförsök hittills
    # Följer med på varje loggrad, så att ordern kan spåras genom hela flödet (IFK8).
    ids = {"correlation_id": headers.get("correlation_id"), "shopify_order_id": order_id,
           "shopify_order_no": headers.get("shopify_order_no"), "retry_count": retry_count}

    with SessionLocal() as db:
        order_status.mark_sent(db, order_id, headers.get("shopify_order_no"), headers.get("correlation_id"))

    outcome = handle_order(body)
    delays = config.RETRY_DELAYS_SECONDS

    if outcome.ok:
        with SessionLocal() as db:
            order_status.mark_done(db, order_id, outcome.erp_order_id)
        log.info("Order klar", extra={**ids, "erp_order_id": outcome.erp_order_id, "note": outcome.reason})

    elif outcome.temporary and retry_count < len(delays):
        # Tillfälligt fel: lägg ordern i väntkön för nästa försök (1, 5, 15 min …).
        attempt = retry_count + 1
        headers["retry_count"] = attempt
        headers["error_reason"] = outcome.reason
        broker.publish(channel, broker.retry_queue(attempt), body, headers,
                       expiration_ms=delays[retry_count] * 1000)
        with SessionLocal() as db:
            order_status.mark_retrying(db, order_id, outcome.reason)
        log.warning("Tillfälligt fel, nytt försök %d av %d om %d s", attempt, len(delays), delays[retry_count],
                    extra={**ids, "reason": outcome.reason})

    else:
        # Permanent fel, eller tillfälligt fel där alla omförsök är slut: till felkön.
        if outcome.temporary:
            outcome.reason = f"{outcome.reason} (gav upp efter {retry_count} omförsök)"
        headers["error_reason"] = outcome.reason
        headers["failed_at"] = datetime.now(timezone.utc).isoformat()
        broker.publish(channel, broker.DEAD, body, headers)
        with SessionLocal() as db:
            order_status.mark_failed(db, order_id, outcome.reason)
        # Larm (FK6): en ERROR-rad i loggen, och ett meddelande till förvaltarens chatt.
        log.error("LARM: order till felkön", extra={**ids, "reason": outcome.reason, "alert": True})
        alerts.send_alert("Order hamnade i felkön", {
            "Order": headers.get("shopify_order_no"), "Shopify-ID": order_id,
            "Orsak": outcome.reason, "Korrelations-ID": headers.get("correlation_id"),
        })

    # Bekräfta först när ordern är klar eller ligger säkert i en väntkö eller felkön.
    # Kraschar workern innan dess levereras meddelandet igen, så inget försvinner.
    channel.basic_ack(delivery_tag=method.delivery_tag)


def main() -> None:
    create_tables()
    while True:
        try:
            connection = broker.connect()
            channel = connection.channel()
            # Kvitto från RabbitMQ på varje publicering (till väntkö eller felkö), så att
            # vi aldrig bekräftar en order som inte hann sparas på sin nya plats.
            channel.confirm_delivery()
            broker.declare_queues(channel)
            channel.basic_qos(prefetch_count=1)  # en order i taget
            channel.basic_consume(queue=broker.INCOMING, on_message_callback=on_message)
            log.info("Worker startad, väntar på ordrar i %s", broker.INCOMING)
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError:
            log.warning("Kan inte ansluta till kön, försöker igen om 5 sekunder")
            time.sleep(5)


if __name__ == "__main__":
    main()
