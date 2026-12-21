// License verifier (SPEC.md sections 1 to 4) for Dart and Flutter.
//
// UNTESTED: written without a Dart SDK. Run the shared cases (verifiers/cases.json)
// with `dart test` before you ship it.
//
// Dependency (pubspec.yaml):  cryptography: ^2.7.0
import 'dart:convert';
import 'dart:io';

import 'package:cryptography/cryptography.dart';

const supportedVersion = 1;
const graceDays = 14;
const modes = ['opensource', 'subscription', 'gated'];
// 'full' was merged into 'subscription'. Licenses issued as 'full' still verify.
String canonicalPlan(String name) => name == 'full' ? 'subscription' : name;

class LicenseResult {
  final bool valid;
  final String reason;
  final Map<String, dynamic> payload;
  final bool inGrace;
  LicenseResult(this.valid, this.reason, [this.payload = const {}, this.inGrace = false]);
}

/// Canonical JSON: keys sorted at every level, no whitespace (SPEC.md section 1).
String canonical(dynamic value) {
  if (value is Map) {
    final keys = value.keys.map((k) => k.toString()).toList()..sort();
    return '{${keys.map((k) => '${jsonEncode(k)}:${canonical(value[k])}').join(',')}}';
  }
  if (value is List) return '[${value.map(canonical).join(',')}]';
  return jsonEncode(value);
}

/// Reads the 32-byte Ed25519 key from an SPKI PEM block.
SimplePublicKey loadPublicKey(String pem) {
  final body = pem.split('\n').where((l) => !l.startsWith('-----')).join();
  final der = base64.decode(body);
  return SimplePublicKey(der.sublist(der.length - 32), type: KeyPairType.ed25519);
}

/// keys: a PEM string, or a map of {kid: PEM} to support key rotation.
String pickKey(dynamic keys, String? kid) {
  if (keys is String) return keys;
  final map = keys as Map<String, String>;
  if (kid == null || !map.containsKey(kid)) throw ArgumentError('no trusted key for kid $kid');
  return map[kid]!;
}

Future<bool> _verifySignature(Map<String, dynamic> doc, dynamic keys) async {
  final sig = base64Url.decode(base64Url.normalize(doc['signature'] as String));
  final key = loadPublicKey(pickKey(keys, doc['kid'] as String?));
  final signature = Signature(sig, publicKey: key);
  return Ed25519().verify(utf8.encode(canonical(doc['payload'])), signature: signature);
}

/// Never throws for bad license input.
Future<LicenseResult> verifyLicense(
  String text,
  dynamic keys,
  String mode, {
  List<String> featuresNeeded = const [],
  DateTime? now,
}) async {
  mode = canonicalPlan(mode);
  if (!modes.contains(mode)) throw ArgumentError('unknown mode: $mode');
  now ??= DateTime.now().toUtc();

  Map<String, dynamic> payload;
  try {
    final doc = jsonDecode(text) as Map<String, dynamic>;
    payload = doc['payload'] as Map<String, dynamic>;
    if (!await _verifySignature(doc, keys)) return LicenseResult(false, 'invalid or unreadable license');
  } catch (_) {
    return LicenseResult(false, 'invalid or unreadable license');
  }

  if (payload['v'] != supportedVersion) return LicenseResult(false, 'unsupported license version', payload);

  final plan = canonicalPlan('${payload['plan']}');
  if (mode != 'opensource' && plan != mode) {
    return LicenseResult(false, "license is for plan '${payload['plan']}', app is '$mode'", payload);
  }

  var inGrace = false;
  if ((mode == 'subscription' || mode == 'gated') && payload['expires_at'] != null) {
    final expires = DateTime.parse(payload['expires_at'] as String).toUtc();
    if (now.isAfter(expires)) {
      if (now.isBefore(expires.add(const Duration(days: graceDays))) ||
          now.isAtSameMomentAs(expires.add(const Duration(days: graceDays)))) {
        inGrace = true;
      } else {
        return LicenseResult(false, 'license expired', payload);
      }
    }
  }

  if (mode == 'gated') {
    final features = ((payload['features'] ?? []) as List).cast<String>().toSet();
    final missing = featuresNeeded.where((f) => !features.contains(f)).toList();
    if (missing.isNotEmpty) return LicenseResult(false, 'feature not licensed: ${missing.join(', ')}', payload);
  }

  return LicenseResult(true, inGrace ? 'in grace period' : 'valid', payload, inGrace);
}

// ---- Signed /v1/check reply (SPEC.md section 5) ----

class OnlineResult {
  final bool active;
  final String status;
  final String reason;
  final bool fresh;
  final bool pending;
  OnlineResult(this.active, this.status, this.reason, this.fresh, [this.pending = false]);
}

