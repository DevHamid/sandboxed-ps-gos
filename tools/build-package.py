#!/usr/bin/env python3
"""build-package.py - build flashable SandboxedPS packages from a layer + config.

Inputs
  --config  configs/<api>/<name>.config   (NikGapps-inspired key=value file)
  --layer   directory produced by fetch-play-layer.py (APKs + layer.json)
  --out     output directory

Outputs
  SandboxedPS-<api>-<abi>-<name>-recovery.zip   flash in a custom recovery
  SandboxedPS-<api>-<abi>-<name>-magisk.zip     install as a Magisk/KernelSU module

The config keys are:
  Name=sandboxed-ps          package name (default: file stem)
  Api=33                     API level (default: the parent directory name)
  Abi=arm64-v8a              CPU ABI of the Play packages
  Placement=user-app         user-app (GrapheneOS model: installed as ordinary
                             user apps at first boot) or system-app
  Packages=gms,vending,gsf,gmscompat-config   which layer packages to ship
  Recovery=yes               build the recovery zip
  Magisk=yes                 build the Magisk/KernelSU module

The recovery zip carries a hard gate: its installer refuses to run unless the
ROM already ships the GrapheneOS GmsCompat layer (GmsCompat.apk + framework
patches).  A zip cannot provide that layer - see docs/FEASIBILITY.md.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INSTALLER = os.path.join(ROOT, 'installer')

ZIP_DATE = (2026, 1, 1, 0, 0, 0)   # fixed timestamp -> reproducible archives

DISCLAIMER = """SandboxedPS (sandboxed-ps-gos)
=================================
Unofficial, unaffiliated project. It is NOT made, endorsed or supported by
GrapheneOS or Google. It reuses GrapheneOS's published sandboxed-Play packages
(Google-signed, unmodified) and its compatibility-layer design.

What this package is:  the official Google-signed Play packages (GMS, Play
Store, GSF where applicable) plus GrapheneOS's gmscompat config flag set,
packaged for installation on a custom ROM.
What it is NOT:        the GmsCompat compatibility layer itself. The layer is
framework code (framework.jar hooks, libcore/bionic changes, SELinux policy,
the platform-signed GmsCompat app and helper library). It has to be built
into the ROM. The installer checks for it and refuses to install without it.

