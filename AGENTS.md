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
3. Installer gate: refuses to run unless /system (or /product) already has
   GmsCompat.apk. See installer/update-binary.

## Directory layout

tools/fetch-play-layer.py   digest-verified package fetcher (API + ABI filter)
tools/build-package.py      builds recovery.zip + magisk.zip from layer+config
tools/ci-matrix.py          emits GitHub Actions build matrix from configs/*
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
- The release-announce-cheip-os Hermes cron (e39a4fd1bd85) announces new
  releases every 5 min; dedupes by release id; ignores ci-logs/shell-dev lanes.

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

## Delegation limit

Do not delegate more than 2 independent cards at once on the dev box.
Report hop status, not device verdicts: "the PC hop is unreachable" is the
honest line; never turn it into "the phone is broken".

## Credit

- GrapheneOS (grapheneos.org) — sandboxed Play design + published packages.
- NikGapps (github.com/nikgapps/config) — flashable addon-style packaging model.
- Unofficial, unaffiliated. Not made or endorsed by GrapheneOS or Google.
