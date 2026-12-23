#!/bin/bash
# scan-image.sh - does this ROM/GSI image carry the GrapheneOS GmsCompat layer?
#
# Reads the image as a stream, so nothing is extracted to disk (a 4 GB system
# image needs no free space). Works on .img, .img.xz and .img.gz.
#
#   ./tools/scan-image.sh path/to/system.img.xz
#   ./tools/scan-image.sh --adb                 # scan the connected device
#
# Exit status: 0 = layer present, 1 = absent, 2 = could not read the input.
#
# Why these markers: `com/android/internal/gmscompat/IGmsCompatLib` is the
# interface GMS imports from the boot classpath, so finding it means the
# framework-side hooks are compiled in, not merely that an APK was copied.
set -u

IGM='com/android/internal/gmscompat/IGmsCompatLib'
LIBIMPL='GmsCompatLibImpl'
FD='gmscompat_fd_'
APK='GmsCompat\.apk'
LIBAPK='GmsCompatLib\.apk'
CFG='app\.grapheneos\.gmscompat\.config'
PAT="$IGM|$LIBIMPL|$FD|$APK|$LIBAPK|$CFG"

usage() {
    sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
}

scan_stream() {
    # $1 = shell command that writes the image bytes to stdout
    local cmd=$1
    eval "$cmd" 2>/dev/null | grep -a -o -m 400 -E "$PAT" | sort | uniq -c | sort -rn
}

report() {
    local found=$1 label=$2
    echo "  markers in $label:"
    if [ -z "$found" ]; then
        echo "    (none)"
    else
        echo "$found" | sed 's/^/    /'
    fi
    echo

    local ok=0
    echo "$found" | grep -q "$IGM" && ok=1
    echo "$found" | grep -q "$LIBIMPL" && ok=1
    echo "$found" | grep -q "$FD" && ok=1
    echo "$found" | grep -q "GmsCompat.apk" && ok=1
    echo "$found" | grep -q "GmsCompatLib.apk" && ok=1

    if [ "$ok" = "1" ]; then
        echo "VERDICT: layer PRESENT in $label"
        echo "         SandboxedPS can install here."
        return 0
    fi
    echo "VERDICT: layer ABSENT in $label"
    echo "         Play packages would install but not work; use an image that"
    echo "         carries the layer (BestGSI 17QPR0, RestlessOS 17.0.0)."
    return 1
}

case "${1:-}" in
    --adb)
        if ! command -v adb >/dev/null 2>&1; then
            echo "adb not found" >&2
            exit 2
        fi
        echo "scanning connected device (framework + app dirs)"
        found=$(
            {
                adb shell 'ls /system/app/GmsCompat* /system/priv-app/GmsCompat* \
                    /product/app/GmsCompat* /product/priv-app/GmsCompat* \
                    /system_ext/app/GmsCompat* /system_ext/priv-app/GmsCompat*' 2>/dev/null
                adb shell 'strings /system/framework/framework.jar 2>/dev/null \
                    | grep -m5 -E "gmscompat"' 2>/dev/null
            } | grep -a -o -E "$PAT" | sort | uniq -c | sort -rn
        )
        report "$found" "device"
        exit $?
        ;;
    ""|-h|--help)
        usage
        ;;
esac

IMG=$1
if [ ! -f "$IMG" ]; then
    echo "not a file: $IMG" >&2
    exit 2
fi

case "$IMG" in
    *.xz)  CMD="xz -dc '$IMG'" ;;
    *.gz)  CMD="gzip -dc '$IMG'" ;;
    *.img|*.raw|*.bin) CMD="cat '$IMG'" ;;
    *)
        echo "unknown extension: $IMG (expected .img, .img.xz or .img.gz)" >&2
        exit 2
        ;;
esac

echo "scanning $(basename "$IMG") ($(du -h "$IMG" | cut -f1)) - streaming, nothing written to disk"
found=$(scan_stream "$CMD")
report "$found" "$(basename "$IMG")"
exit $?