/// Verify a signed reply. Never throws for bad input. Pure: no network.
Future<OnlineResult> checkOnlineReply(
  String text,
  dynamic keys,
  String licenseId, {
  required DateTime now,
  DateTime? lastSeen,
  String? issuerUrl,
}) async {
  OnlineResult invalid(String reason) => OnlineResult(false, 'invalid', reason, false);
  if (lastSeen != null && now.isBefore(lastSeen.subtract(const Duration(minutes: 5)))) {
    return invalid('system clock moved backwards');
  }
  Map<String, dynamic> payload;
  try {
    final doc = jsonDecode(text) as Map<String, dynamic>;
    payload = doc['payload'] as Map<String, dynamic>;
    if (!await _verifySignature(doc, keys)) return invalid('invalid or unreadable reply');
  } catch (_) {
    return invalid('invalid or unreadable reply');
  }
  if (payload['v'] != supportedVersion) return invalid('unsupported reply version');
  if (payload['license_id'] != licenseId) return invalid('reply is for a different license');
  if (!sameIssuer(issuerUrl, payload['issuer_url'] as String?)) return invalid('reply is from a different issuer');

  final status = '${payload['status'] ?? 'unknown'}';
  final validUntil = DateTime.tryParse('${payload['valid_until'] ?? ''}')?.toUtc();
  if (validUntil == null) return invalid('invalid valid_until');
  if (now.isAfter(validUntil)) return OnlineResult(false, status, 'cached reply is too old, check again', false);

  switch (status) {
    case 'active':
      if (payload['fingerprint'] == 'pending') {
        final until = '${payload['grace_until'] ?? ''}';
        return OnlineResult(true, status, 'active; this machine is waiting to be allowed until $until', true, true);
      }
      return OnlineResult(true, status, 'active', true);
    case 'fingerprint_required':
      return OnlineResult(false, status, 'this license is bound to machines and the check sent no fingerprint', true);
    case 'fingerprint_blocked':
      return OnlineResult(false, status, 'this machine is not allowed on the license; ask the issuer to allow it', true);
    case 'limit_reached':
      return OnlineResult(false, status, 'seat limit reached for this license', true);
    case 'revoked':
      return OnlineResult(false, status, 'license revoked', true);
    default:
      return OnlineResult(false, 'unknown', 'license not recognised by the server', true);
  }
}

// ---- One call for the app: checkLicense ----
// The one verdict an app asks for. Composes the rules above into one status. It makes no network
// call: pass in the cached reply from your own check-in. Same answers as the Python check_license().
// The network step (fetching the reply) is not in this file: call your own check-in, then pass the reply in.
const checkInWindow = Duration(days: 30);

class LicenseStatus {
  final bool validForPaidFeatures;
  /// ok | pending | blocked | expired | offline_expired | clock | invalid
  final String state;
  final String reason;
  /// The server's reply status, or 'no_check_in' / 'clock' when the local rules decided.
  final String status;
  /// The license plan: opensource, subscription or gated.
  final String tier;
  final List<String> features;
  final String licensedTo;
  /// Days left in the 30-day window (paid licences only).
  final int? daysLeft;
  /// While the machine is pending, the time it is blocked.
  final String graceUntil;
  final bool inGrace;
  final Map<String, dynamic> payload;
  LicenseStatus({
    required this.validForPaidFeatures,
    required this.state,
    required this.reason,
    this.status = '',
    this.tier = '',
    this.features = const [],
    this.licensedTo = '',
    this.daysLeft,
    this.graceUntil = '',
    this.inGrace = false,
    this.payload = const {},
  });
}

/// The reply's pending grace time, or null when the reply is not pending. Reply must verify.
Future<String?> _pendingGrace(String text, dynamic keys) async {
  try {
    final doc = jsonDecode(text) as Map<String, dynamic>;
    final payload = doc['payload'] as Map<String, dynamic>;
    if (!await _verifySignature(doc, keys)) return null;
    if (payload['fingerprint'] != 'pending') return null;
    return (payload['grace_until'] ?? '').toString();
  } catch (_) {
    return null;
  }
}

