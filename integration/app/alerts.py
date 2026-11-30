"""Larm till förvaltaren (FK6) när en order hamnar i felkön.

Larmet skickas som ett meddelande till en chatt via en "incoming webhook"-adress
(ALERT_WEBHOOK_URL). Slack läser fältet "text" och Discord fältet "content", så vi
skickar båda. Ett larm som inte går att skicka får aldrig stoppa orderflödet: ordern
ligger ändå säkert i felkön och syns på översiktssidan.
"""

import logging

import httpx

from . import config
from .logs import mask

log = logging.getLogger("alerts")


def send_alert(title: str, details: dict) -> bool:
    """Skickar ett larm. Returnerar True om det kom fram."""
    if not config.ALERT_WEBHOOK_URL:
        return False
    lines = [f"🚨 {title}"] + [f"• {k}: {v}" for k, v in details.items() if v not in (None, "")]
    lines.append(f"Översikt: {config.OVERVIEW_URL}")
    text = mask("\n".join(lines))  # skyddsnät: inga e-postadresser i chatten
    try:
        response = httpx.post(config.ALERT_WEBHOOK_URL, json={"text": text, "content": text}, timeout=5)
        response.raise_for_status()
        return True
    except httpx.HTTPError as e:
        log.warning("Kunde inte skicka larm", extra={"reason": type(e).__name__})
        return False
