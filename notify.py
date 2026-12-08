"""
notify.py - Push Notification Service
Handles web push (VAPID) and in-server WebSocket notification delivery.

VAPID keys: VAPID_PRIVATE_KEY (base64url) / VAPID_PUBLIC_KEY / VAPID_CLAIMS_SUB from the environment when set; otherwise made once at first start and kept in data/_portal/vapid_private.pem and vapid_public.txt (outside the image, so a rebuild keeps every device's subscription working). Removing those two files makes new keys: every device then has to turn notifications on again.
Delivery path: a push is end-to-end encrypted to the device, but it travels through the push service of the device's browser (Google's for Chrome and Android, Mozilla's for Firefox, Apple's for Safari); those services see when and to which device, not what. The WebSocket path needs no outside service but reaches only pages that are open.
PushSubscription rows are owned by username. One user may have multiple subscriptions (phone, laptop, etc.). Dead endpoints (404/410) are pruned on each send rather than on a schedule.
WebSocket delivery runs alongside push: an open page shows it in the page; the device's own notification comes from the push.
Routes registered here are included by main.py via notify_router.
"""

import json
import os
import base64
import logging
import pathlib
from typing import Optional
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import Column, Integer, String, JSON, Text
from sqlalchemy.orm import Session
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from .database import Base, engine, get_db, SessionLocal
from .auth import get_current_user
from pywebpush import webpush, WebPushException
from .ws_manager import manager as _ws_manager

logger = logging.getLogger("notify")

# --- Config ---

KEY_DIR = pathlib.Path("./data/_portal")
VAPID_CLAIMS = {"sub": os.getenv("VAPID_CLAIMS_SUB", "mailto:admin@localhost")}   # who sends (push services may contact this address about abuse); set VAPID_CLAIMS_SUB to a real address or https URL of the portal
LAST_ERRORS: list = []   # the latest push failures (endpoint host and the push service's own answer), shown by /push/test and the control panel

