# Wi-Fi / 蓝牙启用、启动耗时排查与 Linux 内免 BROM 更新 boot_b（2026-12-21）

设备：Jumper EZpad M10（UMS512 / T618），当前 `boot_b` 已通过 Linux 内部直接写入新镜像
`54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13`，未使用
BROM/下载模式。

## 1. 新内核镜像（2026-12-21 12:31）

| 产物 | SHA-256 | 说明 |
| --- | --- | --- |
| `artifacts/boot/Image` | `93b0b5d7b5a9da7d0bb29a90f4f83fe17f727656c186a7967331594081a3b679` | 含 0001/0002/0006 修复，cmdline 增加 `log_buf_len=8M` |
| `artifacts/boot/ums512-ezpad-m10.dtb` | `9d74cde38c20249628e38bc96dff8163e125045d29ba0cdfc541551d7d0f4b7f` | 显示/触控修复 + WCN/蓝牙启用 + 霍尔/电源键修正 |
| `artifacts/boot/initrd-fw.cpio.gz` | `f16bafed2b379426fd950ec518dc62f7efb86d014c2af59978e1d88a2dcc6cbd` | 新增 Silead X107_10.fw(CJ_GG)、wcnmodem.bin、sprd 三个 ini |
| `artifacts/stockuboot/boot-v0-avb.img` | `54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13` | 64 MiB，header v0 + legacy SPRD dt_table + AVB 验签通过 |

旧镜像归档：`artifacts/stockuboot/archive/boot-v0-avb-56f81d35.img`（首次的显示/触控修复前镜像）、
`boot-v0-avb-2aeb98c3.img`（上一轮仅显示/触控修复）、`artifacts/boot/archive/initrd-fw-3d138474.cpio.gz`。

## 2. Wi-Fi / 蓝牙（SC2355 Marlin3-Lite，SDIO）

原状态：主线和设备树里 `&sdio1` 与 `sprd_marlin3` 均为 `disabled`，系统只有
`lo`/`sit0`，`/proc/config.gz` 里 `CONFIG_UNISOC_WCN_BSP=y`、`CONFIG_SC23XX_SDIO=y`、
`CONFIG_BT_SPRDSDIO=y` 其实已编入，只差设备树与固件。

### 设备树改动（`ums512-ezpad-m10.dts`）

- `&sdio1`：`status = "okay"`（保留 4-bit、SDR104/SDR50 和高 PHY delay 值，
  `no-sd/no-mmc`）。
- `sprd_marlin3`：`status = "okay"`；按原厂 dtbo 修正 GPIO：
  - `m2-wakeup-ap-gpios = <&ap_gpio 32 GPIO_ACTIVE_LOW>`（原为 33）；
  - 新增 `m2-to-ap-coexist-gpios = <&ap_gpio 119 GPIO_ACTIVE_LOW>`；
  - 新增 `permit-ap-send-gpios = <&ap_gpio 121 GPIO_ACTIVE_LOW>`；
  - 保留 `enable=143`、`reset=95`、`m2-to-ap-irq=94`；
  - 保留 children `wlan { compatible="sprd,sc2355-sdio-wifi" }` 和
    `sprd-mtty { compatible="sprd,mtty" }`（分别绑定 `unisoc/sdio.c` 的 Wi-Fi 驱动
    与 `btsprd_hci.c` 的蓝牙驱动）。
- 与 stock 原始 `"sprd,marlin3"` 不同，主线 `sprd_wcn` 的匹配表使用
  `"unisoc,marlin3lite_sdio"`，因此保持该 compatible。

### 固件 / 配置放入 initrd 和 rootfs

- initrd `/lib/firmware/wcnmodem.bin` 与 `/lib/firmware/updates/wcnmodem.bin`
  （947200 B，取自本机原厂 `wcnmodem_a.img` 前半，SHA-256
  `e0cef3ad111131ae94c968b2fc4dda1211b17709e7167d1c1609fb4f3bbb7826`）。
- initrd `/lib/firmware/sprd/`：
  `wifi_board_config.ini`（`e8f29572...`）、`bt_configure_pskey.ini`
  （`c735ad5a...`）、`bt_configure_rf.ini`（`71515e65...`），与原厂分区提取一致。
