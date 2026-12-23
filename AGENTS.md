# AGENTS.md — sandboxed-ps-gos (unofficial GrapheneOS sandboxed Play packages)

Orchestrator rule: delegate cards to workers, never mass-spawn. One live card
max while there is one phone/workbox. This repo builds no phone image; it
builds recovery flashable zips + Magisk/KernelSU modules that deliver
GrapheneOS's published Google-signed Play packages to custom ROMs.

## Scope & hard facts

1. GmsCompat layer (GmsCompat.apk + framework.jar hooks + libcore/bionic +
   SELinux policy + platform-signed helper library) is FRAMEWORK code. It
   cannot be installed from a zip/module. It must be built into the ROM.
   Evidence: tools/fetch-play-layer.py comment at line 39-42;
   GrapheneOS platform_packages_apps_GmsCompat Android.bp uses
   platform_apis: true and imports com.android.internal.gmscompat.IGmsCompatLib.
2. What this repo ships: com.google.android.gms, com.android.vending,
   com.google.android.gsf (Android < 15 only), app.grapheneos.gmscompat.config
   — all official, Google-signed, digest-verified against
   https://apps.grapheneos.org/metadata.1.0.sjson.
3. Installer gate: refuses to run unless the ROM already has the layer —
   `GmsCompat.apk` under `/system{,ext}/{app,priv-app}` or `/product/{app,priv-app}`,
   or a `gmscompat` marker in `/system/framework/framework.jar`. See
   installer/update-binary.
4. The layer DOES exist in downloadable images; it just cannot be moved between
   them. Verified carriers (streamed scan, 2026-12-23): BestGSI 17QPR0
   arm64-ab (has `IGmsCompatLib` in the framework, ships no Play) and
   RestlessOS 17.0.0-202611021750. Infinity-X GSI vanilla has none.
   Check any image with `tools/scan-image.sh <img>` or `--adb`.
5. Extraction is impossible, not merely hard: the interface is in framework.jar,
   GmsCompat.apk is platform_apis + signature|privileged (per-ROM platform key),
   and a transplanted framework.jar bootloops. Do not promise a "layer zip".

## Directory layout

tools/fetch-play-layer.py   digest-verified package fetcher (API + ABI filter)
tools/build-package.py      builds recovery.zip + magisk.zip from layer+config
tools/ci-matrix.py          emits GitHub Actions build matrix from configs/*
tools/selftest.py           30 offline checks (gate, installer, package integrity)
tools/scan-image.sh         does an image/device carry the layer? (streamed)
configs/<api>/<name>.config NikGapps-style key=value build configs
installer/update-binary     recovery zip shell installer (hard gate + payload)
installer/install.sh        boot-time user-app installer (user-app placement)
installer/sandboxed-ps.rc   init service that triggers install.sh
installer/magisk-update-binary module update-binary
out/                        build output (gitignored)
layer/                      fetched Play layer (gitignored)
work/                       worker scratch (gitignored)

## CI contract

- Builds run on GitHub Actions free runners (ubuntu-latest: 4 vCPU / 16 GB /
  ~90 GB disk / 6 h). No source build happens here — only APK download +
  zip assembly. That fits easily.
- Matrix: one job per configs/<api>/<name>.config (see tools/ci-matrix.py).
- Release job creates/updates a `sandboxedps-YYYYMMDD` release and uploads
  every .zip with --clobber.
- `build` depends on a `selftest` job. A red self-test publishes nothing, so
  never "fix" CI by skipping it.
- Announcements: Hermes cron `release-announce-sandboxed-ps`
  (f79ddc08a2a4), every 5 min, no-agent, script
  `sandboxed_ps_release_notify.py`, config
  /opt/data/config/release-announce/sandboxed-ps-gos.json, delivers to
  telegram -1003628710660 thread 58964. Dedupes by release id.

## Worker instructions (in order)

1. Claim ONE ready card before delegating. `todo` cards are not run by the
   dispatcher — only `ready` cards are claimed.
2. Cap: `hermes config set kanban.max_in_progress 4` and per-profile `2`.
   Never mass-spawn; 18 workers OOM-killed the gateway on 2026-12-22.
3. Docs rule (two audiences, every run/commit):
   - PROGRESS.md — technical record: command output, run ids, hashes, sysfs,
     dmesg lines. One dated entry per real step.
   - CHANGELOG.md — plain-language owner prose under
     `## DD Month YYYY - <what now works, in plain words>`.
   - Sync worktree FIRST: `git fetch && git reset --hard origin/main`, then
     write both docs, then commit + push. Never `git reset --hard` after
     writing docs.
4. Verify the child's work yourself; do not cite child summaries.
5. Disk rule: `df -h` first. If any filesystem is at 95%+, clear cache/temp/
   scratch/last-build leftovers before spawning workers. Never touch working
   project trees while cleaning.
6. No local builds — GitHub Actions only. Local /srv/ssd trees are for
   editing/pushing only.
7. Installer invariants (each one was a real shipped bug, now covered by
   tools/selftest.py):
   - split APKs go in through ONE `pm install-create/-write/-commit` session per
     package; `pm install base.apk` alone leaves Play Store and GMS broken;
   - `install.sh` must honour `SPS_PAYLOAD_DIR` / `SPS_LOG` (the Magisk module
     sets them) and `SPS_NO_WAIT`;
   - the recovery installer must copy `sandboxed-ps.rc` into
     `/system/etc/init/`, and the service is `sandboxed_ps_install`
     (underscores) — `ctl.start sandboxed_ps_install`, not `sandboxed-ps-install`;
   - packages already at or above the packaged versionCode are skipped.

## Delegation limit

Do not delegate more than 2 independent cards at once on the dev box.
Report hop status, not device verdicts: "the PC hop is unreachable" is the
honest line; never turn it into "the phone is broken".

## Credit

- GrapheneOS (grapheneos.org) — sandboxed Play design + published packages.
- NikGapps (github.com/nikgapps/config) — flashable addon-style packaging model.
- Unofficial, unaffiliated. Not made or endorsed by GrapheneOS or Google.
