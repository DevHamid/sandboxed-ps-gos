#!/system/bin/sh
# SandboxedPS user-app installer - runs once at first boot (triggered by init
# service sandboxed_ps_install). Installs the staged Play APKs as ordinary
# user apps, skipping anything already installed.
D=/data/local/tmp/sandboxed-ps
L=/data/local/tmp/sandboxed-ps-install.log

wait_boot() {
    i=0
    while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ] && [ $i -lt 300 ]; do
        sleep 2; i=$((i+1))
    done
}

log() { echo "[$(date +%H:%M:%S)] $*" >> "$L"; }

log "sandboxed-ps: start"
wait_boot

for dir in "$D"/*; do
    [ -d "$dir" ] || continue
    pkg=${dir##*/}
    if pm list packages 2>/dev/null | grep -qx "package:$pkg"; then
        log "sandboxed-ps: $pkg already installed, skipping"
        continue
    fi
    if [ -f "$dir/base.apk" ]; then
        log "sandboxed-ps: installing $pkg"
        if pm install -r "$dir/base.apk" >> "$L" 2>&1; then
            log "sandboxed-ps: $pkg ok"
        else
            log "sandboxed-ps: $pkg FAILED"
        fi
    fi
done

log "sandboxed-ps: done"
