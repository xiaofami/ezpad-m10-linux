# B 槽 Linux 启动镜像、部署与 BROM 回退准备（2026-12-20）

状态：最终镜像与恢复脚本已离线生成并校验。

**执行记录（2026-12-20）：**
- 阶段 1 已执行：用 `slot-b-write-boot-b.sh` 写入未激活 `boot_b`，读回 SHA-256
  `3d62602b...` 匹配；`misc` 仍为原厂 `53921b77...`，`boot0/1`、`uboot_a/b`、
  `boot_a` 全部原厂哈希。
- Android A 槽正常重启并 `sys.boot_completed=1`，adb 上线。
- 阶段 2 已执行（2026-12-20）：用户插入 SD 卡后确认，`slot-b-switch-misc.sh` 写入
  `misc-select-b.img`，读回 SHA-256 `cad477bf...` 匹配；写前核对 `boot_b`=`3d62602b...`、
  `misc`=`53921b77...`、SD p1/p2/p3 可见、电量 100%。
- 写后核对：`boot0/1`=`a92a5c3d...`、`uboot_a/b`=`8cb9ae49...`、`boot_a`=`6724abde...`
  均未变；`boot_b`=`3d62602b...`，`misc`=`cad477bf...`。已通过 `sync; reboot -p`
  完全关机，等待冷启动。<br>下一步：用户按电源键冷启动观察；失败则彻底断电进 BROM 执行
  `brom-restore-slot-b-stock.sh`。

## 1. 产物与哈希

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `artifacts/boot/Image`（重编，带强制 cmdline） | 30771712 | `da4f1b3f2f4a10d4c540b7c1cc19b94da086dd391280b1b195af32e11d587a80` |
| `artifacts/boot/initrd-fw.cpio.gz` | 2486037 | `97611984bc471781249efdd83dd67d467eb812479666ae4ada2d77a7bfa8f5ce` |
| `artifacts/boot/ums512-ezpad-m10.dtb` | 73358 | `c73232860a29eb97c6dee105894af09586508a8510f61e4f5a167e1b1790c2cc` |
| `artifacts/stockuboot/boot-v0-avb.img`（写入 `boot_b`） | 67108864 | `3d62602bd30db7402fd6293109730bd68886c42dce2cfb7f024c17a3e1d03447` |
| `artifacts/stockuboot/misc-select-b.img`（写入 `misc`） | 1048576 | `cad477bfb3718212b7f6534d8e07d8e18ffdfb36f8de7b723f006fbf93a9c6b1` |
| `backup/misc.img`（原厂回退） | 1048576 | `53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477` |
| `backup/boot_b.img`（原厂回退） | 67108864 | `249f80c9d3d0b22242ea9f6d60065b8ae7262dbb097cddba7a89c4d8f5525388` |

## 2. 离线校验结果

- 内核重编：`MAKE_RC=0`；`CONFIG_CMDLINE_FORCE=y`，新 Image 内已确认有
  `console=tty0 console=ttyS1,115200n8 loglevel=7 root=PARTUUID=6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a rootwait rw`；
  构建时间为 2026-12-20 14:40:46 CST。
- `boot-v0-avb.img`：64 MiB；header magic `ANDROID!`，page 2048，
  kernel_size=30771712，ramdisk_size=2486037，second_size=0；kernel 段与
  `artifacts/boot/Image` 逐字节一致，ramdisk 与 `initrd-fw.cpio.gz` 一致。
- boot 头后的 dt 段：`SPRD` dt_table（magic `0x44525053`、version 1、num_entries 1、
  entry `platform_id=512, variant_id=1, soc_rev=0x20000, offset=32, size=73358`），
  FDT 与 `ums512-ezpad-m10.dtb` 逐字节一致；dt 后到 vbmeta 前全零填充。
