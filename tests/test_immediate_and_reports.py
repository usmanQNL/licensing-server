import importlib
import subprocess
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.storage import JsonStorage
from report_overused import find_rejected


@pytest.fixture
def server(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    path = str(tmp_path / "data.json")
    monkeypatch.setenv("LICENSE_SIGNING_KEY", key)
    monkeypatch.setenv("LICENSE_JSON_PATH", path)
    monkeypatch.setenv("LICENSE_STORAGE", "json")
    import app.main
    main = importlib.reload(app.main)
    main.storage.put_license("LIC-1", {"status": "active", "max_installs": 1, "customer": "Acme"})
    return TestClient(main.app), main.storage, path


def admin(path, *args):
    return subprocess.run([sys.executable, "license_admin.py", "--json-path", path, *args],
                          capture_output=True, text=True)


def check(client):
    return client.post("/v1/check", json={"license_id": "LIC-1", "install_hash": "install-0001"}).json()["payload"]


def test_immediate_revoke_is_signed_into_the_reply_and_can_be_undone(server):
    client, store, path = server
    assert admin(path, "revoke", "LIC-1", "--immediate", "--yes").returncode != 0  # needs a reason
    assert admin(path, "revoke", "LIC-1", "--immediate", "--reason", "forged", "--yes").returncode == 0
    assert check(client)["immediate"] is True
    assert store.get_license("LIC-1")["revoke_reason"] == "forged"
    assert admin(path, "revoke", "LIC-1", "--yes").returncode == 0  # back to the normal notice period
    assert "immediate" not in check(client)
    assert admin(path, "reinstate", "LIC-1", "--yes").returncode == 0
    assert check(client)["status"] == "active"


def report(client, license_id="LIC-1", install="install-0001", reason="bad_signature"):
    return client.post("/v1/report", json={"install_hash": install, "rejected": [
        {"license_id": license_id, "reason": reason, "at": "2026-12-30T08:00:00Z"}]})


def test_reports_are_kept_for_known_licences_only_and_change_nothing(server):
    client, store, _ = server
    before = store.get_license("LIC-1")
    assert report(client).status_code == 200
    assert report(client).status_code == 200
    assert report(client, license_id="LIC-NOPE").status_code == 200
    assert [r["count"] for r in store.list_reports("LIC-1")] == [2]
    assert store.list_reports("LIC-NOPE") == []
    assert store.get_license("LIC-1") == before
    assert find_rejected(store)[0]["customer"] == "Acme"
    store.delete_license("LIC-1")
    assert store.list_reports("LIC-1") == []


def test_reports_are_limited(server):
    client, store, _ = server
    for i in range(25):
        report(client, install=f"install-{i:04d}")
    assert len(store.list_reports("LIC-1")) == 20
    assert report(client, reason="other").status_code == 422
    assert report(client, license_id="x" * 65).status_code == 422
