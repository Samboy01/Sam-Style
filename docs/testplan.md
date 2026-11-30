# Testplan

Hur integrationen testas, och vilket test som visar att varje krav i [kravspecifikationen](kravspecifikation.md) är uppfyllt.

## 1. Omfattning

**Testas:** orderflödet (webhook → kö → worker → affärssystem), lagersynken (affärssystem → webshop), felhantering, omförsök och omkörning, översikt och larm, loggning, säkerhet och GDPR.

**Testas inte:** Shopifys egna funktioner (kassa, betalning, frakt) och affärssystemets interna logik utöver det API integrationen använder.

## 2. Testnivåer

| Nivå | Vad | Var | Kör | Körs automatiskt |
|---|---|---|---|---|
| **Enhetstester** | Varje del för sig: mappning, signaturkontroll, workerns beslut, statustabell, loggning, gallring. Kön och Shopify ersätts med låtsasversioner, databasen med SQLite. | `tests/test_*.py` (79 st) | `pytest` | Ja, GitHub Actions vid varje push |
| **Helhetstest** | Hela systemet med de riktiga containrarna. Signerade ordrar skickas till webhooken och kontrolleras i affärssystemet. | `tests/e2e/e2e_flow.py` (5 st) | `python tests/e2e/e2e_flow.py` | Ja, GitHub Actions vid varje push |
| **Manuella tester** | Det som kräver den riktiga Shopify-butiken eller en människa som tittar. | Avsnitt 5 nedan | Enligt stegen | Nej |

## 3. Testmiljö

- **Lokalt:** Docker Desktop med alla containrar (`docker compose up -d`), Shopify-utvecklarbutiken `sam-bolaget-dev`, mini-ERP:t med 8 testartiklar.
- **GitHub Actions:** Ubuntu, Python 3.13 och Docker. Helhetstestet använder `.env.example` som hemligheter och korta väntetider (`RETRY_DELAYS_SECONDS=5,10,20`). Lagersynken startas inte där, eftersom den behöver en riktig Shopify-butik.
- **Testdata:** artiklarna i [shopify-produkter.csv](testdata/shopify-produkter.csv). Testordrar får slumpade order-ID:n, så att de inte krockar med varandra.
- **Felbrytare:** mini-ERP:t kan låtsas vara nere (`ERP_FAILURE_MODE=down`) eller långsamt (`slow`).

## 4. Kravmatris

Vilka tester som täcker varje krav. **E** = enhetstest, **H** = helhetstest, **M** = manuellt test (avsnitt 5).

### Funktionella krav

| Krav | Tester |
|---|---|
| **FK1** Betald order finns i affärssystemet inom 5 minuter | H `test_order_kommer_fram_till_erp` (tar några sekunder) · E `test_giltig_order_laggs_pa_kon`, `test_skapad_i_erp_ar_klar`, `test_exemplet_i_mappningstabellen`, `test_sommartid`, `test_kund_saknas_ger_guest`, `test_ingen_frakt_ger_noll`, `test_flera_fraktrader_summeras`, `test_mellanslag_i_sku_tas_bort`, `test_annat_amne_ignoreras` · M1 |
| **FK2** Lagersaldo uppdateras minst var 15:e minut | E `test_andrat_saldo_uppdateras_i_shopify`, `test_samma_saldo_hoppas_over`, `test_forsta_korningen_hamtar_allt`, `test_lyckad_korning_sparar_tidpunkt_och_nasta_hamtar_bara_nytt`, `test_fel_sparar_inte_tidpunkt_sa_nasta_korning_gor_om` · M3. Intervallet är 10 minuter (`SYNC_INTERVAL_SECONDS=600`). |
| **FK3** Misslyckad order sparas med orsak och visas i översikt | H `test_okant_artikelnummer_hamnar_i_felkon` · E `test_fel_sparar_orsak`, `test_efter_sista_omforsoket_till_felkon`, `test_oversikt_visar_felko_och_siffror`, `test_oversikt_fungerar_nar_kon_ar_nere`, `test_oversikt_kraver_losenord`, `test_valideringsfel_pa_ordern`, `test_valideringsfel_pa_rad`, `test_ogiltig_json_till_felkon` · M6 |
| **FK4** Förvaltaren kan köra om en misslyckad överföring | E `test_omkorning_satter_status_mottagen`, `test_omkorning_kraver_nyckel`, `test_kor_om_fran_oversikten`, `test_kor_om_kraver_formularnyckel` · M4, M6 |
| **FK5** Okänd SKU försöks inte igen, utan markeras som fel med orsak | H `test_okant_artikelnummer_hamnar_i_felkon` · E `test_okant_artikelnummer_till_felkon`, `test_okant_artikelnummer_ar_permanent`, `test_permanent_fel_direkt_till_felkon`, `test_mappningsfel_ar_permanent`, `test_mappningsfel_skickas_aldrig_till_erp` |
| **FK6** Larm vid misslyckade överföringar | E `test_larm_skickas_och_maskar_epost`, `test_inget_larm_utan_adress`, `test_larm_som_misslyckas_stoppar_inget` · M5 |
| **FK7** Status per order: mottagen, skickad, klar, fel | E `test_ny_order_far_status_mottagen`, `test_hela_livscykeln_till_klar`, `test_worker_skapar_rad_om_den_saknas`, `test_tillfalligt_fel_gar_till_forsta_vantkon` (status `väntar`), `test_lyckad_order_publiceras_ingenstans`, `test_admin_visar_status`, `test_admin_kraver_nyckel` · M6 |
| **FK8** SKU som saknas i webshoppen loggas som varning utan att stoppa synken | E `test_sku_som_saknas_stoppar_inte_resten` |

