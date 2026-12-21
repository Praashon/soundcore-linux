#!/usr/bin/env bash
set -euo pipefail

VERSION="1.0.0"
PKG_NAME="soundcore-linux"
ARCH="all"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/${PKG_NAME}-deb.XXXXXX")"
PKG_ROOT="${STAGE_DIR}/pkg"
DEB_PATH="${DIST_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.deb"

cleanup() {
    rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

mkdir -p "${DIST_DIR}"
mkdir -p \
    "${PKG_ROOT}/DEBIAN" \
    "${PKG_ROOT}/usr/bin" \
    "${PKG_ROOT}/usr/lib/${PKG_NAME}" \
    "${PKG_ROOT}/usr/share/applications" \
    "${PKG_ROOT}/usr/share/icons/hicolor/scalable/apps" \
    "${PKG_ROOT}/usr/share/doc/${PKG_NAME}"

# Copy Python package (excluding caches)
cp -a "${ROOT_DIR}/soundcore_linux" "${PKG_ROOT}/usr/lib/${PKG_NAME}/"
find "${PKG_ROOT}/usr/lib/${PKG_NAME}" -type d -name "__pycache__" -exec rm -rf {} +
find "${PKG_ROOT}/usr/lib/${PKG_NAME}" -type f -name "*.py[cod]" -delete

# Copy icon assets
mkdir -p "${PKG_ROOT}/usr/lib/${PKG_NAME}/assets"
cp -a "${ROOT_DIR}/assets/soundcore-linux.svg" "${PKG_ROOT}/usr/lib/${PKG_NAME}/assets/soundcore-linux.svg"
cp -a "${ROOT_DIR}/assets/soundcore-linux.svg" "${PKG_ROOT}/usr/share/icons/hicolor/scalable/apps/${PKG_NAME}.svg"

# Install launchers
cat > "${PKG_ROOT}/usr/bin/soundcore-linux" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/soundcore-linux${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m soundcore_linux.cli gui "$@"
EOF
chmod 0755 "${PKG_ROOT}/usr/bin/soundcore-linux"

cat > "${PKG_ROOT}/usr/bin/soundcore-ctl" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/soundcore-linux${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m soundcore_linux.cli "$@"
EOF
chmod 0755 "${PKG_ROOT}/usr/bin/soundcore-ctl"

# Desktop entry pointing to installed binary and icon
cat > "${PKG_ROOT}/usr/share/applications/${PKG_NAME}.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Soundcore Linux
Comment=Control Anker Soundcore headphones on Linux
Exec=/usr/bin/soundcore-linux
Icon=soundcore-linux
Terminal=false
Categories=AudioVideo;Audio;Settings;
Keywords=soundcore;anker;q20i;anc;equalizer;headphones;bluetooth;
StartupWMClass=soundcore-linux
EOF
chmod 0644 "${PKG_ROOT}/usr/share/applications/${PKG_NAME}.desktop"

# Documentation & copyright
cp -a "${ROOT_DIR}/LICENSE" "${PKG_ROOT}/usr/share/doc/${PKG_NAME}/copyright"
cp -a "${ROOT_DIR}/README.md" "${PKG_ROOT}/usr/share/doc/${PKG_NAME}/README.md"
chmod 0644 "${PKG_ROOT}/usr/share/doc/${PKG_NAME}/copyright" "${PKG_ROOT}/usr/share/doc/${PKG_NAME}/README.md"

# Installed size in KiB
INSTALLED_SIZE="$(du -sk "${PKG_ROOT}/usr" | awk '{print $1}')"

# DEBIAN/control
cat > "${PKG_ROOT}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Prashon <prashon.social@gmail.com>
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtmultimedia, bluez
Recommends: python3-dbus
Homepage: https://github.com/Praashon/soundcore-linux
Description: Desktop app and CLI for Anker Soundcore headphones
 Control noise cancellation modes, the 8-band equalizer with 22 presets,
 dual connections, auto power off, and ambient soundscapes on Anker
 Soundcore Q20i (A3004) and compatible Bluetooth headphones.
EOF
chmod 0644 "${PKG_ROOT}/DEBIAN/control"

# DEBIAN/postinst & postrm (update desktop & icon caches if available)
cat > "${PKG_ROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "${PKG_ROOT}/DEBIAN/postinst"

cat > "${PKG_ROOT}/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "${PKG_ROOT}/DEBIAN/postrm"

# Generate md5sums for installed files
(
    cd "${PKG_ROOT}"
    find usr -type f | LC_ALL=C sort | xargs md5sum > DEBIAN/md5sums
)
chmod 0644 "${PKG_ROOT}/DEBIAN/md5sums"

# Normalize file permissions for directories
find "${PKG_ROOT}/usr" -type d -exec chmod 0755 {} +

rm -f "${DEB_PATH}"

if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --build --root-owner-group "${PKG_ROOT}" "${DEB_PATH}"
else
    printf '2.0\n' > "${STAGE_DIR}/debian-binary"
    (
        cd "${PKG_ROOT}/DEBIAN"
        tar --format=gnu --owner=0 --group=0 --numeric-owner -czf "${STAGE_DIR}/control.tar.gz" .
    )
    (
        cd "${PKG_ROOT}"
        tar --format=gnu --owner=0 --group=0 --numeric-owner -cJf "${STAGE_DIR}/data.tar.xz" usr
    )
    (
        cd "${STAGE_DIR}"
        ar rcsD "${DEB_PATH}" debian-binary control.tar.gz data.tar.xz
    )
fi

echo "Built ${DEB_PATH} ($(du -h "${DEB_PATH}" | awk '{print $1}'))"
