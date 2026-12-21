# pigeonholes-licensing (Rust)

Licence checks for Rust apps. It verifies the signed licence file, the expiry and grace period, the signed reply from the licensing server, and the 30-day check-in window. An app calls one function.

```toml
[dependencies]
pigeonholes-licensing = "0.1.0"
```

The library is named `licensing` in code:

```rust
use licensing::{check_license, CheckInputs};

let status = check_license(&license_text, &[("", public_key_pem)], "subscription", &inputs, chrono::Utc::now());
if status.valid_for_paid_features {
    // paid features on
} else {
    // paid features off; status.reason says why
}
```

`status.state` is one of `ok`, `pending`, `blocked`, `expired`, `offline_expired`, `clock` or `invalid`. `status.days_left` counts down the 30-day window for paid licences.

Pin the exact version in `Cargo.toml`. Updating the library is then a version bump.

The verifier passes the shared fixtures in `verifiers/cases.json` and `verifiers/online-replies.json`, which every language package runs too. See SPEC.md in the repository for the formats.

Licence checks make piracy harder. They are not DRM, and this crate does not make an app tamper-proof.

Apache-2.0. Source and the licensing server: https://github.com/usmanQNL/licensing-server
