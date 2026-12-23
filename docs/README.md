# 文档索引 / Documentation index

这是开发期间的原始笔记与专题文档，按时间顺序追加，保留了很多当时的日志、命令和失败尝试。
**最终结论和已验证状态以仓库顶层 [README](../README.md) 为准**；较早章节里的“待验证/计划”
可能已经被后续文档取代。

## 建议阅读顺序

### 1. 当前成果与操作指南

- [audio-volume-power-2026-12-22.md](audio-volume-power-2026-12-22.md)：
  扬声器 mixer 路由修复、音量键、关机自动开机、传感器/相机/基带/FM 现状。
- [bt-remote-backlight-2026-12-22.md](bt-remote-backlight-2026-12-22.md)：
  蓝牙遥控器 `Télécommande`（BLE HID）可用、`CONFIG_UHID=y`、背光 1800 持久化。
- [audio-dma-fix-2026-12-23.md](audio-dma-fix-2026-12-23.md)：
  扬声器“嘟嘟嘟”根因（DMA 步长）与 0022 修复、#27 实机验证；耳机手动路由与自动检测待办。
- [trusty-modem-2026-12-22.md](trusty-modem-2026-12-22.md)：
  Trusty 驱动移植与 `kernelbootcp` TA 逆向、AVB 校验/启动 pmsys 打通、modem 尚未
  回 SIPC OPEN 的当前状态与下一步排查（附 `research/2026-12-22-modem-report/`）。
- [modem-status-2026-12-23.md](modem-status-2026-12-23.md)：
  modem 调试收尾记录：CP 早期断言二次崩溃的定位、cpcmdline/启动模式核对、断言文本
  捕获方案与未解决的 CP 内存写入问题；项目暂时封存，设备已切回 Android A 槽。
- [charger-mode-2026-12-22.md](charger-mode-2026-12-22.md)：
  原厂 U-Boot 的 `androidboot.mode=charger` 启动标记、离线充电模式（systemd 生成器 +
  Python UI，15 s 熄屏 / 短按唤醒 / 长按 2 s 开机 / 拔线关机）、以及下沉到 initrd 静态 C
  的后续设计。
- [network-access-2026-12-21.md](network-access-2026-12-21.md)：
  5 GHz Wi-Fi + SSH 免密的配置与实测速度，后续快速传输/调试方式。
- [wcn-bt-shutdown-battery-fixes-2026-12-21.md](wcn-bt-shutdown-battery-fixes-2026-12-21.md)：
  Wi-Fi 连接失败后堵死的固件 assert 定位（probe/assoc extra IEs）、蓝牙、关机、
  假电池/假充电器修复与 0014–0018 补丁。
- [wcn-bt-boot-and-linux-flash-2026-12-21.md](wcn-bt-boot-and-linux-flash-2026-12-21.md)：
  Wi-Fi/BT 启用、无 BROM 在线更新 `boot_b`、启动耗时、显示/触控/按键修正、镜像哈希。
- [display-touch-flicker-fixes-2026-12-20.md](display-touch-flicker-fixes-2026-12-20.md)：
  画面右移 600 px（DSI `VIDEO_SIG_DELAY`）、屏闪（DPI 时钟 38.4 MHz 硬编码）、
  触控量程 1728×1152 与 Silead 固件选择的根因和修复。

### 2. 启动链 / 双系统 / 回退路线

- [stock-boot-chain-static-analysis.md](stock-boot-chain-static-analysis.md)：
  原厂 BootROM → SPL → TrustOS/SML → U-Boot → AVB → Android 启动链的静态分析与证书验签。
- [slot-b-plan-and-rollback.md](slot-b-plan-and-rollback.md)：
  当前采用的 B 槽方案（保留原厂 SPL/U-Boot + `misc` 选 B + `boot_b` 自定义镜像 + SD 卡 rootfs）、
  `misc` 切换与 BROM 回退步骤。
- [openspl-route-research.md](openspl-route-research.md)：
  open SPL 写入 boot0 的两次实测（签名格式、黑屏原因分析、已回滚）。
- [uboot-signed-stock-spl.md](uboot-signed-stock-spl.md)：
  用公开 `rsa2048_1` 私钥签名自定义 U-Boot 写入 `uboot_a`、由原厂 SPL 校验加载的路线与
  黑屏结果。
- [uboot-chainload-black-screen-analysis.md](uboot-chainload-black-screen-analysis.md)：
  自定义 U-Boot 链式加载原厂 U-Boot 后 Android 黑屏的排查。
- [stock-uboot-boot.md](stock-uboot-boot.md)：
  用原厂 U-Boot `fastboot boot` 从 RAM 启动 Linux 的零写入方案及其限制。
- [zero-write-sd-boot.md](zero-write-sd-boot.md)：
  不写 eMMC 的早期 SD 卡启动方案与限制。
- [stock-spl-sd-loader-plan.md](stock-spl-sd-loader-plan.md)：
  原厂 SPL 不读 SD 卡（只读 eMMC 控制器）的反汇编依据与 SD loader 设想。
- [dual-boot-base618-assessment.md](dual-boot-base618-assessment.md)、
  [dual-boot-write-and-rollback-plan.md](dual-boot-write-and-rollback-plan.md)：
  双系统方案评估与写入/回退计划。

### 3. 总日志与构建

- [PROJECT_STATUS.md](PROJECT_STATUS.md)：
  最长的一份开发日志/状态清单（2026-12-19 起）；前几节写于 2026-12-20 早期，包含当时的
  计划与“待验证”项，后续章节逐步补充了实机结果；以顶层 README 为最终状态。
- [macos-host-build/README.md](macos-host-build/README.md)：
  在 macOS 上交叉编译该内核时 host 工具（`uuid_t`、`endian.h`、BSD sed、GNU make 4.3）
  的兼容说明、wrapper 脚本与 host 兼容补丁；以及避免每次全量重编的 `kernel-hwcap.h`
  mtime 处理。Linux 构建机不需要。

## 说明

- 文档里的 `<workspace>`、`<device-serial>`、`<device-ip>`、`<ssid>`、`<mac>` 等是对原始
  工作站路径、设备序列号和家庭网络信息的脱敏占位符。
- 历史笔记中的命令/文件名有些已迁移或删除（例如整机镜像、备份分区、串口临时脚本）；
  可复用的脚本和补丁在仓库的 `tools/`、`sd-card/`、`kernel-patches/` 下。
