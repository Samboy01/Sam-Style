# ADR 0002: En kö mellan webhooken och affärssystemet

**Status:** Beslutat · **Datum:** 2026-11-25

## Sammanhang

Shopify skickar en webhook när en order är betald och väntar bara några sekunder på svar. Om svaret dröjer eller är ett fel försöker Shopify igen senare. Affärssystemet kan vara nere eller långsamt. Kravet är att ingen order får försvinna (IFK1) och att ingen order skapas två gånger (IFK2).

## Beslut

Webhooken skickar **inte** ordern direkt till affärssystemet. Den verifierar signaturen, lägger ordern på en **kö (RabbitMQ)** och svarar `200` direkt. En separat **worker** hämtar ordrar från kön, en i taget, och för över dem.

- Kön och meddelandena sparas på disk (`durable`, `delivery_mode=2`).
- Webhooken svarar `200` först när RabbitMQ har bekräftat att ordern är sparad (publisher confirms). Annars svarar den `503` och Shopify skickar igen.
- Workern bekräftar ett meddelande först när ordern är klar eller ligger i felkön. Kraschar workern levereras meddelandet igen.

## Alternativ

| Alternativ | Emot |
|---|---|
| **Anropa affärssystemet direkt från webhooken** | Om affärssystemet är nere måste webhooken svara fel, och då är vi beroende av att Shopify försöker igen. Ett långsamt affärssystem gör att Shopify ger upp. |
| **Spara ordrar i databasen och låta ett jobb läsa tabellen** | Fungerar, men vi skulle bygga om det en kö redan kan: låsning, omleverans och felkö. |
| **Azure Service Bus eller AWS SQS** | Bra i molnet, men går inte att köra lokalt med `docker compose up` (IFK9). |

## Konsekvenser

- **Bra:** webhooken svarar på millisekunder oavsett hur affärssystemet mår. Toppar (kampanjer) jämnas ut. Workern kan stoppas utan att ordrar försvinner, vilket används vid backning i [driftsättningsplanen](../driftsattningsplan.md).
- **Dåligt:** en tjänst till att drifta och övervaka. Ordern finns inte i affärssystemet i samma ögonblick som webhooken svarar, men oftast inom en sekund.
- **Dåligt:** samma order kan levereras två gånger från kön (efter en krasch). Det hanteras med dubblettskydd i två lager (IFK2).
