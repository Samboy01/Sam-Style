"""Gallring (IFK7): rensar integrationens egna data som är äldre än 30 dagar.

Startas som en egen process:
    python -m app.cleanup          rensar en gång per dygn
    python -m app.cleanup --once   rensar en gång (bra för test och demo)

Rensar:
- rader i statustabellen order_status som inte ändrats på RETENTION_DAYS dagar
- meddelanden i felkön som legat där längre än RETENTION_DAYS dagar

Affärssystemets ordrar rensas inte här. De är bokföringsunderlag och ägs av affärssystemet.
"""

import sys
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from . import broker, config
from .db import SessionLocal, create_tables
from .logs import setup_logging
from .models import OrderStatus

log = setup_logging("cleanup")


def cutoff(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) - timedelta(days=config.RETENTION_DAYS)


def purge_order_status(before: datetime) -> int:
    """Tar bort statusrader som inte ändrats sedan before. Returnerar antal borttagna."""
    with SessionLocal() as db:
        result = db.execute(delete(OrderStatus).where(OrderStatus.updated_at < before))
        db.commit()
        return result.rowcount


def _is_old(headers: dict, before: datetime) -> bool:
    try:
        return datetime.fromisoformat(headers["failed_at"]) < before
    except (KeyError, TypeError, ValueError):
        return False  # okänd ålder: behåll hellre än att slänga


def purge_dead_letters(before: datetime) -> int:
    """Tar bort meddelanden från felkön som hamnade där före before.

    Samma teknik som omkörningen: alla meddelanden hämtas utan att bekräftas. De gamla
    bekräftas, och försvinner då. Övriga läggs tillbaka i felkön när anslutningen stängs.
    """
    removed = 0
    connection = broker.connect()
    try:
        channel = connection.channel()
        broker.declare_queues(channel)
        while True:
            method, properties, _body = channel.basic_get(queue=broker.DEAD, auto_ack=False)
            if method is None:
                break
            if _is_old(dict(properties.headers or {}), before):
                channel.basic_ack(delivery_tag=method.delivery_tag)
                removed += 1
    finally:
        connection.close()
    return removed


def run_once() -> None:
    before = cutoff()
    statuses = purge_order_status(before)
    dead = purge_dead_letters(before)
    log.info("Gallring klar", extra={"retention_days": config.RETENTION_DAYS, "cutoff": before.isoformat(),
                                     "order_status_removed": statuses, "dead_letters_removed": dead})


def main() -> None:
    create_tables()
    if "--once" in sys.argv:
        run_once()
        return
    log.info("Gallring startad", extra={"interval_seconds": config.CLEANUP_INTERVAL_SECONDS})
    while True:
        try:
            run_once()
        except Exception:
            log.exception("Gallringen misslyckades, försöker igen vid nästa körning")
        time.sleep(config.CLEANUP_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
