# FEASIBILITY.md — SandboxedPS on custom ROMs (sandboxed-ps-gos)

## The problem

GrapheneOS's sandboxed Google Play is not just four APKs. Every Play package
declares:

    staticDeps: app.grapheneos.gmscompat >= 1000

and GMS itself imports:

    com.android.internal.gmscompat.IGmsCompatLib

Both are supplied by the GrapheneOS compatibility layer:

- GmsCompat app (platform_apis: true, imports hidden framework API)
- GmsCompatLib helper library (separately signed APK, loaded into GMS
  processes by framework hooks)
- GmsCompatConfig / AppCompatConfig flag sets
- framework.jar patches + libcore/bionic changes + SELinux policy

This layer cannot be injected into an existing image: it needs the framework
rebuilt, platform-signed, and flashed as part of the system partition. A
recovery zip or Magisk module physically cannot carry it.

Evidence in this repo: tools/fetch-play-layer.py (line 39-42),
tools/build-package.py manifest gate, installer/update-binary gate.

## What this repo DOES deliver

A NikGapps-style flashable package containing:

- the official, unmodified, Google-signed Play packages that GrapheneOS
  publishes (GMS, Play Store, GSF where applicable),
- app.grapheneos.gmscompat.config (the flag set the framework reads),
- a hard installer gate that checks for GmsCompat.apk on the target ROM,
- a boot-time user-app installer (GrapheneOS model: Play as ordinary user
  apps, not system/priv-app).

## What this repo does NOT deliver (and cannot)

- app.grapheneos.gmscompat itself — not in GrapheneOS's app metadata
  (verified: `packages: 21` in metadata.1.0.sjson, no gmscompat package
  entry; app.grapheneos.gmscompat.lib exists as an entry but with empty
  variants, meaning it is not downloadable).
- The framework patches, libcore/bionic changes, SELinux policy, or the
  platform-signed GmsCompat.apk helper library.

## API-level caveat (verified from live metadata)

The Play variants GrapheneOS publishes are capped:

- GMS: maxSdk 34 for the API-31+ arm64-v8a variants (vc 244034029);
  newer 26.x variants need minSdk 35.
- Play Store: 42.x–53.x, minSdk 31–34.
- GSF: only minSdk 32–34, one APK each (`android < 35` static dep).
- gmscompat.config: minSdk 32, vc 179.

So this package targets API 33–34 reliably. API 35+ needs newer Play
variants (minSdk 35) that are present in metadata but much larger
(367–379 MB each for GMS 26.x) and untested here.

## The infinity-x GSI check (user suggestion #4)

Scanned the VANILLA A17 QPR0 GSI
(Doze-off/ProjectInfinity-X_gsi tag 2026-12-05, 1.0 GB xz) with
`strings | grep -i gmscompat`: 0 occurrences. Conclusion: that GSI does not
ship a GmsCompat layer; it is not a layer source for this project.

## RestlessOS (user suggestion) — not usable as-is

cawilliamson/treble_restlessos (android-17.0 branch) carries
platform_packages_apps_GmsCompat patches and frameworks_base GmsCompat
references, but it is a full AOSP/GrapheneOS-derived GSI build needing EC2
spot instances and ~300 GB — outside this repo's GitHub Actions-free-runner
constraint. It is a reference, not a dependency.

## Verdict

- Rebuild the framework on GitHub Actions free runners? NO — disk/time cap,
  and larger runners are org-only billed even for public repos.
- Flashable sandboxed Play as NikGapps-style zip? YES — for ROMs that already
  ship GmsCompat. That is this repo's deliverable.
- Making Play work on a ROM without GmsCompat? NO — not from a zip. Needs
  a full ROM source build with the GrapheneOS patch set.

## Open items

- [ ] Test install on a ROM that ships GmsCompat (gate passes, packages
      install as user apps).
- [ ] API 35+ variant size/fit check (367+ MB GMS 26.x vs free-runner disk).
- [ ] Document the exact GmsCompat detection paths per ROM variant.
