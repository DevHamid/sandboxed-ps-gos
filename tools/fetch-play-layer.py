#!/usr/bin/env python3
"""fetch-play-layer.py - fetch the sandboxed-Play packages GrapheneOS publishes.

GrapheneOS mirrors the *official, unmodified, Google-signed* Play packages in
its app repository and publishes their digests in a signed metadata file:

    metadata  https://apps.grapheneos.org/metadata.1.0.sjson
    packages  https://apps.grapheneos.org/packages/<package>/<versionCode>/<file>

This tool picks the newest variant of each package that fits a target Android
API level and CPU ABI, downloads every file of that variant (base APK plus
splits), verifies each SHA-256 against the metadata, and writes:

    <out>/<package>/<file>     the APKs, unmodified
    <out>/layer.json           manifest: versions, digests, source, metadata hash

Nothing here modifies or re-signs an APK. `app.grapheneos.gmscompat` itself is
NOT fetched: it is a platform app (framework patches + platform-signed helper)
and cannot be installed like this - see docs/FEASIBILITY.md.

usage:
  fetch-play-layer.py --out layer --api 33 --abi arm64-v8a
  fetch-play-layer.py --out layer --api 36 --abi arm64-v8a --packages gms,vending
  fetch-play-layer.py --out layer --api 33 --abi arm64-v8a --dry-run

exit: 0 = every wanted package fetched and digest-verified
      1 = a package had no fitting variant or a digest mismatch
      2 = usage
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.request

METADATA_URL = 'https://apps.grapheneos.org/metadata.1.0.sjson'
PACKAGE_URL = 'https://apps.grapheneos.org/packages/%s/%s/%s'
USER_AGENT = 'sandboxed-ps-gos/1 (unofficial GrapheneOS Play package builder)'

# short key -> package name.  `gsf` is only for Android < 15 (see staticDeps).
PLAY_PACKAGES = [
    ('gms', 'com.google.android.gms'),
    ('vending', 'com.android.vending'),
    ('gsf', 'com.google.android.gsf'),
    ('gmscompat-config', 'app.grapheneos.gmscompat.config'),
]
DEFAULT_PACKAGES = ['gms', 'vending', 'gsf', 'gmscompat-config']


def fetch(url, timeout=180):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def load_metadata(path=None):
    raw = open(path, 'rb').read() if path else fetch(METADATA_URL)
    text = raw.decode('utf-8', 'replace')
    data, end = json.JSONDecoder().raw_decode(text)
    return data, len(raw) - end, hashlib.sha256(raw).hexdigest()


def android_cap(entry):
    """Highest `android < N` from staticDeps, or None."""
    cap = None
    for dep in entry.get('staticDeps') or []:
        d = dep.strip()
        if d.startswith('android <'):
            try:
                n = int(d.split('<', 1)[1].strip())
            except ValueError:
                continue
            cap = n if cap is None else min(cap, n)
    return cap


def variant_fits(v, api, abi):
    mn, mx = v.get('minSdk'), v.get('maxSdk')
    if api is not None:
        if mn is not None and api < mn:
            return False
        if mx is not None and api > mx:
            return False
    abis = v.get('abis') or []
    if abi and abis and abi not in abis:
        return False
    return True


def pick(md, pkg, api, abi):
    e = md['packages'].get(pkg)
    if not e:
        return None, None
    best = None
    for key, v in (e.get('variants') or {}).items():
        if not variant_fits(v, api, abi):
            continue
        if best is None or v.get('versionCode', 0) > best[1].get('versionCode', 0):
            best = (key, v)
    return best if best else (None, None)


def download_package(md, pkg, key, v, out, dry_run=False):
    files = v.get('apks') or []
    hashes = v.get('apkHashes') or []
    sizes = v.get('apkSizes') or []
    if len(files) != len(hashes):
        print('  ERROR: metadata has %d files but %d hashes for %s'
              % (len(files), len(hashes), pkg), file=sys.stderr)
        return None
    dest = os.path.join(out, pkg)
    if not dry_run:
        os.makedirs(dest, exist_ok=True)
    total = 0
    written = []
    for name, want, size in zip(files, hashes, sizes + [None] * len(files)):
        url = PACKAGE_URL % (pkg, key, name)
        target = os.path.join(dest, name)
        if dry_run:
            print('    %-44s %10s bytes' % (name, size))
            written.append({'name': name, 'sha256': want, 'size': size, 'url': url})
            total += size or 0
            continue
        blob = fetch(url)
        got = hashlib.sha256(blob).hexdigest()
        if got != want:
            print('  ERROR: %s %s digest %s != metadata %s'
                  % (pkg, name, got[:16], want[:16]), file=sys.stderr)
            return None
        with open(target, 'wb') as f:
            f.write(blob)
        written.append({'name': name, 'sha256': got, 'size': len(blob), 'url': url})
        total += len(blob)
    e = md['packages'].get(pkg, {})
    return {'package': pkg, 'versionCode': v.get('versionCode'),
            'versionName': v.get('versionName'), 'minSdk': v.get('minSdk'),
            'maxSdk': v.get('maxSdk'), 'abis': v.get('abis') or ['java'],
            'source': e.get('source'), 'signatures': e.get('signatures') or [],
            'staticDeps': e.get('staticDeps') or [],
            'files': written, 'bytes': total}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True)
    ap.add_argument('--api', type=int, default=33)
    ap.add_argument('--abi', default='arm64-v8a')
    ap.add_argument('--packages', default=','.join(DEFAULT_PACKAGES))
    ap.add_argument('--metadata', help='use a local metadata file instead of downloading')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(argv)

    wanted = [p.strip() for p in args.packages.split(',') if p.strip()]
    by_key = dict(PLAY_PACKAGES)
    by_name = {v: k for k, v in PLAY_PACKAGES}

    md, sig_len, md_sha = load_metadata(args.metadata)
    print('repository:  %s (metadata %d bytes, %d bytes signature after the JSON)'
          % (METADATA_URL, len(json.dumps(md)), sig_len))
    print('target:      api=%d abi=%s' % (args.api, args.abi))
    print('layer dir:   %s%s' % (args.out, '  (dry run)' if args.dry_run else ''))

    layer = {'api': args.api, 'abi': args.abi, 'metadataUrl': METADATA_URL,
             'metadataTime': md.get('time'), 'metadataSha256': md_sha,
             'packages': {}, 'skipped': {}}
    rc = 0
    for short, pkg in PLAY_PACKAGES:
        if short not in wanted and pkg not in wanted:
            continue
        entry = md['packages'].get(pkg, {})
        cap = android_cap(entry)
        if cap is not None and args.api >= cap:
            print('\n%s: skipped (metadata staticDeps: android < %d)' % (pkg, cap))
            layer['skipped'][pkg] = 'android < %d' % cap
            continue
        key, v = pick(md, pkg, args.api, args.abi)
        if not v:
            print('\n%s: NO VARIANT fits api=%d abi=%s' % (pkg, args.api, args.abi))
            rc = 1
            continue
        print('\n%s  versionCode %s (%s), minSdk %s, source %s'
              % (pkg, key, v.get('versionName'), v.get('minSdk'), entry.get('source')))
        rec = download_package(md, pkg, key, v, args.out, args.dry_run)
        if rec is None:
            rc = 1
            continue
        layer['packages'][pkg] = rec
        print('  %d file(s), %.1f MB, all digests match the repository'
              % (len(rec['files']), rec['bytes'] / 1e6))

    if args.dry_run:
        return rc
    os.makedirs(args.out, exist_ok=True)
    out_json = os.path.join(args.out, 'layer.json')
    with open(out_json, 'w') as f:
        json.dump(layer, f, indent=1, sort_keys=True)
        f.write('\n')
    print('\nwrote %s (%d packages, %d skipped)'
          % (out_json, len(layer['packages']), len(layer['skipped'])))
    return rc


if __name__ == '__main__':
    sys.exit(main())
