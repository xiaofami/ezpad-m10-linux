#!/bin/sh
# 在 macOS 上编译内核前应用 host 工具兼容补丁；Linux 构建机不需要。
# 用法: ./apply-host-compat.sh <kernel-tree>
set -e
TREE="${1:?usage: $0 <kernel-tree>}"
HERE="$(cd "$(dirname "$0")" && pwd)"
git -C "$TREE" apply "$HERE/0001-host-tools-macos-compat.patch"
# Keep these host-only files older than generated outputs.  Rewriting them
# with the current mtime makes kbuild regenerate kernel-hwcap.h (3572 of
# 3923 objects include it) and the host tools on every build, turning each
# one-file test into a full rebuild.
for f in scripts/mod/modpost.h arch/arm64/tools/gen-kernel-hwcaps.sh \
	 usr/gen_init_cpio.c certs/extract-cert.c; do
	touch -t 202501010000 "$TREE/$f"
done
echo "applied host-tools macOS compat; revert with: git -C $TREE checkout -- scripts/mod/modpost.h arch/arm64/tools/gen-kernel-hwcaps.sh usr/gen_init_cpio.c certs/extract-cert.c"
