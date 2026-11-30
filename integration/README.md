# Integrationstjänst

Tar emot ordrar från webshoppen via webhook, lägger dem på en kö och skickar dem vidare till affärssystemet.

Består av fyra processer som byggs från samma kod:

| Process | Start | Uppgift |
|---|---|---|
| **integration** | `uvicorn app.main:app` | Tar emot webhooks på `POST /webhooks/shopify/orders`, verifierar signaturen och lägger ordern på kön `orders.incoming`. |
| **worker** | `python -m app.worker` | Hämtar ordrar från kön, mappar dem enligt [mappningstabellen](../docs/mappning.md) och anropar `POST /orders` i mini-ERP:t. Vid tillfälliga fel (ERP:t nere, timeout, 5xx) läggs ordern i en väntkö och försöks igen efter 1, 5 och 15 minuter. Permanenta fel (t.ex. okänt artikelnummer) och ordrar där alla omförsök är slut läggs i felkön `orders.dead` med orsak. |
| **stock-sync** | `python -m app.stock_sync` | Var 10:e minut: hämtar ändrade saldon från mini-ERP:t (`GET /articles/changed`) och sätter dem i Shopify via Admin API. Kör en gång med `docker compose exec stock-sync python -m app.stock_sync --once`. |
| **cleanup** | `python -m app.cleanup` | En gång per dygn: tar bort statusrader och felkö-meddelanden äldre än 30 dagar (GDPR). Kör en gång med `docker compose exec cleanup python -m app.cleanup --once`. |

Lagersynken loggar in i Shopify med en app från Dev Dashboard (`SHOPIFY_CLIENT_ID` och `SHOPIFY_CLIENT_SECRET` i `.env`). Appen behöver behörigheterna `read_products`, `read_inventory`, `write_inventory` och `read_locations`. Integrationen byter Client ID och secret mot en åtkomstnyckel som gäller i 24 timmar och hämtar en ny automatiskt.

## Starta

Från projektroten:

```
docker compose up -d --build
```

- Webhook: http://localhost:8000/webhooks/shopify/orders (nås från Shopify via tunnel)
- **Översiktssida för förvaltaren: http://localhost:8000/oversikt.** Webbläsaren frågar efter användarnamn och lösenord. Användarnamnet spelar ingen roll, lösenordet är `INTEGRATION_ADMIN_KEY` i `.env`. Sidan visar klara och misslyckade ordrar senaste dygnet, felkön med orsak och knappar för omkörning, de senaste ordrarna, köernas storlek och när lagersynken senast gick igenom. Den laddas om var 30:e sekund.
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

## Loggning

Alla tre processerna loggar en JSON-rad per händelse till stdout, där Docker samlar dem (`docker compose logs worker`, eller fliken Logs i Docker Desktop):

```json
{"time": "2026-11-30T13:52:20.146Z", "level": "INFO", "service": "worker", "logger": "worker",
 "message": "Order klar", "correlation_id": "8c5f9eac-…", "shopify_order_id": "5005414",
 "shopify_order_no": "#R5414", "retry_count": 0, "erp_order_id": 28, "note": ""}
```

- **Korrelations-ID** (IFK8): webhooken skapar ett `correlation_id` per order. Det följer med ordern genom kön och står på varje loggrad i integration och worker, så att man kan söka fram hela ordern med ett enda ID. Lagersynken använder ett eget `correlation_id` per körning.
- **Inga personuppgifter** (IFK3): ordern på kön innehåller inga personuppgifter alls (se [säkerhet och GDPR](../docs/sakerhet-och-gdpr.md)), och bara ID:n loggas, aldrig orderinnehållet. Som skyddsnät maskar loggningen automatiskt e-postadresser (`a***@example.com`) och fält som `email`, `name`, `phone`, `address` och `customer`, även i felmeddelanden.
- **Larm** (FK6): när en order hamnar i felkön skrivs en rad på nivå `ERROR` med `"alert": true`. Om `ALERT_WEBHOOK_URL` är satt i `.env` skickas larmet också till en chatt (en "incoming webhook" i Slack, Teams eller Discord) med ordernummer, orsak, korrelations-ID och länk till översikten. Ett larm som inte kommer fram stoppar aldrig orderflödet.

Koden finns i `app/logs.py`.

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
| `app/logs.py` | JSON-loggning och maskning av personuppgifter |
| `app/overview.py` | Översiktssidan `/oversikt` med omkörning |
| `app/alerts.py` | Larm till chatt när en order hamnar i felkön |
| `app/privacy.py` | Dataminimering: tar bort personuppgifter innan ordern läggs på kön |
| `app/cleanup.py` | Gallring efter 30 dagar |

## Tester

```
pip install -r requirements-dev.txt
pytest
```
