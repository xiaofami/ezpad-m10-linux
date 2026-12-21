#!/bin/bash
# 在已 root 的 EZpad M10 Android 上检查/刷入 open SPL 到 eMMC boot0（boot1 保持原厂）。
#
# 用法：
#   ./flash-spl-open.sh                     # 只检查（设备状态、当前 boot0/boot1 sha256、备份比对）
#   ./flash-spl-open.sh --write <spl.img>   # 备份 boot0/boot1、写 boot0、读回校验
#
# 警告：boot0 是引导链第一环。写错可能无法开机；原厂备份见 ../backup/mmcblk0boot0.img，
# 真变砖需 BROM/spd_dump 恢复。强烈建议先用 --write 仅写 boot0，boot1 保持原厂不动。
set -u
export PATH=$HOME/tools/platform-tools:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
BACKUP="$HERE/../backup"
SPL="$1"; MODE=check
if [ "${1:-}" = "--write" ]; then MODE=write; SPL="${2:?usage: $0 --write <spl.img>}"; fi

arch() { adb shell "su -c 'dd if=/dev/block/$1 bs=4M 2>/dev/null'" 2>/dev/null | shasum -a 256 | awk '{print $1}'; }

[ "$(adb get-state 2>/dev/null)" = "device" ] || { echo "设备未连接或不在系统模式" >&2; exit 1; }
adb shell "su -c id" 2>/dev/null | grep -q 'uid=0' || { echo "设备 root 不可用" >&2; exit 1; }
echo "设备: $(adb shell getprop ro.product.model 2>/dev/null | tr -d '\r')  串号: $(adb shell getprop ro.serialno 2>/dev/null | tr -d '\r')"

echo "== 当前 eMMC boot 分区与备份 =="
for p in mmcblk0boot0 mmcblk0boot1; do
  cur=$(arch $p)
  bak=""
  [ -f "$BACKUP/$p.img" ] && bak=$(shasum -a 256 "$BACKUP/$p.img" | awk '{print $1}')
  echo "$p"
  echo "  device: $cur"
  echo "  backup: $bak"
  [ "$cur" = "$bak" ] && echo "  -> 与备份一致" || echo "  -> 与备份不同（可能已不是原厂）"
done

if [ "$MODE" = "check" ]; then
  echo
  echo "只检查，未写入。确认无误后用: $0 --write $HERE/../artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img"
  echo "（不要使用旧 artifacts/spl_a_open.img：它是未签名镜像，BootROM 可能拒绝。）"
  echo "（写之前请把 SD 卡写好镜像并备份设备数据；刷完后需要完全关机冷启动测试。）"
  exit 0
fi

[ -f "$SPL" ] || { echo "找不到 $SPL" >&2; exit 1; }
want=$(shasum -a 256 "$SPL" | awk '{print $1}')
printf '即将把 %s (sha256 %s) 写入 /dev/block/mmcblk0boot0。确认继续？[y/N] ' "$SPL" "$want"
read -r a; [ "$a" = y ] || [ "$a" = Y ] || exit 1

# 本地已有原厂备份则先确保存在（不存在则现场读一份）
for p in mmcblk0boot0 mmcblk0boot1; do
  if [ ! -f "$BACKUP/$p.img" ]; then
    echo "本地无 $p 备份，现场导出到 $BACKUP/$p.img"
    adb shell "su -c 'dd if=/dev/block/$p bs=4M 2>/dev/null'" > "$BACKUP/$p.img"
  fi
done

adb push "$SPL" /data/local/tmp/spl_a_open.img >/dev/null || exit 1
adb shell "su -c 'chmod 644 /data/local/tmp/spl_a_open.img'" 2>/dev/null
adb shell "su -c 'echo 0 > /sys/block/mmcblk0boot0/force_ro 2>/dev/null || echo 0 > /sys/class/block/mmcblk0boot0/force_ro 2>/dev/null; dd if=/data/local/tmp/spl_a_open.img of=/dev/block/mmcblk0boot0 bs=4M conv=fsync'"
sync
got=$(arch mmcblk0boot0)
echo "写入后读回 sha256: $got"
[ "$got" = "$want" ] && { echo "[成功] boot0 已写入并校验一致。"; echo "下一步：完全关机（不是重启），插好 SD 卡后开机测试；失败可写回备份 $BACKUP/mmcblk0boot0.img。"; } || { echo "[失败] 读回不一致，请立刻用备份写回！" >&2; exit 1; }