- rootfs 原 `/lib/firmware/wcnmodem.bin` 是指向 Armbian `uwe5622/wcnmodem.bin`
  的符号链接，已替换为上述原厂 `wcnmodem.bin`，避免 rootfs 挂载后重载固件时用错版本。
- `silead_ts` 也因 initrd 已带 `X107_10.fw` 在 1.0 s 自动 probe 成功，不再依赖
  `ezpad-silead-bind.service`（该服务仍存在，因驱动已绑定而空操作）。

### 实测结果（2026-12-21 13:31 启动）

- 内核日志：`mmc1: new UHS-I speed SDR104 SDIO card at address 8800`（7.104 s），
  随后 `WCN BOOT`/`WCN SLP` 完成供电与下载、`WCN SDIO loopcheck` 正常；
  用户确认 Wi-Fi、蓝牙可用。
- `wlan0`：`<wlan0-mac>`，`UP`，`rfkill` 无 soft/hard block；
  `nmcli dev wifi list` 能扫描出周边 SSID（<ssid>、<neighbor-ssid>、<neighbor-ssid> 等）。
- 蓝牙：`hci0 Type: Primary Bus: SDIO`，`BD Address <hci0-bdaddr>`，
  `UP RUNNING`，`bluetoothctl` 显示 Powered yes / PowerState on。
- 注意：WCN 驱动在控制台仍会打印大量 `WCN BASE mdbg_ring_write` 调试日志，
  后续可降 loglevel 或修改驱动日志宏减少串口噪音；`bluetoothd` 的
  `blueman-mechanism.service` 目前是 userspace 最慢项（2.5 s），不影响功能。

## 3. 启动耗时（旧 2 分钟 → 新 17 秒）

- 旧内核（#9，`boot_b` `56f81d35`）实测 `systemd-analyze`：
  `Startup finished in 2min 8.881s (kernel) + 8.259s (userspace) = 2min 17.141s`。
  旧 `linux-boot-serial-firstboot.log` 中 `mmc0` 在启动早期反复报
  `Got command interrupt 0x1/0x2 even though no command operation was in progress`
  与 SDHCI 寄存器 dump，直到 `[131.236] mmc0: new UHS-I speed SDR104 SDXC card`
  才识别到 SD 卡、`[131.335] VFS: Mounted root`，说明慢在**内核等待 SD 根文件系统
  枚举（约 128 秒）**，不是 userspace 服务堵塞。
- 新内核（`54dfea47`，cmdline 加 `log_buf_len=8M`）本次（从旧内核 `systemctl reboot`
  热启动）实测：
  - `[2.215] mmc0: new UHS-I speed SDR104 SDXC card at address 59b4`
  - `[6.487] VFS: Mounted root (ext4 filesystem)`（`/dev/mmcblk0p3`）
  - `[7.104] mmc1: new UHS-I speed SDR104 SDIO card`（WCN）
  - `systemd-analyze`: `Startup finished in 6.664s (kernel) + 10.414s (userspace) = 17.079s`
  - `systemd-analyze blame` 前几项：`blueman-mechanism 2.54s`、`NetworkManager 2.47s`、
    `armbian-led-state 1.94s`、`accounts-daemon 1.90s`、`alsa-restore 1.85s`、
    `chrony 1.84s`、`dbus 1.76s`，没有 10 秒级 blocking 服务。
- 根因判断：慢启动与 SDHCI/SD 卡初始化重试有关，属于**冷启动/热启动状态相关**的
  SDHCI stale-IRQ/重试问题；本次热启动 SD 卡一次识别成功所以很快。旧内核的失败
  证据在 `artifacts/logs/linux-boot-serial-firstboot.log`。仍需在彻底关机冷启动下
  复测确认；由于新内核已加 8M 日志缓冲，即使复现也能保留完整早期 dmesg 定位。
- 另：新内核下串口跑码不再像旧镜像那样大量换行错乱，可能与新 initrd/console/打印
  时序有关；如再出现，优先把 `loglevel=7` 降到 `4` 或减少 WCN 调试输出。

## 4. 额外外设/输入修正（同镜像）

- `key-power` 从错误的 `&ap_gpio 1` 改为原厂 dtbo 的
  `&pmic_eic 1 GPIO_ACTIVE_LOW`。
- `hall-switch` 从错误的 `&pmic_eic 5` 改为原厂 `intdev` 使用的
  `&eic_debounce 5 GPIO_ACTIVE_LOW`，并引用已定义的
  `pinctrl-0 = <&hall_pin_func &hall_pin_misc>`（UMS512_SPI2_DI func4 + pull-up）。
  尚未用磁铁做 evtest 实测。
