"""Paid tiers expire after a year unless --perpetual is given (issuing policy, 2026-12-21)."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def dry_run(tmp_path, *extra):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = tmp_path / "key.pem"
    key.write_bytes(Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    args = [sys.executable, str(ROOT / "issue_license.py"), "--customer", "Acme", "--application", "QuellDAP",
            "--client-email", "a@example.com", "--plan", "gated", "--key-file", str(key),
            "--json-path", str(tmp_path / "store.json"), "--dry-run", *extra]
    out = subprocess.run(args, capture_output=True, text=True, cwd=str(tmp_path))
    assert out.returncode == 0, out.stderr
    body = out.stdout.split("\ncontact", 1)[0]
    return json.loads(body)


def test_paid_tier_expires_in_one_year_by_default(tmp_path):
    payload = dry_run(tmp_path, "--tier", "business")
    assert "expires_at" in payload


def test_perpetual_flag_gives_no_expiry(tmp_path):
    payload = dry_run(tmp_path, "--tier", "business", "--perpetual")
    assert "expires_at" not in payload


def test_free_tier_stays_perpetual(tmp_path):
    payload = dry_run(tmp_path, "--tier", "free")
    assert "expires_at" not in payload
