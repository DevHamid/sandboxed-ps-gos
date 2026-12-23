#!/usr/bin/env python3
"""selftest.py - offline checks for the SandboxedPS installers.

Runs without a device and without network:

  gate         update-binary must abort on a ROM with no GmsCompat.apk, and
               must stage the payload + init .rc when one is present
  installer    install.sh must install every split through one pm session per
               package, in dependency order, and skip packages already at or
               above the packaged versionCode
  package      build-package.py output must carry a manifest whose digests
               match the payload byte for byte

Exit code is non-zero on the first failure, so CI stops before publishing.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILED = []


def check(name, ok, detail=''):
    print(('  PASS  ' if ok else '  FAIL  ') + name + (('  ' + detail) if detail and not ok else ''))
    if not ok:
        FAILED.append(name)


def sh(script, env=None, args=()):
    return subprocess.run(['bash', script, *args], capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


# --- fake ROM root ----------------------------------------------------------
def fake_root(tmp, case, layer_path=None):
    root = os.path.join(tmp, case)
    os.makedirs(os.path.join(root, 'system/etc/init'), exist_ok=True)
    if layer_path:
        ap = os.path.join(root, layer_path)
        os.makedirs(os.path.dirname(ap), exist_ok=True)
        open(ap, 'w').write('fake gmscompat')
    return root


def make_stage(tmp, pkgs, splits):
    stage = os.path.join(tmp, 'stage')
    os.makedirs(os.path.join(stage, 'system/etc/init'), exist_ok=True)
    os.makedirs(os.path.join(stage, 'system/etc/sandboxed-ps'), exist_ok=True)
    shutil.copy(os.path.join(ROOT, 'installer/sandboxed-ps.rc'),
                os.path.join(stage, 'system/etc/init/sandboxed-ps.rc'))
    shutil.copy(os.path.join(ROOT, 'installer/install.sh'),
                os.path.join(stage, 'system/etc/sandboxed-ps/install.sh'))
    json.dump({'schema': 1, 'api': 33, 'files': []},
              open(os.path.join(stage, 'manifest.json'), 'w'))
    open(os.path.join(stage, 'sandboxed-ps.config'), 'w').write('Placement=user-app\n')
    rows = ['# package\tversionCode']
    for pkg, vc in pkgs:
        d = os.path.join(stage, 'system/etc/sandboxed-ps', pkg)
        os.makedirs(d, exist_ok=True)
        for f in splits[pkg]:
            open(os.path.join(d, f), 'wb').write(b'x' * 512)
        rows.append('%s\t%s' % (pkg, vc))
    open(os.path.join(stage, 'system/etc/sandboxed-ps/packages.tsv'), 'w').write('\n'.join(rows) + '\n')
    return stage


def rewrite_update_binary():
    """Point every absolute ROM path at $FAKE so the script can run unprivileged."""
    t = open(os.path.join(ROOT, 'installer/update-binary')).read()
    t = t.replace('unzip -o "$ZIPFILE" >/dev/null 2>&1', 'cp -a "$STAGE"/. .')
    t = t.replace('mount -o rw,remount /system 2>/dev/null || true', 'true')
    t = t.replace('setprop ctl.start sandboxed_ps_install 2>/dev/null || true', 'true')
    t = t.replace('if command -v pm >/dev/null 2>&1', 'if false')
    pat = re.compile(r'(?<!["\w$])/(?:system|product|system_ext|data|tmp)(?:/[\w.\-]+)*')
    t = pat.sub(lambda m: '"$FAKE"' + m.group(0), t)
    return re.sub(r'^set -e$', '', t, flags=re.M)


def test_gate(tmp, stage, test_src):
    ub = os.path.join(tmp, 'ub.sh')
    open(ub, 'w').write(test_src)

    root = fake_root(tmp, 'no_layer')
    r = sh(ub, {'FAKE': root, 'STAGE': stage}, ['3', '2', 'x.zip'])
    check('gate aborts without GmsCompat', r.returncode != 0 and 'ABORT' in r.stdout)
    check('gate stages nothing without GmsCompat',
          not os.path.isdir(os.path.join(root, 'data/local/tmp/sandboxed-ps')))

    # layer present only as the framework interface, app placed outside the
    # usual paths: the secondary check must still accept the ROM
    root = fake_root(tmp, 'layer_framework_only')
    fw = os.path.join(root, 'system/framework/framework.jar')
    os.makedirs(os.path.dirname(fw), exist_ok=True)
    open(fw, 'wb').write(b'PK\x03\x04 com/android/internal/gmscompat/IGmsCompatLib')
    r = sh(ub, {'FAKE': root, 'STAGE': stage}, ['3', '2', 'x.zip'])
    check('gate accepts framework marker without a known apk path',
          r.returncode == 0 and 'framework marker' in r.stdout, r.stdout[-200:])

    for case, layer in [
        ('layer_system_app', 'system/app/GmsCompat/GmsCompat.apk'),
        ('layer_priv_app', 'system/priv-app/GmsCompat/GmsCompat.apk'),
        ('layer_product', 'product/priv-app/GmsCompat/GmsCompat.apk'),
        ('layer_system_ext', 'system_ext/app/GmsCompat/GmsCompat.apk'),
    ]:
        root = fake_root(tmp, case, layer)
        r = sh(ub, {'FAKE': root, 'STAGE': stage}, ['3', '2', 'x.zip'])
        staged = os.path.join(root, 'data/local/tmp/sandboxed-ps')
        rc_dst = os.path.join(root, 'system/etc/init/sandboxed-ps.rc')
        check('gate passes on %s' % case, r.returncode == 0)
        check('payload staged on %s' % case,
              os.path.isfile(os.path.join(staged, 'packages.tsv')))
        check('init rc installed on %s' % case, os.path.isfile(rc_dst))


# --- fake device tools ------------------------------------------------------
FAKE_PM = r"""#!/bin/sh
ST=$FAKE_STATE
mkdir -p "$ST"
cmd=$1; shift
case "$cmd" in
  install-create)
    while [ $# -gt 0 ]; do case "$1" in -S) total=$2; shift 2;; *) shift;; esac; done
    sid=$(( $(ls "$ST" | wc -l) + 100 ))
    echo "$total" > "$ST/$sid.total"; : > "$ST/$sid.files"
    echo "Success: created install session [$sid] with $total bytes";;
  install-write)
    size=$2; sid=$3; name=$4; path=$5
    actual=$(stat -c %s "$path")
    [ "$size" = "$actual" ] || { echo "Failure: size mismatch"; exit 1; }
    echo "$name $(basename "$path")" >> "$ST/$sid.files";;
  install-commit)
    echo "$1 $(wc -l < "$ST/$1.files") $(cat "$ST/$1.total")" >> "$FAKE_STATE/commits";;
  install-abandon) echo "$1" >> "$FAKE_STATE/abandoned";;
  *) echo "fake pm: unhandled $cmd" >&2; exit 1;;
