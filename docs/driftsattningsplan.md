# Driftsättningsplan

Hur integrationen tas i drift hos Sam Bolaget: förberedelser, steg på driftsättningsdagen, kontroller efteråt och hur man backar om något går fel. Planen gäller första driftsättningen (version 1.0) och senare uppdateringar.

> Planen beskriver en tänkt produktionsmiljö. I projektet körs allt lokalt med Docker Compose.

## 1. Från lokal miljö till produktion

| Del | Lokalt (i projektet) | I produktion (förslag) |
|---|---|---|
| Integration, worker, lagersynk, gallring | Containrar i Docker Compose | Samma containeravbild i **Azure Container Apps**. Byggs av GitHub Actions och sparas i GitHub Container Registry. |
| Integrationens databas | PostgreSQL-container | **Azure Database for PostgreSQL**, med automatisk säkerhetskopiering |
| Kön | RabbitMQ-container | **RabbitMQ som tjänst** (t.ex. CloudAMQP), med beständig lagring |
| Affärssystem | Mini-ERP:t | Företagets **riktiga affärssystem**. Samma API-kontrakt (`POST /orders`, `GET /articles/changed`). |
| Webshop | Utvecklarbutik `sam-bolaget-dev` | **Skarpa butiken.** Ny webhook och ny app med samma behörigheter. |
| Webhookens adress | Tillfällig tunnel (cloudflared) | **Fast HTTPS-adress**, t.ex. `https://integration.sambolaget.se` |
| Hemligheter | Filen `.env` | **Azure Key Vault** |
| Loggar | Docker, 3 × 10 MB per container | **Azure Monitor / Log Analytics** med 30 dagars lagring (IFK7) |
| Larm | Loggrad, valfritt chatt | Chattkanal för förvaltningen (Teams eller Slack) |

Koden behöver inte ändras. Allt som skiljer sig mellan miljöerna ställs in med miljövariabler (se `.env.example`).

## 2. Roller

| Roll | Ansvar på driftsättningsdagen |
|---|---|
| **Driftsättare** (integrationsutvecklare) | Genomför stegen, gör kontrollerna, beslutar om backning tillsammans med förvaltaren |
| **Förvaltare** (IT) | Tar emot larm, följer översikten, äger runbooken efter driftsättningen |
| **Ekonomi / lager** (verksamheten) | Stämmer av ordrar i affärssystemet, inventerar lagersaldon innan första synken |
| **Webshopsansvarig** | Skapar webhook och app i Shopify, gör testordern |

## 3. Förberedelser (veckan innan)

- [ ] Alla tester gröna i GitHub Actions på versionen som ska driftsättas. Versionen märks, t.ex. `git tag v1.0.0`.
- [ ] Manuella tester i [testplanen](testplan.md) gjorda mot en testmiljö som liknar produktion.
- [ ] Produktionsmiljön skapad: databas, kö, containrar och Key Vault.
- [ ] Hemligheter inlagda i Key Vault: affärssystemets API-nyckel, admin-nyckel och kölösenord. Shopifys hemligheter läggs in på driftsättningsdagen.
- [ ] Larmkanalen skapad och provad (`ALERT_WEBHOOK_URL`).
- [ ] **Lagersaldon i affärssystemet inventerade och korrekta.** Första lagersynken skriver över alla saldon i webshoppen (affärssystemet är källan till sanningen).
- [ ] Verksamheten informerad om datum, tid och vad som ändras.
- [ ] Tidpunkt vald när få kunder handlar, t.ex. tisdag kl. 07.00. Inte fredag och inte under en kampanj.

## 4. Driftsättning steg för steg

Tidsåtgång: cirka 1 timme. **T** = tidpunkten då integrationen tar över från den manuella rutinen.

| # | Tid | Steg | Klart när |
|---|---|---|---|
| 1 | T − 30 min | Starta integration, worker och gallring i produktion. **Lagersynken startas inte än.** | `/health` svarar `ok`. Översikten visar tomma köer. |
| 2 | T − 20 min | Skapa appen i den skarpa butiken (Dev Dashboard) och lägg Client ID och secret i Key Vault. | `SHOPIFY_CONFIGURED` är sant. Loggen säger inte "Lagersynken är avstängd". |
| 3 | T − 10 min | Ekonomi för över sista manuella ordern och **noterar dess ordernummer**. | Ordernumret är antecknat. |
| 4 | **T** | Skapa webhooken *Order payment* i Shopify med den fasta HTTPS-adressen. Lägg signeringshemligheten i Key Vault och starta om integrationen. | Shopifys knapp "Skicka test" ger `200` och raden "Order mottagen" i loggen. |
| 5 | T + 5 min | Testorder i skarpa butiken: testprodukt med 100 % rabattkod. | Ordern är `klar` på översikten och finns i affärssystemet med rätt belopp. |
| 6 | T + 15 min | Starta lagersynken. | Loggen visar "Lagersynk klar" med `failed: 0`. Saldon för tre stickprovsartiklar stämmer i Shopify. |
| 7 | T + 30 min | Testordern makuleras i affärssystemet. Ekonomi stämmer av att alla ordrar efter det antecknade numret kom in via integrationen. | Inga luckor och inga dubbletter. |
| 8 | T + 60 min | Beslut: driftsättningen godkänns, eller backning enligt avsnitt 6. | Beslutet meddelas verksamheten. |

