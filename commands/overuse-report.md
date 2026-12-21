---
description: Report licences whose recent installs are more than their seats
argument-hint: [--days N] [--json]
---
Run `python report_overused.py $ARGUMENTS` in the licensing server checkout (the folder that holds report_overused.py and .env). Use `--json` for machine-readable output.

Exit status 0 means nothing is flagged, 1 means at least one licence is flagged, and 2 means a usage or storage error. Report the flagged licence ids with their install counts.

The script sends no email and revokes nothing. Do not revoke or change any licence unless the user asks you to.
