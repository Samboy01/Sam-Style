# ADR 0003: Omförsök med väntköer

**Status:** Beslutat · **Datum:** 2026-11-30

## Sammanhang

När affärssystemet är nere ska ordern försökas igen efter 1, 5 och 15 minuter och sedan hamna i felkön (integrationsspecifikationen, avsnitt 5). Permanenta fel, som ett okänt artikelnummer, ska inte försökas igen (FK5). Workern behandlar en order i taget.

## Beslut

En **väntkö per försök** i RabbitMQ: `orders.retry.1`, `orders.retry.2` och `orders.retry.3`. Väntköerna har ingen konsument. Workern lägger ordern i rätt väntkö med en väntetid (`expiration`). När tiden gått ut skickar RabbitMQ själv tillbaka ordern till `orders.incoming` (dead-letter), och workern gör ett nytt försök. Antal försök hittills följer med i headern `retry_count`.

**Tillfälligt fel:** 5xx, 429, timeout eller nätverksfel. **Permanent fel:** övriga 4xx och mappningsfel, som går direkt till felkön.

## Alternativ

| Alternativ | Emot |
|---|---|
| **Vänta (`sleep`) i workern innan nytt försök** | Workern står still i upp till 15 minuter, och alla andra ordrar väntar bakom. En krasch under väntan gör att räkningen börjar om. |
| **Lägga tillbaka ordern direkt (`nack` med requeue)** | Ingen väntan: workern hamrar på ett affärssystem som redan är nere. |
| **En gemensam väntkö med olika väntetid per meddelande** | RabbitMQ släpper bara meddelandet som ligger först. En order med 15 minuters väntan blockerar då en med 1 minut. Med en kö per försök har alla i samma kö samma väntetid. |
| **Schemaläggare som läser en tabell** | Mer kod för något RabbitMQ redan gör. |

## Konsekvenser

- **Bra:** workern är aldrig blockerad. Andra ordrar flyter på medan en order väntar. Väntande ordrar ligger säkert på disk.
- **Bra:** väntetiderna ställs in med `RETRY_DELAYS_SECONDS`, t.ex. korta i testerna.
- **Dåligt:** fler köer att förstå. Översiktssidan visar därför antal i väntköerna.
- **Dåligt:** efter cirka 20 minuter ger integrationen upp. Längre avbrott kräver omkörning från felkön, vilket är medvetet: förvaltaren får ett larm och vet att något är allvarligt fel.