- AVB：`avbtool info_image` 显示公钥 SHA-1 `ea410c1b46cdb2e40e526880ff383f083bd615d5`、
  SHA256_RSA4096、salt `6e7a76be...`、rollback 0、props
  `com.android.build.boot.fingerprint` 与 `com.android.build.boot.os_version:11` 正确；
  `avbtool verify_image --key rsa4096_boot.pem` 输出：
  - `vbmeta: Successfully verified footer and SHA256_RSA4096 vbmeta struct`
  - `boot: Successfully verified sha256 hash ... for image of 33334958 bytes`
- `misc-select-b.img`：仅 `0x801..0x81f` 与 `backup/misc.img` 不同；suffix `_b`，
  magic BCAB、version 1、nb_slots 2；A priority14/tries7/successful1，
  B priority15/tries7/successful1；CRC `0xf06d5163` 与计算一致；不会进入会写
  `splloader` 的 `ab_slot_rollback_spl()` 分支。

## 3. 写入前检查

1. 设备在 Android A 槽，adb 序列号 `<device-serial>`，电量充足；当前 `misc`、
   `boot_b` 与上表原厂哈希一致。
2. 准备可启动的 SD 卡：插入已写入 `sd-card/ezpad-m10-debian13-sd.img`（至少 p2 bootfs
   与 p3 Debian rootfs；当前 B 槽方案不使用 p1 U-Boot）的 microSD。
3. UART 当前不可用：若切 B 槽后黑屏/无响应，无法看日志，直接走第 5 节 BROM 回退。
4. 所有写入需用户明确确认后再执行。

## 4. 分阶段执行（尚未执行）

### 阶段 1：只写未激活的 `boot_b`

```sh
cd <workspace>/artifacts/dual-boot-prep
CONFIRM_WRITE_BOOT_B=YES ./slot-b-write-boot-b.sh
```

- 脚本先确认当前 `misc` 仍是原厂哈希（A 槽生效），只把
  `artifacts/stockuboot/boot-v0-avb.img` 写入 `/dev/block/by-name/boot_b` 并读回
  SHA-256；预期 `BOOT_B WRITE VERIFIED` 和哈希 `3d62602b...`。
- 此阶段不写 `misc`，不写 `boot_a`、`boot0/1`、`uboot_a/b`、`vbmeta*`、`dtbo*`；
  重启后仍应正常进入 Android（A 槽）。

### 阶段 2：切 `misc` 到 B 槽

在插入 SD 卡、确认阶段 1 成功且再次得到用户确认后：

```sh
cd <workspace>/artifacts/dual-boot-prep
CONFIRM_SELECT_SLOT_B=YES ./slot-b-switch-misc.sh
```
- 脚本要求当前 `boot_b` 的 SHA-256 已等于 `3d62602b...`，且 `misc` 仍是原厂后再写
  `misc-select-b.img`，读回校验 SHA-256 `cad477bf...`。
- 脚本不会重启；随后完全关机（冷启动）并开机。预期原厂 SPL 选中 `_b`（B 槽安全镜像
  与原厂一致），原厂 U-Boot 读取 `boot_b`，按 v0 + legacy SPRD dt_table 加载主线内核，
  用强制 cmdline 挂 SD 卡 p3 根文件系统。
- 无 UART 时若屏幕一直黑/无反应：不要反复重启，按第 5 节回退。

## 5. BROM 回退（失败时）

前提：彻底断电（黑屏卡住时断开电池再上电/保持断电），按住**音量下**插 USB 到 Mac，
确认进入 BROM（`1782:4d00`）。

```sh
cd <workspace>/artifacts/dual-boot-prep
WAIT=600 ./brom-restore-slot-b-stock.sh
```

脚本在单次 BROM/FDL2 会话中依次：

1. `read_part uboot_log` 保存到 `slot-b-failure-uboot_log.bin`（供离线分析）；
2. `write_part misc` 写回 `backup/misc.img`；
3. `write_part boot_b` 写回 `backup/boot_b.img`；
4. `read_part misc`/`read_part boot_b` 到 `slot-b-restore-*-check.bin`；
5. `poweroff`；
6. 主机 Python 逐字节比对（允许尾部零填充差异），预期输出：
   - `misc: MATCHES STOCK BACKUP`
   - `boot_b: MATCHES STOCK BACKUP`
   - `SLOT_B_RESTORED: STOCK MISC AND BOOT_B MATCH BACKUP`

