"""Loggning: en JSON-rad per händelse (IFK8), med personuppgifter maskade (IFK3).

Användning:

    log = setup_logging("worker")
    log.info("Order klar", extra={"correlation_id": cid, "shopify_order_id": oid})

ger

    {"time": "2026-11-30T13:48:44.982Z", "level": "INFO", "service": "worker",
     "message": "Order klar", "correlation_id": "…", "shopify_order_id": "…"}

Fälten i extra blir egna fält i JSON-raden. Då kan man söka på dem i ett loggverktyg,
t.ex. alla rader med ett visst correlation_id, och följa en order genom hela flödet.

Maskningen är ett skyddsnät. Huvudregeln är fortfarande att aldrig logga personuppgifter.
"""

import json
import logging
import re
import sys
from datetime import datetime, timezone

# Fält som aldrig får loggas i klartext, oavsett värde
SENSITIVE_KEYS = {"email", "name", "first_name", "last_name", "phone", "address",
                  "address1", "address2", "customer", "billing_address", "shipping_address"}

# anna.andersson@example.com → a***@example.com
EMAIL = re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+-]*@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")

# Fält som finns på alla loggposter. Allt annat på posten har kommit via extra.
# (color_message är uvicorns färgkodade kopia av meddelandet, som inte behövs.)
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName", "color_message"}


def mask(value):
    """Maskar e-postadresser i text och känsliga fält i dict:ar och listor."""
    if isinstance(value, str):
        return EMAIL.sub(r"\1***@\2", value)
    if isinstance(value, dict):
        return {k: "***" if str(k).lower() in SENSITIVE_KEYS else mask(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds")
                    .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "message": mask(record.getMessage()),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD and not key.startswith("_"):
                entry[key] = "***" if key.lower() in SENSITIVE_KEYS else mask(value)
        if record.exc_info:
            entry["error"] = mask(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(service: str) -> logging.Logger:
    """Gör så att allt som loggas i processen skrivs som JSON till stdout (där Docker läser loggarna)."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)

    # Bibliotek som pratar för mycket på INFO-nivå
    for noisy in ("pika", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # Webbservern (uvicorn) har egna loggformat. Skicka dess rader vidare till vår JSON-hanterare.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True

    return logging.getLogger(service)