### Icke-funktionella krav

| Krav | Tester |
|---|---|
| **IFK1** Ingen order försvinner om affärssystemet är nere eller långsamt | H `test_omforsok_nar_erp_ar_nere` · E `test_erp_nere_ar_tillfalligt`, `test_timeout_ar_tillfalligt`, `test_erp_nere_misslyckas_med_orsak`, `test_timeout_misslyckas_med_orsak`, `test_tillfalligt_fel_gar_till_forsta_vantkon`, `test_andra_omforsoket_vantar_fem_minuter`, `test_kon_nere_ger_503`, `test_kon_nere_registrerar_inte_ordern` · M4, M11 |
| **IFK2** Samma order skapas aldrig två gånger | H `test_dubblett_skapas_inte_igen` · E `test_dubblett_laggs_inte_pa_kon_igen`, `test_dubblett_i_erp_raknas_som_klar`, `test_dubblett_i_erp_sparar_befintligt_order_id` · M2, M9 |
| **IFK3** Inga personuppgifter i klartext i loggar | E `test_epost_loggas_inte`, `test_epost_maskas_i_meddelandet`, `test_kansliga_falt_maskas_helt`, `test_epost_maskas_aven_i_felmeddelanden`, `test_order_id_och_sku_maskas_inte` · M7 |
| **IFK4** Bara ordrar med verifierad signatur tas emot | H `test_falsk_signatur_avvisas` · E `test_ratt_signatur_godkanns`, `test_fel_signatur_avvisas`, `test_andrad_body_avvisas`, `test_saknad_signatur_avvisas`, `test_tom_hemlighet_avvisar_allt`, `test_ogiltig_signatur_ger_401_och_inget_pa_kon`, `test_saknad_signatur_ger_401` · M1 |
| **IFK5** Inga hemligheter i koden eller repot | M8 |
| **IFK6** Bara nödvändiga personuppgifter förs över | E `test_inga_personuppgifter_fors_over`, `test_personuppgifter_tas_bort`, `test_mappningen_ger_samma_resultat_efter_minimering`, `test_gastorder_utan_kund`, `test_giltig_order_laggs_pa_kon` (kontrollerar kön) · H `test_order_kommer_fram_till_erp` (kontrollerar `customer_ref`) · M7 |
| **IFK7** Egna data och loggar rensas efter 30 dagar | E `test_statusrader_aldre_an_30_dagar_rensas`, `test_felko_meddelanden_aldre_an_30_dagar_rensas` · M10 |
| **IFK8** Order kan följas i loggarna med korrelations-ID | E `test_giltig_order_laggs_pa_kon` (ID följer med på kön), `test_varje_rad_ar_json_med_grundfalt`, `test_extra_blir_egna_falt` · M7 |
| **IFK9** Hela lösningen startar med ett kommando | H: hela helhetstestet startar systemet med `docker compose up` i en tom miljö vid varje push · M11 |

Alla krav har minst ett test.

## 5. Manuella tester

