"""Reissuing a licence under an existing ID keeps its approved machines and its revoked status."""
import pathlib
import sys
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import issue_license  # noqa: E402

PAYLOAD = {"license_id": "LIC-1", "customer": "Acme", "plan": "gated", "features": ["standby"], "max_installs": 2,
           "issued_at": "2026-12-30T00:00:00Z", "expires_at": None, "issuer_url": None}


def _args(json_path):
    return SimpleNamespace(firestore_project=None, json_path=str(json_path), application="QuellDAP",
                           client_email="a@example.com", client_phone="", no_bind=False)


def test_reissue_keeps_approved_machines(tmp_path):
    from app.storage import build_admin_storage

    path = tmp_path / "data.json"
    store = build_admin_storage(None, str(path))
    store.put_license("LIC-1", {"status": "active", "allowed_fingerprints": ["abc", "def"], "customer": "Old", "max_installs": 1})
    issue_license.register_license(_args(path), PAYLOAD)
    got = build_admin_storage(None, str(path)).get_license("LIC-1")
    assert got["allowed_fingerprints"] == ["abc", "def"]
    assert got["features"] == ["standby"] and got["max_installs"] == 2 and got["customer"] == "Acme"


def test_reissue_keeps_a_revoked_licence_revoked(tmp_path):
    from app.storage import build_admin_storage

    path = tmp_path / "data.json"
    store = build_admin_storage(None, str(path))
    store.put_license("LIC-1", {"status": "revoked", "customer": "Old"})
    issue_license.register_license(_args(path), PAYLOAD)
    assert build_admin_storage(None, str(path)).get_license("LIC-1")["status"] == "revoked"


def test_new_licence_is_active(tmp_path):
    from app.storage import build_admin_storage

    path = tmp_path / "data.json"
    issue_license.register_license(_args(path), PAYLOAD)
    assert build_admin_storage(None, str(path)).get_license("LIC-1")["status"] == "active"


def test_merge_reports_what_it_kept():
    merged, notes = issue_license.merge_reissued({"status": "revoked", "allowed_fingerprints": ["x"]}, {"status": "active"})
    assert merged["status"] == "revoked" and merged["allowed_fingerprints"] == ["x"] and len(notes) == 2
