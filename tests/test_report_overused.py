"""Overuse report: flags licences whose recent distinct installs exceed their seats."""
import json
import pathlib
import subprocess
import sys
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.storage import JsonStorage  # noqa: E402
import report_overused as ro  # noqa: E402

NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)


def stamp(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_store(tmp_path):
    store = JsonStorage(str(tmp_path / "data.json"))
    store.put_license("OVER", {"status": "active", "application": "QD", "customer": "Acme", "max_installs": 1})
    store.save_install("OVER", "fp-a", stamp(5))
    store.save_install("OVER", "fp-b", stamp(2))
    store.save_install("OVER", "fp-b", stamp(0.5))  # same install again: still one fingerprint
    store.put_license("OK", {"status": "active", "application": "QD", "customer": "Beta", "max_installs": 2})
    store.save_install("OK", "fp-c", stamp(1))
    store.save_install("OK", "fp-d", stamp(3))
    store.put_license("STALE", {"status": "active", "application": "QD", "customer": "Old", "max_installs": 1})
    store.save_install("STALE", "fp-e", stamp(60))
    store.save_install("STALE", "fp-f", stamp(1))
    store.put_license("REV", {"status": "revoked", "application": "QD", "customer": "Rev", "max_installs": 1})
    store.save_install("REV", "fp-g", stamp(1))
    store.save_install("REV", "fp-h", stamp(1))
    return store


def test_flags_only_licences_over_seats_in_window(tmp_path):
    flagged = ro.find_overused(make_store(tmp_path), days=30, now=NOW)
    assert [f["license_id"] for f in flagged] == ["OVER"]
    item = flagged[0]
    assert item["recent_installs"] == 2 and item["max_installs"] == 1
    assert {rec["install_hash"] for rec in item["installs"]} == {"fp-a", "fp-b"}


def test_window_controls_which_installs_count(tmp_path):
    store = make_store(tmp_path)
    # With a 1-day window only fp-b is recent for OVER (fp-a was 5 days ago)
    assert [f["license_id"] for f in ro.find_overused(store, days=1, now=NOW)] == []
    # STALE has fp-f recently (1 day) and fp-e 60 days ago: one install in 30 days, not flagged
    assert "STALE" not in [f["license_id"] for f in ro.find_overused(store, days=30, now=NOW)]


def test_application_filter(tmp_path):
    store = make_store(tmp_path)
    assert ro.find_overused(store, days=30, now=NOW, application="Other") == []


def test_cli_text_and_exit_codes(tmp_path):
    make_store(tmp_path)
    data = str(tmp_path / "data.json")
    out = subprocess.run([sys.executable, str(ROOT / "report_overused.py"), "--json-path", data],
                         capture_output=True, text=True, cwd=str(tmp_path))
    assert out.returncode == 1
    assert "OVER" in out.stdout and "Acme" in out.stdout and "seats: 1" in out.stdout


def test_cli_json_output_and_clean_exit(tmp_path):
    store = JsonStorage(str(tmp_path / "clean.json"))
    store.put_license("A", {"status": "active", "max_installs": 1})
    store.save_install("A", "only", stamp(0))
    out = subprocess.run([sys.executable, str(ROOT / "report_overused.py"), "--json-path",
                          str(tmp_path / "clean.json"), "--json"], capture_output=True, text=True, cwd=str(tmp_path))
    assert out.returncode == 0
    body = json.loads(out.stdout)
    assert body["flagged"] == [] and body["days"] == 30


def test_bad_days_is_usage_error(tmp_path):
    out = subprocess.run([sys.executable, str(ROOT / "report_overused.py"), "--json-path",
                          str(tmp_path / "x.json"), "--days", "0"], capture_output=True, text=True, cwd=str(tmp_path))
    assert out.returncode == 2
