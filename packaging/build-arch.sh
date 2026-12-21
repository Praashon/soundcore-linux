#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
PKGBUILD_SRC="${ROOT_DIR}/packaging/arch/PKGBUILD"
PKGVER="$(grep -E '^pkgver=' "${PKGBUILD_SRC}" | cut -d= -f2)"
PKGNAME="$(grep -E '^pkgname=' "${PKGBUILD_SRC}" | cut -d= -f2)"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/${PKGNAME}-arch.XXXXXX")"

cleanup() {
    rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

mkdir -p "${DIST_DIR}"
cp "${PKGBUILD_SRC}" "${STAGE_DIR}/PKGBUILD"

# Pack the committed HEAD tree (or fall back to working copy if outside git)
if git -C "${ROOT_DIR}" rev-parse --verify HEAD >/dev/null 2>&1; then
    git -C "${ROOT_DIR}" archive --format=tar --prefix="${PKGNAME}-${PKGVER}/" HEAD \
        | gzip -n > "${STAGE_DIR}/${PKGNAME}-${PKGVER}.tar.gz"
else
    tar --exclude='.git' --exclude='dist' --exclude='__pycache__' \
        --transform="s,^\.,${PKGNAME}-${PKGVER}," \
        -czf "${STAGE_DIR}/${PKGNAME}-${PKGVER}.tar.gz" -C "${ROOT_DIR}" .
fi

(
    cd "${STAGE_DIR}"
    PKGDEST="${DIST_DIR}" makepkg -f --noconfirm --nodeps
)

echo "Built package in ${DIST_DIR}:"
ls -lh "${DIST_DIR}/${PKGNAME}-${PKGVER}"*.pkg.tar.zst