说明：该脚本的命令结构复用此前在本机实测成功的 `spd_dump_macos` FDL1/FDL2 写回流程
（boot0/uboot_a 恢复）；`misc`/`boot_b` 分区名已在 FDL 分区表中确认，但脚本本身针对
B 槽尚未在真机执行过。若失败或读回不一致，脚本退出非零，不要上电，重新进 BROM 再跑。
回退只恢复 `misc` 和 `boot_b`；`boot0/boot1/uboot_a/uboot_b/boot_a` 始终未改动。

## 6. 2026-12-20 晚更新：充电/触控/霍尔新镜像与新 rootfs（待实机验证）

B 槽 Linux 已实机进入过桌面（USB gadget 串口 `ttyGS0` 自动登录 root），确认 SD 卡
`mmc0` 根文件系统、Xorg/Panfrost、Linux 内写 `misc` 再 `reboot` 切回 Android 均可工作。
随后定位并修改了下列问题；**这些修改已离线编入新内核并打包验签，但尚未在设备上验证**：

- 显示灰阶闪烁：`megacores_pll.c` 写 D-PHY 寄存器 `0x25` 低 3 位为驱动能力 7，
  DSI probe 读取 DT `sprd,mipi-drive-capability = <7>`。
- 充电：DTS 电池属性改为主线 `constant-charge-*`/`precharge-current-microamp` 名称；
  `bq256xx_charger.c` 初始化优先用 simple-battery 的电流/电压/截止电流，缺失才回退默认值。
- 触摸：改用 Silead GSL3616（i2c3 `0x40`，`silead,gsl1680`，IRQ GPIO144，reset GPIO145，
  pinctrl `EXTINT0/1` func4）。`silead.c` 增加可选 `reset-gpios` 脉冲。固件从原厂 4.14
  内核内嵌的 `fw_X107_*` 数组提取 5 个变体到 `artifacts/firmware/silead/`；rootfs
  `/lib/firmware/silead/X107_10.fw` 默认装 `X107_CJHY_GG_10.fw`（原厂找不到匹配 ID 时的
  回退项），另 4 个变体也在同目录，可用 `ezpad-silead-fw <变体名>` 切换后重启。
- 霍尔：`gpio-keys` 增加 `hall-switch`（`pmic_eic` gpio5，低有效，`EV_SW`/`SW_LID`）。
- Wi-Fi/蓝牙：未启用 DT 节点（仍 disabled，避免首次验证引入未知卡初始化卡死）；但 rootfs
  已放入原厂 vendor 的 `sprd/wifi_board_config.ini`、`sprd/bt_configure_pskey.ini`、
  `sprd/bt_configure_rf.ini`，现有 `/lib/firmware/wcnmodem.bin` 指向 Armbian 自带的
  `uwe5622/wcnmodem.bin`。
- rootfs 新增 `/usr/local/sbin/ezpad-switch-android`（写 `mmcblk3p3` 回原厂 misc 并
  校验后重启）与 `/usr/share/ezpad-m10/misc-stock.img`、`misc-select-b.img`。
- 修复内核 O= 构建：`drivers/net/wireless/sprdwcn/Makefile` 的 include 路径从
  `$(srctree)/$(src)` 改为 `$(src)`，避免 O= 时路径重复导致 `misc/wcn_bus.h` 找不到。
- 补丁栈已更新：`kernel-patches/board/0001..0005-*.patch`。