def _b64(b: bytes) -> str: return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def _keys() -> tuple:
    """(Vapid, public key for browsers): from the environment, else from data/_portal (migrating from data/_core if present)."""
    if env := os.getenv("VAPID_PRIVATE_KEY", "").strip(): v = Vapid.from_string(private_key=env)
    else:
        pem = KEY_DIR / "vapid_private.pem"
        old_pem = pathlib.Path("./data/_core/vapid_private.pem")
        if not pem.exists() and old_pem.exists():
            KEY_DIR.mkdir(parents=True, exist_ok=True)
            pem.write_bytes(old_pem.read_bytes())
            os.chmod(pem, 0o600)
        if not pem.exists():
            KEY_DIR.mkdir(parents=True, exist_ok=True)
            (v := Vapid()).generate_keys()
            v.save_key(str(pem))
            os.chmod(pem, 0o600)
            logger.warning("Push notifications: made new VAPID keys in %s", KEY_DIR)
        v = Vapid.from_file(private_key_file=str(pem))
    pub = os.getenv("VAPID_PUBLIC_KEY", "").strip() or _b64(v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    (KEY_DIR / "vapid_public.txt").write_text(pub + "\n")
    return v, pub

VAPID, VAPID_PUBLIC = _keys()
PUSH_ENABLED = True

# --- Model ---

class PushSubscription(Base):
    """One row per browser push subscription endpoint. A user may have several."""
    __tablename__ = "push_subscriptions"
    id       = Column(Integer, primary_key=True, index=True)
    username = Column(String, index=True, nullable=False)
    endpoint = Column(Text, unique=True, nullable=False)
    keys     = Column(JSON, nullable=False, default=dict)

# Ensure table exists (same pattern as ensure_db_column in database.py)
Base.metadata.create_all(bind=engine, tables=[PushSubscription.__table__], checkfirst=True)

# --- Core send functions ---

def _try_push(sub: PushSubscription, title: str, body: str, url: str = "/") -> bool:
    """One push. True when the subscription is dead (404/410: the device turned it off or the browser dropped it) and should be pruned; any other failure is kept in LAST_ERRORS and logged with the push service's own answer."""
    try:
        webpush(subscription_info={"endpoint": sub.endpoint, "keys": sub.keys}, data=json.dumps({"title": title, "body": body, "icon": "/static/icon-192.png", "url": url}), vapid_private_key=VAPID, vapid_claims=dict(VAPID_CLAIMS), ttl=86400)
        return False
    except WebPushException as e:
        code = e.response.status_code if e.response is not None else None
        if code in (404, 410): return True
        _failed(sub, f"""{code or ""} {e.response.text if e.response is not None else e}""".strip())
    except Exception as e: _failed(sub, f"{type(e).__name__}: {e}")
    return False

def _failed(sub: PushSubscription, why: str):
    host = sub.endpoint.split("/")[2] if sub.endpoint.count("/") > 2 else sub.endpoint
    LAST_ERRORS[:] = (LAST_ERRORS + [f"{sub.username} via {host}: {why}"])[-10:]
    logger.warning("Push to %s via %s failed: %s", sub.username, host, why)

async def send_push(username: str, title: str, body: str, url: str = "/") -> int:
    """Send push to all subscriptions for username. Prunes dead endpoints.
    Opens its own DB session - never accepts a caller's, since a module's injected
    `db` dependency may be bound to that module's own separate database engine."""
    if _ws_manager:
        try: await _ws_manager.send_personal_message({"type": "notification", "title": title, "body": body, "url": url}, username)
        except Exception as e: logger.debug("WS notify error for %s: %s", username, e)
    db = SessionLocal()
    try:
        subs = db.query(PushSubscription).filter(PushSubscription.username == username).all()
        if not subs: return 0
        dead = [s for s in subs if _try_push(s, title, body, url)]
        for s in dead: db.delete(s)
        if dead: db.commit()
        return len(subs) - len(dead)
    finally: db.close()

async def broadcast_push(title: str, body: str, url: str = "/", role_filter: Optional[str] = None) -> int:
    if _ws_manager:
        try: await _ws_manager.broadcast({"type": "notification", "title": title, "body": body, "url": url})
        except Exception as e: logger.debug("WS broadcast error: %s", e)
    db = SessionLocal()
    try:
        if role_filter:
            from .models import User as _User
            usernames = {u.username for u in db.query(_User).filter(_User.role == role_filter).all()}
            subs = db.query(PushSubscription).filter(PushSubscription.username.in_(usernames)).all()
        else:
            subs = db.query(PushSubscription).all()
        if not subs: return 0
        dead = [s for s in subs if _try_push(s, title, body, url)]
        for s in dead: db.delete(s)
        if dead: db.commit()
        return len(subs) - len(dead)
    finally: db.close()

# --- Router ---

router = APIRouter(tags=["notifications"])

@router.get("/vapid_public_key")
async def vapid_key(): return JSONResponse({"key": VAPID_PUBLIC, "enabled": PUSH_ENABLED}) #Returns the VAPID public key for the browser to register a push subscription.

@router.post("/push/subscribe", response_class=HTMLResponse)
async def push_subscribe(request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Register a browser push subscription endpoint for the current user."""
    try: body = await request.json()
    except Exception: return HTMLResponse("Invalid JSON", status_code=400)
    endpoint = body.get("endpoint", "").strip()
    if not endpoint: return HTMLResponse("Missing endpoint", status_code=400)
    existing = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).first()
    if not existing:
        db.add(PushSubscription(username=user.username, endpoint=endpoint, keys=body.get("keys", {})))
        db.commit()
    elif existing.username != user.username:
        # Endpoint migrated to a different user (re-registered browser) — update owner
        existing.username = user.username
        existing.keys = body.get("keys", existing.keys)
        db.commit()
    return HTMLResponse("OK")

@router.post("/push/unsubscribe", response_class=HTMLResponse)
async def push_unsubscribe(request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Remove a push subscription for the current user."""
    try: body = await request.json()
    except Exception: return HTMLResponse("Invalid JSON", status_code=400)
    endpoint = body.get("endpoint", "")
    deleted = (db.query(PushSubscription).filter(PushSubscription.username == user.username, PushSubscription.endpoint == endpoint).delete())
    if deleted: db.commit()
    return HTMLResponse("OK")

@router.get("/push/status", response_class=HTMLResponse)
async def push_status(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """How many active push subscriptions the current user has."""
    count = db.query(PushSubscription).filter(PushSubscription.username == user.username).count()
    return JSONResponse({"subscriptions": count, "push_enabled": PUSH_ENABLED})

@router.post("/push/test", response_class=HTMLResponse)
async def push_test(user=Depends(get_current_user)):
    """A test notification to every device of the current user that turned notifications on; answers what happened."""
    LAST_ERRORS.clear()
    n = await send_push(user.username, "Portal Server", "Notifications reach this device.", "/")
    why = " | ".join(LAST_ERRORS)
    return HTMLResponse(f"""Sent to {n} device(s).{" Failed: " + why if why else ""}{" No device has notifications on yet: turn them on here first." if not n and not why else ""}""")

