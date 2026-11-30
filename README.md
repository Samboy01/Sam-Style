# Orderintegration webshop–affärssystem

[![Tester](https://github.com/Samboy01/Sam-Style/actions/workflows/tester.yml/badge.svg)](https://github.com/Samboy01/Sam-Style/actions/workflows/tester.yml)

Integration som automatiskt för över ordrar från en webshop (Shopify) till ett affärssystem och synkar lagersaldon tillbaka, för det fiktiva klädföretaget Sam Bolaget.

> 🚧 Projektet är under uppbyggnad.

## Problemet

Idag förs ordrar över för hand från webshoppen till affärssystemet. Det ger fel och förseningar. Integrationen gör överföringen automatiskt och ser till att ingen order försvinner eller skapas två gånger.

## Mappstruktur

| Mapp | Innehåll |
|------|----------|
| `docs/` | Kravspecifikation, integrationsspecifikation, mappning, testplan, runbook, ADR |
| `integration/` | Integrationstjänsten: webhook, kö-worker, lagersynk |
| `mini-erp/` | Ett enkelt affärssystem (REST-API + databas) att integrera mot |
| `tests/` | Enhets- och integrationstester |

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
python tests/e2e/e2e_flow.py
```

Skickar signerade testordrar genom webhooken och kontrollerar att de hamnar i mini-ERP:t. Ordrarna syns sedan på översiktssidan.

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
