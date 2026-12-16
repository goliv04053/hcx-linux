#!/bin/sh
# Builds HCX-x86_64.AppImage, and HCX-x86_64.AppImage.zsync for updates, from this folder.
# Needs: mksquashfs (squashfs-tools), zsyncmake (zsync) and the AppImage type2 runtime
# (https://github.com/AppImage/type2-runtime/releases, file "runtime-x86_64").
# Usage: ./build-appimage.sh [path/to/runtime-x86_64]
#
# The AppImage says where newer versions are published (the GitHub releases of this
# repository), so AppImage managers such as Gear Lever can update it. Another fork can
# set UPDATE_INFORMATION to its own, or to "" to leave it out.
set -e
cd "$(dirname "$0")"
RUNTIME="${1:-runtime-x86_64}"
[ -f "$RUNTIME" ] || { echo "AppImage runtime not found: $RUNTIME" >&2; exit 1; }
ID=io.github.pgostation.HCX
OUT=HCX-x86_64.AppImage
UPDATE_INFORMATION="${UPDATE_INFORMATION-gh-releases-zsync|goliv04053|hcx-linux|latest|HCX-*x86_64.AppImage.zsync}"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' hcx/app.py)
A=build/HCX.AppDir
rm -rf $A
mkdir -p $A/usr/share/hcx $A/usr/share/applications $A/usr/share/metainfo \
    $A/usr/share/icons/hicolor/scalable/apps $A/usr/share/icons/hicolor/symbolic/apps \
    $A/usr/share/icons/hicolor/256x256/apps
cp -r hcx $A/usr/share/hcx/
find $A -name __pycache__ -prune -exec rm -rf {} +
cp packaging/AppRun $A/AppRun && chmod +x $A/AppRun
# the version goes in the desktop file, where AppImage managers show it
sed "/^\[Desktop Entry\]/a X-AppImage-Version=$VERSION" packaging/$ID.desktop > $A/$ID.desktop
cp $A/$ID.desktop $A/usr/share/applications/
cp packaging/$ID.metainfo.xml $A/usr/share/metainfo/
cp packaging/$ID.svg $A/usr/share/icons/hicolor/scalable/apps/
cp packaging/$ID-symbolic.svg $A/usr/share/icons/hicolor/symbolic/apps/
cp packaging/$ID.png $A/usr/share/icons/hicolor/256x256/apps/
# the AppImage's own icon: the SVG named like the desktop file's Icon=, and a PNG for .DirIcon
cp packaging/$ID.svg $A/$ID.svg
cp packaging/$ID.png $A/.DirIcon
rm -f build/hcx.squashfs $OUT $OUT.zsync
mksquashfs $A build/hcx.squashfs -root-owned -noappend -comp zstd -quiet
cat "$RUNTIME" build/hcx.squashfs > $OUT
chmod +x $OUT
if [ -n "$UPDATE_INFORMATION" ]; then
    python3 tools/update_info.py $OUT "$UPDATE_INFORMATION"
    if command -v zsyncmake >/dev/null; then
        zsyncmake -u $OUT -o $OUT.zsync $OUT >/dev/null
        echo "OK: $OUT.zsync"
    else
        echo "zsyncmake not found: $OUT.zsync not made (package zsync)" >&2
    fi
fi
echo "OK: $OUT $VERSION"
