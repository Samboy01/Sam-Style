"""Tester för lagersynken (FK2, FK8)."""

from datetime import datetime, timedelta, timezone

from app import stock_sync
from app.db import SessionLocal
from app.models import SyncState


class FakeShopify:
    """Låtsas-Shopify: ett lager med saldon per SKU."""

    def __init__(self, stock: dict[str, int], broken: set[str] = frozenset()):
        self.stock = dict(stock)
        self.broken = broken
        self.calls = []

    def find_inventory(self, sku):
        if sku not in self.stock:
            return None
        return f"item-{sku}", self.stock[sku]

    def set_available(self, item_id, quantity, change_from, reference):
        sku = item_id.removeprefix("item-")
        if sku in self.broken:
            raise RuntimeError("Shopify svarar inte")
        assert change_from == self.stock[sku]
        self.calls.append(sku)
        self.stock[sku] = quantity


def article(sku, qty):
    return {"article_no": sku, "stock_qty": qty}


def last_success():
    with SessionLocal() as db:
        state = db.get(SyncState, "stock")
        return state.last_success_at.replace(tzinfo=timezone.utc) if state else None


def test_andrat_saldo_uppdateras_i_shopify():
    shop = FakeShopify({"SB-HOD-001": 12})
    result = stock_sync.run_once(lambda since: [article("SB-HOD-001", 15)], shop)
    assert shop.stock["SB-HOD-001"] == 15
    assert result.updated == ["SB-HOD-001"]


def test_samma_saldo_hoppas_over():
    shop = FakeShopify({"SB-HOD-001": 15})
    result = stock_sync.run_once(lambda since: [article("SB-HOD-001", 15)], shop)
    assert shop.calls == []
    assert result.unchanged == ["SB-HOD-001"]


def test_sku_som_saknas_stoppar_inte_resten():
    """FK8: en artikel som saknas i webshoppen loggas som varning, resten synkas ändå."""
    shop = FakeShopify({"SB-HOD-001": 12})
    result = stock_sync.run_once(lambda since: [article("SB-NY-001", 5), article("SB-HOD-001", 15)], shop)
    assert result.missing == ["SB-NY-001"]
    assert shop.stock["SB-HOD-001"] == 15
    assert result.complete  # saknad SKU räknas inte som fel


def test_forsta_korningen_hamtar_allt():
    asked = []
    stock_sync.run_once(lambda since: asked.append(since) or [], FakeShopify({}))
    assert asked[0] < datetime(2001, 1, 1, tzinfo=timezone.utc)


def test_lyckad_korning_sparar_tidpunkt_och_nasta_hamtar_bara_nytt():
    before = datetime.now(timezone.utc)
    stock_sync.run_once(lambda since: [], FakeShopify({}))
    saved = last_success()
    assert saved >= before - timedelta(seconds=1)

    asked = []
    stock_sync.run_once(lambda since: asked.append(since) or [], FakeShopify({}))
    # Nästa körning frågar efter ändringar sedan förra körningen, minus överlappet.
    assert asked[0] == saved - timedelta(seconds=stock_sync.config.SYNC_OVERLAP_SECONDS)


def test_fel_sparar_inte_tidpunkt_sa_nasta_korning_gor_om():
    shop = FakeShopify({"SB-HOD-001": 12, "SB-ACC-001": 40}, broken={"SB-ACC-001"})
    result = stock_sync.run_once(lambda since: [article("SB-HOD-001", 15), article("SB-ACC-001", 38)], shop)
    assert result.failed.keys() == {"SB-ACC-001"}
    assert shop.stock["SB-HOD-001"] == 15  # de andra uppdaterades ändå
    assert last_success() is None          # men tidpunkten sparades inte
