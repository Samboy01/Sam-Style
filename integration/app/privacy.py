"""Dataminimering (IFK6): ta bort personuppgifter ur ordern innan den läggs på kön.

En Shopify-order innehåller kundens namn, e-post, telefon och adresser. Inget av det behövs
för att skapa ordern i affärssystemet (se docs/mappning.md). Därför sparar vi bara de fält
som mappningen använder. Allt annat tas bort redan i webhooken, så att personuppgifterna
aldrig hamnar i kön, i felkön eller på disk hos RabbitMQ.

Vitlista i stället för svartlista: nya fält som Shopify lägger till i framtiden kommer
inte med av misstag.
"""

ORDER_FIELDS = ("id", "name", "created_at", "currency", "total_price", "total_discounts")
LINE_ITEM_FIELDS = ("sku", "title", "quantity", "price")
SHIPPING_LINE_FIELDS = ("price",)


def _pick(source, fields) -> dict:
    return {k: source[k] for k in fields if isinstance(source, dict) and k in source}


def minimize_order(order: dict) -> dict:
    """Returnerar en kopia av ordern med bara de fält som affärssystemet behöver."""
    minimal = _pick(order, ORDER_FIELDS)
    customer = order.get("customer")
    if isinstance(customer, dict) and "id" in customer:
        minimal["customer"] = {"id": customer["id"]}  # bara kund-ID:t, aldrig namn eller e-post
    if "line_items" in order:
        minimal["line_items"] = [_pick(item, LINE_ITEM_FIELDS) for item in order.get("line_items") or []]
    if "shipping_lines" in order:
        minimal["shipping_lines"] = [_pick(line, SHIPPING_LINE_FIELDS) for line in order.get("shipping_lines") or []]
    return minimal
