---
description: Issue a signed licence for a customer with the licensing server's issuer script
argument-hint: [--customer ... --plan ... --expires-days ...]
---
Issue a licence from the licensing server checkout: the folder that holds issue_license.py, admin/ and its .env. Do not run it from the plugin cache.

1. Ask for anything missing: customer name, application, client email, plan (opensource, subscription or gated), features or tier for gated, and expiry in days or as a date. Do not guess the customer or the email.
2. Run a dry run first with admin/issue-license.sh (admin\issue-license.bat on Windows) and `--dry-run`, and show the output.
3. Run it for real only after the user confirms. Report the licence id and the output path.

Never print or copy the signing key, the .env values, or the contents of the issued file beyond what the user needs. Arguments given: $ARGUMENTS
