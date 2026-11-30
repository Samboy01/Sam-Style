"""Kön (RabbitMQ): köer och hur meddelanden läggs på dem."""

import pika

from . import config

INCOMING = "orders.incoming"  # nya ordrar som väntar på att föras över
DEAD = "orders.dead"          # felkö: ordrar som inte gick att föra över

# Väntköer för omförsök: orders.retry.1, orders.retry.2, orders.retry.3 …
# Ett meddelande ligger kvar i väntkön tills väntetiden (expiration) har gått ut.
# Då skickar RabbitMQ automatiskt tillbaka det till orders.incoming (dead-letter),
# och workern gör ett nytt försök. En kö per försök gör att alla meddelanden i samma
# kö har samma väntetid, så att inget fastnar bakom ett meddelande med längre väntan.
RETRY_PREFIX = "orders.retry."


def retry_queue(attempt: int) -> str:
    return f"{RETRY_PREFIX}{attempt}"


def connect() -> pika.BlockingConnection:
    return pika.BlockingConnection(pika.URLParameters(config.RABBITMQ_URL))


def declare_queues(channel) -> None:
    """Skapar köerna om de inte finns. durable = köerna överlever en omstart av RabbitMQ."""
    channel.queue_declare(queue=INCOMING, durable=True)
    channel.queue_declare(queue=DEAD, durable=True)
    for attempt in range(1, len(config.RETRY_DELAYS_SECONDS) + 1):
        channel.queue_declare(queue=retry_queue(attempt), durable=True, arguments={
            "x-dead-letter-exchange": "",             # när väntetiden gått ut …
            "x-dead-letter-routing-key": INCOMING,    # … tillbaka till orders.incoming
        })


def publish(channel, queue: str, body: bytes, headers: dict, expiration_ms: int | None = None) -> None:
    """Lägger ett meddelande på en kö.

    delivery_mode=2 betyder att meddelandet sparas på disk, så att det finns kvar
    även om RabbitMQ startas om (IFK1).
    """
    channel.basic_publish(
        exchange="",
        routing_key=queue,
        body=body,
        properties=pika.BasicProperties(
            content_type="application/json",
            delivery_mode=2,
            headers=headers,
            expiration=str(expiration_ms) if expiration_ms is not None else None,
        ),
        mandatory=True,
    )


def publish_order(body: bytes, headers: dict) -> None:
    """Används av webhooken: lägger en order på orders.incoming och väntar på kvitto.

    confirm_delivery gör att RabbitMQ bekräftar att meddelandet är sparat. Först då
    svarar webhooken 200 till Shopify. Om något går fel kastas ett undantag, webhooken
    svarar 503 och Shopify skickar ordern igen senare. Så försvinner ingen order.
    """
    connection = connect()
    try:
        channel = connection.channel()
        channel.confirm_delivery()
        declare_queues(channel)
        publish(channel, INCOMING, body, headers)
    finally:
        connection.close()


def rerun_dead(shopify_order_id: str | None = None) -> list[str]:
    """Flyttar ordrar från felkön tillbaka till orders.incoming (FK4).

    Utan shopify_order_id flyttas alla. Returnerar order-ID:n som flyttades.

    Alla meddelanden i felkön hämtas utan att bekräftas. De som ska köras om läggs på
    orders.incoming och bekräftas sedan, så att de försvinner ur felkön. Övriga bekräftas
    aldrig och läggs därför tillbaka i felkön när anslutningen stängs.
    """
    moved = []
    connection = connect()
    try:
        channel = connection.channel()
        channel.confirm_delivery()
        declare_queues(channel)
        while True:
            method, properties, body = channel.basic_get(queue=DEAD, auto_ack=False)
            if method is None:  # felkön är genomgången
                break
            headers = dict(properties.headers or {})
            order_id = headers.get("shopify_order_id")
            if shopify_order_id is not None and order_id != shopify_order_id:
                continue
            for key in ("error_reason", "failed_at"):
                headers.pop(key, None)
            headers["retry_count"] = 0  # nya omförsök från början
            publish(channel, INCOMING, body, headers)
            channel.basic_ack(delivery_tag=method.delivery_tag)
            moved.append(order_id)
    finally:
        connection.close()
    return moved


def queue_counts() -> dict[str, int]:
    """Antal meddelanden som ligger i varje kö just nu (till översiktssidan)."""
    connection = connect()
    try:
        channel = connection.channel()
        declare_queues(channel)
        names = [INCOMING] + [retry_queue(i) for i in range(1, len(config.RETRY_DELAYS_SECONDS) + 1)] + [DEAD]
        return {name: channel.queue_declare(queue=name, passive=True).method.message_count for name in names}
    finally:
        connection.close()
