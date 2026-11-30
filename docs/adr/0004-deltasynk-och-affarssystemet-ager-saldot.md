# ADR 0004: Deltasynk av lagersaldo, och affärssystemet äger saldot

**Status:** Beslutat · **Datum:** 2026-11-30

## Sammanhang

Lagersaldot i webshoppen ska uppdateras från affärssystemet minst var 15:e minut (FK2). Saldot påverkas av mycket som webshoppen inte känner till: inleveranser, returer, inventering och försäljning i butik.

## Beslut

1. **Affärssystemet är källan till sanningen** för lagersaldo. Synken går bara åt ett håll, från affärssystemet till webshoppen. Ändringar direkt i webshoppen skrivs över.
2. **Deltasynk var 10:e minut:** integrationen hämtar bara artiklar som ändrats sedan förra lyckade körningen (`GET /articles/changed?since=`). Tidpunkten sparas i tabellen `sync_state` och uppdateras **bara om hela körningen gick igenom**. Varje körning går 60 sekunder längre bakåt än förra (överlapp), så att ändringar som sparades mitt i en körning inte missas.
3. Saldot sätts i Shopify med `inventorySetQuantities`, en unik nyckel per ändring (`@idempotent`) och det saldo vi förväntar oss (`changeFromQuantity`). Har Shopify redan rätt saldo hoppar vi över artikeln.

## Alternativ

| Alternativ | Emot |
|---|---|
| **Synk åt båda hållen** | Vem har rätt när siffrorna skiljer sig? Risk för en evig loop där systemen uppdaterar varandra. |
| **Full synk av alla artiklar varje gång** | Enkelt, men många onödiga anrop till Shopify, som begränsar antalet anrop. Skalar dåligt med tusentals artiklar. |
| **Affärssystemet skickar en händelse vid varje ändring** | Snabbast, men kräver att affärssystemet kan skicka webhooks. Det kan inte alla affärssystem. |

## Konsekvenser

- **Bra:** en tydlig regel för verksamheten: rätta alltid i affärssystemet (se [användarguiden](../anvandarguide.md)).
- **Bra:** en misslyckad körning tappar inga ändringar, eftersom nästa körning hämtar samma ändringar igen.
- **Dåligt:** upp till 10 minuters fördröjning. Webshoppen drar själv av saldot vid köp, så risken att sälja något som inte finns gäller främst varor som säljs i butik samtidigt.
- **Dåligt:** överlappet gör att samma artikel ibland kommer med två gånger. Det är ofarligt, eftersom artiklar med rätt saldo hoppas över.
