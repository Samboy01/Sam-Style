# Integrationstjänst

Tar emot ordrar från webshoppen via webhook, lägger dem på en kö och skickar dem vidare till affärssystemet.

Består av två processer som byggs från samma kod:

| Process | Start | Uppgift |
|---|---|---|
| **integration** | `uvicorn app.main:app` | Tar emot webhooks på `POST /webhooks/shopify/orders`, verifierar signaturen och lägger ordern på kön `orders.incoming`. |
| **worker** | `python -m app.worker` | Hämtar ordrar från kön, mappar dem enligt [mappningstabellen](../docs/mappning.md) och anropar `POST /orders` i mini-ERP:t. Vid tillfälliga fel (ERP:t nere, timeout, 5xx) läggs ordern i en väntkö och försöks igen efter 1, 5 och 15 minuter. Permanenta fel (t.ex. okänt artikelnummer) och ordrar där alla omförsök är slut läggs i felkön `orders.dead` med orsak. |
| **stock-sync** | `python -m app.stock_sync` | Var 10:e minut: hämtar ändrade saldon från mini-ERP:t (`GET /articles/changed`) och sätter dem i Shopify via Admin API. Kör en gång med `docker compose exec stock-sync python -m app.stock_sync --once`. |

Lagersynken loggar in i Shopify med en app från Dev Dashboard (`SHOPIFY_CLIENT_ID` och `SHOPIFY_CLIENT_SECRET` i `.env`). Appen behöver behörigheterna `read_products`, `read_inventory`, `write_inventory` och `read_locations`. Integrationen byter Client ID och secret mot en åtkomstnyckel som gäller i 24 timmar och hämtar en ny automatiskt.

## Starta

Från projektroten:

```
docker compose up -d --build
```

- Webhook: http://localhost:8000/webhooks/shopify/orders (nås från Shopify via tunnel)
- Orderstatus: http://localhost:8000/admin/orders och `/admin/orders/{shopify_order_id}`, kräver headern `X-Admin-Key` med värdet av `INTEGRATION_ADMIN_KEY` i `.env`. Testsida på http://localhost:8000/docs.
- Omkörning från felkön: `POST http://localhost:8000/admin/dead-letters/rerun?shopify_order_id=...` (samma `X-Admin-Key`). Utan `shopify_order_id` körs alla ordrar i felkön om.
- RabbitMQ:s webbgränssnitt: http://localhost:15672 (användare och lösenord: `RABBITMQ_USER` och `RABBITMQ_PASSWORD` i `.env`)

## Omförsök och felkö

```
orders.incoming ──▶ worker ──▶ ERP:t
       ▲              │
       │              ├─ tillfälligt fel ──▶ orders.retry.1 (1 min) ─┐
       │              │                      orders.retry.2 (5 min)  ├─ väntetiden ute
       │              │                      orders.retry.3 (15 min) ┘
       └──────────────┼──────────────────────────────────────────────┘
                      └─ permanent fel / omförsök slut ──▶ orders.dead ──(omkörning)──▶ orders.incoming
```

Väntköerna har ingen konsument. När ett meddelandes väntetid (`expiration`) har gått ut skickar RabbitMQ själv tillbaka det till `orders.incoming` (dead-letter). Antal omförsök hittills följer med i headern `retry_count`. Väntetiderna ställs in med `RETRY_DELAYS_SECONDS` (standard `60,300,900`). En order som ligger i en väntkö har status `väntar`, och när den hamnar i felkön skrivs en loggrad `LARM` på nivå ERROR (FK6).

## Filer

| Fil | Innehåll |
|---|---|
| `app/main.py` | Webhook-endpointen |
| `app/shopify.py` | Verifiering av Shopifys HMAC-signatur |
| `app/broker.py` | Köer och publicering till RabbitMQ |
| `app/worker.py` | Workern |
| `app/mapping.py` | Shopify-order → ERP-order |
| `app/erp.py` | Anrop till mini-ERP:t |
| `app/stock_sync.py` | Lagersynken (deltasynk) |
| `app/shopify_api.py` | Anrop till Shopifys Admin API: åtkomstnyckel, uppslag på SKU, sätta saldo |
| `app/models.py`, `app/status.py` | Statustabellen `order_status`: mottagen → skickad → klar / fel |
| `app/db.py` | Databasanslutning |
| `app/config.py` | Inställningar från miljövariabler |

## Tester

```
pip install -r requirements-dev.txt
pytest
```
