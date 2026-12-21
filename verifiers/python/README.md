# pigeonholes-licensing

Licence checks for Python apps. It verifies the signed licence file, the expiry and the grace period, the signed reply from the licensing server, and the 30-day check-in window. An app calls one function.

```bash
pip install pigeonholes-licensing
```

The module is named `licensing`:

```python
from licensing import check_license

status = check_license(license_text, public_key_pem, "subscription",
                       reply_text=cached_reply, checked_at=last_check_in, last_seen=newest_time_seen)
if status.valid_for_paid_features:
    ...  # paid features on
else:
    ...  # paid features off; status.reason says why
```

`status.state` is one of `ok`, `pending`, `blocked`, `expired`, `offline_expired`, `clock` or `invalid`. `status.days_left` counts down the 30-day window for paid licences.

Pin a version in your `requirements.txt` or `pyproject.toml`, for example `pigeonholes-licensing==0.1.0`. Updating the library is then a version bump.

The verifier passes the shared fixtures in `verifiers/cases.json` and `verifiers/online-replies.json`, which every language package runs too. See SPEC.md in the repository for the formats.

Licence checks make piracy harder. They are not DRM, and this package does not make an app tamper-proof.

Apache-2.0. Source and the licensing server: https://github.com/usmanQNL/licensing-server