Sources and digests are recorded in manifest.json.
"""

PKG_ORDER = ['app.grapheneos.gmscompat.config', 'com.google.android.gms',
             'com.android.vending', 'com.google.android.gsf']
SHORT = {'gms': 'com.google.android.gms', 'vending': 'com.android.vending',
         'gsf': 'com.google.android.gsf',
         'gmscompat-config': 'app.grapheneos.gmscompat.config',
         'gmscompat.config': 'app.grapheneos.gmscompat.config'}


def parse_config(path):
    cfg = {}
    with open(path, encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip()
            if not ln or ln.startswith('#'):
                continue
            if '=' not in ln:
                raise SystemExit('%s: bad line (no =): %r' % (path, ln))
            k, v = ln.split('=', 1)
            cfg[k.strip()] = v.strip()
    return cfg


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def truthy(v, default=True):
    if v is None:
        return default
    return str(v).strip().lower() in ('1', 'yes', 'true', 'on')


def resolve_packages(cfg, layer):
    raw = cfg.get('Packages', 'gms,vending,gsf,gmscompat-config')
    want = []
    for tok in raw.replace(' ', ',').split(','):
        tok = tok.strip()
        if not tok:
            continue
        pkg = SHORT.get(tok, tok)
        if pkg not in layer['packages']:
            if pkg in layer.get('skipped', {}):
                print('  note: %s not shipped for api %s (%s)'
                      % (pkg, layer.get('api'), layer['skipped'][pkg]))
                continue
            raise SystemExit('config asks for %s but the layer has no such package '
                             '(layer has: %s)' % (pkg, ', '.join(layer['packages'])))
        if pkg not in want:
            want.append(pkg)
    if not want:
        raise SystemExit('config selected no packages')
    want.sort(key=lambda p: PKG_ORDER.index(p) if p in PKG_ORDER else 99)
    return want


def verify_layer(layer_dir, layer, pkgs):
    """Check every selected file exists and matches the layer digest."""
    for pkg in pkgs:
        rec = layer['packages'][pkg]
        for f in rec['files']:
            p = os.path.join(layer_dir, pkg, f['name'])
            if not os.path.isfile(p):
                raise SystemExit('missing layer file %s' % p)
            got = sha256_file(p)
            if got != f['sha256']:
                raise SystemExit('layer digest mismatch: %s (%s != %s)'
                                 % (p, got[:16], f['sha256'][:16]))


def add_file(zf, arcname, data, mode=0o644, compress=None):
    if isinstance(data, str):
        data = data.encode('utf-8')
    if compress is None:
        compress = zipfile.ZIP_DEFLATED
    zi = zipfile.ZipInfo(arcname, date_time=ZIP_DATE)
    zi.compress_type = compress
    zi.external_attr = (mode & 0xFFFF) << 16
    zf.writestr(zi, data)


def add_layer_files(zf, layer_dir, layer, pkgs, placement, manifest):
    """Write the payload tree under system/ and record what went where."""
    for pkg in pkgs:
        rec = layer['packages'][pkg]
        if placement == 'system-app':
            base = 'system/app/%s' % pkg
        else:
            base = 'system/etc/sandboxed-ps/%s' % pkg
        for f in rec['files']:
            src = os.path.join(layer_dir, pkg, f['name'])
            name = f['name']
            if placement == 'system-app' and name == 'base.apk':
                # system apps are conventionally named after their package
                name = '%s.apk' % pkg
            arc = '%s/%s' % (base, name)
            with open(src, 'rb') as fh:
                data = fh.read()
            add_file(zf, arc, data, mode=0o644, compress=zipfile.ZIP_STORED)
            manifest['files'].append({'path': arc, 'sha256': f['sha256'],
                                      'size': len(data)})
            if name != f['name']:
                manifest['renamed'].append({'from': f['name'], 'to': name})


INSTALL_ORDER = ['com.google.android.gsf', 'com.google.android.gms',
                 'com.android.vending', 'app.grapheneos.gmscompat.config']


def packages_tsv(layer, pkgs):
    """pkg<TAB>versionCode lines, in install order.

    The on-device installer is a plain shell script: it cannot parse
    manifest.json, so the version codes it needs are written as TSV.
    """
    ordered = sorted(pkgs, key=lambda p: INSTALL_ORDER.index(p)
                     if p in INSTALL_ORDER else 99)
    out = ['# package\tversionCode']
    for p in ordered:
        vc = layer['packages'][p].get('versionCode') or 0
        out.append('%s\t%s' % (p, vc))
    return '\n'.join(out) + '\n'


def installer_text(name):
    with open(os.path.join(INSTALLER, name), 'rb') as f:
        return f.read()


def build_manifest(cfg_path, cfg, layer, pkgs, placement, name):
    return {
        'schema': 1,
        'tool': 'sandboxed-ps-gos build-package.py',
        'unofficial': True,
        'affiliation': 'none - not made or endorsed by GrapheneOS or Google',
        'name': name,
        'api': int(cfg.get('Api', layer.get('api', 0))),
        'abi': cfg.get('Abi', layer.get('abi', 'arm64-v8a')),
        'placement': placement,
        'builtAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'config': {'path': os.path.relpath(cfg_path, ROOT),
                   'sha256': sha256_file(cfg_path)},
        'layer': {
            'metadataUrl': layer.get('metadataUrl'),
            'metadataTime': layer.get('metadataTime'),
            'metadataSha256': layer.get('metadataSha256'),
            'packages': {p: {'versionCode': layer['packages'][p].get('versionCode'),
                             'versionName': layer['packages'][p].get('versionName'),
                             'source': layer['packages'][p].get('source'),
                             'signatures': layer['packages'][p].get('signatures'),
                             'staticDeps': layer['packages'][p].get('staticDeps'),
                             'files': [{'name': f['name'], 'sha256': f['sha256'],
                                        'size': f['size']}
                                       for f in layer['packages'][p]['files']]}
                         for p in pkgs},
        },
        'gate': {
            'requires': ['GmsCompat.apk'],
            'note': 'The installer refuses to run on a ROM without the GrapheneOS '
                    'GmsCompat layer. The layer is framework code and cannot be '
                    'shipped in a zip.',
        },
        'files': [],
        'renamed': [],
    }


def build_recovery_zip(out_path, cfg_path, cfg, layer_dir, layer, pkgs, placement,
                       name, manifest):
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        add_file(zf, 'META-INF/com/google/android/update-binary',
                 installer_text('update-binary'), mode=0o755)
        add_file(zf, 'META-INF/com/google/android/updater-script',
                 '# SandboxedPS (sandboxed-ps-gos) - shell update-binary\n')
        add_layer_files(zf, layer_dir, layer, pkgs, placement, manifest)
        if placement == 'user-app':
            add_file(zf, 'system/etc/sandboxed-ps/install.sh',
                     installer_text('install.sh'), mode=0o755)
            add_file(zf, 'system/etc/init/sandboxed-ps.rc',
                     installer_text('sandboxed-ps.rc'), mode=0o644)
            add_file(zf, 'system/etc/sandboxed-ps/packages.tsv',
                     packages_tsv(layer, pkgs))
        add_file(zf, 'manifest.json', json.dumps(manifest, indent=1, sort_keys=True) + '\n')
        add_file(zf, 'sandboxed-ps.config', open(cfg_path, 'rb').read())
        add_file(zf, 'DISCLAIMER.txt', DISCLAIMER)
    return out_path


def build_magisk_zip(out_path, cfg_path, cfg, layer_dir, layer, pkgs, placement,
                     name, manifest):
    version = '%s-%s' % (manifest['api'], manifest['abi'])
    modprop = (
        'id=sandboxed-ps-gos\n'
        'name=SandboxedPS (unofficial GrapheneOS Play packages)\n'
        'version=%s\n'
        'versionCode=%s\n'
        'author=DevHamid (unofficial)\n'
        'description=Installs the Google-signed Play packages published by '
        'GrapheneOS as ordinary user apps on a ROM that already ships the '
        'GmsCompat layer. Unofficial, not affiliated with GrapheneOS.\n'
        % (version, manifest['api'])
    )
    service = (
        '#!/system/bin/sh\n'
        '# SandboxedPS Magisk/KernelSU module: install the payload as user apps.\n'
        'MODDIR=${0%%/*}\n'
        'SPS_PAYLOAD_DIR="$MODDIR/system/etc/sandboxed-ps" '
        'SPS_LOG=/data/local/tmp/sandboxed-ps-install.log \\\n'
        '    sh "$MODDIR/system/etc/sandboxed-ps/install.sh"\n'
    )
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        add_file(zf, 'META-INF/com/google/android/update-binary',
                 installer_text('magisk-update-binary'), mode=0o755)
        add_file(zf, 'META-INF/com/google/android/updater-script', '#MAGISK\n')
        add_file(zf, 'module.prop', modprop)
        add_layer_files(zf, layer_dir, layer, pkgs, placement, manifest)
        if placement == 'user-app':
            add_file(zf, 'system/etc/sandboxed-ps/install.sh',
                     installer_text('install.sh'), mode=0o755)
            add_file(zf, 'service.sh', service, mode=0o755)
            add_file(zf, 'system/etc/sandboxed-ps/packages.tsv',
                     packages_tsv(layer, pkgs))
        add_file(zf, 'manifest.json', json.dumps(manifest, indent=1, sort_keys=True) + '\n')
        add_file(zf, 'sandboxed-ps.config', open(cfg_path, 'rb').read())
        add_file(zf, 'DISCLAIMER.txt', DISCLAIMER)
    return out_path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', required=True)
    ap.add_argument('--layer', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--tag', default='', help='extra tag in the file name')
    args = ap.parse_args(argv)

    cfg = parse_config(args.config)
    cfg_dir = os.path.basename(os.path.dirname(os.path.abspath(args.config)))
    api = int(cfg.get('Api', cfg_dir if cfg_dir.isdigit() else 0))
    if api <= 0:
        raise SystemExit('cannot determine the API level: put the config in '
                         'configs/<api>/ or set Api=')
    cfg.setdefault('Api', str(api))
    abi = cfg.get('Abi', 'arm64-v8a')
    name = cfg.get('Name', os.path.splitext(os.path.basename(args.config))[0])
    placement = cfg.get('Placement', 'user-app')
    if placement not in ('user-app', 'system-app'):
        raise SystemExit('Placement must be user-app or system-app')

    layer_path = os.path.join(args.layer, 'layer.json')
    if not os.path.isfile(layer_path):
        raise SystemExit('no layer.json in %s - run fetch-play-layer.py first' % args.layer)
    with open(layer_path, encoding='utf-8') as f:
        layer = json.load(f)
    if layer.get('api') not in (None, api):
        raise SystemExit('layer is for api %s but the config is for api %d'
                         % (layer.get('api'), api))
    if layer.get('abi') not in (None, abi):
        raise SystemExit('layer is for abi %s but the config is for %s'
                         % (layer.get('abi'), abi))

    pkgs = resolve_packages(cfg, layer)
    verify_layer(args.layer, layer, pkgs)

    os.makedirs(args.out, exist_ok=True)
    manifest = build_manifest(args.config, cfg, layer, pkgs, placement, name)
    tag = ('-' + args.tag) if args.tag else ''
    stem = 'SandboxedPS-%d-%s-%s%s' % (api, abi, name, tag)
    built = []
    if truthy(cfg.get('Recovery'), True):
        p = os.path.join(args.out, stem + '-recovery.zip')
        build_recovery_zip(p, args.config, cfg, args.layer, layer, pkgs,
                           placement, name, manifest)
        built.append(p)
        # manifest['files'] is cumulative: keep a copy per zip
        manifest['files'] = []
        manifest['renamed'] = []
    if truthy(cfg.get('Magisk'), True):
        p = os.path.join(args.out, stem + '-magisk.zip')
        build_magisk_zip(p, args.config, cfg, args.layer, layer, pkgs,
                         placement, name, manifest)
        built.append(p)
    for p in built:
        print('built %s (%.1f MB)' % (p, os.path.getsize(p) / 1e6))
    return 0


if __name__ == '__main__':
    sys.exit(main())
