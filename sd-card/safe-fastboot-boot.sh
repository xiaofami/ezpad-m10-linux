#!/bin/bash
# 零风险启动 Debian：用原厂 U-Boot 的 fastboot boot 把内核/initrd/DTB 从内存启动。
# 不写 eMMC（不改 boot0/SPL、不改 boot_a/boot_b、不刷任何分区），失败重启即回 Android。
#
# 前提：microSD 卡已写入 sd-card/ezpad-m10-debian13-sd.img 并插在平板上。
# 用法：./safe-fastboot-boot.sh
set -u
export PATH=$HOME/tools/platform-tools:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
IMG="$HERE/../artifacts/fastbootboot/boot-avb.img"

[ -f "$IMG" ] || { echo "缺少 $IMG" >&2; exit 1; }

if adb get-state 2>/dev/null | grep -q device; then
  echo "重启到 fastboot（不写闪存）..."
  adb reboot bootloader
else
  echo "当前不在 Android/adb 状态，直接尝试 fastboot。"
fi
sleep 6
for i in 1 2 3 4 5 6 7 8 9 10; do
  fastboot devices 2>/dev/null | grep -q . && break
  sleep 2
done
if ! fastboot devices 2>/dev/null | grep -q .; then
  echo "fastboot 设备未出现；设备可能仍在 Android 或需要重新上电。" >&2
  exit 1
fi

echo "设备在 fastboot。即将把 $(basename "$IMG") 作为 RAM boot 发送（不写 eMMC）..."
echo "镜像：$IMG"
printf '确认继续？[y/N] '
read -r a; [ "$a" = y ] || [ "$a" = Y ] || exit 1

fastboot boot "$IMG"
echo
echo "已发送 fastboot boot（RAM 启动）。"
echo "- 若 SD 卡有正确 rootfs：平板将进入 Debian（XFCE 自动登录 ezpad/ezpad）。"
echo "- 若没有/失败：等一会儿或按住电源键 10 秒强制重启，会回到原厂 Android。"
echo "- eMMC 上的 SPL、U-Boot、boot_a/b、vbmeta 均未被修改。"
