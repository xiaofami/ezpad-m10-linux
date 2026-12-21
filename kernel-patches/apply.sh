#!/bin/sh
# 用法: ./apply.sh <linux-mainline-sprd 树路径>
# 在 464b3e7bf 基线上应用设备补丁（不含任何 macOS host 兼容补丁）。
set -e
TREE="${1:?usage: $0 <kernel-tree>}"
HERE="$(cd "$(dirname "$0")" && pwd)"
git -C "$TREE" apply --index "$HERE"/board/*.patch