### 新产物与哈希（2026-12-20 晚构建）

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `artifacts/boot/Image`（含 D-PHY/充电/Silead/霍尔） | 30771712 | `adfa4c0e461443269aca59cae230eebdc74dc090112bca1776607c74de38480a` |
| `artifacts/boot/ums512-ezpad-m10.dtb` | 73951 | `01654f8d72109e2b1f11ebe939700c6ad1ced815cf347d48fbcffdfa30b5e4fc` |
| `artifacts/stockuboot/boot-v0-avb.img`（待写入 `boot_b`，AVB 已验签） | 67108864 | `b5bc57f63f00321ec03dace1e9d3ecfe305510c52022c7b3908133a3e4392a4b` |
| `sdp3-live3.img`（SD 卡 p3 rootfs，已 e2fsck 干净） | 8589934592 | `e4ff744db3707fae13796c6383ab7d7cc556b228610a5c5fec339cd42660f18b` |
| `artifacts/stockuboot/misc-select-b.img` | 1048576 | `cad477bfb3718212b7f6534d8e07d8e18ffdfb36f8de7b723f006fbf93a9c6b1` |
| `backup/misc.img`（原厂回退） | 1048576 | `53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477` |

旧版内核镜像已存档：`artifacts/stockuboot/archive/boot-v0-avb-22d96e91.img`（设备上当前
`boot_b`，仅含旧 D-PHY/充电尝试）与 `boot-v0-avb-10b13349.img`（上一轮构建）。

### 下一轮实机步骤（写入 eMMC 前仍需用户明确确认）

1. 把 SD 卡接到 Mac，将 `sdp3-live3.img` 写到 SD 卡 p3（或整卡镜像中对应 p3 分区），
   插回平板。
2. 平板在 Android A 槽（原厂 `misc`）且 adb 上线后（序列号 `<device-serial>`），确认后跑
   `CONFIRM_WRITE_BOOT_B=YES ./slot-b-write-boot-b.sh`，再
   `CONFIRM_SELECT_SLOT_B=YES ./slot-b-switch-misc.sh`，完全关机冷启动。
3. 串口 root shell 验证：`dmesg | grep -iE 'silead|bq256|touch'`（记录 Silead chip ID 与
   probe 结果）、`cat /sys/class/input/input*/name`、`evtest` 或 `hexdump /dev/input/eventX`、
   `ls /sys/class/power_supply/` 与 `uevent`（`status`/`current_now`/`health`）、灰阶色带
   是否仍有黑线、`evtest` 看 `Hall Sensor`。若触摸 probe 的固件变体不对：运行
   `ezpad-silead-fw X107_DFL_GG_10`（或其它变体）并重启再试。
4. 上述通过后，再在下一轮启用 `&sdio1` 与 `sprd_marlin3` 验证 Wi-Fi/蓝牙，并实测
   `ezpad-switch-android`。

> 2026-12-21 更新：显示/触控修复后的新 B 槽镜像已构建并验签，
> `artifacts/stockuboot/boot-v0-avb.img` SHA-256 =
> `2aeb98c35c56eececcf97d7b7978dff57cd71edc4a073ec2a81ab16092f7ed38`
> （Image `0d25e60c...`、DTB `043e1e60...`、initrd `3d138474...`）；旧
> `56f81d35...` 已归档到 `artifacts/stockuboot/archive/`。该镜像**尚未写入设备**
> （设备关机），写入前仍需用户确认；详细修复见
> `docs/display-touch-flicker-fixes-2026-12-20.md`。

> 2026-12-21 更新 2：`boot_b` 现已通过运行中的 Linux 直接从 SD rootfs 更新为
> `54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13`
> （Image `93b0b5d7...`、DTB `9d74cde3...`、initrd `f16bafed...`，含 Wi-Fi/蓝牙
> 启用与显示/触控修复），旧 `56f81d35...` 备份在设备
> `/root/boot_b-backup-56f81d35....img`。流程：`tools/ezpad_push.py` 串口分块推送
> + 设备端 `/usr/local/sbin/ezpad-flash-bootb`（`dd` 到
> `/dev/disk/by-partlabel/boot_b` 并读回 sha256），不再需要 BROM 下载模式。
