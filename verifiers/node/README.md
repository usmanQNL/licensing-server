# @pigeonholes/licensing

Licence checks for Node.js apps. It uses only Node's built-in `crypto`. It verifies the signed licence file, the expiry and grace period, the signed reply from the licensing server, and the 30-day check-in window. An app calls one function.

```bash
npm install @pigeonholes/licensing@0.1.0
```

```js
const { checkLicense } = require('@pigeonholes/licensing');

const status = checkLicense(licenseText, publicKeyPem, 'subscription', {
  replyText: cachedReply, checkedAt: lastCheckIn, lastSeen: newestTimeSeen,
});
if (status.valid) {
  // paid features on
} else {
  // paid features off; status.reason says why
}
```

`status.state` is one of `ok`, `pending`, `blocked`, `expired`, `offline_expired`, `clock` or `invalid`. `status.daysLeft` counts down the 30-day window for paid licences.

Pin the exact version in `package.json`. Updating the library is then a version bump.

The verifier passes the shared fixtures in `verifiers/cases.json` and `verifiers/online-replies.json`, which every language package runs too. See SPEC.md in the repository for the formats.

Licence checks make piracy harder. They are not DRM, and this package does not make an app tamper-proof.

Apache-2.0. Source and the licensing server: https://github.com/usmanQNL/licensing-server
