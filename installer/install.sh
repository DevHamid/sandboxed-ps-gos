#!/system/bin/sh
# SandboxedPS user-app installer.
#
# Runs once at first boot (init service sandboxed_ps_install) or from the
# Magisk/KernelSU module's service.sh. Installs each Play package as an
# ordinary user app using a pm install session, so split APKs (GMS ships 14
# files, Play Store 80) land as one atomic install instead of a broken
# base-only install. Skips packages already at or above the packaged version.
#
# Environment:
#   SPS_PAYLOAD_DIR  staged payload directory (default /data/local/tmp/sandboxed-ps)
#   SPS_LOG          log file path
#   SPS_NO_WAIT=1    do not wait for sys.boot_completed

D=${SPS_PAYLOAD_DIR:-/data/local/tmp/sandboxed-ps}
L=${SPS_LOG:-/data/local/tmp/sandboxed-ps-install.log}

log() {
    m="[$(date +%H:%M:%S)] $*"
    echo "$m" >> "$L" 2>/dev/null
    echo "$m"
}

wait_boot() {
    [ "$SPS_NO_WAIT" = "1" ] && return 0
    i=0
    while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ] && [ $i -lt 150 ]; do
        sleep 2; i=$((i+1))
    done
}

installed_vc() {
    dumpsys package "$1" 2>/dev/null \
        | awk '/versionCode=/{sub(/.*versionCode=/,"");sub(/[^0-9].*/,"");print;exit}'
}

size_of() {
    stat -c %s "$1" 2>/dev/null || wc -c < "$1" 2>/dev/null || echo 0
}

install_pkg() {
    pkg=$1
    dir=$D/$pkg
    apks=$(ls "$dir"/*.apk 2>/dev/null)
    if [ -z "$apks" ]; then
        log "$pkg: no apk in $dir, skipping"
        return 1
    fi

    total=0
    for a in $apks; do
        s=$(size_of "$a")
        total=$((total + s))
    done
    if [ "$total" -le 0 ]; then
        log "$pkg: cannot size apks, skipping"
        return 1
    fi

    session=$(pm install-create -r --user 0 -S "$total" 2>&1 \
        | tr -d '\r' | sed -n 's/.*\[\([0-9]\{1,\}\)\].*/\1/p' | tail -1)
    if [ -z "$session" ]; then
        log "$pkg: install-create failed (see $L)"
        pm install-create -r --user 0 -S "$total" >> "$L" 2>&1
        return 1
    fi

    i=0
    failed=0
    for a in $apks; do
        s=$(size_of "$a")
        if ! pm install-write -S "$s" "$session" "$i" "$a" >> "$L" 2>&1; then
            failed=1
            log "$pkg: install-write failed on $(basename "$a")"
            break
        fi
        i=$((i+1))
    done

    if [ "$failed" = "0" ]; then
        if pm install-commit "$session" >> "$L" 2>&1; then
            log "$pkg: installed ($i apk)"
            return 0
        fi
        log "$pkg: install-commit failed (see $L)"
        return 1
    fi

    pm install-abandon "$session" >/dev/null 2>&1
    return 1
}

log "sandboxed-ps: start (payload $D)"
wait_boot

if [ ! -d "$D" ]; then
    log "sandboxed-ps: payload missing at $D, nothing to do"
    exit 1
fi

if ! command -v pm >/dev/null 2>&1; then
    log "sandboxed-ps: pm not available, deferring to a normal boot"
    exit 1
fi

ok=0; skipped=0; failed=0

if [ -f "$D/packages.tsv" ]; then
    while read -r pkg want; do
        [ -n "$pkg" ] || continue
        case "$pkg" in \#*) continue ;; esac
        cur=$(installed_vc "$pkg")
        if [ -n "$cur" ] && [ "$cur" -ge "$want" ] 2>/dev/null; then
            log "$pkg: already at $cur (>= $want), skipping"
            skipped=$((skipped+1))
            continue
        fi
        if install_pkg "$pkg"; then ok=$((ok+1)); else failed=$((failed+1)); fi
    done < "$D/packages.tsv"
else
    for dir in "$D"/*; do
        [ -d "$dir" ] || continue
        pkg=${dir##*/}
        cur=$(installed_vc "$pkg")
        if [ -n "$cur" ]; then
            log "$pkg: already installed ($cur), skipping"
            skipped=$((skipped+1))
            continue
        fi
        if install_pkg "$pkg"; then ok=$((ok+1)); else failed=$((failed+1)); fi
    done
fi

log "sandboxed-ps: done - installed $ok, skipped $skipped, failed $failed"
log "sandboxed-ps: Play packages are ordinary user apps; they need the ROM's GmsCompat layer to work."
[ "$failed" -eq 0 ]
