#!/bin/bash
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD_DIR="${SONGLAB_BUILD_DIR:-$TASK_ROOT/Build}"
DIST_DIR="${SONGLAB_DIST_DIR:-$TASK_ROOT/Installers}"
APP="${1:-$BUILD_DIR/SongLab.app}"
PKG_ROOT="$BUILD_DIR/package-root"
mkdir -p "$BUILD_DIR" "$DIST_DIR"
rm -rf "$PKG_ROOT"
mkdir -p "$PKG_ROOT/Applications"
ditto --noextattr --norsrc "$APP" "$PKG_ROOT/Applications/SongLab.app"
pkgbuild --root "$PKG_ROOT" --component-plist "$TASK_ROOT/native/Components.plist" \
  --identifier music.songlab.desktop.pkg --version 0.1.0.3 --install-location / \
  --ownership recommended "$BUILD_DIR/SongLab-component.pkg"
PACKAGE="$DIST_DIR/SongLab-0.1.0-beta.3-macOS-arm64.pkg"
productbuild --distribution "$TASK_ROOT/native/Distribution.xml" \
  --resources "$TASK_ROOT/native/installer-resources" --package-path "$BUILD_DIR" "$PACKAGE"
if [ -n "${SONGLAB_INSTALLER_IDENTITY:-}" ]; then
  productsign --sign "$SONGLAB_INSTALLER_IDENTITY" "$PACKAGE" "$PACKAGE.signed"
  mv "$PACKAGE.signed" "$PACKAGE"
fi
(cd "$DIST_DIR" && shasum -a 256 "$(basename "$PACKAGE")" > SHA256SUMS.txt)
echo "Built $PACKAGE"
