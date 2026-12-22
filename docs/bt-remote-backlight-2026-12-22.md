# 2026-12-22：蓝牙遥控器与屏幕亮度持久化

## 蓝牙遥控器（HID over GATT）

- 设备名 `Télécommande`（蓝牙遥控器，BLE HID），已在 Bluetooth 中配对/信任，
  电量约 46%。
- `CONFIG_UHID` 早期为模块，靠 `/root/uhid.ko` 与 init 服务加载；内核 `#25` 起改为
  `CONFIG_UHID=y` 编进内核，不再依赖 rootfs 里的 `uhid.ko`。
- 开机后 `dmesg`/输入设备中自动出现该遥控器的 Keyboard 与 Mouse 输入设备，可作为
  HID 键盘/鼠标操作桌面。注意 `ezpad-bt-ready.sh` 仍负责开机解除蓝牙 rfkill 阻塞
  并上电、使控制器可发现。

## 屏幕亮度持久化

- 背光节点：`/sys/class/backlight/...`（PWM `pwm-backlight`，max 2499）。
- 通过向 `/sys/class/backlight/<dev>/brightness` 写值调高后，systemd 会把当前值保存到
  `/var/lib/systemd/backlight/platform-backlight:backlight:backlight`，开机由
  `systemd-backlight@backlight:...` 自动恢复。
- 当前持久化值为 **1800/2499**；若默认值偏低（曾见 124），可手动写 brightness 后再次
  触发保存，或直接改上述文件为期望值。
