# Firmware needed at runtime (not included)

本仓库不包含原厂固件二进制（版权/设备校准数据原因）。运行主线 Linux 时，需要从**你自己的
已 Root 的 EZpad M10**（参见 [xiaofami/ezpad-m10-root](https://github.com/xiaofami/ezpad-m10-root)
的解锁/固件读取流程）提取以下文件，并放进 initrd（启动早期驱动 probe 需要）及/或
rootfs 的 `/lib/firmware/`：

| 文件 / 目录 | 用途 | 设备上的来源分区/路径（示例） |
|---|---|---|
| `/lib/firmware/wcnmodem.bin` | SC2355 / UWE5622 Wi-Fi + BT 固件（实测版本 `MARLIN3_20A_W21.15.3`，2021-04-14；SHA-256 前缀 `e0cef3ad…`） | 原厂 `wcnmodem_a` / `wcnmodem_b` 分区 |
| `/lib/firmware/sprd/wifi_board_config.ini` | WCN Wi-Fi 板级/射频配置 | 原厂 Android `/vendor/etc/...` 或 rootfs（从原厂系统提取） |
| `/lib/firmware/sprd/bt_configure_pskey.ini` | 蓝牙 pskey 配置 | 同上 |
| `/lib/firmware/sprd/bt_configure_rf.ini` | 蓝牙射频配置 | 同上 |
| `/lib/firmware/silead/X107_10.fw` | Silead GSL3616 触摸固件；本机应使用 1200×1920 配置的 `X107_CJ_GG_10.fw`（不是 800×1280 的 `X107_CJHY_GG_10.fw`） | 原厂 4.14 内核内嵌的 `fw_X107_*` 数组（见 `docs/slot-b-plan-and-rollback.md` / `docs/display-touch-flicker-fixes-2026-12-20.md`） |
| `/lib/firmware/` 中的 `agdsp`、`pm_sys`（若使用音频/传感器相关驱动） | 音频 DSP / 电源协处理器固件 | 原厂 `l_agdsp_a/b`、`pm_sys_a/b` 分区；缺失时对应驱动可能 probe 失败但不影响基本启动 |

initrd 里的固件目录布局与 `docs/wcn-bt-boot-and-linux-flash-2026-12-21.md` 一致；本项目
的 `research/2026-12-21-wcn-boot/` 有当时保存的 initrd 说明与设备摘要。不同固件版本的
SC2355 行为可能不同（例如本机 `MARLIN3_20A_W21.15.3` 对 probe/assoc extra IEs 会 assert，
见补丁 0014–0018）。

`backup/`、`artifacts/`、`sdp3-live*.img` 等开发机上的整机/分区镜像未纳入本仓库。
