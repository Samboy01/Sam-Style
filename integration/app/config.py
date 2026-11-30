"""Inställningar som läses från miljövariabler (se .env.example i projektroten)."""

import os

# Hemligheten som Shopify signerar webhooks med. Tom = alla webhooks avvisas.
SHOPIFY_WEBHOOK_SECRET = os.environ.get("SHOPIFY_WEBHOOK_SECRET", "")

# Shopify-appen (Dev Dashboard) för lagersynken
SHOPIFY_SHOP = os.environ.get("SHOPIFY_SHOP", "")
SHOPIFY_CLIENT_ID = os.environ.get("SHOPIFY_CLIENT_ID", "")
SHOPIFY_CLIENT_SECRET = os.environ.get("SHOPIFY_CLIENT_SECRET", "")
# Ifyllt på riktigt, inte tomt eller platshållarna från .env.example?
SHOPIFY_CONFIGURED = all(v and v not in ("byt-mig", "din-butik")
                         for v in (SHOPIFY_SHOP, SHOPIFY_CLIENT_ID, SHOPIFY_CLIENT_SECRET))

# Lagersynken: hur ofta den körs, och hur långt bakåt varje körning överlappar den förra
SYNC_INTERVAL_SECONDS = int(os.environ.get("SYNC_INTERVAL_SECONDS", "600"))
SYNC_OVERLAP_SECONDS = int(os.environ.get("SYNC_OVERLAP_SECONDS", "60"))

# Integrationens egen databas (statustabellen)
DATABASE_URL = os.environ.get("INTEGRATION_DATABASE_URL", "sqlite:///integration.db")

# Nyckel för att läsa status via /admin. Tom = /admin är avstängt.
ADMIN_API_KEY = os.environ.get("INTEGRATION_ADMIN_KEY", "")

# Kön
RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")

# Mini-ERP (används av workern)
ERP_URL = os.environ.get("ERP_URL", "http://localhost:8001")
ERP_API_KEY = os.environ.get("ERP_API_KEY", "")
ERP_TIMEOUT_SECONDS = float(os.environ.get("ERP_TIMEOUT_SECONDS", "10"))

# Omförsök vid tillfälliga fel: väntetider i sekunder, ett värde per försök.
# 60,300,900 = nytt försök efter 1, 5 och 15 minuter, sedan till felkön.
RETRY_DELAYS_SECONDS = [int(x) for x in os.environ.get("RETRY_DELAYS_SECONDS", "60,300,900").split(",") if x.strip()]

# Gallring (IFK7): hur länge integrationens egna data sparas, och hur ofta gallringen körs
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30"))
CLEANUP_INTERVAL_SECONDS = int(os.environ.get("CLEANUP_INTERVAL_SECONDS", "86400"))

# Larm (FK6): adress till en "incoming webhook" i t.ex. Slack, Teams eller Discord.
# Tom = larmet skrivs bara som en ERROR-rad i loggen.
ALERT_WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "")
# Länk till översiktssidan som skickas med i larmet
OVERVIEW_URL = os.environ.get("OVERVIEW_URL", "http://localhost:8000/oversikt")