| ID | Test | Steg | Förväntat resultat | Resultat |
|---|---|---|---|---|
| **M1** | Riktig webhook från Shopify | Shopify admin → Inställningar → Aviseringar → Webhooks → ⋯ → Skicka test. | Integrationen svarar 200 och loggar "Order mottagen". Signaturen godkänns med den riktiga hemligheten. | ✅ 2026-11-25 |
| **M2** | Många webhooks samtidigt | Skicka 30 webhooks samtidigt, varav 10 dubbletter. | 20 ordrar `klar`, 0 fel, inga dubbletter i affärssystemet. | ✅ 2026-11-25 |
| **M3** | Lagersynk till riktiga Shopify | Ändra saldo i mini-ERP:t via `PUT /articles/{sku}/stock` på http://localhost:8001/docs. Vänta högst 10 minuter. | Samma saldo syns i Shopify under Produkter → Lager. Bara den ändrade artikeln uppdateras. | ✅ 2026-11-30 (hoodie 15 → 22, jeansjacka 3 → 10) |
| **M4** | Affärssystemet nere en längre stund | Väntetider 15, 30 och 45 s. Stäng av mini-ERP:t (`ERP_FAILURE_MODE=down`), skicka två ordrar, starta ERP:t efter en stund. Kör om ordern som hamnat i felkön. | Första ordern ger upp efter 3 omförsök och hamnar i felkön med larm. Den andra kommer fram när ERP:t är uppe. Omkörningen lyckas. | ✅ 2026-11-30 |
| **M5** | Larm till chatt | Sätt `ALERT_WEBHOOK_URL` till en testmottagare och skicka en order med okänd SKU. | Ett meddelande med ordernummer, orsak, korrelations-ID och länk till översikten kommer fram. Ingen e-post finns i meddelandet. | ✅ 2026-11-30 (testmottagare, inte riktig chatt) |
| **M6** | Översiktssidan | Öppna http://localhost:8000/oversikt och logga in. | Siffror för senaste dygnet, felkön med orsak och Kör om-knappar, de senaste ordrarna och köernas storlek. Fel lösenord ger 401. | ✅ 2026-11-30 |
| **M7** | Personuppgifter genom hela flödet | Skicka en order med e-post, namn och adress. Titta på meddelandet på kön och sök i alla loggar. | Kön innehåller bara artiklar, priser och kund-ID. 0 träffar på e-post eller namn i loggarna. Ordern har samma korrelations-ID i webhookens och workerns loggar. | ✅ 2026-11-30 |
| **M8** | Hemligheter i repot | `git log --all -p` och sök efter nycklar och lösenord. Kontrollera att `.env` aldrig committats. | Inga träffar. | ✅ 2026-11-30 |
| **M9** | Samtidiga anrop till affärssystemet | Skicka samma order 10 gånger samtidigt direkt till `POST /orders`. | En `201` och nio `409`. Saldot minskar med exakt 1. | ✅ 2026-11-30 |
| **M10** | Gallring | `docker compose exec cleanup python -m app.cleanup --once` | Loggraden "Gallring klar" med antal borttagna rader och meddelanden. | ✅ 2026-11-30 |
| **M11** | Omstart | Starta om Docker Desktop. | Alla containrar startar av sig själva och ordrar på kön behandlas. | ✅ 2026-11-30 |

## 6. Godkännande

- Alla enhetstester och helhetstestet ska vara gröna i GitHub Actions innan en ändring räknas som klar.
- Manuella tester görs om när det berör delen de testar, t.ex. M3 vid ändringar i lagersynken.
- En bugg som hittas ska få ett test som visar felet innan den rättas.

## 7. Risker och det som inte testas

| Område | Varför | Hur risken hanteras |
|---|---|---|
| Last över några hundra ordrar per dag | Ingen lasttestmiljö | M2 visar att samtidiga ordrar hanteras rätt. Kön jämnar ut toppar. |
| Lagersynk i GitHub Actions | Kräver en riktig Shopify-butik och hemligheter | Enhetstester med låtsas-Shopify och manuellt test M3. |
| Larm till en riktig chatt | Ingen chatt kopplad än | M5 med testmottagare. Slack och Discord läser samma meddelandeformat. |
| Shopify ändrar sitt API | Utanför vår kontroll | API-versionen är låst (2026-10). Uppdateras planerat. |