/// Never throws for bad input. [replyText] is the cached signed /v1/check reply, or null.
/// [checkedAt] is the last successful check-in; [licenceDate] counts the window when there was none.
Future<LicenseStatus> checkLicense(
  String text,
  dynamic keys,
  String mode, {
  String? replyText,
  String? licenseId,
  DateTime? checkedAt,
  DateTime? lastSeen,
  DateTime? licenceDate,
  List<String> featuresNeeded = const [],
  bool checkIn = true,
  DateTime? now,
}) async {
  now ??= DateTime.now().toUtc();
  final local = await verifyLicense(text, keys, mode, featuresNeeded: featuresNeeded, now: now);
  final payload = local.payload;
  final tier = canonicalPlan('${payload['plan'] ?? ''}');
  final features = ((payload['features'] ?? []) as List).cast<String>();
  final licensedTo = '${payload['customer'] ?? ''}';
  LicenseStatus fail(bool valid, String state, String reason, {String status = '', int? daysLeft}) => LicenseStatus(
        validForPaidFeatures: valid, state: state, reason: reason, status: status, tier: tier,
        features: features, licensedTo: licensedTo, daysLeft: daysLeft, inGrace: local.inGrace, payload: payload);

  if (lastSeen != null && now.isBefore(lastSeen.subtract(const Duration(minutes: 5)))) {
    return fail(false, 'clock', 'system clock moved backwards', status: 'clock');
  }
  if (!local.valid) {
    return fail(false, local.reason.contains('expired') ? 'expired' : 'invalid', local.reason);
  }

  int? daysLeft;
  if (checkIn && tier != 'opensource') {
    DateTime? reference = checkedAt ?? licenceDate;
    if (reference == null && payload['issued_at'] != null) {
      reference = DateTime.tryParse('${payload['issued_at']}')?.toUtc();
    }
    if (reference != null) {
      final cutOff = reference.add(checkInWindow);
      daysLeft = now.isAfter(cutOff) ? 0 : cutOff.difference(now).inSeconds ~/ 86400;
      if (now.isAfter(cutOff)) {
        return fail(false, 'offline_expired', 'no check-in with the licensing server for 30 days',
            status: 'no_check_in', daysLeft: 0);
      }
    }
  }

  if (replyText == null || !checkIn) {
    return LicenseStatus(validForPaidFeatures: true, state: 'ok', reason: 'valid', tier: tier, features: features,
        licensedTo: licensedTo, daysLeft: daysLeft, inGrace: local.inGrace, payload: payload);
  }
  final id = licenseId ?? '${payload['license_id'] ?? ''}';
  final online = await checkOnlineReply(replyText, keys, id, now: now, lastSeen: lastSeen,
      issuerUrl: payload['issuer_url'] as String?);
  if (online.fresh && !online.active) {
    return fail(false, 'blocked', online.reason, status: online.status, daysLeft: daysLeft);
  }
  if (online.fresh) {
    final grace = await _pendingGrace(replyText, keys);
    return LicenseStatus(validForPaidFeatures: true, state: grace != null ? 'pending' : 'ok', reason: online.reason,
        status: online.status, tier: tier, features: features, licensedTo: licensedTo, daysLeft: daysLeft,
        graceUntil: grace ?? '', inGrace: local.inGrace, payload: payload);
  }
  // A reply that is missing, badly signed, for another licence or too old is ignored (as in evaluate()).
  return LicenseStatus(validForPaidFeatures: true, state: 'ok', reason: 'valid', tier: tier, features: features,
      licensedTo: licensedTo, daysLeft: daysLeft, inGrace: local.inGrace, payload: payload);
}

// ---- Locating the license file (.env: <APP_NAME>_LICENSE_FILE) ----
// Pure string helpers, so they work in Flutter too. Read the variable from your app's .env
// (for example with flutter_dotenv) or Platform.environment. It holds the full path; resolve a relative
// value against the app root. Unset: use defaultLicenseFile in the current working directory.

/// Name of the .env variable that holds the license file's location, e.g. 'QuellDAP' -> 'QUELLDAP_LICENSE_FILE'.
String licenseFileEnvVar(String appName) {
  var stem = appName.toUpperCase().replaceAll(RegExp(r'[^A-Z0-9]+'), '_').replaceAll(RegExp(r'^_+|_+$'), '');
  if (stem.isEmpty) stem = 'APP';
  if (RegExp(r'^[0-9]').hasMatch(stem)) stem = 'APP_$stem';
  return '${stem}_LICENSE_FILE';
}

/// Used when <APP>_LICENSE_FILE is not set: license.json in the current working directory.
const defaultLicenseFile = 'license.json';

/// KEY=VALUE pairs from the text of a .env file. Comments and blank lines are skipped.
Map<String, String> parseDotenv(String text) {
  final values = <String, String>{};
  for (var line in const LineSplitter().convert(text)) {
    line = line.trim();
    if (line.isEmpty || line.startsWith('#') || !line.contains('=')) continue;
    var key = line.substring(0, line.indexOf('=')).trim();
    if (key.startsWith('export ')) key = key.substring(7).trim();
    var value = line.substring(line.indexOf('=') + 1).trim();
    if (value.length >= 2 && value[0] == value[value.length - 1] && (value[0] == '"' || value[0] == "'")) {
      value = value.substring(1, value.length - 1);
    }
    values[key] = value;
  }
  return values;
}

