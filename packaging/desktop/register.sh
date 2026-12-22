#!/bin/bash
# The installer calls this script after extraction and before undoing extraction.
set -euo pipefail
case ${1-} in install|remove) ;; *) exit 2 ;; esac
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
prefix=$(cd -- "$here/../../.." && pwd -P)
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
[[ $data == /* ]] || data="$HOME/.local/share"
[[ ! $prefix =~ [[:cntrl:]] ]] || exit 2
owner=$(printf %s "$prefix" | sha256sum | cut -d' ' -f1)
apps="$data/applications"
icons="$data/icons/hicolor"
tmp=
trap 'if [[ -n "$tmp" ]]; then rm -f -- "$tmp"; fi' EXIT

register() {
    local id=$1 name=$2 binary=$3 art=$4 group=$5 wm=$6
    local entry="$apps/$id.desktop" icon="$id-$owner" size src target path
    if [[ -e $entry || -L $entry ]]; then
        if [[ -L $entry || ! -f $entry ]] || ! grep -Fqx "X-Resonance-Owner=$owner" "$entry"; then
            echo "Keeping unrelated desktop entry $id" >&2
            # Icons are prefix-specific even when the shared desktop ID changed hands.
            if [[ $action == install ]]; then return 0; fi
        elif [[ $action == remove ]]; then
            rm -f -- "$entry"
        fi
    fi
    for size in scalable 32 64 128 256; do
        if [[ $size == scalable ]]; then
            src="$here/$art.svg"
            target="$icons/scalable/apps/$icon.svg"
        else
            src="$here/$art-$size.png"
            target="$icons/${size}x$size/apps/$icon.png"
        fi
        if [[ $action == remove ]]; then
            if cmp -s "$src" "$target"; then rm -f -- "$target"; fi
        else
            mkdir -p -- "$(dirname -- "$target")"
            tmp=$(mktemp "$target.XXXXXX")
            install -m644 -- "$src" "$tmp"
            mv -fT -- "$tmp" "$target"
        fi
    done
    if [[ $action == remove ]]; then return; fi
    mkdir -p -- "$apps"
    # Escape field codes, Exec quoting and desktop string escaping, in order.
    path=$(printf %s "$prefix/$binary" | sed 's/%/%%/g;s/["$\x60\\]/\\&/g;s/\\/\\\\/g')
    tmp=$(mktemp "$entry.XXXXXX")
    cat > "$tmp" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$name
Exec="$path"
Icon=$icon
Categories=$group
StartupWMClass=$wm
Terminal=false
X-Resonance-Owner=$owner
DESKTOP
    chmod 644 "$tmp"
    mv -fT -- "$tmp" "$entry"
}
action=$1
register xyz.younglion.ResonanceStudio "YoungLion Resonance Studio" bin/resonance-studio studio "AudioVideo;Audio;Music;Qt;" resonance-studio
register ResonanceMaintenanceTool "Resonance Studio Maintenance Tool" ResonanceMaintenanceTool maintenance "System;Qt;" ResonanceMaintenanceTool
if [[ -d $icons ]]; then touch -c "$icons"; fi
if [[ -d $apps ]] && command -v update-desktop-database >/dev/null; then
    update-desktop-database "$apps" || echo "Refresh the application menu after signing in again." >&2
fi
