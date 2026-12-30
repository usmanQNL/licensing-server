#!/usr/bin/env python3
"""Manage licenses: list, show, revoke and reinstate (SPEC.md section 6).

Pick the backend with --firestore-project P (Firestore) or --json-path FILE (JSON file).
Any NoSQL database works by adding an adapter in app/storage.py.

Examples:
  python license_admin.py --firestore-project P list
  python license_admin.py --json-path dev-data.json show LIC-20261110-ABC123
  python license_admin.py --firestore-project P revoke LIC-20261110-ABC123

`revoke`, `reinstate` and `allow-fingerprint` ask for confirmation unless --yes is given. Add --dry-run to see what would change.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.storage import build_admin_storage  # noqa: E402


def set_status(store, license_id, status, args):
    doc = store.get_license(license_id)
    if doc is None:
        sys.exit(f"error: no license {license_id}")
    immediate = status == "revoked" and args.immediate
    if immediate and not args.reason:
        sys.exit("error: --immediate needs --reason, for your own records")
    print(f"{license_id}: {doc.get('status')} -> {status}" + (" (immediate: sign-ins stop with no notice period)" if immediate else ""))
    if args.dry_run:
        print("dry run: nothing changed")
        return
    if not args.yes:
        answer = input(f"Set {license_id} to {status}? [y/N] ").strip().lower()
        if answer != "y":
            sys.exit("cancelled")
    if status == "revoked":
        # A plain revoke after an immediate one goes back to the normal notice period.
        immediate = bool(args.immediate)
        store.put_license(license_id, {**doc, "status": status, "revoke_immediate": immediate,
                                       "revoke_reason": args.reason or ""})
    else:
        store.put_license(license_id, {**doc, "status": status, "revoke_immediate": False, "revoke_reason": ""})
    print("done. The next online check picks this up.")


def allow_fingerprint(store, license_id, fingerprint, args):
    """Add a checked-in machine fingerprint to a license's allowed list (SPEC.md section 5b)."""
    doc = store.get_license(license_id)
    if doc is None:
        sys.exit(f"error: no license {license_id}")
    allowed = list(doc.get("allowed_fingerprints", []))
    if fingerprint in allowed:
        print(f"{license_id}: that fingerprint is already allowed")
        return
    seen = {rec.get("fingerprint_hash") for rec in store.list_installs(license_id)}
    if fingerprint not in seen:
        sys.exit("error: that fingerprint has not checked in for this license. Copy it from the report or show output.")
    limit = int(doc.get("max_installs", 1))
    if len(allowed) >= limit:
        if not args.replace:
            sys.exit(f"error: the allowed list is full ({len(allowed)} of {limit}). Pass --replace FINGERPRINT to remove one.")
        if args.replace not in allowed:
            sys.exit("error: --replace is not on the allowed list")
        allowed.remove(args.replace)
    allowed.append(fingerprint)
    print(f"{license_id}: allow {fingerprint[:12]}...")
    if args.dry_run:
        print("dry run: nothing changed")
        return
    if not args.yes:
        answer = input("Allow this machine on the license? [y/N] ").strip().lower()
        if answer != "y":
            sys.exit("cancelled")
    store.set_allowed_fingerprints(license_id, allowed)
    print("done. The next online check picks this up.")


def main():
    p = argparse.ArgumentParser(description="Manage licenses.")
    backend = p.add_mutually_exclusive_group()
    backend.add_argument("--firestore-project", help="Google Cloud project ID (Firestore backend).")
    backend.add_argument("--json-path", help="License JSON file (JSON backend, local use).")
    p.add_argument("--dry-run", action="store_true", help="Show what would change, change nothing.")
    p.add_argument("--yes", action="store_true", help="Skip the confirmation prompt.")
    # The same flags after the command too, so "revoke LIC-... --yes" works as well as "--yes revoke LIC-...".
    flags = argparse.ArgumentParser(add_help=False)
    flags.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS)
    flags.add_argument("--yes", action="store_true", default=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command", required=True)
    ls = sub.add_parser("list", help="List licenses and their status.")
    ls.add_argument("--status", help="Only this status, e.g. active or revoked.")
    ls.add_argument("--application", help="Only this application.")
    sub.add_parser("show", help="Show one license.").add_argument("license_id")
    rv = sub.add_parser("revoke", help="Set status to revoked.", parents=[flags])
    rv.add_argument("license_id")
    rv.add_argument("--immediate", action="store_true",
                    help="For severe misuse: apps that support it stop sign-ins at the next check, with no notice period.")
    rv.add_argument("--reason", help="Why. Kept in the license store only. Required with --immediate.")
    sub.add_parser("reinstate", help="Set status back to active.", parents=[flags]).add_argument("license_id")
    af = sub.add_parser("allow-fingerprint", help="Allow a machine fingerprint on a license.", parents=[flags])
    af.add_argument("license_id")
    af.add_argument("fingerprint", help="The fingerprint hash, as the report shows it.")
    af.add_argument("--replace", help="Fingerprint to remove when the allowed list is full.")
    args = p.parse_args()

    store = build_admin_storage(args.firestore_project, args.json_path)
    if args.command == "allow-fingerprint":
        return allow_fingerprint(store, args.license_id, args.fingerprint, args)
    if args.command == "list":
        docs = store.list_licenses(status=args.status, application=args.application)
        if not docs:
            print("no licenses found")
            return
        print("license_id\tstatus\tplan\tapplication\tcustomer\texpires_at")
        for d in docs:
            print(f"{d['license_id']}\t{d.get('status')}\t{d.get('plan')}\t{d.get('application', '')}\t{d.get('customer', '')}\t{d.get('expires_at') or 'never'}")
    elif args.command == "show":
        doc = store.get_license(args.license_id)
        if doc is None:
            sys.exit(f"error: no license {args.license_id}")
        installs = [{k: rec.get(k) for k in ("install_hash", "first_seen", "last_seen", "fingerprint_hash", "pending_since")}
                    for rec in store.list_installs(args.license_id)]
        reports = store.list_reports(args.license_id)
        print(json.dumps({"license_id": args.license_id, **doc, "installs": installs, "rejected_reports": reports},
                         indent=2, default=str))
    elif args.command == "revoke":
        set_status(store, args.license_id, "revoked", args)
    elif args.command == "reinstate":
        set_status(store, args.license_id, "active", args)


if __name__ == "__main__":
    main()
