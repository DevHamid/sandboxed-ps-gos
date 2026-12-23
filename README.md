# SandboxedPS (sandboxed-ps-gos)

Unofficial, unaffiliated flashable packages for GrapheneOS's sandboxed Google
Play. Inspired by NikGapps (github.com/nikgapps/config).

**This project is NOT made, endorsed or supported by GrapheneOS or Google.**
It only reuses GrapheneOS's published, Google-signed Play packages and its
sandboxed-Play design.

## What you get

- `SandboxedPS-<api>-<abi>-<name>-recovery.zip` — flash in a custom recovery.
- `SandboxedPS-<api>-<abi>-<name>-magisk.zip` — install as a Magisk/KernelSU
  module.

Both contain the same payload: the official Google-signed Play packages
(GMS, Play Store, GSF where applicable) plus `app.grapheneos.gmscompat.config`,
pulled digest-verified from GrapheneOS's app repository, plus a manifest
recording every version, hash and source URL.

## The hard gate

The installer refuses to run unless the target ROM already ships the
GrapheneOS **GmsCompat** layer (`GmsCompat.apk` in `/system` or `/product`).
A zip cannot provide that layer — it is framework code
(framework.jar hooks, libcore/bionic changes, SELinux policy, the
platform-signed GmsCompat app and its separately-signed helper library) that
must be built into the ROM.

Install this package only on a ROM that already has GmsCompat active. On any
other ROM the installer aborts with a clear message.

## Build matrix (GitHub Actions)

One job per config in `configs/<api>/<name>.config`:

| config | API | ABI | placement | packages |
|--------|-----|-----|-----------|----------|
| configs/33/arm64-v8a.config | 33 | arm64-v8a | user-app | gms, vending, gsf, gmscompat-config |
| configs/34/arm64-v8a.config | 34 | arm64-v8a | user-app | gms, vending, gmscompat-config |
| configs/35/arm64-v8a.config | 35 | arm64-v8a | user-app | gms, vending, gmscompat-config |
| configs/36/arm64-v8a.config | 36 | arm64-v8a | user-app | gms, vending, gmscompat-config |
| configs/37/arm64-v8a.config | 37 | arm64-v8a | user-app | gms, vending, gmscompat-config |

API 33–34 are verified to fit the Play variants GrapheneOS publishes. API 35+
needs newer Play variants (minSdk 35) that exist in metadata but are much
larger and untested here.

## How the install works

- recovery zip: hard gate → payload to `/system/etc/sandboxed-ps/` (system-app)
  or staged to `/data/local/tmp/sandboxed-ps/` (user-app), then installed at
  first boot by an init service. Each package goes in through one
  `pm install-create`/`install-write`/`install-commit` session so split APKs
  (Play Store ships 80 files, GMS 14) land atomically; packages already at or
  above the packaged versionCode are skipped.
- Magisk module: same payload under the module path; `service.sh` runs
  `install.sh` at boot.

## What's NOT in this package

- `app.grapheneos.gmscompat` itself (not published by GrapheneOS as an
  installable APK).
- The GmsCompat framework patch set, libcore/bionic changes, SELinux policy,
  or the platform-signed helper library.
- Any modified or re-signed APK — all APKs are byte-identical to Google's
  release, verified by SHA-256 against GrapheneOS's signed metadata.

## Docs in this repo

- `AGENTS.md` — worker/orchestrator contract (kanban caps, two-docs rule,
  disk rule, no-local-build rule).
- `docs/FEASIBILITY.md` — why a zip cannot carry the compat layer, API caps,
  the infinity-x GSI scan result, RestlessOS assessment.
- `PROGRESS.md` / `CHANGELOG.md` — per-run technical and plain-language logs.

## Release announcements

New releases are announced by the Hermes cron `release-announce-sandboxed-ps`
(`f79ddc08a2a4`) every 5 min, deduped by release id; CI-only lanes
(ci-logs, shell-dev) are ignored.

## Does my ROM already have the layer?

```sh
./tools/scan-image.sh path/to/system.img.xz   # GSI / ROM image, streamed
./tools/scan-image.sh --adb                   # or the connected device
```

Exit code 0 means the layer is present and this package will work; 1 means it is
absent. The decisive marker is `com/android/internal/gmscompat/IGmsCompatLib` in
the framework, which is what GMS imports from the boot classpath.

Verified carriers as of 2026-12-23: **BestGSI 17QPR0** (arm64-ab, ships without
Play) and **RestlessOS 17.0.0-202611021750**. Infinity-X GSI vanilla does not
carry it.

## Verification

`python3 tools/selftest.py` runs offline, with no device and no network: it
drives `update-binary` against simulated ROM trees (with and without the
GmsCompat layer), drives `install.sh` against a simulated `pm`, and rebuilds a
package to confirm every manifest digest matches the payload. CI runs it as a
`selftest` job that `build` depends on.
