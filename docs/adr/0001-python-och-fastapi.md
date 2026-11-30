# ADR 0001: Python och FastAPI

**Status:** Beslutat · **Datum:** 2026-11-25

## Sammanhang

Integrationen behöver ett webb-API (webhooken och översikten) och mini-ERP:t behöver ett REST-API. Språket var redan valt: Python, som är vanligt inom integration och som utvecklaren kan. Frågan var vilket ramverk.

## Beslut

**FastAPI** för både integrationstjänsten och mini-ERP:t, med Pydantic för datavalidering och SQLAlchemy för databasen.

## Alternativ

| Alternativ | För | Emot |
|---|---|---|
| **Flask** | Enkelt, välkänt, mycket dokumentation | Validering och API-dokumentation måste byggas eller läggas till själv |
| **Django** | Allt ingår: admin, databas, inloggning | Mycket mer än vad två små API:er behöver |
| **FastAPI** (valt) | Validerar indata automatiskt utifrån typer. Ger testsidan `/docs` (Swagger) gratis. Snabbt och modernt. | Nyare och lite mindre utbrett än Flask |

## Konsekvenser

- **Bra:** felaktiga anrop till mini-ERP:t avvisas automatiskt med `422` och tydligt fel. `/docs` gör det enkelt att testa API:erna för hand och fungerar som levande API-dokumentation.
- **Bra:** samma språk och ramverk i båda tjänsterna gör kodbasen enklare att förstå.
- **Dåligt:** typer och Pydantic-scheman är ytterligare ett begrepp att lära sig för den som är ny.
