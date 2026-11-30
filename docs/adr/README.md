# Arkitekturbeslut (ADR)

Ett ADR (Architecture Decision Record) beskriver ett viktigt beslut: varför det togs, vilka alternativ som fanns och vad det får för konsekvenser. Då förstår den som kommer efteråt varför lösningen ser ut som den gör, och kan ändra beslutet medvetet.

| Nr | Beslut | Status |
|---|---|---|
| [0001](0001-python-och-fastapi.md) | Python och FastAPI för integrationen och mini-ERP:t | Beslutat |
| [0002](0002-ko-mellan-webhook-och-affarssystem.md) | En kö (RabbitMQ) mellan webhooken och affärssystemet | Beslutat |
| [0003](0003-omforsok-med-vantkoer.md) | Omförsök med väntköer i RabbitMQ | Beslutat |
| [0004](0004-deltasynk-och-affarssystemet-ager-saldot.md) | Deltasynk av lagersaldo, och affärssystemet äger saldot | Beslutat |
| [0005](0005-dataminimering-i-webhooken.md) | Dataminimering med vitlista redan i webhooken | Beslutat |

Mall: **Status** · **Datum** · **Sammanhang** (problemet) · **Beslut** · **Alternativ** · **Konsekvenser** (både bra och dåliga).
