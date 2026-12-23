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


## Verified: which images actually carry the layer (2026-12-23)

Scanned by streaming each image through `xz -dc | strings -n 10 | grep` (no
1 GB download kept on disk). This settles the earlier "lead only" entries.

**BestGSI 17QPR0** — `BestGSI_Arm64_AB.img.xz` (729 MB): **carries the layer.**

```
app.grapheneos.gmscompat.lib.GmsCompatLibImpl
Lcom/android/internal/gmscompat/IGmsCompatLib;
/gmscompat_fd_
<allow-in-power-save package="app.grapheneos.gmscompat" />
app.grapheneos.gmscompat.permission.CLIENT
```

`IGmsCompatLib` is the interface GMS imports from the boot classpath, so its
presence means the framework-side hooks are compiled in, not just the APKs.

**RestlessOS 17.0.0-202611021750** — `-erofs.img.xz` (1.1 GB): **carries the
layer.**

```
GmsCompat.apkoat          GmsCompatLib.apkoat
/gmscompat_fd_            /gmscompat_fd_%d
app.grapheneos.gmscompat.xml          (sysconfig allowlist)
<allow-in-power-save package="app.grapheneos.gmscompat" />
```

Earlier Infinity-X GSI vanilla (2026-12-05) scanned **0** occurrences: not a
carrier. So "any GSI has it" is false and "no GSI has it" is false - it is a
per-image property that must be scanned, and two of the three tested have it.

## Why you cannot extract the layer into another ROM

The APK parts are extractable (`/system/app/GmsCompat`, `GmsCompatLib`), and
with a privapp-permissions whitelist plus `sepolicy.rule` in a Magisk module
they can even satisfy `staticDeps: app.grapheneos.gmscompat >= 1000`, so the
Play packages will *install*. They still will not work, because:

- `com.android.internal.gmscompat.IGmsCompatLib` lives in the ROM's
  **framework** (boot classpath), not in any APK. Without it, GMS's
  `staticDeps` are met but its calls into the compat interface fail.
- `GmsCompat.apk` is `platform_apis: true` and `SHOW_UI` is
  `signature|privileged`; it must be signed with the platform key, which is
  unique per ROM and not obtainable.
- Copying a foreign `framework.jar` over another ROM's is a bootloop: the
  classpath is odex/vdex-compiled against that build and its checksums are
  verified at boot.

So the layer travels **with the image it was built into**, and only that way.
That leaves two real routes: use a GSI that carries it (proven above), or build
it into the ROM from GrapheneOS's patch set - which needs a full source tree
(~300 GB, 5 h+), i.e. not a free GitHub runner.
