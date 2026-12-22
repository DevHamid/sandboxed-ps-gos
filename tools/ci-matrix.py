#!/usr/bin/env python3
"""ci-matrix.py - emit the GitHub Actions build matrix from configs/*/*.config.

Each config lives in configs/<api>/<name>.config and is a key=value file
(NikGapps-inspired).  Output is the JSON object GitHub wants for
`strategy.matrix` plus a flat `include` list.

usage: ci-matrix.py [--root .]
"""
import argparse
import json
import os
import sys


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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = ap.parse_args(argv)
    root = args.root
    base = os.path.join(root, 'configs')
    entries = []
    for api_dir in sorted(os.listdir(base)):
        d = os.path.join(base, api_dir)
        if not os.path.isdir(d) or not api_dir.isdigit():
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith('.config'):
                continue
            path = os.path.join(d, name)
            cfg = parse_config(path)
            entries.append({
                'api': int(cfg.get('Api', api_dir)),
                'abi': cfg.get('Abi', 'arm64-v8a'),
                'name': cfg.get('Name', name[:-7]),
                'config': os.path.relpath(path, root),
                'recovery': cfg.get('Recovery', 'yes').lower() in ('1', 'yes', 'true', 'on'),
                'magisk': cfg.get('Magisk', 'yes').lower() in ('1', 'yes', 'true', 'on'),
            })
    if not entries:
        print('no configs found under %s' % base, file=sys.stderr)
        return 1
    print(json.dumps({'include': entries}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
