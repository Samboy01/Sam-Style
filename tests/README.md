# Tester

Enhetstester (t.ex. mappningen) och integrationstester som kör hela flödet. Varje testfall kopplas till ett krav-ID i `docs/testplan.md`.

## Två sorters tester

| Typ | Var | Kör lokalt | Behöver Docker |
|---|---|---|---|
| **Enhetstester** | `tests/test_*.py` | `pytest` | Nej (SQLite och låtsas-kö) |
| **Helhetstest** | `tests/e2e/e2e_flow.py` | `python tests/e2e/e2e_flow.py` | Ja, containrarna måste vara igång |

Helhetstestet skickar riktiga, signerade ordrar till webhooken och kontrollerar att de kommer fram till mini-ERP:t: lyckad order, dubblett, falsk signatur, okänt artikelnummer och omförsök när ERP:t är nere. Sätt `RETRY_DELAYS_SECONDS=5,10,20` innan containrarna startas, annars tar omförsökstestet flera minuter.

Båda körs automatiskt i GitHub Actions vid varje push (`.github/workflows/tester.yml`). Resultatet syns som en grön bock eller ett rött kryss vid varje commit, och som statusbrickan överst i projektets README.