- 已识别但本次未做的外设：
  - `sc27xx:vibrator` 已在 `/dev/input/event0` 注册，驱动 `CONFIG_INPUT_SC27XX_VIBRA=y`；
  - PMIC LED（红/绿/蓝）驱动 `CONFIG_LEDS_SC27XX_BLTC=y`；
  - 原厂 dtbo 中**没有**加速度计/陀螺仪/磁力计/光感/距离传感器（只有霍尔），
    触摸/霍尔/电池/FGU/充电/热敏 ADC 是全部可驱动传感器；
  - 前后摄像头 `sprd,sensor-main/sub` 无主线驱动（`CONFIG_VIDEO_SPRD_CAMSYS` 未启用）；
  - `cp2155` 闪光灯（GPIO137 torch-en/GPIO139 flash-en）尚未做 gpio-leds 映射；
  - GNSS 在主线 sprdwcn 中被裁剪为 stub，暂不启用。

## 5. 免 BROM 从 Linux 直接更新 `boot_b`

设备运行 Linux 时 eMMC 分区可见：
`/dev/disk/by-partlabel/boot_b -> ../../mmcblk3p43`。因此无需 BROM 下载模式：

1. 主机把新 `boot-v0-avb.img`（64 MiB）通过 USB gadget 串口传到设备
   （`tools/ezpad_push.py`：gzip + 1 MiB 分块 base64 + raw tty + 每块 sha256 校验与重试，
   实测约 75–85 KB/s，16.8 MB 压缩镜像约 3.4 分钟；直接 heredoc 或过快写入会丢字节）。
2. 平板端脚本 `tools/ezpad-flash-bootb.sh`（已安装为
   `/usr/local/sbin/ezpad-flash-bootb`）：
   - 校验输入 64 MiB；
   - 计算当前/目标 sha256；
   - 若不同，先把当前 `boot_b` 备份到 `/root/boot_b-backup-<sha>.img`；
   - `dd if=IMG of=/dev/disk/by-partlabel/boot_b bs=4M conv=fsync` + `sync`；
   - 读回 `sha256sum boot_b` 与目标比对，不一致报错退出。
3. 实际执行记录（2026-12-21 13:28）：
   `boot_b current: 56f81d35...` → `boot_b target: 54dfea47...` →
   `BOOT_B WRITE VERIFIED: 54dfea47...`，备份
   `/root/boot_b-backup-56f81d3596a2bd0ddf9e03980c151dd439bb077fb28fb296db96bc1a520feebf.img`。
   之后一次热重启即运行新内核，未触碰 `misc`/`boot_a`/`boot0/1`/`uboot_*`/`vbmeta*`。
4. 注意：每次写 `boot_b` 前仍需用户确认；推送脚本不要过快写（ttyGS0 无硬件流控，
   512 B/4 ms 为可靠档）。如果新镜像起不来且无法进入 Linux，仍保留原厂
   BROM 回退脚本与备份（`artifacts/dual-boot-prep/brom-restore-slot-b-stock.sh`），
   但正常迭代已不需要 BROM。

## 6. 本轮新增/更新持久化文件

- 文档：本文、`docs/PROJECT_STATUS.md` 第 16 节、`docs/slot-b-plan-and-rollback.md`
  末尾更新、`kernel-patches/README.md`。
- 补丁：`kernel-patches/board/0001-arm64-dts-sprd-add-Jumper-Ezpad-M10.patch`
  已更新为含 WCN/霍尔/电源键的最终 DTS；`0002`（D-PHY + DSI video-sig-delay 手动覆盖）、
  `0006`（DPI 时钟按 mode 设置）保持。
- 工具：`tools/ezpad_push.py`（分块校验串口推送）、`tools/ezpad-flash-bootb.sh`
  （Linux 内写 boot_b 并校验/备份）。
- 取证：`research/2026-12-21-wcn-boot/logs/dmesg-boot-wcn.txt`（新内核完整启动 dmesg，
  4892 行）、`device-summary.txt`、`device-kernel.config`，脚本副本在
  `research/2026-12-21-wcn-boot/scripts/`。
- 旧取证仍在 `research/2026-12-20-display-touch/`。
