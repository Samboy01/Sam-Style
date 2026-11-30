# Säkerhet och GDPR

Hur integrationen skyddar information och personuppgifter. Kopplat till kraven IFK3–IFK7 i [kravspecifikationen](kravspecifikation.md).

## 1. CIA-triaden

Informationssäkerhet brukar delas in i tre mål: **konfidentialitet** (bara behöriga kommer åt informationen), **riktighet** (informationen är korrekt och inte manipulerad) och **tillgänglighet** (informationen finns när den behövs).

| Mål | Risk i den här integrationen | Skydd | Krav |
|---|---|---|---|
| **Konfidentialitet** | Kunders personuppgifter läcker via loggar, köer eller databaser. | Dataminimering i webhooken, maskning i loggar, gallring efter 30 dagar. | IFK3, IFK6, IFK7 |
| | Hemligheter (API-nycklar, lösenord) hamnar i repot. | Alla hemligheter i `.env`, som aldrig committas. | IFK5 |
| | Obehöriga når översikten, admin-API:t, databaser eller kön. | Lösenord eller nyckel på `/oversikt` och `/admin`. Portarna öppnas bara på `127.0.0.1`. | |
| **Riktighet** | Någon skickar falska ordrar till webhooken. | HMAC-signaturen verifieras på varje anrop. | IFK4 |
| | Samma order skapas två gånger. | Dubblettskydd i två lager. | IFK2 |
| | En annan webbplats lurar förvaltarens webbläsare att köra om ordrar (CSRF). | Hemlig nyckel i omkörningsformuläret. | |
| **Tillgänglighet** | Affärssystemet är nere och ordrar försvinner. | Beständig kö, omförsök efter 1, 5 och 15 minuter, felkö och omkörning. | IFK1 |
| | En tjänst kraschar. | `restart: unless-stopped` på alla containrar. Meddelanden bekräftas först när de är klara. | IFK1 |
| | Loggarna fyller disken. | Loggrotation: högst 3 × 10 MB per container. | |

## 2. Personuppgifter i flödet

En Shopify-order innehåller kundens namn, e-post, telefon och adresser. Integrationen behöver inga av dem.

| Var | Personuppgifter? | Hur |
|---|---|---|
| Webhook-anropet från Shopify | Ja | Tas emot över HTTPS via tunneln och verifieras. Sparas aldrig i sin helhet. |
| Kön, väntköerna och felkön | **Nej** | Webhooken tar bort allt utom fälten som mappningen behöver innan ordern läggs på kön (`app/privacy.py`, vitlista). |
| Statustabellen `order_status` | Nej | Bara ID:n, ordernummer, status och felorsak. |
| Loggar | Nej | Bara ID:n loggas. E-postadresser och känsliga fält maskas automatiskt som skyddsnät (`app/logs.py`). |
| Larm i chatten | Nej | Ordernummer, ID:n och felorsak. Maskas på samma sätt som loggar. |
| Affärssystemet | Pseudonym | `customer_ref` = `SHOP-<kund-ID>`. Inga namn eller adresser (se [mappningen](mappning.md)). |

**Dataminimering (IFK6):** bara det som behövs för att skapa ordern i affärssystemet förs över. Leveransadressen hanteras av webshoppens eget fraktflöde i MVP:n.

## 3. Gallring (IFK7)

Tjänsten `cleanup` körs en gång per dygn och tar bort:

- rader i statustabellen som inte ändrats på 30 dagar
- meddelanden som legat i felkön längre än 30 dagar

Antalet dagar ställs in med `RETENTION_DAYS`. Kör en gallring direkt med `docker compose exec cleanup python -m app.cleanup --once`.

**Loggar:** lokalt roterar Docker loggarna efter storlek (3 × 10 MB per container). Docker kan inte gallra efter ålder. I produktion skickas loggarna till en loggplattform (t.ex. Azure Monitor eller Grafana Loki) med 30 dagars lagringstid.

**Undantag:** ordrarna i affärssystemet är bokföringsunderlag och ska enligt bokföringslagen sparas i 7 år. De ägs av affärssystemet och omfattas inte av integrationens gallring.

## 4. Hemligheter (IFK5)

- Alla hemligheter finns i `.env` i projektroten. Filen står i `.gitignore` och har aldrig committats (kontrollerat i hela git-historiken 2026-11-30).
- `.env.example` visar vilka variabler som behövs, med platshållare i stället för riktiga värden.
- Hemligheter jämförs med `secrets.compare_digest`, så att svarstiden inte avslöjar hur stor del av en gissning som var rätt.
- Shopify-appen har bara de behörigheter lagersynken behöver: `read_products`, `read_inventory`, `write_inventory` och `read_locations`. Åtkomstnyckeln gäller i 24 timmar.
- Om en hemlighet läcker: byt den hos källan (Shopify, `.env`) och starta om containrarna med `docker compose up -d`.

## 5. Övriga skydd

- **Containrar kör inte som root.** Integrationen och mini-ERP:t kör som användaren `appuser`, så att den som tar sig in i en container får så få rättigheter som möjligt.
- **Portar bara lokalt.** Databaser, kö och API:er nås bara från den här datorn (`127.0.0.1`), inte från andra på samma nätverk. `erp-db` har ingen port alls utåt.
- **Översikten** kräver lösenord (HTTP Basic) och omkörningsknapparna är skyddade mot CSRF.

## 6. Kända begränsningar (MVP)

| Begränsning | I produktion |
|---|---|
| Översikten och admin-API:t går över HTTP utan kryptering. Fungerar bara för att de nås lokalt. | HTTPS framför tjänsten, och inloggning via företagets konto (SSO). |
| Hemligheter ligger i en fil på disk. | Ett hemlighetsvalv, t.ex. Azure Key Vault. |
| Databaser och kön lagrar data okrypterat på disk. | Kryptering av lagring, som molntjänsterna har inbyggt. |
| Webhooken har ingen gräns för hur många anrop som får komma per sekund. | Begränsning i en API-gateway eller brandvägg. |
| Beroendena låses med lägsta version (`>=`), inte exakt version. | Exakta versioner och automatisk sårbarhetskontroll (t.ex. Dependabot). |
