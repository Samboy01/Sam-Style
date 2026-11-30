# Runbook (driftmanual)

För förvaltaren: dagliga rutiner, vanliga uppgifter och vad man gör när något går fel. Kommandona körs i projektmappen. Där kommandot skiljer sig visas både PowerShell (Windows) och bash (Mac/Linux).

## 1. Översikt

```
Shopify ──webhook──▶ integration ──▶ kö (RabbitMQ) ──▶ worker ──▶ affärssystem
   ▲                                                                  │
   └───────────── stock-sync (var 10:e minut) ◀── ändrade saldon ─────┘
```

| Tjänst (container) | Gör | Om den stannar |
|---|---|---|
| `integration` | Tar emot ordrar från Shopify, översiktssidan | Shopify får fel och skickar igen senare. Ingen order försvinner. |
| `worker` | För över ordrar från kön till affärssystemet | Ordrarna väntar på kön. |
| `stock-sync` | Uppdaterar lagersaldon i Shopify | Saldona i Shopify blir inaktuella. Nästa körning tar igen allt. |
| `cleanup` | Rensar data äldre än 30 dagar | Inget akut. |
| `rabbitmq` | Kön | Webhooken svarar `503`, Shopify skickar igen senare. |
| `db` | Statustabellen | Webhooken svarar `503`, workern väntar. |
| `mini-erp`, `erp-db` | Affärssystemet (i projektet) | Ordrar försöks igen efter 1, 5 och 15 minuter, sedan felkön. |

Alla containrar startar om av sig själva om de kraschar och när Docker startar.

## 2. Daglig kontroll (2 minuter)

