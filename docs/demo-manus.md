# Demoguide: visa flödet live (1–2 minuter)

För en intervju, ett kundmöte eller en inspelning. Visar det viktigaste på kort tid: en order kommer fram, affärssystemet går ner, ordern väntar och kommer fram när affärssystemet är uppe igen.

## Förberedelser

1. Starta allt med korta väntetider för omförsök, så att demon inte blir lång:
   ```powershell
   $env:RETRY_DELAYS_SECONDS = "10,20,30"; docker compose up -d
   ```
2. Öppna två fönster sida vid sida:
   - **Vänster:** webbläsaren med översikten, http://localhost:8000/oversikt (inloggad)
   - **Höger:** en terminal i projektmappen
3. Gör ett provvarv innan.
4. Ska du spela in: **Win + Alt + R** (Xbox Game Bar, inbyggt i Windows) startar och stoppar inspelningen. Filen hamnar i Videor → Inspelningar.

## Steg för steg

| Tid | Gör | Säg |
|---|---|---|
| 0:00 | Visa arkitekturbilden i README | "Det här är en integration som för över ordrar från Shopify till ett affärssystem, och synkar lagersaldon tillbaka." |
| 0:10 | Kör `python scripts/demo.py order` | "En kund betalar en order. Shopify skickar en webhook, integrationen verifierar signaturen och lägger ordern på en kö." |
| 0:20 | Ladda om översikten: ordern är `klar` | "Workern har fört över ordern till affärssystemet på under en sekund." |
| 0:25 | Kör `python scripts/demo.py status <id>` | "Här är ordern i affärssystemet: rätt artikel och belopp, och ett kundnummer i stället för namn och e-post (GDPR)." |
| 0:35 | Kör `python scripts/demo.py erp-ner` | "Nu stänger jag av affärssystemet." |
| 0:40 | Kör `python scripts/demo.py order` och ladda om översikten | "En ny order kommer in. Affärssystemet svarar inte, så ordern hamnar i en väntkö i stället för att försvinna. Se 'Väntar på omförsök'." |
| 0:55 | Kör `python scripts/demo.py erp-upp` | "Affärssystemet är uppe igen." |
| 1:00 | Vänta på nästa omförsök (högst 20 s) och ladda om översikten: `klar`, 2–3 försök | "Vid nästa omförsök kommer ordern fram, utan att någon behövde göra något. Ingen order försvann, och ingen skapades två gånger." |
| 1:15 | Visa felkön med ordern som har okänt artikelnummer | "Permanenta fel, som ett artikelnummer som inte finns, går direkt till felkön med orsak. Förvaltaren får ett larm och kan köra om med en knapp." |
| 1:25 | Visa den gröna brickan och fliken Actions på GitHub | "Allt testas automatiskt vid varje push: enhetstester och ett helhetstest mot de riktiga containrarna." |
| 1:35 | Slut | — |

## Efteråt

1. Återställ väntetiderna:
   ```powershell
   Remove-Item Env:RETRY_DELAYS_SECONDS; docker compose up -d
   ```
