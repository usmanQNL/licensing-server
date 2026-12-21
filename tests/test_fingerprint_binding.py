"""Machine fingerprint binding (SPEC.md section 5b): first machine fills the seats, a new machine is
pending for 30 days, then blocked until an admin allows it."""
import importlib
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.storage import JsonStorage  # noqa: E402
import license_admin  # noqa: E402

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
FP_A = "fp-machine-AAAAAAAAAAAAAA"
FP_B = "fp-machine-BBBBBBBBBBBBBB"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = tmp_path / "key.pem"
    key.write_bytes(Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    monkeypatch.setenv("LICENSE_STORAGE", "json")
    monkeypatch.setenv("LICENSE_JSON_PATH", str(tmp_path / "data.json"))
    monkeypatch.setenv("LICENSE_SIGNING_KEY_PATH", str(key))
    import app.main as main
    main = importlib.reload(main)
    store = JsonStorage(str(tmp_path / "data.json"))
    store.put_license("BOUND", {"status": "active", "plan": "gated", "customer": "a", "max_installs": 1,
                                "bind_machine": True, "allowed_fingerprints": []})
    main.storage = store
    return main, store


def req(main, install="install-1", fingerprint=FP_A):
    return main.CheckRequest(license_id="BOUND", install_hash=install, fingerprint=fingerprint)


def lic_of(store):
    return store.get_license("BOUND")


def fp_hash(main, value):
    return main._token_hash(value)


def test_first_machine_fills_the_seat(env):
    main, store = env
    status, extra, fields = main._fingerprint_check(lic_of(store), req(main), None, NOW,
                                                    "2026-12-21T12:00:00Z")
    assert status == "active" and extra == {"fingerprint": "ok"}
    assert store.get_license("BOUND")["allowed_fingerprints"] == [fp_hash(main, FP_A)]


def test_new_machine_is_pending_then_blocked(env):
    main, store = env
    store.set_allowed_fingerprints("BOUND", [fp_hash(main, FP_A)])
    install = {"install_hash": "install-1", "fingerprint_hash": fp_hash(main, FP_A), "pending_since": None}
    status, extra, fields = main._fingerprint_check(lic_of(store), req(main, fingerprint=FP_B), install,
                                                    NOW, "2026-12-21T12:00:00Z")
    assert status == "active" and extra["fingerprint"] == "pending"
    assert extra["grace_until"] == "2027-01-20T12:00:00Z"
    later = NOW + timedelta(days=31)
    install = {"install_hash": "install-1", "fingerprint_hash": fp_hash(main, FP_B),
               "pending_since": "2026-12-21T12:00:00Z"}
    status, _, _ = main._fingerprint_check(lic_of(store), req(main, fingerprint=FP_B), install,
                                           later, later.strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert status == "fingerprint_blocked"


def test_allowed_machine_is_ok_and_missing_fingerprint_is_refused(env):
    main, store = env
    store.set_allowed_fingerprints("BOUND", [fp_hash(main, FP_A), fp_hash(main, FP_B)])
    status, extra, _ = main._fingerprint_check(lic_of(store), req(main, fingerprint=FP_B), None, NOW,
                                               "2026-12-21T12:00:00Z")
    assert status == "active" and extra == {"fingerprint": "ok"}
    lic = dict(lic_of(store), bind_machine=True)
    status, _, _ = main._fingerprint_check(lic, req(main, fingerprint=None), None, NOW, "2026-12-21T12:00:00Z")
    assert status == "fingerprint_required"


def test_unbound_licence_is_untouched(env):
    main, store = env
    lic = {"status": "active", "plan": "gated", "max_installs": 1, "bind_machine": False}
    status, extra, fields = main._fingerprint_check(lic, req(main, fingerprint=None), None, NOW,
                                                    "2026-12-21T12:00:00Z")
    assert (status, extra, fields) == ("active", None, None)


def test_allow_fingerprint_command_fills_or_replaces(env, tmp_path):
    main, store = env
    store.set_allowed_fingerprints("BOUND", [fp_hash(main, FP_A)])
    store.save_install("BOUND", "install-1", "2026-12-21T12:00:00Z")
    store.set_install_fields("BOUND", "install-1", {"fingerprint_hash": fp_hash(main, FP_B)})
    args = SimpleNamespace(dry_run=False, yes=True, replace=None)
    with pytest.raises(SystemExit):  # list is full: needs --replace
        license_admin.allow_fingerprint(store, "BOUND", fp_hash(main, FP_B), args)
    args.replace = fp_hash(main, FP_A)
    license_admin.allow_fingerprint(store, "BOUND", fp_hash(main, FP_B), args)
    assert store.get_license("BOUND")["allowed_fingerprints"] == [fp_hash(main, FP_B)]


def test_show_lists_installs_with_fingerprint_hash(env, tmp_path, monkeypatch, capsys):
    main, store = env
    store.save_install("BOUND", "install-1", "2026-12-21T12:00:00Z")
    store.set_install_fields("BOUND", "install-1", {"fingerprint_hash": fp_hash(main, FP_B),
                                                    "pending_since": "2026-12-21T12:00:00Z"})
    monkeypatch.setattr(sys, "argv", ["license_admin.py", "--json-path", str(tmp_path / "data.json"), "show", "BOUND"])
    license_admin.main()
    import json
    shown = json.loads(capsys.readouterr().out)
    assert shown["installs"] == [{"install_hash": "install-1", "first_seen": "2026-12-21T12:00:00Z",
                                  "last_seen": "2026-12-21T12:00:00Z", "fingerprint_hash": fp_hash(main, FP_B),
                                  "pending_since": "2026-12-21T12:00:00Z"}]