// ---- issuer_url and the license cache (.env: <APP_NAME>_LICENSE_CACHE) ----
// This verifier checks license files only. If your Dart or Flutter app runs the online check,
// follow SPEC.md section 5: send it to the license's issuer_url, keep the cache file below,
// and port check_online_reply from the Python or Node verifier, including the issuer match.

/// Name of the .env variable that holds the license cache file's location, e.g. 'QuellDAP' -> 'QUELLDAP_LICENSE_CACHE'.
String licenseCacheEnvVar(String appName) {
  final fileVar = licenseFileEnvVar(appName);
  return '${fileVar.substring(0, fileVar.length - '_LICENSE_FILE'.length)}_LICENSE_CACHE';
}

/// The cache file used when <APP>_LICENSE_CACHE is unset: next to the license file, named after it.
/// license.json -> license.cache.json, LIC-1.license.json -> LIC-1.license.cache.json.
String defaultCacheFile(String licenseFile) {
  final cut = licenseFile.lastIndexOf(RegExp(r'[/\\]')) + 1;
  final folder = licenseFile.substring(0, cut);
  final name = licenseFile.substring(cut);
  final stem = name.toLowerCase().endsWith('.json') ? name.substring(0, name.length - 5) : name;
  return '$folder$stem.cache.json';
}

/// issuer_url must be https. http is accepted only for localhost, for local tests.
bool validIssuerUrl(String? url) {
  if (url == null || url.length > 2048) return false;
  final u = Uri.tryParse(url);
  if (u == null) return false;
  if (u.scheme == 'https') return u.host.isNotEmpty;
  return u.scheme == 'http' && const ['localhost', '127.0.0.1', '::1'].contains(u.host);
}

/// True unless both sides name an issuer and they differ. Licenses and replies from before
/// issuer_url existed have none, and still match.
bool sameIssuer(String? licenseIssuer, String? replyIssuer) {
  if (licenseIssuer == null || licenseIssuer.isEmpty || replyIssuer == null || replyIssuer.isEmpty) return true;
  String norm(String u) => u.replaceAll(RegExp(r'/+$'), '');
  return norm(licenseIssuer) == norm(replyIssuer);
}

// ---- Machine fingerprint (SPEC.md section 5b) ----
// Send it as `fingerprint` in the POST /v1/check body. Unbound licenses ignore it.

const fingerprintPrefix = 'licensing-fp-v1';

/// Lowercase hex SHA-256 of "licensing-fp-v1\n<license_id>\n<machine_id>\n<hostname>", with machineId
/// trimmed and hostname trimmed and lowercased. The raw values never leave the machine.
Future<String> fingerprintFrom(String licenseId, String machineId, String hostname) async {
  final text = [fingerprintPrefix, licenseId, machineId.trim(), hostname.trim().toLowerCase()].join('\n');
  final hash = await Sha256().hash(utf8.encode(text));
  return hash.bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
}

/// The OS machine ID: /etc/machine-id on Linux, MachineGuid on Windows, IOPlatformUUID on macOS. '' if unreadable.
/// Mobile platforms have no readable machine ID: pass your own stable ID to fingerprintFrom instead.
Future<String> readMachineId() async {
  try {
    if (Platform.isWindows) {
      final r = await Process.run('reg', [r'query', r'HKLM\SOFTWARE\Microsoft\Cryptography', '/v', 'MachineGuid']);
      final line = (r.stdout as String).split(RegExp(r'\r?\n')).firstWhere((l) => l.contains('MachineGuid'), orElse: () => '');
      return line.trim().isEmpty ? '' : line.trim().split(RegExp(r'\s+')).last;
    }
    if (Platform.isMacOS) {
      final r = await Process.run('ioreg', ['-rd1', '-c', 'IOPlatformExpertDevice']);
      final m = RegExp(r'"IOPlatformUUID"\s*=\s*"([^"]+)"').firstMatch(r.stdout as String);
      return m?.group(1) ?? '';
    }
    for (final path in ['/etc/machine-id', '/var/lib/dbus/machine-id']) {
      final f = File(path);
      if (await f.exists()) {
        final v = (await f.readAsString()).trim();
        if (v.isNotEmpty) return v;
      }
    }
  } catch (_) {}
  return '';
}

/// fingerprintFrom() for this machine.
Future<String> machineFingerprint(String licenseId) async =>
    fingerprintFrom(licenseId, await readMachineId(), Platform.localHostname);
