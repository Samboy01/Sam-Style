"""Översiktssidan för förvaltaren (FK3, FK4, FK7): http://localhost:8000/oversikt

Visar hur många ordrar som gått bra och dåligt senaste dygnet, vad som ligger i köerna,
ordrar i felkön med orsak och en knapp för att köra om dem, och när lagersynken senast
gick igenom.

Inloggning: webbläsaren frågar efter användarnamn och lösenord (HTTP Basic).
Användarnamnet spelar ingen roll, lösenordet är INTEGRATION_ADMIN_KEY.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy import func, select

from . import broker, config
from . import status as order_status
from .db import SessionLocal
from .models import DONE, FAILED, OrderStatus, SyncState

log = logging.getLogger("integration")
router = APIRouter(tags=["Översikt"])
basic = HTTPBasic(realm="Sam-Style integration")
STOCKHOLM = ZoneInfo("Europe/Stockholm")


def require_login(credentials: HTTPBasicCredentials = Depends(basic)) -> None:
    if not config.ADMIN_API_KEY or not secrets.compare_digest(credentials.password.encode(),
                                                               config.ADMIN_API_KEY.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Fel lösenord",
                            headers={"WWW-Authenticate": 'Basic realm="Sam-Style integration"'})


def form_token() -> str:
    """Hemligt värde i omkörningsformuläret. Bevisar att knapptrycket kom från vår egen sida,
    så att en annan webbplats inte kan lura webbläsaren att köra om ordrar (CSRF)."""
    return hmac.new(config.ADMIN_API_KEY.encode(), b"oversikt-omkorning", hashlib.sha256).hexdigest()


def local_time(value: datetime | None) -> str:
    if value is None:
        return "–"
    if value.tzinfo is None:  # SQLite sparar utan tidszon
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(STOCKHOLM).strftime("%Y-%m-%d %H:%M")


def collect() -> dict:
    """Hämtar allt som sidan visar."""
    since = datetime.now(timezone.utc) - timedelta(days=1)
    with SessionLocal() as db:
        counts = dict(db.execute(
            select(OrderStatus.status, func.count()).where(OrderStatus.updated_at >= since)
            .group_by(OrderStatus.status)).all())
        failed = db.scalars(select(OrderStatus).where(OrderStatus.status == FAILED)
                            .order_by(OrderStatus.updated_at.desc()).limit(100)).all()
        latest = db.scalars(select(OrderStatus).order_by(OrderStatus.received_at.desc()).limit(20)).all()
        sync = db.get(SyncState, "stock")
    try:
        queues = broker.queue_counts()
    except Exception:
        log.warning("Översikt: kön är inte nåbar")
        queues = None
    return {"counts": counts, "failed": failed, "latest": latest, "queues": queues,
            "last_sync": sync.last_success_at if sync else None}


CSS = """
body{font-family:system-ui,sans-serif;margin:0;background:#f5f6f8;color:#1f2328}
header{background:#1f2328;color:#fff;padding:16px 32px}
header h1{margin:0;font-size:20px} header p{margin:4px 0 0;opacity:.7;font-size:13px}
main{padding:24px 32px;max-width:1200px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:24px}
.card{background:#fff;border-radius:8px;padding:14px 16px;box-shadow:0 1px 2px #0001}
.card .n{font-size:28px;font-weight:600} .card .l{font-size:13px;color:#59636e}
.ok .n{color:#1a7f37} .bad .n{color:#cf222e} .warn .n{color:#9a6700}
section{background:#fff;border-radius:8px;padding:16px 20px;margin-bottom:24px;box-shadow:0 1px 2px #0001}
h2{font-size:16px;margin:0 0 12px} table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid #eaeef2;vertical-align:top}
th{color:#59636e;font-weight:500} .reason{color:#cf222e}
.badge{padding:2px 8px;border-radius:10px;font-size:12px;background:#eaeef2}
.b-klar{background:#dafbe1;color:#1a7f37} .b-fel{background:#ffebe9;color:#cf222e}
.b-väntar{background:#fff8c5;color:#9a6700}
button{background:#1f2328;color:#fff;border:0;border-radius:6px;padding:6px 12px;cursor:pointer}
button.secondary{background:#fff;color:#1f2328;border:1px solid #d0d7de}
.msg{background:#ddf4ff;border-radius:8px;padding:10px 14px;margin-bottom:16px}
.empty{color:#59636e} code{font-size:12px;color:#59636e}
"""


def _card(label: str, value, cls: str = "") -> str:
    return f'<div class="card {cls}"><div class="n">{escape(str(value))}</div><div class="l">{label}</div></div>'


def _rerun_form(token: str, order_id: str | None = None, label: str = "Kör om") -> str:
    hidden = f'<input type="hidden" name="shopify_order_id" value="{escape(order_id)}">' if order_id else ""
    cls = "" if order_id else ' class="secondary"'
    return (f'<form method="post" action="/oversikt/kor-om" style="margin:0">'
            f'<input type="hidden" name="token" value="{escape(token)}">{hidden}<button{cls}>{label}</button></form>')


def render(data: dict, msg: str | None) -> str:
    c, q = data["counts"], data["queues"]
    token = form_token()

    dead = q[broker.DEAD] if q else "?"
    waiting = sum(v for k, v in q.items() if k.startswith(broker.RETRY_PREFIX)) if q else "?"
    cards = "".join([
        _card("Klara senaste dygnet", c.get(DONE, 0), "ok"),
        _card("Fel senaste dygnet", c.get(FAILED, 0), "bad" if c.get(FAILED) else ""),
        _card("I felkön just nu", dead, "bad" if dead not in (0, "?") else ""),
        _card("Väntar på omförsök", waiting, "warn" if waiting not in (0, "?") else ""),
        _card("Senaste lagersynk", local_time(data["last_sync"])),
    ])

    if data["failed"]:
        rows = "".join(
            f"<tr><td>{escape(r.shopify_order_no or '–')}<br><code>{escape(r.shopify_order_id)}</code></td>"
            f"<td class='reason'>{escape(r.last_error or '')}</td><td>{r.attempts}</td>"
            f"<td>{local_time(r.updated_at)}</td><td>{_rerun_form(token, r.shopify_order_id)}</td></tr>"
            for r in data["failed"])
        failed = (f"<table><tr><th>Order</th><th>Orsak</th><th>Försök</th><th>Senast</th><th></th></tr>"
                  f"{rows}</table><p>{_rerun_form(token, None, 'Kör om alla i felkön')}</p>")
    else:
        failed = '<p class="empty">Felkön är tom.</p>'

    latest = "".join(
        f"<tr><td>{escape(r.shopify_order_no or '–')}</td>"
        f"<td><span class='badge b-{escape(r.status)}'>{escape(r.status)}</span></td>"
        f"<td>{r.attempts}</td><td>{escape(str(r.erp_order_id or '–'))}</td>"
        f"<td>{local_time(r.received_at)}</td><td><code>{escape(r.correlation_id)}</code></td></tr>"
        for r in data["latest"])

    if q:
        queues = "".join(f"<tr><td><code>{escape(k)}</code></td><td>{v}</td></tr>" for k, v in q.items())
    else:
        queues = '<tr><td colspan="2" class="reason">Kön (RabbitMQ) svarar inte</td></tr>'

    notice = f'<div class="msg">{escape(msg)}</div>' if msg else ""
    now = datetime.now(STOCKHOLM).strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!doctype html><html lang="sv"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="30"><title>Översikt – Sam-Style integration</title>
<style>{CSS}</style></head><body>
<header><h1>Sam Bolaget · Orderintegration</h1><p>Uppdaterad {now} · laddas om var 30:e sekund</p></header>
<main>{notice}<div class="cards">{cards}</div>
<section><h2>Felkön – ordrar som inte kom fram till affärssystemet</h2>{failed}</section>
<section><h2>Senaste ordrarna</h2><table><tr><th>Order</th><th>Status</th><th>Försök</th>
<th>ERP-order</th><th>Mottagen</th><th>Korrelations-ID</th></tr>{latest}</table></section>
<section><h2>Köer just nu</h2><table><tr><th>Kö</th><th>Meddelanden</th></tr>{queues}</table></section>
</main></body></html>"""


@router.get("/oversikt", response_class=HTMLResponse, dependencies=[Depends(require_login)])
def overview(msg: str | None = Query(default=None, max_length=200)):
    """Översiktssidan."""
    return render(collect(), msg)


@router.post("/oversikt/kor-om", dependencies=[Depends(require_login)])
def overview_rerun(token: str = Form(...), shopify_order_id: str | None = Form(default=None)):
    """Knapparna "Kör om" på översiktssidan (FK4)."""
    if not secrets.compare_digest(token, form_token()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ogiltigt formulär")
    try:
        moved = broker.rerun_dead(shopify_order_id)
    except Exception:
        log.exception("Omkörning från översikten misslyckades")
        return _back("Kön svarar inte, försök igen om en stund")
    with SessionLocal() as db:
        for order_id in moved:
            order_status.mark_rerun(db, order_id)
    log.info("Omkörning från översikten", extra={"moved": len(moved), "shopify_order_ids": moved})
    return _back(f"{len(moved)} order(s) skickades tillbaka till kön" if moved else "Ingen order hittades i felkön")


def _back(message: str) -> RedirectResponse:
    return RedirectResponse(f"/oversikt?msg={quote(message)}", status.HTTP_303_SEE_OTHER)
