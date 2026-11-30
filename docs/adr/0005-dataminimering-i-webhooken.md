# ADR 0005: Dataminimering med vitlista redan i webhooken

**Status:** Beslutat · **Datum:** 2026-11-30

## Sammanhang

En Shopify-order innehåller kundens namn, e-post, telefon och adresser. Affärssystemet behöver inget av det, bara artiklar, belopp och ett kundnummer (se [mappningen](../mappning.md)). Först lade webhooken hela ordern på kön. Då låg personuppgifter i kön och i felkön, där en order kan ligga i upp till 30 dagar. GDPR kräver att man inte behandlar fler personuppgifter än nödvändigt (IFK6).

## Beslut

Webhooken tar bort allt utom de fält som mappningen använder **innan** ordern läggs på kön (`app/privacy.py`). Det sker med en **vitlista**: bara uppräknade fält följer med, och av kunden bara `id`.

Som skyddsnät maskar loggningen dessutom e-postadresser och känsliga fältnamn (`app/logs.py`).

## Alternativ

| Alternativ | Emot |
|---|---|
| **Behålla hela ordern på kön** (för att kunna mappa om allt i efterhand) | Personuppgifter i kö och felkö. Svårt att motivera enligt GDPR. |
| **Svartlista: ta bort kända personuppgiftsfält** | Nya fält som Shopify lägger till i framtiden följer med av misstag. |
| **Minimera i workern i stället** | Då hinner personuppgifterna ändå sparas på disk i kön. |

## Konsekvenser

- **Bra:** inga personuppgifter i kön, felkön, statustabellen eller loggarna. Det som inte sparas kan inte läcka.
- **Bra:** testat: mappningen ger exakt samma resultat före och efter minimeringen.
- **Dåligt:** behöver mappningen ett nytt fält i framtiden måste vitlistan också uppdateras. Annars saknas fältet. Testerna fångar det.
- **Dåligt:** ordrar som redan ligger i felkön kan inte mappas om med fält som togs bort.
