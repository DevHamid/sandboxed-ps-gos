# PROGRESS.md — sandboxed-ps-gos (technical)

## 2026-12-22 — repo scaffolded (run r1)

- Created `DevHamid/sandboxed-ps-gos` (public, unofficial, unaffiliated with
  GrapheneOS). Clone at /opt/data/sandboxed-ps-gos, origin/main.
- tools/fetch-play-layer.py — digest-verified fetcher for the four publishable
  Play packages from https://apps.grapheneos.org/metadata.1.0.sjson
  (gms, vending, gsf, gmscompat-config). Verified against live metadata:
  packages: 21; GmsCompat NOT in metadata; app.grapheneos.gmscompat.lib exists
  but with empty variants (not downloadable).
- tools/build-package.py — builds recovery.zip + Magisk/KernelSU module zip
  from a layer + NikGapps-style config, with manifest.json recording versions,
  digests, sources, and a hard GmsCompat gate entry.
- tools/ci-matrix.py — emits the GitHub Actions build matrix from configs/*.
- installer/update-binary — recovery shell installer; aborts unless
  GmsCompat.apk found in /system or /product.
- installer/install.sh — boot-time user-app installer (user-app placement).
- installer/sandboxed-ps.rc — init service triggering install.sh.
- installer/magisk-update-binary — module update-binary.
- configs/33..37/arm64-v8a.config — API 33–37, arm64-v8a, user-app placement.
- .github/workflows/build.yml — fetch → build → upload artifact → release
  `sandboxedps-YYYYMMDD` with --clobber.
- AGENTS.md, README.md, docs/FEASIBILITY.md written.

Evidence: metadata scan printed above (GMS vc 244034029 arm64-v8a minSdk 31
maxSdk 34, 14 files 179 MB; Play Store vc 84251530..85354840; gsf minSdk 32-34;
gmscompat.config vc 179 minSdk 32).

## 2026-12-22 — local dry-run verification (planned)

- Run fetch-play-layer.py --dry-run for api 33 arm64-v8a.
- Run build-package.py against a synthesized layer (offline verifier).
- Verify zip contents: manifest.json, payload paths, update-binary,
  install.sh, DISCLAIMER.txt.

Blocked: none. Storage /opt/data at 76% (4.8 GB free) — below 95% threshold,
no cleanup needed.


## 2026-12-22 — local toolchain verified (run r2)

- fetch-play-layer.py --api 33 --abi arm64-v8a: downloaded all 4 publishable
  packages, digests verified against GrapheneOS's signed metadata:
  - com.google.android.gms vc 244034029 (24.40.34), 14 files, 179.6 MB
  - com.android.vending vc 85202230 (52.0.22-31), 80 files, 113.6 MB
  - com.google.android.gsf vc 33 (13), 1 file, 7.3 MB
  - app.grapheneos.gmscompat.config vc 179 (179), 1 file, 24.8 KB
  Total ~300 MB, every SHA-256 matched metadata.
- build-package.py --config configs/33/arm64-v8a.config --layer ... --out ...:
  built both zips successfully (~300.6 MB each):
  - SandboxedPS-33-arm64-v8a-sandboxed-ps-verify-recovery.zip
    (update-binary + updater-script + payload under system/etc/sandboxed-ps/
    + install.sh + sandboxed-ps.rc + manifest.json + config + DISCLAIMER.txt;
    96 payload files)
  - SandboxedPS-33-arm64-v8a-sandboxed-ps-verify-magisk.zip
    (update-binary + module.prop + service.sh + same payload + manifest;
    97 payload files)
- manifest.json verified: name=sandboxed-ps, api=33, placement=user-app,
  gate.requires=['GmsCompat.apk'], layer packages all 4 with version codes,
  signatures, staticDeps and per-file digests.
- Zip contents listed programmatically — both zips complete and consistent.

Conclusion: the fetch → build → zip pipeline works end-to-end locally.
GitHub Actions free runners can run it (no source build, only download + zip
assembly; ~300 MB per API/ABI fits the ~90 GB runner disk).

Next: push to origin/main, let CI build the matrix, then create a release
from CI artifacts.


## 2026-12-22 — CI fully green, first release published (run r3)

- GitHub Actions CI: all 5 build jobs (API 33/34/35/36/37, arm64-v8a) completed
  success. Run 51175293890.
- Release job: fixed two issues — (1) added workflow-level
  `permissions: contents: write` so GITHUB_TOKEN can create releases (was
  HTTP 403), (2) replaced `artifacts/*/*.zip` glob with
  `find artifacts -name '*.zip' -type f -print0` because merge-multiple
  extracts all zips into artifacts/ at one level.
- Release `sandboxedps-20261222` published at
  https://github.com/DevHamid/sandboxed-ps-gos/releases/tag/sandboxedps-20261222
  with 10 assets:
  SandboxedPS-33..37-arm64-v8a-sandboxed-ps-{recovery,magisk}.zip
- Local verification done earlier (run r2): fetch-play-layer.py downloaded
  all 4 publishable Play packages with digest verification (~300 MB);
  build-package.py built both zip formats successfully.

Storage /opt/data: 76% (4.8 GB free) — below 95% threshold, no cleanup needed.
Temp artifacts from local test build removed (/tmp/test-layer, /tmp/test-out).

Next: the release-announce-cheip-os cron (e39a4fd1bd85) should pick up the
new release on its next 5-min tick. Verify delivery in the next run.


## 2026-12-23 — offline verification found four installer defects; fixed, gated in CI

First real end-to-end check of the published artifacts (`sandboxedps-20261222`) instead of trusting a green build. Downloaded
`SandboxedPS-33-arm64-v8a-sandboxed-ps-sandboxedps-{recovery,magisk}.zip` and inspected them.

**Verified good:** 96/96 payload APKs match their manifest SHA-256 and size byte for byte (300.6 MB), manifest carries
`unofficial`, `affiliation`, gate and layer metadata, recovery zip ships `META-INF/com/google/android/{update-binary,updater-script}`,
`system/etc/init/sandboxed-ps.rc`, `install.sh`, `sandboxed-ps.config`, `DISCLAIMER.txt`; Magisk zip ships `module.prop` + `service.sh`.

**Defects found and fixed:**

1. `install.sh` installed only `base.apk` per package (`pm install -r "$dir/base.apk"`). GMS ships 14 files and Play Store 80, so
   every install was incomplete. Now uses a `pm install-create` / `install-write` / `install-commit` session per package, so all
   splits land atomically.
2. `install.sh` hardcoded `D=/data/local/tmp/sandboxed-ps` and ignored the `SPS_PAYLOAD_DIR` / `SPS_LOG` variables that the
   Magisk module's `service.sh` sets, so the module lane would read a directory that does not exist and install nothing.
3. The recovery `update-binary` staged `system/etc/sandboxed-ps/*` but never copied `system/etc/init/sandboxed-ps.rc` into
   `/system/etc/init/`, so init never saw the service and the boot-time installer never ran. It now copies the `.rc` (with a
   remount attempt) and, if `/system` is read-only, tells the user to use the module zip or run `install.sh` once manually.
4. The trigger was `setprop ctl.restart sandboxed-ps-install`, but the service is `sandboxed_ps_install`; it never matched.
   Now `setprop ctl.start sandboxed_ps_install`.

Also added: version-aware skipping (reads `packages.tsv`, compares against `dumpsys package` versionCode, skips packages already
at or above the packaged build), install order `gsf -> gms -> vending -> gmscompat.config`, `/system_ext` gate paths, and
`SPS_NO_WAIT=1` so a recovery with `pm` can install immediately without waiting for `sys.boot_completed`.

**New `tools/selftest.py`** — 29 offline checks, no device and no network: gate aborts with no layer and passes on four
different layer locations (staging payload + init rc), installer opens exactly one session per package with the right split
counts in the right order and skips a newer installed GMS, and builder output carries a manifest whose digests match the payload.
The workflow now runs it as a `selftest` job that `build` depends on, so a broken installer cannot publish again.


## 2026-12-23 — layer carriers identified by direct image scan; extraction ruled out

Streamed three GSIs through `xz -dc | strings` (nothing kept on disk):

| image | result |
|---|---|
| BestGSI 17QPR0 `Arm64_AB` (729 MB) | **carries the layer** - `IGmsCompatLib`, `GmsCompatLibImpl`, `/gmscompat_fd_` |
| RestlessOS 17.0.0-202611021750 erofs (1.1 GB) | **carries the layer** - `GmsCompat.apkoat`, `GmsCompatLib.apkoat`, gmscompat sysconfig allowlist |
| Infinity-X GSI vanilla 2026-12-05 | 0 occurrences - not a carrier |

`com.android.internal.gmscompat.IGmsCompatLib` in the BestGSI image is the
decisive marker: it is the interface GMS imports from the boot classpath, so the
framework-side hooks are compiled in. `docs/FEASIBILITY.md` records the exact
grep output.

Conclusion recorded there: the layer cannot be extracted into a foreign ROM
(interface lives in `framework.jar`, `GmsCompat.apk` needs the per-ROM platform
key, a transplanted `framework.jar` bootloops), but it does not have to be
built - flashing a carrier GSI gives the layer, and the SandboxedPS zip then
supplies the Play packages on top. Installer gate failure text now names the
two verified carriers instead of only linking to the GrapheneOS page.

Repo: `DevHamid/sandboxed-ps-gos`.


## 2026-12-23 (2) — carrier scanner shipped; gate gains a framework check

- **`tools/scan-image.sh`** — answers "does this image carry the layer?" by
  streaming the image through `grep -a` (nothing extracted, so a 4 GB system
  image needs no disk). Handles `.img`, `.img.xz`, `.img.gz`, and `--adb` for a
  running device. Reports marker counts and exits 0 (present) / 1 (absent) / 2
  (unreadable). Tested both ways on synthetic images: a carrier image with the
  four markers returns PRESENT and rc=0, an image without them returns ABSENT
  and rc=1.
- **Gate hardened** — `update-binary` now falls back to grepping
  `/system/framework/framework.jar` (and the boot-framework jars) for
  `gmscompat` when no `GmsCompat.apk` is found at a known path. That catches
  ROMs that ship the layer but place the app outside `/system{,ext}/app` and
  `/product/{app,priv-app}`. Covered by a new self-test case
  (`layer_framework_only`); suite is now 30 checks, all passing.
- The ad-hoc scans that produced this are reproducible by anyone now, instead
  of living in a session log.

## 2026-12-24 — A16-native layer source discovered (Waydroid lane; cheip-os runs 51509942756, 51529432524, 51530858854)

- GrapheneOS keeps release tags even after deleting branches: reading
  `core/build_id.mk` from `GrapheneOS/platform_build`, `2026061600` is the last
  Android 16 release (`BP4A.251205.006`) and `2026061800` the first Android 17
  one (`CP2A.260605.016`).
- `tools/extract-a16-layer.py` (same tool as cheip-os
  `ci/waydroid-gmscompat/extract-a16-layer.py`) reads a patch inventory, fetches
  each touched file from GrapheneOS at the A16 tag and from the target branch,
  and classifies it NEW / MERGE / SAME / A17_ONLY. `--materialize` runs a
  3-way merge per file (ancestor = AOSP 16 from `aosp-mirror`, ours = ROM,
  theirs = GrapheneOS A16). Raw fetches only - no Android tree needed.
- Measured against `lineage-23.2` using the A17 reference port as the file map:
  frameworks/base 359 files -> 129 NEW, 98 clean merges, 36 take-upstream,
  13 SAME, 59 conflicts, 3 no-ancestor, 21 A17-only (263/359 automatic).
  bionic 16 -> 5 clean, 5 take-upstream, 5 conflicts, 1 NEW. art 9 and libcore
  11 are mostly no-ancestor: `aosp-mirror` has no `android-16.0.0_r1` tag for
  those repos.
- The full Android build still needs ~300 GB and hours of CPU: it runs only on
  a self-hosted runner, not on free GitHub-hosted ones.
