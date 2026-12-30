"""Online license check server (SPEC.md sections 5 and 6)."""
import hashlib
import logging
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from .signing import load_private_key, sign_payload
from .storage import build_storage, now_iso

VALID_FOR = timedelta(days=int(os.environ.get("LICENSE_VALID_DAYS", "7")))
# This server's public URL, signed into every reply as issuer_url (SPEC.md section 5).
# Set it to the same value issue_license.py writes into licenses (--issuer-url). Unset: no issuer_url.
ISSUER_URL = os.environ.get("LICENSE_ISSUER_URL", "").strip().rstrip("/")
log = logging.getLogger("license-check")

app = FastAPI(title="License check", version="1")
storage = build_storage()

# Abuse protection. Limits are per instance and per client IP. For a hard global limit,
# add Cloud Armor (or your gateway's) rate limiting in front of the service as well.
RATE_LIMIT_PER_MIN = int(os.environ.get("LICENSE_RATE_LIMIT_PER_MIN", "60"))
MAX_BODY_BYTES = 2048
MAX_REPORTS_PER_LICENCE = 20
SWEEP_AT = 5000  # drop idle client entries when the table grows past this size
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    # Cloud Run appends the real client address to X-Forwarded-For, so the last entry is the
    # one the client can't forge. The first entry is whatever the client sent.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _sweep(now: float) -> None:
    for ip in list(_hits):
        hits = _hits[ip]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if not hits:
            del _hits[ip]


@app.middleware("http")
async def limit_abuse(request: Request, call_next):
    if request.method == "POST":
        length = request.headers.get("content-length")
        if length and int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "request too large"}, status_code=413)
        ip = _client_ip(request)
        now = time.monotonic()
        with _hits_lock:
            if len(_hits) > SWEEP_AT:
                _sweep(now)
            hits = _hits[ip]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= RATE_LIMIT_PER_MIN:
                log.warning("rate limited ip=%s", ip)
                return JSONResponse({"detail": "too many requests"}, status_code=429,
                                    headers={"Retry-After": "60"})
            hits.append(now)
    return await call_next(request)


def _signing_key():
    """Reads the key from LICENSE_SIGNING_KEY_PATH (file) or LICENSE_SIGNING_KEY (PEM text).
    Google Secret Manager support can be added here later without touching callers."""
    path = os.environ.get("LICENSE_SIGNING_KEY_PATH")
    if path:
        with open(path, "rb") as f:
            return load_private_key(f.read())
    pem = os.environ.get("LICENSE_SIGNING_KEY")
    if not pem:
        raise RuntimeError("no signing key configured")
    return load_private_key(pem.encode())


signing_key = None


class CheckRequest(BaseModel):
    license_id: str = Field(min_length=1, max_length=128)
    install_hash: str = Field(min_length=8, max_length=128)
    # Sent by the app on every check after the first. The server issued it on activation.
    install_token: str | None = Field(default=None, max_length=128)
    # Machine fingerprint hash from the app (a hash of the machine ID and hostname, never the raw values).
    # Required for paid plans. See SPEC.md section 5b.
    fingerprint: str | None = Field(default=None, min_length=16, max_length=128)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


PENDING_DAYS = timedelta(days=30)


def _fingerprint_check(lic: dict, req: "CheckRequest", install: dict | None, seen: datetime,
                       seen_iso: str) -> tuple[str, dict | None, dict | None]:
    """Return (status, extra reply fields, install fields to store) for a bound license's machine fingerprint.
    Only licences with bind_machine set (issued for paid plans by default) are checked.

    The first machine fills the license's seats in the allowed list. Any other fingerprint is pending
    for PENDING_DAYS, then blocked until an admin adds it to the allowed list (license_admin.py allow-fingerprint)."""
    if not lic.get("bind_machine"):
        return "active", None, None
    if not req.fingerprint:
        return "fingerprint_required", None, None
    fp = _token_hash(req.fingerprint)
    allowed = list(lic.get("allowed_fingerprints", []))
    if fp in allowed:
        return "active", {"fingerprint": "ok"}, {"fingerprint_hash": fp, "pending_since": None}
    if len(allowed) < int(lic.get("max_installs", 1)) and install is None:
        storage.set_allowed_fingerprints(req.license_id, allowed + [fp])
        return "active", {"fingerprint": "ok"}, {"fingerprint_hash": fp, "pending_since": None}
    if install is not None and install.get("fingerprint_hash") == fp and install.get("pending_since"):
        since = install["pending_since"]
    else:
        since = seen_iso
    since_dt = datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if seen - since_dt > PENDING_DAYS:
        return "fingerprint_blocked", None, {"fingerprint_hash": fp, "pending_since": since}
    grace_until = (since_dt + PENDING_DAYS).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "active", {"fingerprint": "pending", "grace_until": grace_until}, {"fingerprint_hash": fp, "pending_since": since}


