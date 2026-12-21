"""Regenerate verifiers/cases.json, the shared license fixtures every verifier must pass.

Run from the repo root:  python tests/make_cases.py
It signs every case with a new throwaway Ed25519 key and does not save the private key.
Add a case to CASES below, run this, then run every verifier's tests.
"""
import base64
import json
import pathlib

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOW = "2026-11-10T12:00:00Z"
BASE = {"v": 1, "license_id": "LIC-1", "customer": "Example", "issued_at": "2026-10-11T12:00:00Z"}
ISSUER = "https://licensing.example.com"
OTHER_ISSUER = "https://evil.example.net"

# Online replies checked against a license's issuer_url (SPEC.md section 5), at NOW.
# (name, license issuer_url, reply issuer_url, reply status, expect active)
ISSUER_CASES = [
    ("same_issuer", ISSUER, ISSUER, "active", True),
    ("same_issuer_trailing_slash", ISSUER, ISSUER + "/", "active", True),
    ("different_issuer", ISSUER, OTHER_ISSUER, "active", False),
    ("old_license_new_reply", None, ISSUER, "active", True),
    ("new_license_old_reply", ISSUER, None, "active", True),
    ("same_issuer_revoked", ISSUER, ISSUER, "revoked", False),
]

# Machine fingerprints (SPEC.md section 5b): (license_id, machine_id, hostname). The expected hash is
# computed here with hashlib, so each verifier's fingerprint_from is checked against it.
FINGERPRINT_INPUTS = [
    ("LIC-1", "4c4c4544-0051-3510-8052-b4c04f4e4b32", "WORKSTATION-07"),
    ("LIC-1", "  4c4c4544-0051-3510-8052-b4c04f4e4b32\n", " workstation-07 "),  # trimmed and lowercased: same hash
    ("LIC-2", "4c4c4544-0051-3510-8052-b4c04f4e4b32", "WORKSTATION-07"),  # another license: another hash
    ("LIC-1", "", "laptop"),  # no machine ID readable
]

# Replies for a machine-bound license (SPEC.md section 5b), at NOW: (name, status, extra fields, expect active)
FINGERPRINT_REPLIES = [
    ("fingerprint_ok", "active", {"fingerprint": "ok"}, True),
    ("fingerprint_pending", "active", {"fingerprint": "pending", "grace_until": "2026-12-10T11:00:00Z"}, True),
    ("fingerprint_required", "fingerprint_required", {}, False),
    ("fingerprint_blocked", "fingerprint_blocked", {}, False),
]

