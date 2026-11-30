# Orderintegration webshop–affärssystem

[![Tester](https://github.com/Samboy01/Sam-Style/actions/workflows/tester.yml/badge.svg)](https://github.com/Samboy01/Sam-Style/actions/workflows/tester.yml)

**Integration som automatiskt för över betalda ordrar från en webshop (Shopify) till ett affärssystem och synkar lagersaldon tillbaka, så att det fiktiva klädföretaget Sam Bolaget slipper föra över ordrar för hand – utan att någon order försvinner eller skapas två gånger.**

Python · FastAPI · RabbitMQ · PostgreSQL · Docker · Shopify Admin API · GitHub Actions

## Arkitektur

```mermaid
flowchart LR
    Kund([Kund]) -->|betalar| Shop[Shopify<br/>webshop]

    subgraph Integration["Integrationen (Docker Compose)"]
        direction LR
        Webhook["<b>integration</b><br/>webhook + översikt<br/>verifierar HMAC<br/>tar bort personuppgifter"]
        Q[("<b>RabbitMQ</b><br/>orders.incoming")]
        Retry[("väntköer<br/>1 · 5 · 15 min")]
        DLQ[("felkö<br/>orders.dead")]
        Worker["<b>worker</b><br/>mappar och<br/>skickar order"]
        DB[("<b>PostgreSQL</b><br/>status per order")]
        Sync["<b>stock-sync</b><br/>deltasynk<br/>var 10:e minut"]
        Clean["<b>cleanup</b><br/>gallring<br/>efter 30 dagar"]
    end

    ERP["<b>Affärssystem</b><br/>(mini-ERP, REST)"]
    Admin([Förvaltare])

    Shop -- "webhook orders/paid" --> Webhook
    Webhook --> Q
    Webhook --> DB
    Q --> Worker
    Worker -- "POST /orders" --> ERP
    Worker -- "tillfälligt fel" --> Retry
    Retry -- "väntetiden ute" --> Q
    Worker -- "permanent fel /<br/>omförsök slut" --> DLQ
    Worker --> DB
    DLQ -. "larm" .-> Admin
    Admin -. "översikt + kör om" .-> Webhook
    ERP -- "GET /articles/changed" --> Sync
    Sync -- "inventorySetQuantities" --> Shop
    Clean --> DB
    Clean --> DLQ
```

**Ordrar** går från Shopify till affärssystemet: händelsestyrt, via en kö. **Lagersaldon** går från affärssystemet till Shopify: schemalagt, bara det som ändrats. Affärssystemet äger saldot. Mer i [integrationsspecifikationen](docs/integrationsspecifikation.md) och [sekvensdiagrammen](docs/sekvensdiagram.md).

### Dataflöden i detalj

Hur datan går mellan Shopify, Cloudflare-tunneln, datorn och de 8 containrarna i Docker. Blått är ordrar (1–7), grönt är lagersaldo (A–B).

![Dataflöden: Shopify, Cloudflare-tunnel, Docker-containrar och mini-ERP](docs/bilder/dataflode.png)

## Demo

> 🎬 **Demovideo (1–2 min):** *kommer snart.* En order läggs och syns i affärssystemet. Affärssystemet stängs av, ordern väntar i kön och kommer fram när affärssystemet är uppe igen. Manus finns i [demo-manus.md](docs/demo-manus.md).

Översiktssidan för förvaltaren, efter ett test där affärssystemet var avstängt. Order `#R1616` gav upp efter tre omförsök, kördes om från felkön och kom fram på femte försöket:

![Översiktssidan med felkö, senaste ordrar och status](docs/bilder/oversikt.png)

## Vad integrationen hanterar

| Problem | Lösning | Krav |
|---|---|---|
| Affärssystemet är nere eller långsamt | Beständig kö. Tillfälliga fel (5xx, timeout) försöks igen efter 1, 5 och 15 minuter i väntköer, sedan felkön. Inget försvinner, även om en tjänst kraschar. | IFK1 |
| Permanenta fel, t.ex. okänt artikelnummer | Direkt till felkön med tydlig orsak, utan omförsök. Larm till förvaltaren, och omkörning med en knapp när felet är åtgärdat. | FK3–FK6 |
| Samma order kommer flera gånger | Idempotens i två lager: statustabellen stoppar omskickade webhooks, och affärssystemet svarar `409` på ett känt order-ID. Testat med 10 samtidiga anrop. | IFK2 |
| Falska ordrar | HMAC-SHA256-signaturen från Shopify verifieras på den råa bodyn innan något annat görs. | IFK4 |
| Personuppgifter (GDPR) | Vitlista tar bort namn, e-post och adress redan i webhooken. Loggar maskas. Gallring efter 30 dagar. | IFK3, IFK6, IFK7 |
| Lagersaldo | Deltasynk med sparad tidpunkt och överlapp. Idempotenta uppdateringar i Shopify. Saknade artiklar loggas utan att stoppa synken. | FK2, FK8 |
| Felsökning | En JSON-rad per händelse med korrelations-ID genom hela flödet. Översiktssida med status per order. | FK7, IFK8 |
| Kvalitet | 79 enhetstester och ett helhetstest mot de riktiga containrarna, i GitHub Actions vid varje push. Varje krav spåras till tester i [testplanen](docs/testplan.md). | |

## Kom igång

Allt körs i Docker. Du behöver bara [Docker Desktop](https://www.docker.com/products/docker-desktop/) och git.

**1. Hämta koden**

```
git clone https://github.com/Samboy01/Sam-Style.git
cd Sam-Style
```

**2. Skapa `.env` med inställningar och hemligheter**

```
cp .env.example .env
```

(I PowerShell: `Copy-Item .env.example .env`.) Byt ut `byt-mig` mot egna lösenord. För att bara prova räcker exemplets värden som de är.

**3. Starta allt med ett kommando**

```
docker compose up -d --build
```

Första gången tar det några minuter att bygga. Sedan startar alla 8 containrar på under en halv minut, och de startar av sig själva när Docker Desktop startar.

**4. Öppna**

| Vad | Adress | Inloggning |
|---|---|---|
| Översikt för förvaltaren | http://localhost:8000/oversikt | Valfritt användarnamn, lösenord = `INTEGRATION_ADMIN_KEY` |
| Integrationens API (testsida) | http://localhost:8000/docs | `X-Admin-Key` = `INTEGRATION_ADMIN_KEY` |
| Mini-ERP:ts API (testsida) | http://localhost:8001/docs | `X-API-Key` = `ERP_API_KEY` |
| Kön (RabbitMQ) | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` |

**5. Prova hela flödet**

```
python scripts/demo.py order
```

Skickar en signerad testorder, som om en kund just har betalat. Den syns direkt på översiktssidan och i mini-ERP:t. Prova också `python scripts/demo.py erp-ner`, skicka en order, och sedan `erp-upp`. Hela testsviten mot de riktiga containrarna körs med `python tests/e2e/e2e_flow.py`.

### Koppla till en riktig Shopify-butik (valfritt)

Utan Shopify fungerar allt utom lagersynken, som då står avstängd och säger det i sin logg. Så här kopplar du en butik:

1. **Ordrar:** skapa en webhook i Shopify admin (Inställningar → Aviseringar → Webhooks, händelse *Order payment*, JSON) som pekar på `/webhooks/shopify/orders` via en tunnel, t.ex. `cloudflared tunnel --url http://localhost:8000`. Klistra in signeringshemligheten som `SHOPIFY_WEBHOOK_SECRET`.
2. **Lagersaldon:** skapa en app i Shopifys Dev Dashboard med behörigheterna `read_products`, `read_inventory`, `write_inventory` och `read_locations`. Fyll i `SHOPIFY_SHOP`, `SHOPIFY_CLIENT_ID` och `SHOPIFY_CLIENT_SECRET`.
3. Kör `docker compose up -d` igen.

Mer i [integrationens README](integration/README.md).

### Stoppa

```
docker compose down       # stoppar, men behåller data
docker compose down -v    # stoppar och raderar all data (börja om från noll)
```

### Köra testerna

```
pip install -r requirements-dev.txt
pytest
```

Testerna körs också automatiskt i GitHub Actions vid varje push. Se [testplanen](docs/testplan.md).

## Dokumentation

| Dokument | Innehåll |
|---|---|
| [Kravspecifikation](docs/kravspecifikation.md) | Verksamhetsproblem, krav FK1–FK8 och IFK1–IFK9 |
| [Integrationsspecifikation](docs/integrationsspecifikation.md) | Flöden, felhantering, köer och status |
| [Mappningstabell](docs/mappning.md) | Shopify-order → affärssystemets order, fält för fält |
| [Sekvensdiagram](docs/sekvensdiagram.md) | Lyckat fall, dubblett, fel och lagersynk |
| [Säkerhet och GDPR](docs/sakerhet-och-gdpr.md) | CIA-triaden, personuppgifter i flödet, gallring |
| [Testplan](docs/testplan.md) | Testnivåer, kravmatris och manuella tester |
| [Driftsättningsplan](docs/driftsattningsplan.md) | Steg, kontroller efteråt och hur man backar |
| [Runbook](docs/runbook.md) | För förvaltaren: daglig kontroll och felsökning |
| [Användarguide](docs/anvandarguide.md) | För lager och ekonomi, utan teknik |
| [Arkitekturbeslut (ADR)](docs/adr/README.md) | Varför kö, väntköer, deltasynk, dataminimering och FastAPI |

## Mappstruktur

| Mapp | Innehåll |
|------|----------|
| `integration/` | Integrationstjänsten: webhook, översikt, worker, lagersynk, gallring ([README](integration/README.md)) |
| `mini-erp/` | Ett enkelt affärssystem (REST-API och databas) att integrera mot ([README](mini-erp/README.md)) |
| `tests/` | Enhetstester och helhetstest |
| `scripts/` | Demoskript |
| `docs/` | All dokumentation |
| `.github/workflows/` | GitHub Actions |

## Vad jag skulle göra härnäst

- **Driftsätta i molnet** enligt [driftsättningsplanen](docs/driftsattningsplan.md) (Azure Container Apps, Key Vault, Log Analytics) i stället för lokalt med tunnel.
- **Avstämning mellan systemen:** ett schemalagt jobb som jämför ordrar i Shopify, statustabellen och affärssystemet, och larmar om något glidit isär. Det är i dag en manuell kontroll.
- **Fler orderhändelser:** makulerade ordrar och returer från Shopify, inte bara betalda ordrar.
- **Mätvärden** (antal ordrar, tid till affärssystemet, köns längd) med larmgränser, t.ex. Prometheus och Grafana.
- **Koppla larmet** till en riktig Teams- eller Slack-kanal.
- **Låsa beroendenas versioner** och slå på automatisk sårbarhetskontroll (Dependabot).
- **Flera lager:** i dag synkas saldot till butikens första lager.
