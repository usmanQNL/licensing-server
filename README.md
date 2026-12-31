# Licensing toolkit

Reusable licensing for your projects: signed Ed25519 license files, a daily online check, and a grace period. It includes:

- `SKILL.md`: the add-licensing skill, which walks an agent (Claude, or any agent that reads skill files) through adding licensing to a project. [`docs/licensing-skill-flow.html`](docs/licensing-skill-flow.html) shows its steps and the files each one creates.
- `SPEC.md`: the license file, key list, online check and cache formats that every part follows.
- `.claude-plugin/plugin.json`, `commands/`: the Claude Code plugin (`/licensing:issue-licence`, `/licensing:overuse-report`). See [Install as a plugin](#install-as-a-plugin).
- `issue_license.py`: signs license files and registers them in the storage backend (Firestore or a JSON file). Paid tiers get a one-year expiry and machine binding by default.
- `tiers.json` and `tiers.py`: the named feature sets (Free, Business, Premium, Enterprise) that `--tier` expands into features. Edit them with `admin/tier-editor.html`. See [Tiers](#tiers).
- `report_overused.py`: lists licences with more recent installs than seats, for spotting shared licences. See [Find possibly shared licences](#find-possibly-shared-licences).
- `admin/`: one `.bat` and `.sh` script per license task (list, show, issue, revoke, reinstate, purge, regenerate, sign key list), plus the tier editor. See [Manage licenses](#manage-licenses).
- `app/`: an online check server (FastAPI), with storage behind an interface. Firestore is the first adapter.
- `verifiers/`: license checks for Python, Node.js, and Rust, with examples. A Dart verifier is included but untested (see below).
- `verifiers/cases.json`: shared test cases that every verifier must pass.
- `samples/`: ready-made plan and gate checks in six languages, plus server-side gates. See [Plan and gate samples](#plan-and-gate-samples).
- `templates/licenses/`: open-source and paid license texts that the skill copies into a project. See [Choose a license](#choose-a-license).

Licensing is a deterrent, not DRM. A check on the user's machine can always be bypassed. Use the online check and revocation to limit the damage.

## Install as a plugin

This repo is also a Claude Code plugin, `licensing`, listed in the `pigeonholes` marketplace (in the `distribution` repo). It gives you the add-licensing skill and two commands: `/licensing:issue-licence` (dry run first, then issues after you confirm) and `/licensing:overuse-report` (runs `report_overused.py`).

```
/plugin marketplace add usmanQNL/distribution
/plugin install licensing@pigeonholes
```

Install `distribution@pigeonholes` as well if you want release builds. Each plugin has its own version in its `plugin.json`.

## Choose a mode

| Mode | What it does |
|---|---|
| OpenSource | Adds a free license (MIT by default). No keys, no checks. |
| Subscription | Signed license with an expiry date, checked at launch, with a 14-day grace period. All paid features are on. Licenses issued with the old `full` plan count as Subscription. |
| Gated | Signed license listing features, or a tier from `tiers.json`. Each paid feature checks its flag. Optional end date, with the same 14-day grace period; paid tiers default to one year. |

Every mode also gets a license file for the project. See "Choose a license" below.

## Choose a license

The skill asks which license to publish the project under and copies the text from `templates/licenses/`, filling in only the copyright holder, year and other placeholders. [`templates/licenses/README.md`](templates/licenses/README.md) lists every file and where it goes.

| For | License | SPDX ID | In short |
|---|---|---|---|
| Free code | MIT (default) | `MIT` | Shortest and most used. Keep the copyright notice. |
| Free code | Apache 2.0 | `Apache-2.0` | Like MIT, plus an explicit patent grant and a `NOTICE` file. |
| Free code | BSD 2-Clause | `BSD-2-Clause` | Like MIT. |
| Free code | BSD 3-Clause | `BSD-3-Clause` | Like BSD 2-Clause, and bars using your name to promote derived products. |
| Add-on | DCO sign-off | n/a | Contributors sign off every commit; a workflow checks pull requests. |
| Docs and assets only | Creative Commons Attribution 4.0 | `CC-BY-4.0` | Reuse with credit. Not for code. |
| Docs and assets only | CC0 1.0 | `CC0-1.0` | Public domain. Not for code. |
| Paid | Proprietary EULA (default) | `LicenseRef-Proprietary` | All rights reserved, plus an EULA whose seats, term, grace period and features match the license file. |
| Paid, public source | Business Source License 1.1 | `BUSL-1.1` | Production use is paid; each version becomes Apache 2.0 on a Change Date. |
| Paid, public source | Elastic License 2.0 | `Elastic-2.0` | Free to use, but no hosted-service resale and no bypassing license keys. |
| Paid, public source | PolyForm Noncommercial 1.0.0 | `PolyForm-Noncommercial-1.0.0` | Free for noncommercial use; commercial use is paid. |
| Paid | Dual licensing | e.g. `AGPL-3.0-only` + commercial | A how-to, not a template: copyleft for free users, a paid license for others. Needs a CLA. |

This is not legal advice. The standard licenses are safe to use as they are; have a lawyer review the EULA template before you sell under it.

## Use the skill

Add `SKILL.md` to your Claude skills (claude.ai: Capabilities, then Skills). In a new project, ask Claude to add licensing. It asks for the mode, the project's license, application name, languages, whether to enable the online check, feature names, and for paid modes the seats, tiers, term and machine binding. It then walks you through the keys, verifier, feature gating, and tests.

Other agents can use it too: point them at `SKILL.md` (for example from the project's `AGENTS.md`), since it is plain Markdown with every command written out.

The skill keeps one record in each project it touches, `licensing/licensing.md`: every answer, the license and its files, where each key lives (never the key itself), the commands that ran, the verifier wiring, the paid features and their feature IDs, and a progress table. Any agent or person can pick the work up from that file. The skill also adds a pointer to it in the project's agent instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and the like), and creates `AGENTS.md` if there is none. Projects that still have the older `licensing/features.md` get it moved into the record.

## Manage licenses

The `admin/` folder has one script per task, as a `.bat` for Windows and a `.sh` for Linux and Mac. They read `.env` in the repo root (copy `.env.example`), so the storage backend and Firestore project come from `LICENSE_STORAGE` and `LICENSE_FIRESTORE_PROJECT`, not from flags. They run from the repo root.

They run only inside a Python virtual environment: the active one, else `.venv` or `venv` in the repo root. Without one, or if it lacks the dependencies, they stop and run nothing. Create it once:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

On Linux and Mac: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.

| Script | What it does |
|---|---|
| `list-licenses` | List licenses: id, status, plan, application, customer, expiry. `--status revoked`, `--application NAME` filter. |
| `show-license LIC-...` | Show every stored field of one license, and its installs with their fingerprint hashes. |
| `issue-license ...` | Issue and register a license. With no arguments it prints the options. |
| `revoke-license LIC-...` | Revoke. The next online check refuses the license. Asks to confirm. For severe misuse add `--immediate --reason "..."`: apps that support it then skip their notice period. Undo either kind with `reinstate-license`. |
| `reinstate-license LIC-...` | Set a revoked license back to active. Asks to confirm. |
| `purge-expired` | Delete licenses that expired more than 30 days ago, with their installs. Asks to confirm. |
| `regenerate-licenses ...` | Reissue every active license with a new signing key (key rotation). |
| `sign-keylist` | Sign `keys.json` with `keys/root_private.pem` into `keylist.json`. Add `--revoked k0` to block a kid. |

`--dry-run` shows what would change and changes nothing (revoke, reinstate, allow-fingerprint, purge, regenerate, issue). `--yes` skips the prompt.

```bat
admin\list-licenses.bat
admin\issue-license.bat --customer "Example Ltd" --application QuellDAP --client-email contact@example.com ^
  --plan gated --tier premium
admin\revoke-license.bat LIC-20261117-ABC123
```

```bash
./admin/list-licenses.sh --status active
./admin/revoke-license.sh LIC-20261117-ABC123 --yes
```

The scripts call `license_admin.py`, `issue_license.py`, `purge_expired.py`, `regenerate_licenses.py` and `sign_keylist.py`, which you can also run directly. `--firestore-project` or `--json-path` on those overrides `.env`.

### Tiers

Tiers are named feature sets in `tiers.json` (Free, Business, Premium, Enterprise for QuellDAP). Edit them in `admin/tier-editor.html`: drag each feature into a tier column, then download `tiers.json` into this folder. Issue with `--plan gated --tier premium`; the feature names are written into the license, so later edits never change issued licenses. The old names `basic`, `full`, `ultra`, `tier-1` and `tier-2` still work and map to Business, Premium, Enterprise, Business and Premium. Each tier must include every feature of the tier below it; `tiers.py` checks this when the file loads. `--tier` and `--features` can be combined: the license gets both lists.


### Machine binding

Paid licences are bound to machines by default (`bind_machine`). The first machines fill the seats in `allowed_fingerprints`. A machine that is not on the list is pending for 30 days, then blocked until you allow it:

```
python license_admin.py --json-path data.json allow-fingerprint LIC-... <FINGERPRINT> [--replace OLD_FINGERPRINT]
```

The app sends a hash of its machine ID and hostname as `fingerprint` on each online check; the server stores a SHA-256 of that, never the raw values. `license_admin.py show LIC-...` lists each install with its `fingerprint_hash` and `pending_since`, and `report_overused.py --json` includes them for flagged licences. Copy the hash from there into `allow-fingerprint`. When the allowed list is full, `--replace` swaps out an old machine.

Replies for a bound licence:

| Reply | When | Paid features |
|---|---|---|
| `active`, `"fingerprint": "ok"` | the machine is on the allowed list, or took a free seat | on |
| `active`, `"fingerprint": "pending"`, `grace_until` | a new machine on an install that holds a seat, first 30 days | on |
| `fingerprint_blocked` | that machine is still not allowed after 30 days | off |
| `fingerprint_required` | the app sent no fingerprint | off |

Pass `--no-bind` to `issue_license.py` to issue an unbound licence. Open-source licences are never bound, and licences issued before binding existed have no `bind_machine`, so they behave as before. See SPEC.md section 5b.

**In the app:** the Python and Node helpers (`refresh_online_status`, `refreshOnlineStatus`) compute and send the fingerprint on every check. Pass `fingerprint=` to use your own value, for example in containers whose machine ID changes on each start. Rust and Dart apps send their own request, so add `machine_fingerprint(license_id)` (Rust) or `await machineFingerprint(licenseId)` (Dart) to the body. SPEC.md section 5b gives the exact hash. Apps built before this change send no fingerprint, so give their customers an update before you issue them bound licences, or issue with `--no-bind`.

### Expiry policy

`issue_license.py` gives paid tiers (`--tier business`, `premium`, `enterprise`) a one-year expiry when no `--expires-days` or `--expires-on` is given. Pass `--perpetual` to issue one with no end date. Free tier and plan-only licences stay perpetual unless you pass an expiry.

### Find possibly shared licences

`report_overused.py` lists licences whose installs checked in more often than their seats allow. A licence is flagged when the number of distinct install hashes seen in the last `--days` days (default 30) is greater than its `max_installs`. Revoked licences are skipped.

```
python report_overused.py                       # plain text
python report_overused.py --days 14 --json      # JSON for another tool
python report_overused.py --application QuellDAP --firestore-project my-project
```

It also lists refused (badly signed) license files that apps reported to `/v1/report`; a damaged file looks the same as a forged one, so check before acting. Say in your license terms that the app reports them. Exit status: `0` nothing flagged, `1` at least one flagged or reported, `2` usage or storage error. The script never revokes and never sends mail or messages. Schedule it with cron or Task Scheduler and pipe the output to email, Slack or a file as you prefer. Example: `python report_overused.py --json > overused.json || mail -s "Overused licences" you@example.com < overused.json`.

## Issue a license

Install the dependencies once, in the same virtual environment the `admin/` scripts use:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
gcloud auth application-default login   # only if registering in Firestore
```

The commands below call `issue_license.py` directly. `admin/issue-license` runs the same script with your `.env` settings.

Issue a license. This reads the private key from Secret Manager, so it never sits on disk:

```bash
python issue_license.py --help

python issue_license.py --customer "Example Ltd" --application QuellDAP --plan subscription \
  --client-email contact@example.com --client-phone "+44 20 0000 0000" \
  --features sso,hourly_sync --expires-days 365 \
  --key-secret license-signing-key --project YOUR_PROJECT \
  --issuer-url https://YOUR_SERVICE_URL \
  --firestore-project YOUR_PROJECT
```

Or use a local key file with `--key-file private.pem`. Keep that file out of git.

With neither flag, the key source comes from the environment or `.env`, the same variables the Docker scripts use: `LICENSE_SIGNING_KEY_FILE` (a PEM outside the project), else the secret `LICENSE_SECRET_NAME` (default `license-signing-key`) read with `LICENSE_KEY_SOURCE` (`gcloud` by default, or `aws` or `azure`). The gcloud project is `--project`, else `LICENSE_GCP_PROJECT`, else `LICENSE_FIRESTORE_PROJECT`. `--kid` defaults to `LICENSE_KID`. These hold names and paths, never the key, so they are safe in `.env` (the Docker scripts still read them from the shell only).

A cloud secret is read only when its CLI is installed and signed in (`gcloud auth login`, `aws configure` or `aws sso login`, `az login`). Otherwise the script stops before signing anything and says what to run, or to use `--key-file`. On Windows, `gcloud` is `gcloud.cmd`; the scripts find it on `PATH`.

The output is `licenses/<application>/<license_id>.license.json`. Send that file to the customer. With `--firestore-project`, the license is also registered in the `licenses` collection with `status` set to `active`. The contact email and phone are stored in the license store only.

`--issuer-url` signs the licensing server's URL into the license as `issuer_url`, so the app knows where to send its online check and can't be pointed elsewhere (default: `LICENSE_ISSUER_URL` from the environment or `.env`). Use the same URL as the server's `LICENSE_ISSUER_URL`. It must be `https` (`http` only for `localhost`). Licenses issued without it stay valid and use the app's configured server URL.

`--client-email` is required. `--kid` sets the signing key ID (default `k1`), and `--max-installs` sets the seat limit (default 1). Before writing, the issuer reads `keylist.json` (or `--keylist PATH`) and warns if the kid is missing from it or revoked, so you can upload a new key list first.

Reissuing under an existing `--license-id` replaces the licence's details (features, seats, expiry) but keeps its approved machines (`allowed_fingerprints`), and a revoked licence stays revoked. The issuer prints what it kept.

Revoke a license with `admin/revoke-license` (see [Manage licenses](#manage-licenses)), or set its `status` to `revoked` in the Firestore console. The next online check picks it up.

## Key rotation (`kid`)

Each license file and each server reply has a `kid` (key ID) next to the signature. The issuer sets it with `--kid` (default `k1`), and the server sets it with `LICENSE_KID` (default `k1`).

Apps can trust more than one public key. Pass a map of `{kid: PEM}` instead of a single PEM string. The verifier picks the key that matches the file's `kid`.

To rotate:
1. Generate the new key pair and store the private key in Secret Manager (for example `license-signing-key-2`).
2. Ship an app update that trusts both the old and new public keys.
3. Once most users have updated, switch the issuer and server to the new key and `kid`.
4. Remove the old key in a later release.

If a key is compromised, remove it from the app in an emergency release and reissue licenses. Apps on older versions will reject the new licenses.

### Signed key list (rotate without an app update)

Apps trust a signed list of signing keys, so rotating a key needs no app update. Only the root key has to be built into the app. Run every step below on your own PC.

**Step 1: create the root key (once).**
`python sign_keylist.py init-root --out keys/root_private.pem`
This writes two files:
- `keys/root_private.pem`: the root private key. Keep it offline and out of git. If you lose it, apps need an update to trust a new root.
- `root-public.pem`: the root public key. Ship it inside the app.

**Step 2: add your signing key's public half to `keys.json`.**
Get the k1 public key list without writing the private key to disk. Run this in the same shell as the Secret Manager fetch, so the key is never saved to a file:
`gcloud secrets versions access latest --secret license-signing-key --project YOUR_PROJECT | python sign_keylist.py make-keys --kid k1 --key-stdin --out keys.json`
No private key is copied into keys.json.
Repeat with another kid when you rotate, for example `--kid k2`.

**Step 3: sign the key list with the root key.**
`python sign_keylist.py sign --root-key-file keys/root_private.pem --keys keys.json --out keylist.json`
To block a compromised kid, add `--revoked k1` (or whichever kid).

**Step 4: put the files where they're used.**
- `keylist.json` goes next to the Dockerfile, so the image copies it in. For Cloud Run, either rebuild with the new file or mount it from a secret, then set `LICENSE_KEYLIST_PATH`.
- The server serves it at `GET /v1/keys`. Do this before issuing licenses with the new kid.
- `root-public.pem` goes inside the app.

**Step 5: reissue existing licenses after a rotation.**
`python regenerate_licenses.py --firestore-project YOUR_PROJECT --new-kid k2 --key-file private-k2.pem --dry-run`
The database is not changed.

The Python and Node verifiers fetch and cache the list: `load_trusted_keys(root_pem, cache_path=..., endpoint=...)` in Python, and `loadTrustedKeys(rootPem, {cachePath, endpoint})` in Node. Pass the license cache path (below); the list is kept in that file's `keylist` field. An older cache file that holds only the bare list still works. Each list is verified with the root key. A list older than the cached one is ignored, so an old list can't undo a revocation. Rust and Dart don't have this yet.

Only the root key needs an app update if it is ever compromised.

## Verify a license in your app

Embed the public key in your app. Never embed the private key. Use the verifier for your language, with the public key PEM.

### Where the app finds the license file

The app reads the license file's location from its `.env` file, in a variable named after the app: `<APP_NAME>_LICENSE_FILE`. The name is the app name in uppercase with other characters turned into `_`, so `QuellDAP` uses `QUELLDAP_LICENSE_FILE`. The value is the full path of the license file, with its file name and extension:

```bash
# .env (gitignored; the skill creates it if the project has none)
QUELLDAP_LICENSE_FILE=/srv/quelldap/license.json
```

The skill also adds the line to `.env.example` and makes sure `.env`, `license.json` and `*.license.json` are in `.gitignore`. A real environment variable overrides `.env`. A relative value still works and resolves against the project root. With neither set, the app looks for `license.json` in the current working directory. A missing file only turns paid features off.

Every verifier has the lookup:

| Language | Call |
|---|---|
| Python | `find_license_file("QuellDAP", project_root=".")` |
| Node.js | `findLicenseFile('QuellDAP', '.')` |
| Rust | `find_license_file("QuellDAP", Path::new("."))` |
| Dart | `licenseFileEnvVar('QuellDAP')` and `parseDotenv(text)` (read `.env` your own way, e.g. with `flutter_dotenv`) |

### Where the app keeps what it fetches

Everything the app gets from the server lives in one cache file: the last signed check reply, `install_hash`, `install_token`, `last_seen` and the signed key list. Its location is a second variable in the same `.env`:

```bash
QUELLDAP_LICENSE_FILE=/srv/quelldap/license.json
QUELLDAP_LICENSE_CACHE=/srv/quelldap/license.cache.json
```

When `<APP_NAME>_LICENSE_CACHE` is unset, the cache sits next to the license file and is named after it (`license.json` gives `license.cache.json`). Pick a folder the app can write to. Keep `*.cache.json` out of git: `install_token` is in it. A missing or damaged cache is treated as empty. The format is in SPEC.md section 5a.

| Language | Call |
|---|---|
| Python | `find_license_cache("QuellDAP", project_root=".")` |
| Node.js | `findLicenseCache('QuellDAP', '.')` |
| Rust | `find_license_cache("QuellDAP", Path::new("."))` |
| Dart | `licenseCacheEnvVar('QuellDAP')` and `defaultCacheFile(licensePath)` |

### Python

```python
from licensing import find_license_file, verify_license

text = open(find_license_file("QuellDAP"), encoding="utf-8").read()  # QUELLDAP_LICENSE_FILE in .env
public_key = open("license-public.pem", encoding="utf-8").read()

result = verify_license(text, public_key, mode="subscription")
if result.valid_for_paid_features:
    print("Licensed:", result.payload["customer"], result.reason)
else:
    print("Paid features are off:", result.reason)
```

Install the verifier package with `pip install pigeonholes-licensing==0.1.0` (module `licensing`, needs `cryptography`). Until it is published to PyPI, copy `verifiers/python/licensing.py` into your project instead. See `verifiers/python/example.py` for a full script:

```bash
python verifiers/python/example.py path/to/license.json path/to/license-public.pem
python verifiers/python/example.py --app QuellDAP path/to/license-public.pem   # path from QUELLDAP_LICENSE_FILE in ./.env
```

For a Gated license, use `mode="gated"` and pass the feature the code is about to use. See `verifiers/python/example_gated.py`:

```python
verify_license(text, public_key, mode="gated", features_needed=["online_update"])
```

```bash
python verifiers/python/example_gated.py path/to/gated-license.json path/to/license-public.pem
```

### Rust

`verifiers/rust/` is the `pigeonholes-licensing` crate: license files, `kid` key selection, the online reply check, and `evaluate`. It passes the shared cases and the online-reply fixtures. Add `pigeonholes-licensing = "0.1.0"` to `Cargo.toml` (the code keeps `use licensing::...`), or use a path dependency until it is on crates.io. Run `cargo test` in `verifiers/rust/`.

### Dart and Flutter (available, untested)

`verifiers/dart/` is the `pigeonholes_licensing` package (library in `verifiers/dart/lib/`). It has not been tested. It was written without a Dart SDK. It uses the `cryptography` package, and `publish_to: none` stays until the tests pass. Before you ship it, run the shared cases in `verifiers/cases.json` with `dart test` and fix any failures.

### Node.js

```js
const fs = require('fs');
const { verifyLicense, findLicenseFile } = require('./licensing');

const text = fs.readFileSync(findLicenseFile('QuellDAP'), 'utf8'); // QUELLDAP_LICENSE_FILE in .env
const publicKey = fs.readFileSync('license-public.pem', 'utf8');

const result = verifyLicense(text, publicKey, 'subscription');
if (result.valid) {
  console.log('Licensed:', result.payload.customer, result.reason);
} else {
  console.log('Paid features are off:', result.reason);
}
```

Install the verifier package with `npm install @pigeonholes/licensing@0.1.0`. Until it is published to npm, copy `verifiers/node/licensing.js` into your project instead. It uses only Node's built-in crypto. See `verifiers/node/example.js` for a full script:

```bash
node verifiers/node/example.js path/to/license.json path/to/license-public.pem
node verifiers/node/example.js --app QuellDAP path/to/license-public.pem   # path from QUELLDAP_LICENSE_FILE in ./.env
```

For a Gated license, use `'gated'` and pass the feature. See `verifiers/node/example_gated.js`:

```js
verifyLicense(text, publicKey, 'gated', { featuresNeeded: ['online_update'] });
```

```bash
node verifiers/node/example_gated.js path/to/gated-license.json path/to/license-public.pem
```

Both verifiers return `valid`, `reason`, `payload`, and whether the license is in its grace period. They never throw for bad license input.

### Plan and gate samples

Ready-made **Licensing Plan** (plan details as JSON) and **Licensing Gate** (`true`/`false` for one feature) scripts are in [`samples/`](samples/README.md):

- [React](samples/react/LicenseChecks.jsx)
- [Vanilla JS](samples/vanilla-js/license-checks.js)
- [Python](samples/python/plan.py) ([gate](samples/python/gate.py))
- [Ruby](samples/ruby/plan.rb) ([gate](samples/ruby/gate.rb))
- [Rust](samples/rust/src/bin/plan.rs) ([gate](samples/rust/src/bin/gate.rs))
- [curl](samples/curl/plan.sh) ([gate](samples/curl/gate.sh))

Server-side gates, which refuse a paid route with HTTP 403 and can't be bypassed from the browser: [FastAPI](samples/python/server_fastapi.py), [Express](samples/node/server_express.js) (backend for React and vanilla JS), [Rack](samples/ruby/license_gate_middleware.rb) and [axum](samples/rust/server/src/main.rs). See [Server-side gate](samples/README.md#server-side-gate-the-one-that-cant-be-bypassed).

## Publish the verifier packages

The four verifiers are packages built from this repo. They are not published yet, and nothing here publishes them. Each one has the same version (`0.1.0`), Apache-2.0 and a README with the one `check_license` call. Run each package's tests before you publish. Then publish from the package folder, logged in to the registry:

```bash
# PyPI (pip install pigeonholes-licensing)
cd verifiers/python && python -m build && python -m twine upload dist/*

# npm (npm install @pigeonholes/licensing); the pigeonholes org must exist on npm
cd verifiers/node && npm publish --access public

# crates.io (cargo add pigeonholes-licensing)
cd verifiers/rust && cargo publish

# pub.dev (dart pub add pigeonholes_licensing); first run `dart test`, then delete `publish_to: none` in pubspec.yaml
cd verifiers/dart && dart pub publish
```

Bump the version in every package together when the format or a verification rule changes (SPEC.md is the source of truth). Then run `tests/make_cases.py` only if the shared fixtures change.

## Online check

If your app calls the server once a day, the signed reply tells it whether the license is `active`, `revoked`, `unknown`, `limit_reached`, `fingerprint_required` or `fingerprint_blocked`:

```bash
curl -s -X POST "https://YOUR_SERVICE_URL/v1/check" \
  -H "Content-Type: application/json" \
  -d '{"license_id":"LIC-...","install_hash":"a-random-id-per-install"}'
```

For one verdict that combines the license, the online check and the 30-day check-in window, call `check_license` (Python), `checkLicense` (Node and Dart) or `check_license` (Rust). It returns one status with `valid_for_paid_features`, `state` (`ok`, `pending`, `blocked`, `expired`, `offline_expired`, `clock` or `invalid`), `tier`, `features`, `licensed_to`, `days_left` and `grace_until`. It makes no network call. The older `evaluate` call still works but does not apply the 30-day window. It returns off when the local license is invalid, or when a fresh reply says `revoked`, `unknown`, `limit_reached`, `fingerprint_required` or `fingerprint_blocked`. With no reply, or a reply past `valid_until`, the local license decides, so offline use keeps working.

**Where the check goes:** to the license's `issuer_url`. A license without one uses the server URL from the app's settings. The server signs its own URL (`LICENSE_ISSUER_URL`) into every reply as `issuer_url`, and the verifier rejects a reply whose `issuer_url` differs from the license's. Older licenses and servers without the field skip that comparison.

**Signed, not encrypted:** license files, replies and key lists are plain JSON that anyone can read. The Ed25519 signature means they can't be changed without detection. There is nothing to decrypt.

**The helper:** `refresh_online_status(license_text, keys, cache_path, endpoint=SERVER_URL)` in Python, or `await refreshOnlineStatus(licenseText, keys, { cachePath, endpoint })` in Node, does the whole check. It sends the request at most once a day, with the machine fingerprint, stores `install_hash`, `install_token`, the reply and `last_seen` in the cache file (never the fingerprint), and falls back to the cached reply when the server is unreachable. It never throws for network errors. Pass its result to `evaluate`:

```python
cache = find_license_cache("QuellDAP")
keys = load_trusted_keys(ROOT_PUBLIC_PEM, cache_path=cache, endpoint=SERVER_URL)
online = refresh_online_status(license_text, keys, cache, endpoint=SERVER_URL)
result = check_license(license_text, keys, "subscription", reply_text=online.reply_text, license_id=lic_id,
                       checked_at=online.checked_at, last_seen=online.last_seen)  # the one call an app needs
```

To check a reply on its own, use `check_online_reply` (Python, with `issuer_url=`), `checkOnlineReply` (Node, with `issuerUrl`) or `check_online_reply_for_issuer` (Rust). They check the reply's signature, the license ID, the issuer and `valid_until`. A cached reply is reused only until `valid_until` passes.

**Offline and air-gapped use:** with no network, the app runs on the license alone until `expires_at` (plus the 14-day grace period). A paid licence (any plan but `opensource`) also needs a successful check-in within a rolling 30 days, counted from the last check-in (or the licence date if there has never been one). After 30 days without one, `check_license` reports `offline_expired` and paid features turn off. There is no offline exemption for paid licences. A revoke takes effect at the next successful check.

**Moving the server:** `issuer_url` is signed into each license, so a new domain needs either a redirect from the old URL or reissued licenses (`python regenerate_licenses.py ... --issuer-url https://NEW_URL`).

**Install tokens:** the first check from a new install returns an `install_token` once, in the signed reply. Store it, and send it as `install_token` on every later check. A check for a known install without the right token gets HTTP 403.

**Clock guard:** store the newest time the app has seen, and pass it to `evaluate` (or `check_online_reply`) as `last_seen`. If the clock moves back more than 5 minutes, paid features turn off until the clock is corrected.

Statuses:
- `active`: paid features stay on.
- `revoked` or `unknown`: paid features turn off at the next successful check.
- `limit_reached`: this install is beyond the license's seat limit, so paid features turn off.
- `fingerprint_required` or `fingerprint_blocked`: a machine-bound licence was checked without a fingerprint, or from a machine still not allowed after 30 days. Paid features turn off. See [Machine binding](#machine-binding).

Sign-in is never blocked.

**Seat limits:** each license has `max_installs` (default 1). The server counts distinct install hashes. Once the limit is reached, a new install gets `limit_reached`. Issue a license with `--max-installs N` to allow more installs.

Let users turn the online check off in settings.

## Privacy and data retention

What the server stores:
- `licenses`: license ID, customer name, contact email and phone (when given), application, plan, features, seat limit, dates, issuer URL, and status.
- `installs`: license ID, a random install ID (`install_hash`), first and last seen times, and a SHA-256 hash of the install token. It never stores the token itself. For machine-bound licences it also keeps a SHA-256 of the app's fingerprint hash (`fingerprint_hash`, and `pending_since` for a machine waiting to be allowed), and the license keeps the `allowed_fingerprints` list.

What it doesn't store: names, emails, IP addresses, or raw machine identifiers (only the hash of a hash above). Customer names are only in the `licenses` records you create.

What is logged: the hosting platform keeps request logs, which include client IP addresses and the path. The app logs only rate-limited IPs. Set a retention period in your platform (for example, 30 days for Cloud Run logs) and tell customers what you keep.

Retention for installs: delete install records for licenses that have ended. In Firestore, you can set a TTL policy on the `last_seen` field of `installs` (Firestore console: Time-to-live).

Retention policy (for customers and your records):
- License records and install records are kept for as long as the license is valid.
- After the license expires, they are kept for another 30 days, then deleted completely.
- Contact details (`client_email`, `client_phone`) are kept on the same schedule, and are never written to license files or server replies.
- Run `python purge_expired.py --firestore-project YOUR_PROJECT --dry-run` to list records past the 30 days. Run it without `--dry-run` to delete them. It asks you to type DELETE first. Run it on a schedule if you want it automatic.
- To delete one record when a customer asks, delete the license and its install records in the Firestore console.

Tell customers that the daily check sends the license ID, a random install ID and, for machine-bound licences, a hash of the machine ID and hostname to your server, and that you keep the records above, including their contact details, under the retention policy above.

## Known limits

- A leaked license file can still use up seats, since the file is the only thing a customer holds. Install tokens stop spoofing, not leaks. To free a seat, delete the install document in Firestore (or the JSON file). Consider a reset process for customers.
- Installs created before install tokens existed have no token, so they get HTTP 403. Delete their install document so they activate again and get a token.
- Rate limits are per instance, and the client IP comes from the last `X-Forwarded-For` entry. Add platform-level limits (Cloud Armor, AWS WAF, or similar) for a global cap.
- Machine binding is a deterrent too: the fingerprint comes from the app, so a patched app can send any value. It stops casual copying of a license file and its cache to another machine.

## Use another database

The server and the scripts talk to storage through one small interface, in `app/storage.py`. Any NoSQL database works if you implement these methods. The scripts (`issue_license.py`, `license_admin.py`, `regenerate_licenses.py`, `purge_expired.py`, `report_overused.py`) use the same interface, so they work with any backend:

| Method | What it does |
|---|---|
| `get_license(license_id)` | Return the license document as a dict, or `None`. |
| `get_install(license_id, install_hash)` | Return the install record (including `token_hash`), or `None`. |
| `save_install(license_id, install_hash, seen_at, token_hash=None)` | Create or update the install. Keep `first_seen` on updates. Store `token_hash` when given. |
| `set_license_status(license_id, status)` | Set `active` or `revoked`. |
| `count_installs(license_id)` | Count distinct install hashes for the license. |
| `list_licenses(status=None, application=None)` | Return license documents (each with `license_id`), optionally filtered. Used by the admin scripts. |
| `put_license(license_id, doc)` | Create or replace a license document. Used by `issue_license.py`. |
| `delete_license(license_id)` | Delete a license and its install records. Used by `purge_expired.py`. |
| `list_installs(license_id)` | Return the license's install records (`install_hash`, `first_seen`, `last_seen`, `fingerprint_hash`, `pending_since`). Used by `report_overused.py` and `license_admin.py`. |
| `set_install_fields(license_id, install_hash, fields)` | Merge fields into one install record. Used by the fingerprint check. |
| `set_allowed_fingerprints(license_id, fingerprints)` | Replace the license's `allowed_fingerprints` list. Used by the fingerprint check and `allow-fingerprint`. |

Steps:
1. Subclass `Storage` in `app/storage.py`, and implement all thirteen methods. Use the `JsonStorage` and `FirestoreStorage` classes as examples.
2. Add a branch to `build_storage()` for your new name, for example `LICENSE_STORAGE=postgres`.
3. Store the connection details in environment variables, not in code.
4. Store installs with a unique key on `(license_id, install_hash)`, so a repeat check doesn't create a second seat.
5. Add a test in `tests/test_server.py` for your backend, reusing the seat-limit test.

Example: Postgres with `psycopg` (sketch, not tested):

```python
class PostgresStorage(Storage):
    def __init__(self, dsn):
        import psycopg
        self.conn = psycopg.connect(dsn, autocommit=True)

    def get_license(self, license_id):
        row = self.conn.execute(
            "SELECT license_id, status, plan, customer, max_installs FROM licenses WHERE license_id = %s",
            (license_id,)).fetchone()
        return dict(zip(["license_id", "status", "plan", "customer", "max_installs"], row)) if row else None
    # ...implement the other ten methods the same way
```

Works with any SQL database. For DynamoDB, Cosmos DB, or MongoDB, use the same thirteen methods with that database's client.

## Run on other cloud platforms

The server reads only environment variables and mounted files, so it runs on any cloud. Each platform supplies the same settings in its own way:

| Need | Google Cloud | Azure | AWS | DigitalOcean or any host |
|---|---|---|---|---|
| Database | `LICENSE_STORAGE=firestore` | `cosmos` (stub) | `dynamodb` (stub) | `postgres` (stub, `DATABASE_URL`) |
| Database login | Application Default Credentials | `COSMOS_ENDPOINT`, `COSMOS_KEY` | default AWS credential chain (IAM role) | `DATABASE_URL` |
| Signing key | Secret Manager, mounted as a file | Key Vault, mounted as a file | Secrets Manager, mounted as a file | env var or file |
| Deploy | `gcloud run deploy --source .` | `az containerapp up` | App Runner or ECS | App Platform or any Docker host |

The `cosmos`, `dynamodb` and `postgres` adapters are stubs. Selecting one fails with a clear message until someone implements the thirteen storage methods. Everything else in the table works as shown. Keep the rule: never call a cloud's login system from app code, and read secrets only from environment variables or mounted files.

The server is a standard FastAPI app in a Docker image, so it runs anywhere that runs containers.

- **Any container host** (Fly.io, Render, a VPS, Kubernetes): build the `Dockerfile` and run it. Set the same environment variables as in the table above.
- **AWS Lambda:** wrap the app with [Mangum](https://github.com/Kludex/mangum). Add this to a new `lambda_handler.py`:

  ```python
  from mangum import Mangum
  from app.main import app

  handler = Mangum(app)
  ```

  Deploy with a container image, or with a zip file that includes `app/` and the dependencies. Store the signing key in Secrets Manager and load it at startup.

- **Azure Functions:** use a container-based app, or the Python ASGI support. Store the signing key in Key Vault.

- **Cloudflare Workers:** the server is Python, and Workers run JavaScript. You'd port `app/main.py` to JavaScript, and reuse `verifiers/node/licensing.js` for signing checks. Treat this as a new implementation, and run `verifiers/cases.json` against it.

Things to change on any platform:
- The rate limit lives in memory, per instance. For a global limit, use the platform's gateway rate limiting (for example Cloud Armor, AWS WAF, or Cloudflare rate limiting).
- Scale-to-zero platforms restart the process often, so the signing key must load on each cold start from the secret store, not from a file in the image.

## Signing key for local builds

The Docker scripts never keep the signing key in the project folder. Each one reads the key from one of two places:

1. `LICENSE_SIGNING_KEY_FILE`: a PEM file outside the project, such as `~/.config/licensing/private.pem`. Use this if you have no cloud access.
2. `LICENSE_KEY_SOURCE`: `gcloud` (default), `aws` or `azure`. The script fetches the key into a temp file and deletes it when the script exits.

Set the variables in your shell before running the script. Don't put them in `.env`, because `.env` is copied into the image. `LICENSE_SECRET_NAME` defaults to `license-signing-key`.

### Create the secret (once per cloud account)

Run the command for your provider. It stores the key in the place the local build reads from. Replace `license-signing-key` if you use another name.

**Google Cloud (gcloud)**

```bash
gcloud secrets create license-signing-key --project YOUR_PROJECT --replication-policy=automatic
gcloud secrets versions add license-signing-key --project YOUR_PROJECT --data-file=private.pem
```

Fetch it locally: `export LICENSE_GCP_PROJECT=YOUR_PROJECT`, then run the script.

**AWS (Secrets Manager)**

```bash
aws secretsmanager create-secret --name license-signing-key --secret-string file://private.pem
```

Fetch it locally: `export LICENSE_KEY_SOURCE=aws`, then run the script. Your AWS credentials and region must be set in the shell.

**Azure (Key Vault)**

```bash
az keyvault secret set --vault-name YOUR_VAULT --name license-signing-key --file private.pem
```

Fetch it locally: `export LICENSE_KEY_SOURCE=azure LICENSE_AZURE_VAULT=YOUR_VAULT`, then run the script. You need the `az` CLI and `az login`.

**Cloudflare (Workers secret)**

```bash
npx wrangler secret put LICENSE_SIGNING_KEY < private.pem
```

Cloudflare secrets are write-only, so the scripts can't read them back. This stores the key for a Worker deploy only. For local builds, use one of the other options above.

**GitHub (Actions secret)**

```bash
gh secret set LICENSE_SIGNING_KEY < private.pem --repo YOUR_ORG/YOUR_REPO
```

GitHub secrets are also write-only. Use this for CI, and keep the local copy in one of the other stores above or in a local file.

**Local file (no cloud)**

```bash
mkdir -p ~/.config/licensing && cp private.pem ~/.config/licensing/private.pem && chmod 600 ~/.config/licensing/private.pem
export LICENSE_SIGNING_KEY_FILE=~/.config/licensing/private.pem
```

On Windows, use `%USERPROFILE%\.config\licensing\private.pem` and `set LICENSE_SIGNING_KEY_FILE=...` instead.

The root key (`keys/root_private.pem`) is not used by these scripts. It is only used offline by `sign_keylist.py`.

## Set up the server on Google Cloud

This walks through a first install on Google Cloud: Firestore for the license store, Secret Manager for the signing key, and Cloud Run for the online check. It is written for Windows and PowerShell, with the Linux or Mac form given where it differs. Run every step on your own PC, and never commit anything from this list to git.

You need: the `gcloud` CLI signed in (`gcloud auth login`), Python 3.11 or newer with this repo's `requirements.txt` installed, and a Google Cloud project with billing turned on. This guide uses `YOUR_PROJECT` and region `europe-west1`. Replace them everywhere.

**1. Set the project and turn on the services**

```bash
gcloud config set project YOUR_PROJECT
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com firestore.googleapis.com
```

**2. Create the Firestore database (once)**

```bash
gcloud firestore databases create --location=europe-west1 --project=YOUR_PROJECT
```

Use Native mode, which is the default. The server stores licences and install records here. The `licenses` collection fills in as you issue licences.

**3. Create the signing key and store it in Secret Manager (once)**

This key signs every licence and every online check reply. Anyone who has it can issue licences, so keep the copy on your PC short-lived.

Make the key, writing it to a file outside the repo (use `python3` on Linux or Mac):

```bash
mkdir -p ~/.config/licensing
python -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as K; from cryptography.hazmat.primitives import serialization as s; open('private.pem','wb').write(K.generate().private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()))"
```

Store it, then delete the local copy:

```bash
gcloud secrets create license-signing-key --project YOUR_PROJECT --replication-policy=automatic
gcloud secrets versions add license-signing-key --project YOUR_PROJECT --data-file=private.pem
```

On Windows PowerShell, `private.pem` is written to the current folder by the same command. Delete the local file once the secret is stored (`del private.pem`, or `rm private.pem` on Linux and Mac). To sign later, read it back with `gcloud secrets versions access latest --secret license-signing-key --project YOUR_PROJECT` instead of keeping a copy. Keep the same key forever: rotating it is covered in [Key rotation](#key-rotation-kid).

**4. Create the root key (once, offline)**

The root key signs the key list, so apps can trust new signing keys without an update. It is never stored in the cloud.

```bash
python sign_keylist.py init-root --out keys/root_private.pem
```

This writes `keys/root_private.pem` (keep it offline, and put a backup on a USB stick in a safe place) and `keys/root-public.pem`. The public key ships inside your apps. Losing the root key means every app must be updated before it trusts a new key.

**5. Build the signed key list**

Add the public half of the signing key to `keys.json`, reading the key straight from Secret Manager so it is never saved:

```bash
gcloud secrets versions access latest --secret license-signing-key --project YOUR_PROJECT | python sign_keylist.py make-keys --kid k1 --key-stdin --out keys.json
python sign_keylist.py sign --root-key-file keys/root_private.pem --keys keys.json --out keylist.json
```

`keys.json` holds public keys only. `keylist.json` is the signed list the server serves at `GET /v1/keys`.

**6. Get the Firestore service key (not needed on Cloud Run)**

Cloud Run uses its own service account, so it needs no key file. Step 7 sets the permissions it needs. Only download a key (`gcp-sa.json`) when you run the issuer or the scripts from your PC against Firestore with `GOOGLE_APPLICATION_CREDENTIALS`. Create one in the Google Cloud console under IAM and admin, Service accounts, then Keys, then Add key, JSON. Keep the file outside the repo, and never commit it.

**7. Give the Cloud Run service account access**

```bash
PROJECT_NUMBER=$(gcloud projects describe YOUR_PROJECT --format="value(projectNumber)")
gcloud secrets add-iam-policy-binding license-signing-key --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role=roles/secretmanager.secretAccessor --project YOUR_PROJECT
gcloud projects add-iam-policy-binding YOUR_PROJECT --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role=roles/datastore.user
```

On Windows PowerShell, replace `$(...)` with the number that `gcloud projects describe YOUR_PROJECT --format="value(projectNumber)"` prints.

**8. Fill the build folder**

Make one folder, outside the repo if you like, and put these in it:

| File | Where it comes from |
|---|---|
| `Dockerfile`, `.gcloudignore` | copy from this repo |
| `keylist.json` | step 5 |
| `root-public.pem` | step 4 (`keys/root-public.pem`). It goes in the build folder and inside each app |
| `.env` | copy `.env.example` and set `LICENSE_STORAGE=firestore`, `LICENSE_FIRESTORE_PROJECT=YOUR_PROJECT`, `LICENSE_ISSUER_URL` (set it after step 9) |

Then follow [Deploy to Cloud Run](#deploy-to-cloud-run) from step 1 there, which runs the deploy from this folder.

**9. Deploy, then set the issuer URL**

Deploy as in [Deploy to Cloud Run](#deploy-to-cloud-run). Get the service URL with `gcloud run services describe license-check --region europe-west1 --format="value(status.url)"`, put it in `.env` as `LICENSE_ISSUER_URL`, and deploy once more. The URL must start with `https`.

**10. Check it works**

```bash
curl -s https://YOUR_SERVICE_URL/v1/health
```

It should print `{"ok":true}`. Then run the three checks in `SKILL.md`, Step 3.

**11. Issue a first test licence**

From the repo, with the key read from Secret Manager (so nothing is written to disk):

```bash
python issue_license.py --customer "Test Ltd" --application QuellDAP --plan subscription --client-email you@example.com --expires-days 30 --key-secret license-signing-key --project YOUR_PROJECT --issuer-url https://YOUR_SERVICE_URL --firestore-project YOUR_PROJECT --dry-run
```

Drop `--dry-run` to write it. The licence file goes to `licenses/<application>/`. Send it to the customer, and never send the signing key.

## Files needed to build

Put these in the same folder as the `Dockerfile`:

| File | What it is | Made by |
|---|---|---|
| `Dockerfile` | the build recipe | this repo |
| `.gcloudignore` | tells `gcloud run deploy --source .` which files to upload (Cloud Run only) | this repo |
| `keylist.json` | your signed key list | `sign_keylist.py` on your PC |
| `root-public.pem` | the root public key | `sign_keylist.py init-root` |
| `.env` | settings (copy `.env.example`) | you |
| `private.pem` | not in the folder. The Docker scripts read it from `LICENSE_SIGNING_KEY_FILE` or your cloud secret store, then mount it at run time. | `issue_license.py` setup |
| `gcp-sa.json` | Firestore service-account key (only if `.env` sets `GOOGLE_APPLICATION_CREDENTIALS`) | Google Cloud console |

The app code is fetched from the public GitHub repo during the build, so you don't need the `app/` folder.

Run `DockerBuild.bat` (Windows) or `./DockerBuild.sh` (Linux and Mac) from that folder. It checks for each file, stops with a clear message if one is missing, then builds and runs the server. Or build by hand with `docker build -t license-check .`.

## Settings in a .env file

Copy `.env.example` to `.env` in the repo root and fill it in. The server and every script read it, so you don't need to pass the storage flags each time. `.env` is gitignored. Real environment variables override it. Cloud Run ignores the file, so set the same variables on the service at deploy time.

## Deploy to Cloud Run

Run these from the folder that holds the `Dockerfile`, `keylist.json`, `root-public.pem` and `.env`. Cloud Build builds the image in Google Cloud. `.gcloudignore` sets what is uploaded: only those four files (and `gcp-sa.json` if present). Keep it in that folder. Without it, `gcloud` skips everything in `.gitignore`, which includes `keylist.json`, `root-public.pem` and `.env`, and the build fails at `COPY` with "not found". If `gcloud` reports "Building using Buildpacks", you are in the wrong folder.

**1. One-time setup** (replace the project ID if yours differs):
```
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project pigeonholes-license-server
PROJECT_NUMBER=$(gcloud projects describe pigeonholes-license-server --format="value(projectNumber)")
gcloud secrets add-iam-policy-binding license-signing-key --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role=roles/secretmanager.secretAccessor --project pigeonholes-license-server
gcloud projects add-iam-policy-binding pigeonholes-license-server --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role=roles/datastore.user
```
On Windows, replace `$(...)` with the number printed by `gcloud projects describe pigeonholes-license-server --format="value(projectNumber)"`.

**2. Deploy:**
```
gcloud run deploy license-check --source . --region europe-west1 --project pigeonholes-license-server --allow-unauthenticated --min-instances 0 --set-env-vars "LICENSE_STORAGE=firestore,LICENSE_FIRESTORE_PROJECT=pigeonholes-license-server,LICENSE_KID=k1,LICENSE_SIGNING_KEY_PATH=,LICENSE_ISSUER_URL=https://YOUR_SERVICE_URL" --set-secrets LICENSE_SIGNING_KEY=license-signing-key:latest
```
Keep `LICENSE_SIGNING_KEY_PATH=` (empty). `.env` is copied into the image and sets `LICENSE_SIGNING_KEY_PATH=private.pem`, which doesn't exist on Cloud Run. The empty value overrides it, so the key comes from Secret Manager.

**3. Check it:** get the URL with `gcloud run services describe license-check --region europe-west1 --format="value(status.url)"`, then run the three checks in SKILL.md Step 3. On the first deploy you don't know the URL yet: deploy, read the URL, then deploy again with `LICENSE_ISSUER_URL` set to it (or to your own domain, if you map one).

### Redeploy after an update

The `Dockerfile` clones `master` from GitHub during the build, so a redeploy picks up whatever is merged there. Your `keylist.json`, `root-public.pem` and `.env` come from the build folder.

1. Merge the change into `master` on GitHub.
2. Open a shell in the build folder (the one with the `Dockerfile`, `keylist.json`, `root-public.pem` and `.env`). If you keep that folder in a checkout of this repo, run `git pull` first so the `Dockerfile` is current too.
3. Sign in if your session has expired: `gcloud auth login`.
4. Run the deploy command from step 2 above, unchanged. It builds a new image and starts a new revision; traffic moves to it once it passes its health check.
5. Check it: `curl -s https://YOUR_SERVICE_URL/v1/health` should print `{"ok":true}`, then run the three checks in SKILL.md Step 3.
6. If something is wrong, send traffic back to the previous revision: `gcloud run revisions list --service license-check --region europe-west1`, then `gcloud run services update-traffic license-check --region europe-west1 --to-revisions REVISION_NAME=100`.

No data migration is needed for tiers, the one-year expiry or machine binding: new fields are added to Firestore records as they are written, and old licences without `bind_machine` behave as before. The issuer scripts (`issue_license.py`, `license_admin.py`, `report_overused.py`) run on your PC, so update them with `git pull` and `.venv` pip install there, not on Cloud Run.

## Deploy the server (other options)

Set the variables from the table below, then run this from the repo root. For Cloud Run:

```bash
gcloud run deploy license-check --source . --region REGION \
  --set-env-vars LICENSE_STORAGE=firestore,LICENSE_FIRESTORE_PROJECT=YOUR_PROJECT \
  --set-secrets LICENSE_SIGNING_KEY=license-signing-key:latest \
  --allow-unauthenticated --min-instances 0
```

Configuration (environment variables):

| Variable | Purpose |
|---|---|
| `LICENSE_STORAGE` | `json` (default, local testing) or `firestore` |
| `LICENSE_JSON_PATH` | JSON file path when storage is `json` |
| `LICENSE_FIRESTORE_PROJECT` | Google Cloud project ID when storage is `firestore` |
| `LICENSE_SIGNING_KEY_PATH` | Path to the Ed25519 private key PEM |
| `LICENSE_SIGNING_KEY` | Alternative: the PEM text itself |
| `LICENSE_VALID_DAYS` | How long a signed reply stays valid (default 7) |
| `LICENSE_KID` | The `kid` written into every signed reply (default `k1`) |
| `LICENSE_RATE_LIMIT_PER_MIN` | Checks per minute per client IP (default 60) |
| `LICENSE_KEYLIST_PATH` | Path to the signed key list served at `GET /v1/keys` (optional) |
| `LICENSE_ISSUER_URL` | This server's public URL, signed into every reply as `issuer_url`, and the default `--issuer-url` for `issue_license.py` (optional; no trailing `/`) |

Run locally:

```bash
pip install -r requirements.txt
LICENSE_STORAGE=json LICENSE_JSON_PATH=dev-data.json \
LICENSE_SIGNING_KEY_PATH=/path/to/private.pem \
uvicorn app.main:app --reload
```

## Test

Run the tests from the repo root:

- `pytest -q` runs the Python verifier and server tests.
- `node --test tests/node/test.js` runs the Node verifier tests.
- `cargo test` in `verifiers/rust/` runs the Rust tests.

The shared cases in `verifiers/cases.json` must pass in every verifier. The online replies in `verifiers/online-replies.json` (checked with `verifiers/online-public.pem`) cover the reply check. Python, Node, and Rust pass them. Dart is untested.

The repo includes two GitHub Actions workflows: `.github/workflows/tests.yml` runs the Python and Node tests on every push and pull request, and `.github/workflows/dco.yml` fails a pull request that has a commit without a `Signed-off-by` line.

## Contributing

Contributions are welcome. Every commit must be signed off under the [Developer Certificate of Origin](DCO), which `git commit -s` does for you. See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

Agents working on this repo read `AGENTS.md` (copied as `CLAUDE.md` and `GEMINI.md`). It lists the standing rules and which docs to update with each change.

## License

Copyright 2026 Usman Ahmad.

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.

The license templates in `templates/licenses/` are separate: the skill copies them into the projects you apply it to, and they do not change this repo's license. The standard license texts keep their own terms and copyright notices.
