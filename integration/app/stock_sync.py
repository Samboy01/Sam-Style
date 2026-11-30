"""Lagersynk: affärssystemet → webshoppen (flöde 2 i integrationsspecifikationen).

Startas som en egen process:
    python -m app.stock_sync          kör var SYNC_INTERVAL_SECONDS sekund
    python -m app.stock_sync --once   kör en gång (bra för test och demo)
"""

import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import config, erp
from .db import SessionLocal, create_tables
from .logs import setup_logging
from .models import SyncState
from .shopify_api import ShopifyClient

log = setup_logging("stock-sync")

SYNC_NAME = "stock"
BEGINNING = datetime(2000, 1, 1, tzinfo=timezone.utc)  # första körningen hämtar allt


@dataclass
class SyncResult:
    changed: int = 0                                     # ändrade artiklar enligt ERP:t
    updated: list[str] = field(default_factory=list)     # saldot ändrades i Shopify
    unchanged: list[str] = field(default_factory=list)   # Shopify hade redan rätt saldo
    missing: list[str] = field(default_factory=list)     # SKU:n finns inte i Shopify (FK8)
    failed: dict[str, str] = field(default_factory=dict) # SKU → felorsak

    @property
    def complete(self) -> bool:
        return not self.failed


def sync_articles(articles: list[dict], shopify, run_id: str) -> SyncResult:
    """Uppdaterar Shopify för varje ändrad artikel. Ett fel på en artikel stoppar inte de andra."""
    result = SyncResult(changed=len(articles))
    for article in articles:
        sku, quantity = article["article_no"], article["stock_qty"]
        try:
            found = shopify.find_inventory(sku)
            if found is None:
                # FK8: logga som varning och fortsätt med nästa artikel.
                log.warning("SKU saknas i webshoppen", extra={"sku": sku, "correlation_id": run_id})
                result.missing.append(sku)
                continue
            inventory_item_id, current = found
            if current == quantity:
                result.unchanged.append(sku)
                continue
            shopify.set_available(inventory_item_id, quantity, current,
                                  f"gid://sam-style-integration/StockSync/{run_id}")
            log.info("Saldo uppdaterat", extra={"sku": sku, "from_qty": current, "to_qty": quantity,
                                                "correlation_id": run_id})
            result.updated.append(sku)
        except Exception as e:
            log.error("Kunde inte uppdatera saldo", extra={"sku": sku, "reason": str(e), "correlation_id": run_id})
            result.failed[sku] = str(e)
    return result


def run_once(get_changed=erp.get_changed_articles, shopify=None) -> SyncResult:
    """En körning av deltasynken (integrationsspecifikationen, avsnitt 4.2)."""
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)

    # 1. När gick synken senast igenom helt?
    with SessionLocal() as db:
        state = db.get(SyncState, SYNC_NAME)
        last_success = state.last_success_at if state else BEGINNING
    if last_success.tzinfo is None:  # SQLite sparar utan tidszon
        last_success = last_success.replace(tzinfo=timezone.utc)

    # 2. Hämta ändrade artiklar. Vi går lite längre bakåt än förra körningen, så att en
    #    ändring som sparades precis när förra körningen pågick inte missas. Att samma artikel
    #    kommer med två gånger gör inget – har Shopify redan rätt saldo hoppar vi över den.
    since = last_success - timedelta(seconds=config.SYNC_OVERLAP_SECONDS)
    articles = get_changed(since)

    # 3–4. Uppdatera Shopify.
    result = sync_articles(articles, shopify or ShopifyClient(), run_id)

    # 5. Spara starttiden som "senast lyckad" – bara om hela körningen gick igenom.
    #    Annars görs samma hämtning om nästa gång.
    if result.complete:
        with SessionLocal() as db:
            state = db.get(SyncState, SYNC_NAME) or SyncState(name=SYNC_NAME)
            state.last_success_at = started_at
            db.merge(state)
            db.commit()

    log.info("Lagersynk klar", extra={
        "changed": result.changed, "updated": len(result.updated), "unchanged": len(result.unchanged),
        "missing": len(result.missing), "failed": len(result.failed),
        "watermark_saved": result.complete, "correlation_id": run_id,
    })
    return result


def main() -> None:
    create_tables()
    if not config.SHOPIFY_CONFIGURED:
        # T.ex. första starten med .env.example, eller i GitHub Actions. Resten av integrationen
        # fungerar ändå. Containern står kvar (i stället för att krascha och startas om hela tiden).
        log.warning("Lagersynken är avstängd: fyll i SHOPIFY_SHOP, SHOPIFY_CLIENT_ID och "
                    "SHOPIFY_CLIENT_SECRET i .env och starta om med docker compose up -d")
        while True:
            time.sleep(3600)
    shopify = ShopifyClient()  # återanvänds så att åtkomstnyckeln sparas mellan körningar
    if "--once" in sys.argv:
        run_once(shopify=shopify)
        return
    log.info("Lagersynk startad, körs var %d:e sekund", config.SYNC_INTERVAL_SECONDS)
    while True:
        try:
            run_once(shopify=shopify)
        except Exception:
            # T.ex. ERP:t eller Shopify nere. Inget sparas, så nästa körning hämtar samma ändringar.
            log.exception("Lagersynken misslyckades, försöker igen vid nästa körning")
        time.sleep(config.SYNC_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
