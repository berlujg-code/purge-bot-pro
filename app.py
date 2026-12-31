import os, json, re, sqlite3, time
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
DB = os.getenv("DATABASE_PATH", str(BASE / "purge_bot.sqlite3"))
VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", "")
ENABLE_REMOVALS = os.getenv("ENABLE_META_REMOVALS", "false").lower() == "true"

app = FastAPI(title="PURGE BOT PRO", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE.parent / "frontend"), name="static")

@app.get("/manifest.json")
def manifest():
    return JSONResponse(json.loads((BASE.parent / "frontend" / "manifest.json").read_text(encoding="utf-8")))

@app.get("/sw.js")
def service_worker():
    from fastapi.responses import FileResponse
    return FileResponse(BASE.parent / "frontend" / "sw.js", media_type="application/javascript")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at INTEGER,
            event_type TEXT, group_id TEXT, actor TEXT, details TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS moderation (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at INTEGER,
            group_id TEXT, sender TEXT, reason TEXT, excerpt TEXT,
            status TEXT DEFAULT 'pending'
        )""")
init_db()

def add_event(event_type, group_id="", actor="", details=""):
    with db() as con:
        con.execute("INSERT INTO events(created_at,event_type,group_id,actor,details) VALUES(?,?,?,?,?)",
                    (int(time.time()), event_type, group_id, actor, str(details)[:2000]))

def add_flag(group_id, sender, reason, excerpt):
    with db() as con:
        con.execute("INSERT INTO moderation(created_at,group_id,sender,reason,excerpt) VALUES(?,?,?,?,?)",
                    (int(time.time()), group_id, sender, reason, excerpt[:500]))

def detect_message(text: str):
    findings = []
    if len(re.findall(r"https?://|www\.", text, re.I)) >= 2:
        findings.append("Plusieurs liens dans un même message")
    if len(text) > 800 and len(re.findall(r"(.)\1{9,}", text)) > 0:
        findings.append("Répétition anormale de caractères")
    if len(text) > 1200:
        findings.append("Message très long")
    return findings

def walk(obj: Any):
    """Extract recognizable group/message fields without assuming one webhook shape."""
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from walk(value)

@app.get("/", response_class=HTMLResponse)
def home():
    html = (BASE.parent / "frontend" / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/manifest.json"', 'href="/manifest.json"')
    return html

@app.get("/api/health")
def health():
    with db() as con:
        events = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        pending = con.execute("SELECT COUNT(*) FROM moderation WHERE status='pending'").fetchone()[0]
    return {"ok": True, "events": events, "pending": pending, "removals_enabled": ENABLE_REMOVALS}

@app.get("/api/events")
def events():
    with db() as con:
        rows = con.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/moderation")
def moderation():
    with db() as con:
        rows = con.execute("SELECT * FROM moderation WHERE status='pending' ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]

@app.post("/api/moderation/{item_id}/approve")
def approve(item_id: int):
    # Approval is recorded for an administrator to review. A live removal adapter
    # must be explicitly configured for an eligible official Groups API account.
    with db() as con:
        cur = con.execute("UPDATE moderation SET status='approved' WHERE id=? AND status='pending'", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Alerte introuvable ou déjà traitée")
    add_event("moderation_approved", details=f"Alert #{item_id}; action humaine enregistrée, aucun retrait automatique.")
    return {"ok": True, "message": "Décision enregistrée. Aucun membre n'a été retiré par ce prototype."}

@app.post("/api/moderation/{item_id}/dismiss")
def dismiss(item_id: int):
    with db() as con:
        cur = con.execute("UPDATE moderation SET status='dismissed' WHERE id=? AND status='pending'", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Alerte introuvable ou déjà traitée")
    add_event("moderation_dismissed", details=f"Alert #{item_id}")
    return {"ok": True}

@app.get("/webhook")
def verify_webhook(request: Request):
    # Meta webhook verification uses hub.mode, hub.verify_token, hub.challenge.
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and VERIFY_TOKEN and q.get("hub.verify_token") == VERIFY_TOKEN:
        return int(q.get("hub.challenge", "0"))
    raise HTTPException(403, "Webhook verification failed")

@app.post("/webhook")
async def receive_webhook(request: Request):
    payload = await request.json()
    count = 0
    for item in walk(payload):
        group_id = str(item.get("group_id") or item.get("group") or "")
        event_type = str(item.get("type") or item.get("field") or item.get("event") or "webhook_event")
        actor = str(item.get("user") or item.get("wa_id") or item.get("participant") or "")
        # Record group participant/settings lifecycle events.
        if any(k in item for k in ("group_id", "participants", "join_request_id", "subject")):
            add_event(event_type, group_id, actor, json.dumps(item, ensure_ascii=False)[:1800])
            count += 1
        # Message text detection is only available when the configured webhook
        # legitimately supplies message bodies.
        msg = item.get("text")
        if isinstance(msg, dict):
            msg = msg.get("body", "")
        if isinstance(msg, str) and msg.strip():
            for reason in detect_message(msg):
                add_flag(group_id, actor, reason, msg)
                add_event("moderation_flag", group_id, actor, reason)
                count += 1
    return JSONResponse({"received": True, "records": count})

# Deliberately no arbitrary WhatsApp account/session control and no auto-purge route.