esac
"""

FAKE_DUMPSYS = r"""#!/bin/sh
[ "$2" = "com.google.android.gms" ] && [ -n "$FAKE_GMS_VC" ] && \
    echo "    versionCode=$FAKE_GMS_VC minSdk=33"
exit 0
"""

FAKE_GETPROP = "#!/bin/sh\n[ \"$1\" = sys.boot_completed ] && echo 1\nexit 0\n"


def test_installer(tmp, stage):
    bindir = os.path.join(tmp, 'bin')
    os.makedirs(bindir, exist_ok=True)
    for name, body in (('pm', FAKE_PM), ('dumpsys', FAKE_DUMPSYS), ('getprop', FAKE_GETPROP)):
        p = os.path.join(bindir, name)
        open(p, 'w').write(body)
        os.chmod(p, 0o755)

    payload = os.path.join(stage, 'system/etc/sandboxed-ps')
    state = os.path.join(tmp, 'state')

    def run(extra):
        shutil.rmtree(state, ignore_errors=True)
        os.makedirs(state)
        env = {'PATH': bindir + ':/usr/bin:/bin', 'SPS_PAYLOAD_DIR': payload,
               'SPS_LOG': os.path.join(tmp, 'install.log'), 'SPS_NO_WAIT': '1',
               'FAKE_STATE': state, **extra}
        r = sh(os.path.join(ROOT, 'installer/install.sh'), env)
        commits = []
        f = os.path.join(state, 'commits')
        if os.path.isfile(f):
            commits = [ln.split() for ln in open(f).read().splitlines() if ln.strip()]
        return r, commits

    r, commits = run({})
    check('installer exits 0', r.returncode == 0, r.stdout[-300:])
    check('one pm session per package (4)', len(commits) == 4, str(commits))
    check('splits installed through one session each',
          sorted(int(c[1]) for c in commits) == [1, 1, 2, 3], str(commits))
    check('gsf installed first', 'com.google.android.gsf' in r.stdout.split('\n')[1])

    r, commits = run({'FAKE_GMS_VC': '999999999'})
    check('newer installed GMS is skipped', len(commits) == 3, str(commits))
    check('skip is logged', 'skipping' in r.stdout)


# --- package integrity ------------------------------------------------------
def test_package(tmp):
    layer_dir = os.path.join(tmp, 'layer')
    pkgs = {'com.google.android.gms': ['base.apk', 'split_a.apk'],
            'com.android.vending': ['base.apk'],
            'com.google.android.gsf': ['base.apk'],
            'app.grapheneos.gmscompat.config': ['base.apk']}
    layer = {'api': 33, 'abi': 'arm64-v8a', 'metadataUrl': 'test', 'metadataTime': 0,
             'metadataSha256': 'x', 'packages': {}}
    for pkg, files in pkgs.items():
        d = os.path.join(layer_dir, pkg)
        os.makedirs(d, exist_ok=True)
        rec = {'versionCode': 1, 'versionName': '1', 'source': 'test',
               'signatures': ['aa'], 'staticDeps': [], 'files': []}
        for f in files:
            data = (pkg + f).encode() * 64
            open(os.path.join(d, f), 'wb').write(data)
            rec['files'].append({'name': f, 'sha256': hashlib.sha256(data).hexdigest(),
                                 'size': len(data)})
        layer['packages'][pkg] = rec
    json.dump(layer, open(os.path.join(layer_dir, 'layer.json'), 'w'))

    cfgdir = os.path.join(tmp, 'configs/33')
    os.makedirs(cfgdir, exist_ok=True)
    cfg = os.path.join(cfgdir, 'arm64-v8a.config')
    open(cfg, 'w').write('Name=sandboxed-ps\nApi=33\nAbi=arm64-v8a\n'
                         'Placement=user-app\nPackages=gms,vending,gsf,gmscompat-config\n'
                         'Recovery=yes\nMagisk=yes\n')
    out = os.path.join(tmp, 'out')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools/build-package.py'),
                        '--config', cfg, '--layer', layer_dir, '--out', out],
                       capture_output=True, text=True)
    check('builder exits 0', r.returncode == 0, (r.stdout + r.stderr)[-400:])
    zips = sorted(f for f in os.listdir(out) if f.endswith('.zip')) if os.path.isdir(out) else []
    check('both package variants built', len(zips) == 2, str(zips))

    for z in zips:
        path = os.path.join(out, z)
        zf = zipfile.ZipFile(path)
        man = json.loads(zf.read('manifest.json'))
        bad = []
        for f in man['files']:
            data = zf.read(f['path'])
            if hashlib.sha256(data).hexdigest() != f['sha256'] or len(data) != f['size']:
                bad.append(f['path'])
        check('%s digests match payload' % z, not bad, str(bad[:3]))
        names = zf.namelist()
        if 'recovery' in z:
            check('recovery zip ships init rc', 'system/etc/init/sandboxed-ps.rc' in names)
            check('recovery zip ships packages.tsv',
                  'system/etc/sandboxed-ps/packages.tsv' in names)
            check('recovery zip ships install.sh',
                  'system/etc/sandboxed-ps/install.sh' in names)
        else:
            check('magisk zip ships service.sh', 'service.sh' in names)
            check('magisk zip ships packages.tsv',
                  'system/etc/sandboxed-ps/packages.tsv' in names)


def main():
    tmp = tempfile.mkdtemp(prefix='sps-selftest-')
    try:
        stage = make_stage(tmp, [
            ('com.google.android.gsf', 33),
            ('com.google.android.gms', 244034029),
            ('com.android.vending', 85202230),
            ('app.grapheneos.gmscompat.config', 179),
        ], {'com.google.android.gsf': ['base.apk'],
            'com.google.android.gms': ['base.apk', 'split_a.apk', 'split_b.apk'],
            'com.android.vending': ['base.apk', 'split_x.apk'],
            'app.grapheneos.gmscompat.config': ['base.apk']})
        print('== gate (update-binary)')
        test_gate(tmp, stage, rewrite_update_binary())
        print('== installer (install.sh)')
        test_installer(tmp, stage)
        print('== package integrity')
        test_package(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if FAILED:
        print('\n%d check(s) FAILED: %s' % (len(FAILED), ', '.join(FAILED)))
        return 1
    print('\nall checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
