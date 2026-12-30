#!/usr/bin/env python3
"""Report licenses whose install records show more recent installs than seats (possible sharing).

A licence is flagged when the number of distinct install hashes seen in the last --days days
is greater than its max_installs (default 1). Revoked licences are skipped.

Output: plain text by default, JSON with --json. It also lists refused licence files that apps reported.
Exit status: 0 when nothing is flagged,
1 when at least one licence is flagged or reported, 2 on a usage or storage error. The script does not
send email or Slack and does not revoke anything. Schedule it and pipe the output yourself.

Examples:
  python report_overused.py
  python report_overused.py --days 14 --json > overused.json
  python report_overused.py --firestore-project my-project --application QuellDAP
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.storage import build_admin_storage  # noqa: E402  (also loads .env)

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=timezone.utc)


def find_overused(store, days: int = 30, now: datetime | None = None, application: str | None = None) -> list[dict]:
    """Return one entry per flagged licence, sorted by license_id."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    flagged = []
    for lic in store.list_licenses(application=application):
        if lic.get("status") == "revoked":
            continue
        seats = int(lic.get("max_installs", 1))
        recent = [rec for rec in store.list_installs(lic["license_id"])
                  if parse_time(rec["last_seen"]) >= cutoff]
        if len(recent) <= seats:
            continue
        recent.sort(key=lambda rec: rec["last_seen"], reverse=True)
        flagged.append({
            "license_id": lic["license_id"],
            "customer": lic.get("customer", ""),
            "application": lic.get("application", ""),
            "max_installs": seats,
            "recent_installs": len(recent),
            "installs": [{"install_hash": rec["install_hash"], "first_seen": rec.get("first_seen", ""),
                          "last_seen": rec["last_seen"], "fingerprint_hash": rec.get("fingerprint_hash")}
                         for rec in recent],
        })
    return sorted(flagged, key=lambda item: item["license_id"])


def find_rejected(store, days: int = 30, now: datetime | None = None, application: str | None = None) -> list[dict]:
    """Licences with a refused (badly signed) file reported in the window. Revoked ones are included."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    found = []
    for lic in store.list_licenses(application=application):
        recent = [r for r in store.list_reports(lic["license_id"]) if parse_time(r["last_reported"]) >= cutoff]
        if recent:
            found.append({"license_id": lic["license_id"], "customer": lic.get("customer", ""),
                          "reports": sorted(recent, key=lambda r: r["last_reported"], reverse=True)})
    return sorted(found, key=lambda item: item["license_id"])


def format_rejected(rejected: list[dict]) -> str:
    if not rejected:
        return ""
    lines = ["", "Refused licence files reported (a tip-off, not proof: a damaged file looks the same as a forged one):"]
    for item in rejected:
        lines.append(f"{item['license_id']}  {item['customer']}")
        for r in item["reports"]:
            lines.append(f"    {r['install_hash']}  {r['reason']}  {r['count']}x  last {r['last_reported']}")
    return "\n".join(lines) + "\n"


def format_text(flagged: list[dict], days: int, checked_at: str) -> str:
    if not flagged:
        return f"No licence is over its seat limit (last {days} days, checked {checked_at})."
    lines = [f"{len(flagged)} licence(s) over their seat limit (last {days} days, checked {checked_at}):", ""]
    for item in flagged:
        lines.append(f"{item['license_id']}  {item['customer']}  ({item['application'] or 'no application'})")
        lines.append(f"  seats: {item['max_installs']}  distinct installs seen: {item['recent_installs']}")
        for rec in item["installs"]:
            lines.append(f"    {rec['install_hash']}  first {rec['first_seen']}  last {rec['last_seen']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def parse_args(argv):
    p = argparse.ArgumentParser(description="List licences with more recent installs than seats.")
    backend = p.add_mutually_exclusive_group()
    backend.add_argument("--firestore-project", help="Google Cloud project ID (Firestore backend).")
    backend.add_argument("--json-path", help="License JSON file (JSON backend, local use).")
    p.add_argument("--days", type=int, default=30, help="Look back this many days. Default 30.")
    p.add_argument("--application", help="Only licences for this application.")
    p.add_argument("--json", action="store_true", help="Print JSON instead of plain text.")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.days < 1:
        print("error: --days must be at least 1", file=sys.stderr)
        return 2
    try:
        store = build_admin_storage(args.firestore_project, args.json_path)
        now = datetime.now(timezone.utc)
        flagged = find_overused(store, args.days, now, args.application)
        rejected = find_rejected(store, args.days, now, args.application)
    except Exception as e:  # report any storage or data problem as a usage error
        print(f"error: {e}", file=sys.stderr)
        return 2
    checked_at = now.strftime(TIME_FORMAT)
    if args.json:
        print(json.dumps({"days": args.days, "checked_at": checked_at, "flagged": flagged, "rejected": rejected}, indent=2))
    else:
        sys.stdout.write(format_text(flagged, args.days, checked_at).rstrip("\n") + "\n" + format_rejected(rejected))
    return 1 if flagged or rejected else 0


if __name__ == "__main__":
    sys.exit(main())