@app.get("/v1/health")
def health():
    return {"ok": True}


@app.get("/v1/keys")
def keys():
    """Serves the signed key list (SPEC.md section 2a). The list is signed offline with the
    root key by sign_keylist.py. This server never holds the root key, so it only
    returns the file it was given, byte for byte, as the signed envelope."""
    path = os.environ.get("LICENSE_KEYLIST_PATH")
    if not path or not os.path.exists(path):
        return JSONResponse({"detail": "key list not configured"}, status_code=503)
    with open(path, "rb") as f:
        return Response(content=f.read(), media_type="application/json",
                        headers={"Cache-Control": "public, max-age=3600"})


@app.post("/v1/check")
def check(req: CheckRequest):
    global signing_key
    if signing_key is None:
        signing_key = _signing_key()

    seen = datetime.now(timezone.utc)
    seen_iso = seen.strftime("%Y-%m-%dT%H:%M:%SZ")
    lic = storage.get_license(req.license_id)
    max_installs = int((lic or {}).get("max_installs", 1))
    install = storage.get_install(req.license_id, req.install_hash) if lic else None
    issued_token = None

    if lic is None:
        status = "unknown"
    elif lic.get("status") == "revoked":
        status = "revoked"
    elif install is not None:
        # A known install must prove it holds the token it was given at activation.
        if req.install_token is None or install.get("token_hash") != _token_hash(req.install_token):
            return JSONResponse({"detail": "install token required or invalid"}, status_code=403)
        status = "active"
    elif storage.count_installs(req.license_id) >= max_installs:
        # Seat limit reached: this install does not hold one of the licensed seats.
        status = "limit_reached"
    else:
        # New install with a free seat: activate it and hand back its token once.
        status = "active"
        issued_token = secrets.token_urlsafe(32)

    extra, install_fields = None, None
    if status == "active":
        status, extra, install_fields = _fingerprint_check(lic, req, install, seen, seen_iso)
    if status == "active":
        token_hash = _token_hash(issued_token) if issued_token else None
        storage.save_install(req.license_id, req.install_hash, seen_iso, token_hash=token_hash)
        if install_fields:
            storage.set_install_fields(req.license_id, req.install_hash, install_fields)

    payload = {
        "v": 1,
        "license_id": req.license_id,
        "status": status,
        "max_installs": max_installs,
        "checked_at": seen_iso,
        "valid_until": (seen + VALID_FOR).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if ISSUER_URL:
        payload["issuer_url"] = ISSUER_URL
    if issued_token:
        payload["install_token"] = issued_token
    # Signed with the rest of the reply, so it can't be added or removed on the way. Apps that
    # don't know it treat the reply as an ordinary revoke.
    if status == "revoked" and lic.get("revoke_immediate"):
        payload["immediate"] = True
    if extra:
        payload.update(extra)
    return sign_payload(signing_key, payload, kid=os.environ.get("LICENSE_KID", "k1"))


class RejectedLicence(BaseModel):
    license_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    reason: str = Field(pattern=r"^(bad_signature|unknown_key)$")
    at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class ReportRequest(BaseModel):
    install_hash: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    rejected: list[RejectedLicence] = Field(min_length=1, max_length=5)


@app.post("/v1/report")
def report(req: ReportRequest):
    """An app reports licence files it refused because the signature did not check (SPEC.md section 5c).

    Anyone can call this, so it is only a tip-off: it changes nothing about a licence. Only IDs the
    store knows are kept, at most MAX_REPORTS_PER_LICENCE installs and reasons each, and no file."""
    seen = now_iso()
    for item in req.rejected:
        if storage.get_license(item.license_id) is None:
            continue
        key = hashlib.sha256(f"{req.install_hash}:{item.reason}".encode()).hexdigest()[:32]
        stored = {r["key"]: r for r in storage.list_reports(item.license_id)}
        if key not in stored and len(stored) >= MAX_REPORTS_PER_LICENCE:
            continue
        previous = stored.get(key, {})
        storage.save_report(item.license_id, key, {
            "install_hash": req.install_hash, "reason": item.reason, "attempted_at": item.at,
            "first_reported": previous.get("first_reported", seen), "last_reported": seen,
            "count": previous.get("count", 0) + 1,
        })
        log.warning("rejected licence reported license_id=%s reason=%s", item.license_id, item.reason)
    return {"ok": True}
