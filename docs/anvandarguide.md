# Användarguide för lager och ekonomi

Vad integrationen gör för dig, och vad du behöver tänka på. Ingen teknisk kunskap krävs.

## Vad har ändrats?

**Förut** skrev någon in varje webbeställning för hand i affärssystemet, och lagersaldot på hemsidan uppdaterades när någon hann.

**Nu** sker det automatiskt:

```
  Kund handlar i webshoppen ──── ordern ────▶ Affärssystemet
                                              (inom några minuter)

  Webshoppen ◀──── nytt lagersaldo ────────── Affärssystemet
                   (var 10:e minut)
```

## Ordrar: från webshoppen till affärssystemet

- När en kund har **betalat** kommer ordern in i affärssystemet av sig själv, oftast inom några sekunder.
- Obetalda eller avbrutna ordrar kommer inte in.
- Ordern har samma ordernummer som i webshoppen, t.ex. `#1001`, så att du kan hitta den på båda ställena.
- **Kunden** visas som ett kundnummer (`SHOP-123456`) eller `GUEST` för gästköp. Namn, e-post och adress följer inte med. De finns kvar i webshoppen (GDPR: vi flyttar inte fler personuppgifter än nödvändigt).
- Samma order kommer aldrig in två gånger, även om något krånglar på vägen.

**Du ska inte längre skriva in webbordrar för hand.** Då blir de dubbla.

## Lagersaldo: affärssystemet bestämmer

Affärssystemet är det enda stället där lagersaldot ändras. Webshoppen visar en kopia.

| Händelse | Vad du gör | Vad som händer i webshoppen |
|---|---|---|
| En kund köper i webshoppen | Ingenting | Saldot minskar direkt i webshoppen. Affärssystemet minskar när ordern kommer in. |
| En leverans kommer in från leverantören | Registrera inleveransen i **affärssystemet** | Nya saldot syns inom 10 minuter |
| En kund returnerar en vara | Registrera returen i **affärssystemet** | Syns inom 10 minuter |
| Inventering | Rätta saldot i **affärssystemet** | Syns inom 10 minuter |
| En vara säljs i butik | Registreras i **affärssystemet** som vanligt | Syns inom 10 minuter |

### Ändra inte saldot direkt i webshoppen

En ändring som görs i webshoppens admin skrivs över nästa gång artikeln ändras i affärssystemet. Webshoppen och affärssystemet visar då olika siffror under tiden. Rätta alltid i affärssystemet.

### Nya produkter

Artikelnumret (SKU) måste vara **exakt likadant** i webshoppen och i affärssystemet, t.ex. `SB-HOD-001`.

- Lägg upp artikeln i **affärssystemet först**, sedan i webshoppen.
- Finns artikeln i webshoppen men inte i affärssystemet hamnar beställningar av den i felkön, och förvaltaren får ett larm.
- Finns artikeln i affärssystemet men inte i webshoppen händer ingenting. Den säljs helt enkelt inte på webben.

## När något har gått fel

Du märker det oftast så här:

- **En webborder saknas i affärssystemet.** Kontakta förvaltaren och uppge ordernumret (`#1001`). Lägg **inte** in den för hand innan du har pratat med förvaltaren, eftersom den kan vara på väg in.
- **Saldot i webshoppen stämmer inte.** Kontrollera först att saldot är rätt i affärssystemet. Vänta 10 minuter. Stämmer det fortfarande inte: kontakta förvaltaren.
- **Affärssystemet har varit nere.** Ordrarna väntar och kommer in av sig själva när det är uppe igen. Har det varit nere länge kör förvaltaren om dem.

Förvaltaren har en översiktssida som visar alla ordrar, vilka som har fastnat och varför.

## Vanliga frågor

**Hur snabbt kommer en order in?**
Oftast inom några sekunder, högst några minuter. Om affärssystemet är nere tar det längre tid, men ordern försvinner inte.

**Kan en order komma in två gånger?**
Nej. Integrationen känner igen ordrar som redan har förts över.

**Varför ser jag inte kundens namn?**
Av GDPR-skäl förs bara ett kundnummer över. Namn och adress finns i webshoppen.

**Kan jag ändra en order i affärssystemet efteråt?**
Ja, som vanligt. Integrationen skickar bara in ordern en gång och rör den inte efter det.

**Vem kontaktar jag?**
Förvaltaren (IT).
