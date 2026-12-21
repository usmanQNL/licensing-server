# pigeonholes_licensing (Dart and Flutter)

**Untested.** This package was written without a Dart SDK. Run `dart test` against `verifiers/cases.json` before you ship it, and keep `publish_to: none` in `pubspec.yaml` until it passes.

Licence checks for Dart and Flutter apps. It verifies the signed licence file, the expiry and grace period, the signed reply from the licensing server, and the 30-day check-in window.

```yaml
dependencies:
  pigeonholes_licensing: 0.1.0
```

```dart
import 'package:pigeonholes_licensing/pigeonholes_licensing.dart';

final status = await checkLicense(licenseText, keys, 'subscription', replyText: cachedReply);
if (status.validForPaidFeatures) {
  // paid features on
} else {
  // paid features off; status.reason says why
}
```

Pin the exact version in `pubspec.yaml`. Updating the library is then a version bump.

Licence checks make piracy harder. They are not DRM, and this package does not make an app tamper-proof.

Apache-2.0. Source and the licensing server: https://github.com/usmanQNL/licensing-server
