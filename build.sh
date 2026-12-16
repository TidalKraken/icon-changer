#!/bin/sh
set -eu
cd "$(dirname "$0")"
pkg=$(mktemp -d)
trap 'rm -rf "$pkg"' EXIT
chmod 755 "$pkg"
install -Dm644 control "$pkg/DEBIAN/control"
install -Dm755 icon_changer.py "$pkg/usr/bin/icon-changer"
id=io.local.IconChanger
install -Dm644 "$id.desktop" "$pkg/usr/share/applications/$id.desktop"
install -Dm644 "$id.metainfo.xml" "$pkg/usr/share/metainfo/$id.metainfo.xml"
for size in 16 24 32 48 64 96 128 256 512; do
    dir="$pkg/usr/share/icons/hicolor/${size}x$size/apps"
    mkdir -p "$dir"
    gdk-pixbuf-thumbnailer -s "$size" icon.png "$dir/$id.png"
done
chmod -R go-w "$pkg"
version=$(awk '/^Version:/ {print $2}' control)
dpkg-deb --root-owner-group --build "$pkg" "icon-changer_${version}_all.deb"