**Överlämningen (steg 3–4) är det känsligaste momentet.** Ordrar som betalas före T förs över manuellt och ordrar efter T av integrationen. Dubblettskyddet gäller bara ordrar som integrationen själv har skickat, eftersom manuellt inlagda ordrar saknar webshoppens order-ID. Därför behövs det antecknade ordernumret.

## 5. Kontroller efteråt

**Direkt efter driftsättningen:**

- [ ] `/health` svarar på integrationen.
- [ ] Översikten (`/oversikt`) visar testordern som `klar` och en tom felkö.
- [ ] Loggarna innehåller korrelations-ID och inga personuppgifter. Sök på testorderns e-postadress: 0 träffar.
- [ ] Lagersynken har kört minst en gång utan fel.
- [ ] Ett provlarm har kommit fram till förvaltningens chatt.

**Första veckan:**

- [ ] Förvaltaren tittar på översikten varje morgon. Felkön ska vara tom eller ha en känd orsak.
- [ ] Ekonomi stämmer av antal ordrar i webshoppen mot affärssystemet per dag.
- [ ] Lager stickprovar saldon i webshoppen mot affärssystemet.
- [ ] Efter en vecka utan allvarliga fel: den manuella rutinen avvecklas formellt.

## 6. Backa

### När man backar

Backa om något av detta händer och inte går att rätta inom 30 minuter:

- ordrar kommer inte fram till affärssystemet inom 15 minuter
- samma order skapas två gånger
- fel belopp eller fel artiklar i affärssystemet
- lagersynken sätter uppenbart fel saldon i webshoppen

### Tre nivåer, minst ingrepp först

| Nivå | När | Gör så här | Konsekvens |
|---|---|---|---|
| **1. Pausa** | Fel i överföringen till affärssystemet, men webhooken fungerar | Stoppa workern (eller sätt antal instanser till 0). | Ordrar samlas säkert på kön. Ingenting försvinner. När felet är rättat startas workern och kön betas av. |
| **2. Föregående version** | En ny version har infört ett fel | Byt tillbaka till föregående containeravbild (tidigare revision i Container Apps). | Tar några minuter. Webhooken svarar `503` under bytet och Shopify skickar då igen senare. |
| **3. Tillbaka till manuell rutin** | Integrationen kan inte användas alls | Ta bort webhooken i Shopify, stoppa lagersynken och workern. Ekonomi återupptar manuell överföring från första ordern som inte är `klar` på översikten. | Den gamla rutinen gäller igen. Ordrar som redan är `klar` förs inte över igen. |

**Lagersynken pausas separat:** stoppa containern `stock-sync`. Orderflödet påverkas inte. Fel saldon rättas i affärssystemet och skickas med nästa synk.

**Data:** integrationens databas säkerhetskopieras automatiskt. Den innehåller bara status och ID:n, så den kan återställas eller tömmas utan att någon order försvinner. Ordrarna finns i affärssystemet.

## 7. Uppdateringar efter driftsättningen

1. Ändringen görs på en egen gren och testas i GitHub Actions.
2. Grenen slås ihop till `main` och versionen märks (`v1.1.0`).
3. GitHub Actions bygger en ny containeravbild med versionen som namn.
4. Den nya versionen driftsätts en tjänst i taget: först worker och lagersynk, sist webhooken.
5. Kontrollerna i avsnitt 5 görs, i kortare form.
6. Om något går fel: backa till föregående version (nivå 2).

**Varför uppdateringar kan göras mitt på dagen:** meddelanden bekräftas först när de är klara, så en worker som startas om tappar ingen order. Webhooken svarar `503` medan den startar om, och då skickar Shopify ordern igen. Dubblettskyddet ser till att den bara skapas en gång.

## 8. Kommunikation

| När | Till | Vad |
|---|---|---|
| En vecka innan | Ekonomi, lager, kundtjänst | Datum, tid, vad som ändras och vem man kontaktar |
| Dagen innan | Samma | Påminnelse. Inga manuella ordrar efter kl. T − 10 min. |
| Efter steg 8 | Samma | Godkänt eller backat, och vad som gäller nu |
| Vid backning | Samma, plus ledning | Vad som hände, vilken nivå och när nytt försök görs |