# (name, mode, payload changes, features_needed, expect). Times are relative to NOW:
# 2026-12-10 is in the future, 2026-11-05 is in the 14-day grace period, 2026-10-21 is past grace.
CASES = [
    ("full_valid", "full", {"plan": "full", "expires_at": "2026-12-10T12:00:00Z"}, None, True),
    ("full_grace", "full", {"plan": "full", "expires_at": "2026-11-05T12:00:00Z"}, None, True),
    ("full_expired", "full", {"plan": "full", "expires_at": "2026-10-21T12:00:00Z"}, None, False),
    ("plan_mismatch", "full", {"plan": "gated", "expires_at": "2026-12-10T12:00:00Z"}, None, False),
    ("tampered", "full", None, None, False),
    ("gated_has_feature", "gated", {"plan": "gated", "features": ["sso"]}, ["sso"], True),
    ("gated_missing_feature", "gated", {"plan": "gated", "features": ["hourly_sync"]}, ["sso"], False),
    ("gated_with_end_date_valid", "gated", {"plan": "gated", "features": ["sso"], "expires_at": "2026-12-10T12:00:00Z"}, ["sso"], True),
    ("gated_with_end_date_grace", "gated", {"plan": "gated", "features": ["sso"], "expires_at": "2026-11-05T12:00:00Z"}, ["sso"], True),
    ("gated_with_end_date_expired", "gated", {"plan": "gated", "features": ["sso"], "expires_at": "2026-10-21T12:00:00Z"}, ["sso"], False),
    ("unsupported_version", "opensource", {"v": 2, "plan": "opensource"}, None, False),
    # issuer_url is optional. Licenses with it verify the same way; editing it breaks the signature.
    ("subscription_with_issuer_url", "subscription", {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z", "issuer_url": ISSUER}, None, True),
    ("issuer_url_tampered", "subscription", None, None, False),
    ("garbage", "full", None, None, False),
]


# One verdict per case, from check_license() (all verifiers). Times are fixed inputs; NOW is the clock.
# license: payload changes to BASE. reply: fields of a signed /v1/check reply, or None for no reply.
# reply_license_id: the license the reply is for (default LIC-1). checked_at / licence_date / last_seen:
# optional times. expect: valid_for_paid_features, state, and days_left when the window applies.
STATUS_CASES = [
    {"name": "ok_checked_recently", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": None,
     "checked_at": "2026-11-09T12:00:00Z", "expect": {"valid": True, "state": "ok", "days_left": 29}},
    {"name": "ok_active_reply", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": {"status": "active"},
     "checked_at": "2026-11-09T12:00:00Z", "expect": {"valid": True, "state": "ok", "days_left": 29}},
    {"name": "window_counts_from_last_checkin", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": None,
     "checked_at": "2026-10-20T12:00:00Z", "expect": {"valid": True, "state": "ok", "days_left": 9}},
    {"name": "pending_fingerprint", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"},
     "reply": {"status": "active", "fingerprint": "pending", "grace_until": "2026-12-10T11:00:00Z"},
     "checked_at": "2026-11-09T12:00:00Z", "expect": {"valid": True, "state": "pending", "days_left": 29}},
    {"name": "blocked_fingerprint", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"},
     "reply": {"status": "fingerprint_blocked"}, "checked_at": "2026-11-09T12:00:00Z",
     "expect": {"valid": False, "state": "blocked"}},
    {"name": "blocked_revoked", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": {"status": "revoked"},
     "checked_at": "2026-11-09T12:00:00Z", "expect": {"valid": False, "state": "blocked"}},
    {"name": "reply_for_other_licence_is_ignored", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": {"status": "revoked"},
     "reply_license_id": "LIC-OTHER", "checked_at": "2026-11-09T12:00:00Z",
     "expect": {"valid": True, "state": "ok", "days_left": 29}},
    {"name": "offline_expired", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": None,
     "licence_date": "2026-10-01T12:00:00Z", "expect": {"valid": False, "state": "offline_expired"}},
    {"name": "licence_expired", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-10-21T12:00:00Z"}, "reply": None,
     "checked_at": "2026-11-09T12:00:00Z", "expect": {"valid": False, "state": "expired"}},
    {"name": "clock_moved_back", "mode": "subscription",
     "license": {"plan": "subscription", "expires_at": "2026-12-10T12:00:00Z"}, "reply": None,
     "checked_at": "2026-11-09T12:00:00Z", "last_seen": "2026-11-11T12:00:00Z",
     "expect": {"valid": False, "state": "clock"}},
    {"name": "opensource_has_no_window", "mode": "opensource",
     "license": {"plan": "opensource"}, "reply": None, "licence_date": "2026-01-01T12:00:00Z",
     "expect": {"valid": True, "state": "ok"}},
]


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def main():
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def signed(payload):
        sig = base64.urlsafe_b64encode(key.sign(canonical(payload))).rstrip(b"=").decode()
        return {"payload": payload, "signature": sig}

    out = []
    for name, mode, changes, needed, expect in CASES:
        if name == "garbage":
            text = "not json"
        elif name == "tampered":
            # The signature of a valid subscription license, over a payload changed to opensource.
            doc = signed({**BASE, "plan": "full", "expires_at": "2026-12-10T12:00:00Z"})
            doc["payload"]["plan"] = "opensource"
            text = json.dumps(doc)
        elif name == "issuer_url_tampered":
            # A valid license whose issuer_url was edited to point at another server.
            doc = signed({**BASE, "plan": "subscription", "expires_at": "2026-12-10T12:00:00Z", "issuer_url": ISSUER})
            doc["payload"]["issuer_url"] = OTHER_ISSUER
            text = json.dumps(doc)
        else:
            text = json.dumps(signed({**BASE, **changes}))
        case = {"name": name, "mode": mode}
        if needed:
            case["features_needed"] = needed
        case.update({"license": text, "expect": expect})
        out.append(case)

    issuer_cases = []
    for name, lic_issuer, reply_issuer, status, expect in ISSUER_CASES:
        reply = {"v": 1, "license_id": "LIC-1", "status": status, "max_installs": 1,
                 "checked_at": "2026-11-10T11:00:00Z", "valid_until": "2026-11-17T11:00:00Z"}
        if reply_issuer:
            reply["issuer_url"] = reply_issuer
        issuer_cases.append({"name": name, "license_id": "LIC-1", "license_issuer_url": lic_issuer,
                             "reply": json.dumps(signed(reply)), "expect_active": expect})

    import hashlib
    fingerprint_cases = []
    for license_id, machine_id, hostname in FINGERPRINT_INPUTS:
        text = "\n".join(["licensing-fp-v1", license_id, machine_id.strip(), hostname.strip().lower()])
        fingerprint_cases.append({"license_id": license_id, "machine_id": machine_id, "hostname": hostname,
                                  "fingerprint": hashlib.sha256(text.encode("utf-8")).hexdigest()})

    fingerprint_replies = []
    for name, status, extra, expect in FINGERPRINT_REPLIES:
        reply = {"v": 1, "license_id": "LIC-1", "status": status, "max_installs": 1,
                 "checked_at": "2026-11-10T11:00:00Z", "valid_until": "2026-11-17T11:00:00Z", **extra}
        fingerprint_replies.append({"name": name, "license_id": "LIC-1", "reply": json.dumps(signed(reply)),
                                    "expect_active": expect})

    status_cases = []
    for case in STATUS_CASES:
        license_text = json.dumps(signed({**BASE, **case["license"]}))
        item = {"name": case["name"], "mode": case["mode"], "license": license_text, "expect": case["expect"]}
        if case.get("reply") is not None:
            reply = {"v": 1, "license_id": case.get("reply_license_id", "LIC-1"), "status": case["reply"]["status"],
                     "max_installs": 1, "checked_at": "2026-11-10T11:00:00Z", "valid_until": "2026-11-17T11:00:00Z",
                     **{k: v for k, v in case["reply"].items() if k != "status"}}
            item["reply"] = json.dumps(signed(reply))
        for field in ("checked_at", "licence_date", "last_seen"):
            if field in case:
                item[field] = case[field]
        status_cases.append(item)

    path = ROOT / "verifiers" / "cases.json"
    path.write_text(json.dumps({"now": NOW, "public_key_pem": pem, "cases": out, "issuer_cases": issuer_cases,
                               "fingerprint_cases": fingerprint_cases, "fingerprint_replies": fingerprint_replies,
                               "status_cases": status_cases},
                               indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} license cases, {len(issuer_cases)} issuer cases, {len(fingerprint_cases)} fingerprint "
          f"cases, {len(fingerprint_replies)} fingerprint replies and {len(status_cases)} status cases to {path}")


if __name__ == "__main__":
    main()