1. Öppna **http://localhost:8000/oversikt**.
2. **I felkön just nu** ska vara 0. Annars: se [4.1](#41-larm-order-i-felkön).
3. **Väntar på omförsök** ska vara 0 eller sjunka. Står den still eller växer: se [4.2](#42-affärssystemet-svarar-inte).
4. **Senaste lagersynk** ska vara högst 10–15 minuter gammal. Annars: se [4.5](#45-lagersynken-går-inte-igenom).

## 3. Vanliga uppgifter

### Starta, stoppa, starta om

```
docker compose up -d                 # starta allt (eller efter ändring i .env)
docker compose ps                    # vilka containrar kör, och är de friska?
docker compose restart worker        # starta om en tjänst
docker compose stop stock-sync       # pausa en tjänst
docker compose down                  # stoppa allt (data behålls)
```

### Läsa loggar

```
docker compose logs -f worker                 # följ workerns logg live (Ctrl+C avslutar)
docker compose logs --since 1h integration    # senaste timmen
```

I Docker Desktop: klicka på containern och sedan på fliken **Logs**.

### Följa en order genom hela flödet

Hitta orderns **korrelations-ID** på översiktssidan och sök på det i alla loggar:

```powershell
docker compose logs integration worker | Select-String "KORRELATIONS-ID"
```

```bash
docker compose logs integration worker | grep "KORRELATIONS-ID"
```

Du ser då när ordern togs emot, varje försök och när den blev klar eller hamnade i felkön.

### Köra om ordrar från felkön

- **På översiktssidan:** knappen **Kör om** vid en order, eller **Kör om alla i felkön**.
- **Med API:t:** `POST http://localhost:8000/admin/dead-letters/rerun?shopify_order_id=...` med headern `X-Admin-Key`. Utan `shopify_order_id` körs alla om.

Kör bara om när orsaken är åtgärdad. Annars hamnar ordern i felkön igen. Det är ofarligt att köra om en order som redan finns i affärssystemet, eftersom den inte skapas igen.

### Köra lagersynken eller gallringen direkt

```
docker compose exec stock-sync python -m app.stock_sync --once
docker compose exec cleanup python -m app.cleanup --once
```

### Kolla status för en order via API

`GET http://localhost:8000/admin/orders/{shopify_order_id}` med headern `X-Admin-Key`, eller testsidan http://localhost:8000/docs.

## 4. Felsökning

Varje fall: **symptom → orsak → åtgärd**.

### 4.1 Larm: order i felkön

**Symptom:** larm i chatten eller en `ERROR`-rad med `"alert": true`. Ordern syns i felkön på översiktssidan.

Läs **Orsak** på översiktssidan:

| Orsak börjar med | Betyder | Åtgärd |
|---|---|---|
| `ERP svarade 422: Okänt artikelnummer` | Artikeln finns i Shopify men inte i affärssystemet (FK5) | Lägg upp artikeln i affärssystemet, eller rätta SKU:n i Shopify. Kör sedan om. |
| `ERP svarade 422` (annat) eller `ERP svarade 400` | Affärssystemet godtar inte ordern | Läs felmeddelandet. Rätta data i affärssystemet eller kontakta dess leverantör. Kör om. |
| `Valuta stöds inte`, `Rad 1 saknar artikelnummer`, `Ordern saknar rader` m.fl. | Ordern bryter mot mappningsreglerna (se [mappningen](mappning.md)) | Kontakta webshopsansvarig. Ordern kan behöva läggas in manuellt. |
| `… (gav upp efter 3 omförsök)` | Affärssystemet var nere i mer än cirka 20 minuter | Se 4.2. När affärssystemet är uppe: **Kör om alla i felkön**. |
| `Ogiltig JSON` | Trasigt meddelande | Ska inte hända. Spara korrelations-ID:t och kontakta utvecklaren. |

### 4.2 Affärssystemet svarar inte

**Symptom:** **Väntar på omförsök** växer. Loggen visar `Tillfälligt fel, nytt försök` med `ERP svarade 503` eller `ERP svarar inte: ConnectError/ReadTimeout`.

**Åtgärd:**

1. Kontrollera affärssystemet: `docker compose ps mini-erp` och http://localhost:8001/health.
2. I projektet: står felbrytaren på? Kontrollera `ERP_FAILURE_MODE` i `.env`. Den ska vara `none`. Kör sedan `docker compose up -d mini-erp`.
3. Ordrar i väntkön kommer fram av sig själva när affärssystemet är uppe igen.
4. Ordrar som hunnit hamna i felkön (`gav upp efter 3 omförsök`) körs om från översikten.

### 4.3 Ordrar från Shopify kommer inte fram

**Symptom:** kunder handlar, men inga nya ordrar syns på översiktssidan.

**Åtgärd:**

1. Lever integrationen? `docker compose ps integration` och http://localhost:8000/health.
2. **Tunneln** (i projektet): adressen från cloudflared ändras vid varje omstart. Starta tunneln:
   ```
   cloudflared tunnel --url http://localhost:8000
   ```
   Uppdatera sedan webhookens adress i Shopify (Inställningar → Aviseringar → Webhooks) till `https://<ny-adress>/webhooks/shopify/orders`.
3. Testa med **Skicka test** på webhooken i Shopify. Loggen ska visa `Order mottagen`.
4. Loggen visar `Webhook avvisad: ogiltig signatur`: `SHOPIFY_WEBHOOK_SECRET` i `.env` stämmer inte med webhookens hemlighet i Shopify. Kopiera den igen och kör `docker compose up -d integration`.
5. Kontrollera att webhooken finns kvar i Shopify. Shopify kan ta bort en webhook som har misslyckats länge.

Ordrar som Shopify inte lyckades leverera medan integrationen var otillgänglig skickas igen av Shopify under en tid. Stäm av mot ordrarna i Shopify efter ett längre avbrott.

### 4.4 Kön är nere

**Symptom:** loggen visar `Kunde inte ta emot ordern`, webhooken svarar `503`, workern loggar `Kan inte ansluta till kön`.

**Åtgärd:** `docker compose ps rabbitmq`. Starta med `docker compose up -d rabbitmq`. Workern och webhooken kopplar upp sig igen av sig själva, och Shopify skickar om ordrarna.

### 4.5 Lagersynken går inte igenom

**Symptom:** **Senaste lagersynk** på översikten är gammal, eller loggen visar `Kunde inte uppdatera saldo`.

| I loggen | Orsak | Åtgärd |
|---|---|---|
| `Lagersynken är avstängd` | Shopify-uppgifter saknas i `.env` | Fyll i `SHOPIFY_SHOP`, `SHOPIFY_CLIENT_ID` och `SHOPIFY_CLIENT_SECRET`. Kör `docker compose up -d stock-sync`. |
| `Kunde inte hämta åtkomstnyckel: HTTP 400` | Fel Client ID eller secret | Kopiera dem igen från Shopifys Dev Dashboard, med kopieringsknappen. |
| `401`/`403`, `GraphQL-fel: … access denied` eller `Shopify avvisade saldoändringen` | Appen saknar behörighet, är avinstallerad, eller saldot ändrades i Shopify under körningen | Kontrollera appens behörigheter: `read_products`, `read_inventory`, `write_inventory`, `read_locations`. |
| `SKU saknas i webshoppen` (varning) | Artikeln finns i affärssystemet men inte i Shopify (FK8) | Inget fel i integrationen. Lägg upp produkten i Shopify om den ska säljas. |
| `Lagersynken misslyckades` | Affärssystemet eller Shopify svarar inte | Löser sig oftast vid nästa körning. Kvarstår felet: se 4.2. |

En misslyckad körning tappar inga ändringar. Nästa körning hämtar samma ändringar igen.

### 4.6 Fel saldo i Shopify

**Symptom:** lagret säger 10, Shopify visar 7.

**Åtgärd:**

1. Kolla saldot i affärssystemet. Affärssystemet bestämmer alltid (se [användarguiden](anvandarguide.md)).
2. Har någon ändrat saldot direkt i Shopify? Det skrivs över nästa gång artikeln ändras i affärssystemet.
3. Rätta saldot i affärssystemet. Det syns i Shopify inom 10 minuter, eller direkt om du kör lagersynken (avsnitt 3).

### 4.7 En container startar om hela tiden

**Symptom:** `docker compose ps` visar `Restarting`.

**Åtgärd:** läs loggen (`docker compose logs --tail 50 <tjänst>`). Vanligast är att databasen inte är igång eller att något värde i `.env` saknas. Efter rättning: `docker compose up -d --force-recreate <tjänst>`.

### 4.8 En hemlighet har läckt

1. Byt hemligheten hos källan:
   - **Shopify-webhooken:** skapa om webhooken.
   - **Appens secret:** rotera den i Dev Dashboard.
   - **Övriga:** välj ett nytt värde.
2. Uppdatera `.env` och kör `docker compose up -d`.
3. Har hemligheten hamnat i git: att ta bort filen räcker inte, eftersom den finns kvar i historiken. Hemligheten måste alltid bytas.

## 5. Eskalering

| Problem | Kontakta |
|---|---|
| Affärssystemet nere eller svarar fel | Affärssystemets leverantör eller IT-drift |
| Shopify nere eller webhooken borttagen | Webshopsansvarig, och Shopifys status på status.shopify.com |
| Fel i integrationens kod | Integrationsutvecklaren. Bifoga korrelations-ID och tidpunkt. |
| Misstänkt säkerhetsincident eller personuppgifter som läckt | IT-säkerhet och dataskyddsombud. En personuppgiftsincident ska anmälas till IMY inom 72 timmar. |
