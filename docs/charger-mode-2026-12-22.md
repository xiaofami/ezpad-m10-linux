# 2026-12-22：离线充电模式（类似 Android 的 charger mode）

## 根因

关机后插上 USB 线会自动开机，是原厂 SPL/U-Boot 的充电启动流程，不是 Linux 关机
失败。用充电线触发启动后读取 `/sys/firmware/devicetree/base/chosen/bootargs` 可见
原厂 U-Boot 传入：

```
androidboot.mode=charger ... bootcause="Charger connected"
```

Android 的 init 看到 `androidboot.mode=charger` 会进入充电界面；主线的 `/proc/cmdline`
来自我们 boot_b 镜像自带的 cmdline，不含这些参数，也不解析它们，于是直接启动完整
Debian 桌面。纯电池关机不会自动开机；插 USB 或带着充电线关机时，PMIC 先上电，
U-Boot 判定 charger 启动，然后启动 Linux。

## 实现（rootfs 侧，无需改 boot_b/SDP）

文件在 `tools/charger-mode/`，已安装到设备：

- `/etc/systemd/system-generators/ezpad-charger-mode`：systemd 生成器。读取
  `/sys/firmware/devicetree/base/chosen/bootargs`，只有同时满足
  `/etc/ezpad-charger-mode.enabled` 存在且 bootargs 含
  `androidboot.mode=charger` 时，才在 `generator.early` 目录建立
  `default.target -> /etc/systemd/system/charger.target`（`generator.early` 优先于
  `/etc/systemd/system/default.target`，普通启动不受影响）。
- `/etc/systemd/system/charger.target`：`Wants=sysinit.target local-fs.target
  usb-gadget.target ezpad-charger-ui.service serial-getty@ttyGS0.service`；
  不启动 lightdm、Xorg、NetworkManager、bluetooth 等。
- `/etc/systemd/system/ezpad-charger-ui.service` +
  `/usr/local/sbin/ezpad-charger-ui`（Python 3）：打开 `/dev/fb0`
  （1200×1920×32，xRGB8888）绘制深色背景、电池轮廓（充绿色填充，满白色，断开琥珀色）
  和 5×7 大号百分比数字；每秒刷新；写入 `/dev/kmsg` 日志（`ezpad-charger: 94%
  status=Charging online=1`）；启动时解绑 fbcon（避免内核日志覆盖画面）并把背光设为
  1800；每轮读 sc27xx-fgu 的容量/状态和 tcpm online（备用 bq256xx status）：
  - 持续 3 秒检测不到充电（online=0）→ `systemctl poweroff`（无 VBUS 会保持关机）；
  - 读取 `/dev/input/event2`，按电源键（KEY_POWER）→ 重新绑定 fbcon，执行
    `systemctl --no-block isolate graphical.target`，从充电模式切到正常桌面。
- 保留了 `serial-getty@ttyGS0.service`，充电模式下 USB 串口仍是 root shell，便于
  调试（不启动 WiFi/SSH）。

## 已实测

- 安装后，带着 USB 线执行 `systemctl poweroff`：约 6.9 秒断电；约 29 秒后 PMIC/U-Boot
  自动上电进入 charger 启动（`chosen/bootargs` 含 `androidboot.mode=charger`）。
- 新启动的 `systemd` 记录：
  `Queued start job for default target charger.target.`
  14.12 秒出现 `ezpad-charger: UI started`，14.13 秒记录
  `ezpad-charger: 94% status=Charging online=1`。
- 串口 shell 验证：`charger.target active`、`ezpad-charger-ui.service active`、
  `serial-getty@ttyGS0 active`；`graphical.target inactive`、`lightdm` inactive、
  `NetworkManager` inactive；`/sys/class/graphics/fb0/blank=0`、背光 1800。
- 证据：`research/2026-12-21-wcn-debug/logs/poweroff-charger-mode-test.txt`。

## 后续改进方向（下次实施）：下沉到 initramfs

当前 systemd/Python 版是复用现有 rootfs 的临时实现：虽然不启动 lightdm、Xorg、
NetworkManager、Bluetooth，但仍启动完整内核 + systemd + Debian 用户态（含
serial-getty/PAM/logind），比 Android 的充电模式重。正确层级是 **initrd 阶段的
`/init`**：

- 在 `boot_b` 的 initrd 中加入静态编译的 C `/init`（不依赖 Debian/systemd/Python）。
- 正常启动：按 `/proc/cmdline` 挂载 SD 卡 rootfs 并 `switch_root` 到 `/sbin/init`。
- `androidboot.mode=charger` 启动：不挂载 rootfs、不启动网络，只运行 C 充电 UI：
  直接读 power_supply sysfs、写 `/dev/fb0`、evdev 电源键；逻辑同下（15s 超时熄屏、
  屏亮时短按立即熄屏、屏灭时短按亮屏、长按 2s 才 `switch_root` 进入 Debian、
  拔线 3s 后 `poweroff`）。
- 所需驱动（DRM/panel、FGU、BQ256xx、gpio-keys）均为 built-in，initrd 只需增加
  几十 KB 静态二进制。改完需重新打包 initrd + `boot_b`（写前用户确认并备份旧
  `boot_b`）。当前 rootfs 版的 systemd generator/unit/Python 届时将移除。
- 原厂 SPL/U-Boot 是签名的，不适合改其充电模式；而原厂 U-Boot 已经通过
  `chosen/bootargs` 的 `androidboot.mode=charger` 告诉后续阶段这是充电启动，
  initrd 解析它是最小改动。

## 交互逻辑（已加入 UI，2026-12-22 晚）

- 启动/亮屏后 15 秒自动超时：背光亮度和画面熄灭（BACKLIGHT=0）。
- 熄屏时短按电源键：只点亮屏幕，显示当前电量和充电状态，再 15 秒后熄屏。
- 屏亮时短按电源键：立即熄屏。
- 长按电源键 ≥2 秒（无论屏亮/灭）：退出充电模式，`systemctl --no-block isolate
  graphical.target` 切入正常桌面；之前曾因 systemd-logind 也读取 KEY_POWER 触发
  poweroff 导致第一次按电源键重启回充电界面，现 UI 启动时用 `EVIOCGRAB` 独占
  `/dev/input/event2`，logind 收不到该键，只有长按才会开机。
- 拔掉充电线（tcpm online=0 持续 3 秒）：`systemctl --no-block poweroff`，
  无 VBUS 时保持关机。

## 待用户确认/后续

- 屏幕显示是否正确（电池图标 + 百分比、方向、亮度）。
- 按一下电源键能否从充电模式进入正常 Debian 桌面（isolate graphical.target）。
- 拔掉 USB 线后是否约 3 秒后关机并保持关机。
