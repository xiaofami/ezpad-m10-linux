#!/bin/sh
# 撤回 macOS host 兼容补丁，让内核树重新保持干净（只留设备补丁）。
# 用法: ./revert-host-compat.sh <kernel-tree>
set -e
TREE="${1:?usage: $0 <kernel-tree>}"
git -C "$TREE" checkout -- scripts/mod/modpost.h arch/arm64/tools/gen-kernel-hwcaps.sh usr/gen_init_cpio.c certs/extract-cert.c
echo "reverted macOS host compat"
