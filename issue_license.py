#!/usr/bin/env python3
"""Issue a signed license file (SPEC.md section 1).

Keep the private key out of git. Use --key-file for a local PEM, or --key-secret to read it
from your cloud secret store at run time. With neither flag, the key source comes from the
environment or .env (LICENSE_SIGNING_KEY_FILE, or LICENSE_SECRET_NAME + LICENSE_GCP_PROJECT);
see app/keysource.py.

Examples:
  python issue_license.py --customer "Example Ltd" --application QuellDAP --client-email ops@example.com \
      --plan gated --tier business --max-installs 2 --key-secret license-signing-key --project my-project
  python issue_license.py --customer "Example Ltd" --application QuellDAP --client-email ops@example.com \
      --plan gated --tier enterprise --features app-teams --key-file private.pem
"""
import argparse
import base64
import json
import os
import re
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402,F401  (loads the repo's .env, e.g. LICENSE_ISSUER_URL, without overriding real variables)
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.keysource import KeySourceError, describe, load_signing_key  # noqa: E402

PLANS = ("opensource", "subscription", "gated", "full")  # "full" is a legacy alias for "subscription"
PAID_DEFAULT_EXPIRY_DAYS = 365  # paid tiers (--tier business, premium, enterprise) default to one year


def canonical_bytes(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def load_key(args) -> Ed25519PrivateKey:
    try:
        return load_signing_key(args.key_file, args.key_secret, args.project)
    except KeySourceError as e:
        sys.exit(f"error: {e}")


def make_license_id() -> str:
    return "LIC-" + datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()


def parse_args():
    p = argparse.ArgumentParser(
        description="Issue a signed license file for a customer.",
        epilog="Key: --key-file or --key-secret. With neither, LICENSE_SIGNING_KEY_FILE or "
               "LICENSE_SECRET_NAME (default license-signing-key) from the environment or .env is used.",
    )
    p.add_argument("--customer", required=True, help="Customer name, shown in the license.")
    p.add_argument("--application", required=True, help="Application the license is for, e.g. QuellDAP.")
    p.add_argument("--client-email", required=True,
                   help="Contact email for the customer. Stored in the license store only, never in the license file.")
    p.add_argument("--client-phone", default="",
                   help="Optional contact phone. Stored in the license store only, never in the license file.")
    p.add_argument("--firestore-project",
                   help="Also register the license in this Firestore project (licenses collection).")
    p.add_argument("--json-path",
                   help="Also register the license in this JSON file (local use). Pick one backend.")
    p.add_argument("--plan", required=True, choices=PLANS, help="Licensing mode for this product.")
    p.add_argument("--features", default="", help="Comma-separated feature names (gated mode).")
    p.add_argument("--tier", default="", help="Tier from tiers.json (free, business, premium, enterprise). Adds its features to --features.")
    p.add_argument("--license-id", help="Optional ID. Default: LIC-<date>-<random>.")
    p.add_argument("--expires-days", type=int, help="Expire this many days after issue. Omit for perpetual.")
    p.add_argument("--kid", default=os.environ.get("LICENSE_KID") or "k1",
                   help="Key ID of the signing key (key rotation). Must match a key the app trusts. "
                        "Default: $LICENSE_KID, else k1.")
    p.add_argument("--max-installs", type=int, default=1,
                   help="How many installs this license covers (seat limit, enforced by the online check). Default 1.")
    p.add_argument("--expires-on", help="Expiry date, YYYY-MM-DD (UTC). Overrides --expires-days.")
    p.add_argument("--no-bind", action="store_true",
                   help="Do not bind the licence to machine fingerprints (paid plans are bound by default).")
    p.add_argument("--perpetual", action="store_true",
                   help="No expiry. Paid tiers otherwise expire after 365 days when no expiry option is given.")
    p.add_argument("--issuer-url", default=os.environ.get("LICENSE_ISSUER_URL", ""),
                   help="URL of the licensing server that issued this license, signed into the license as issuer_url. "
                        "Apps send the online check there. Must be https (http only for localhost). "
                        "Default: $LICENSE_ISSUER_URL. Omit for a license without an online check.")
    p.add_argument("--keylist", default="keylist.json",
                   help="Last signed key list (from sign_keylist.py). Warns if --kid is not in it. Default keylist.json.")
    key = p.add_mutually_exclusive_group()
    key.add_argument("--key-file", help="Path to the Ed25519 private key PEM. Keep it out of git.")
    key.add_argument("--key-secret", help="Secret name holding the PEM (Google Secret Manager by default; "
                     "LICENSE_KEY_SOURCE=aws or azure for the others).")
    p.add_argument("--project", help="Google Cloud project for the secret. Default: $LICENSE_GCP_PROJECT, "
                   "else $LICENSE_FIRESTORE_PROJECT.")
    p.add_argument("--out", help="Output path. Default: licenses/<application>/<license_id>.license.json")
    p.add_argument("--dry-run", action="store_true",
                   help="Print the payload and the output path, and write nothing (no file, no store).")
    args = p.parse_args()
    if args.plan == "full":
        print("warning: plan 'full' is now 'subscription'. Writing 'subscription'.", file=sys.stderr)
        args.plan = "subscription"
    args.issuer_url = args.issuer_url.strip().rstrip("/")
    if args.issuer_url and not valid_issuer_url(args.issuer_url):
        p.error("--issuer-url must be an https URL (http is allowed only for localhost)")
    return args


def tier_features(tier: str, features: str) -> list:
    """Explicit feature list: the features given, plus the tier's features from tiers.json.
    The license stores only feature names, so later edits to tiers.json never change issued licenses."""
    names = [f.strip() for f in features.split(",") if f.strip()]
    if tier:
        from tiers import resolve_tier
        names += resolve_tier(tier)
    return sorted(set(names))


def valid_issuer_url(url: str) -> bool:
    """Same rule as the verifiers: https, or http for localhost only."""
    from urllib.parse import urlparse
    parts = urlparse(url)
    if len(url) > 2048:
        return False
    if parts.scheme == "https":
        return bool(parts.hostname)
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")


def check_keylist(args) -> None:
    """Warn if the kid is not in the last signed key list, so apps can trust the license.
    Reads only the public list. The root key is never needed here."""
    if not os.path.exists(args.keylist):
        print(f"warning: no key list at {args.keylist}. Make sure apps trust kid {args.kid!r} "
              "before you send this license.", file=sys.stderr)
        return
    with open(args.keylist, encoding="utf-8") as f:
        payload = json.load(f).get("payload", {})
    if args.kid in payload.get("revoked", []):
        print(f"warning: kid {args.kid!r} is revoked in {args.keylist}. Licenses signed with it will not verify.",
              file=sys.stderr)
    elif args.kid not in payload.get("keys", {}):
        print(f"warning: kid {args.kid!r} is not in {args.keylist}. Sign and upload a new key list "
              "(sign_keylist.py) before sending this license.", file=sys.stderr)


def main():
    args = parse_args()
    check_keylist(args)
    print(f"signing key: {describe(args.key_file, args.key_secret, args.project)}, kid {args.kid}", file=sys.stderr)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {
        "v": 1,
        "license_id": args.license_id or make_license_id(),
        "customer": args.customer,
        "plan": args.plan,
        "features": tier_features(args.tier, args.features),
        "max_installs": args.max_installs,
        "issued_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if args.issuer_url:
        payload["issuer_url"] = args.issuer_url
    if args.max_installs < 1:
        sys.exit("error: --max-installs must be at least 1")

    if args.expires_on:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.expires_on):
            sys.exit("error: --expires-on must be YYYY-MM-DD")
        expires = datetime.strptime(args.expires_on, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        payload["expires_at"] = expires.strftime("%Y-%m-%dT%H:%M:%SZ")
    elif args.expires_days:
        payload["expires_at"] = (now + timedelta(days=args.expires_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif args.tier and args.tier != "free" and not args.perpetual:
        # Policy: paid tiers expire after a year unless the issuer asks for perpetual.
        payload["expires_at"] = (now + timedelta(days=PAID_DEFAULT_EXPIRY_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if args.plan == "gated" and not payload["features"]:
        print("warning: gated license has no features, so nothing can be unlocked", file=sys.stderr)

    signature = load_key(args).sign(canonical_bytes(payload))
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        print(f"contact (license store only): {args.client_email}" + (f", {args.client_phone}" if args.client_phone else ""))
        print("dry run: nothing written")
        return

    if args.out:
        out = args.out
    else:
        app_dir = re.sub(r"[^A-Za-z0-9._-]+", "-", args.application).strip("-") or "app"
        os.makedirs(os.path.join("licenses", app_dir), exist_ok=True)
        out = os.path.join("licenses", app_dir, f"{payload['license_id']}.license.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"kid": args.kid, "payload": payload, "signature": b64url(signature)}, f, indent=2)
        f.write("\n")
    print(f"wrote {out}")

    if args.firestore_project or args.json_path or os.environ.get("LICENSE_STORAGE"):
        register_license(args, payload)


def merge_reissued(existing: dict | None, doc: dict) -> tuple[dict, list[str]]:
    """The record to store when a licence is reissued under an existing ID.

    The new licence's details replace the old ones, but the approved machines (allowed_fingerprints) are kept,
    and a revoked licence stays revoked. Returns the record and a note for each thing that was kept.
    """
    if not existing:
        return doc, []
    merged = {**existing, **doc}
    notes = []
    if existing.get("allowed_fingerprints"):
        merged["allowed_fingerprints"] = list(existing["allowed_fingerprints"])
        notes.append(f"kept {len(merged['allowed_fingerprints'])} approved machine(s)")
    if existing.get("status") == "revoked":
        merged["status"] = "revoked"
        notes.append("kept the licence revoked; reinstate it on purpose with license_admin.py")
    return merged, notes


def register_license(args, payload: dict) -> None:
    """Create or update the license record (SPEC.md section 6). Works with any storage backend.

    Reissuing under an existing ID keeps its approved machines and its revoked status (see merge_reissued).
    """
    from app.storage import build_admin_storage

    store = build_admin_storage(args.firestore_project, args.json_path)
    doc = {
        "status": "active",
        "customer": payload["customer"],
        "application": args.application,
        "client_email": args.client_email,
        "client_phone": args.client_phone,
        "plan": payload["plan"],
        "features": payload["features"],
        "max_installs": payload["max_installs"],
        "issued_at": payload["issued_at"],
        "expires_at": payload.get("expires_at"),
        "issuer_url": payload.get("issuer_url"),
        # Paid plans are bound to one machine fingerprint per seat (SPEC.md section 5b). --no-bind turns it off.
        "bind_machine": payload["plan"] != "opensource" and not args.no_bind,
    }
    merged, notes = merge_reissued(store.get_license(payload["license_id"]), doc)
    store.put_license(payload["license_id"], merged)
    target = args.firestore_project and f"Firestore project {args.firestore_project}" or args.json_path or "the server's storage"
    print(f"registered {payload['license_id']} in {target}")
    for note in notes:
        print(f"  {note}")


if __name__ == "__main__":
    main()
