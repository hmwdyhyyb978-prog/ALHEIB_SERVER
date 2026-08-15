import os
import secrets
import sqlite3
import hashlib
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel

DB = os.environ.get("ALHEIB_DB", "alheib_licenses.db")
ADMIN_TOKEN = os.environ.get("ALHEIB_ADMIN_TOKEN", "CHANGE_THIS_ADMIN_TOKEN")

app = FastAPI(title="ALHEIB License Server")

def now():
    return datetime.now(timezone.utc)

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS licenses (
        code_hash TEXT PRIMARY KEY,
        code_last4 TEXT NOT NULL,
        days INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        activated_at TEXT,
        expires_at TEXT,
        device_id TEXT,
        status TEXT NOT NULL DEFAULT 'unused'
    )""")
    c.commit()
    return c

def hash_code(code):
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()

class CreateLicense(BaseModel):
    days: int
    count: int = 1

class Activate(BaseModel):
    code: str
    device_id: str

@app.get("/health")
def health():
    return {"ok": True, "service": "ALHEIB License Server"}

@app.post("/admin/licenses")
def create_licenses(req: CreateLicense, x_admin_token: str = Header(default="")):
    if x_admin_token != ADMIN_TOKEN:
        raise HTTPException(401, "Unauthorized")
    if req.days <= 0 or req.count <= 0 or req.count > 1000:
        raise HTTPException(400, "Invalid days/count")
    result = []
    c = db()
    for _ in range(req.count):
        raw = "ALH-" + "-".join(secrets.token_hex(3).upper() for _ in range(3))
        h = hash_code(raw)
        c.execute(
            "INSERT INTO licenses(code_hash,code_last4,days,created_at) VALUES(?,?,?,?)",
            (h, raw[-4:], req.days, now().isoformat())
        )
        result.append(raw)
    c.commit()
    c.close()
    return {"codes": result, "days": req.days}

@app.post("/activate")
def activate(req: Activate):
    code = req.code.strip().upper()
    device = req.device_id.strip()
    if not code or not device:
        raise HTTPException(400, "Missing code/device_id")

    c = db()
    row = c.execute("SELECT * FROM licenses WHERE code_hash=?", (hash_code(code),)).fetchone()
    if not row:
        c.close()
        raise HTTPException(404, "Invalid code")

    current = now()
    if row["status"] == "revoked":
        c.close()
        raise HTTPException(403, "License revoked")

    if row["expires_at"]:
        expires = datetime.fromisoformat(row["expires_at"])
        if current >= expires:
            c.execute("UPDATE licenses SET status='expired' WHERE code_hash=?", (row["code_hash"],))
            c.commit()
            c.close()
            raise HTTPException(403, "License expired")

    if row["device_id"] and row["device_id"] != device:
        c.close()
        raise HTTPException(403, "License is bound to another device")

    if not row["activated_at"]:
        activated = current
        expires = activated + timedelta(days=row["days"])
        c.execute("""UPDATE licenses
                     SET activated_at=?, expires_at=?, device_id=?, status='active'
                     WHERE code_hash=?""",
                  (activated.isoformat(), expires.isoformat(), device, row["code_hash"]))
        c.commit()
        row = c.execute("SELECT * FROM licenses WHERE code_hash=?", (row["code_hash"],)).fetchone()

    expires = datetime.fromisoformat(row["expires_at"])
    remaining = max(0, int((expires - current).total_seconds()))
    c.close()
    return {
        "valid": True,
        "status": "active",
        "expires_at": expires.isoformat(),
        "remaining_seconds": remaining
    }

@app.get("/license/status")
def license_status(code: str, device_id: str):
    return activate(Activate(code=code, device_id=device_id))

@app.post("/admin/revoke")
def revoke(code: str, x_admin_token: str = Header(default="")):
    if x_admin_token != ADMIN_TOKEN:
        raise HTTPException(401, "Unauthorized")
    c = db()
    cur = c.execute("UPDATE licenses SET status='revoked' WHERE code_hash=?", (hash_code(code),))
    c.commit()
    c.close()
    return {"revoked": cur.rowcount > 0}
