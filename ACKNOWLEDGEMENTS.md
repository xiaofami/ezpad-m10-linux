# 致谢与第三方出处 / Credits and Third-Party Attributions

本仓库的移植工作直接建立在下列上游项目和社区工作之上。补丁栈中的部分提交、设备树模板、
驱动调试结论和工具脚本来自它们；在此明确署名并保留各自许可证。

This work builds on the following upstream projects and community efforts. Several patches,
the board DTS template, debugging findings and tools originate from them; sources and
licenses are listed below.

---

## 1. 核心内核与 T618 / UMS512 主线移植

| 项目 | 用途 | 来源 | 许可证 |
|---|---|---|---|
| **beebono/linux-mainline-sprd** | 本内核补丁栈的基线（`rg-rotate` 分支，提交 `464b3e7bf45bb300e190339977abba36c8078e1f`，Linux 7.1-rc1 + SPRD 驱动） | https://github.com/beebono/linux-mainline-sprd | GPL-2.0 |
| **beebono/rg-rotate-linux** | Anbernic RG Rotate 的早期主线 Linux bring-up 记录 | https://github.com/beebono/rg-rotate-linux | 仓库未声明（文档/说明） |
| **thwonp/linux-mainline-sprd** (`rotate-fixes` / `plorpos-fixes`) | `0007`–`0013` 的来源（SC2355 Wi-Fi/BT、sprdwcn、SDHCI 修复），以及参考的音频/传感器/DTS 修复 | https://github.com/thwonp/linux-mainline-sprd | GPL-2.0 |
| **thwonp/base618** | 同芯片掌机的移植笔记、quirks 与文档；本项目 WCN/U-Boot/SPL 调试时参考了其 README/quirk 文档 | https://github.com/thwonp/base618 | 仓库 MIT；README 标注文档 CC-BY-4.0、脚本 MIT、内核 GPL-2.0 |
| **thwonp/plorpOS** | RG Rotate 用户态与打包经验参考 | https://github.com/thwonp/plorpOS | MIT |
| **crackerjacques/linux-mainline-sprd** | 7.2 移植与 Armbian sprd 补丁来源之一 | https://github.com/crackerjacques/linux-mainline-sprd | GPL-2.0 |
| **thwonp/ums512_spl**、**crackerjacques/ums512_spl** | open SPL / `ums512_spl` 探索与 FDL/签名参考 | https://github.com/thwonp/ums512_spl 、https://github.com/crackerjacques/ums512_spl | 各自上游条款 |
| **thwonp/u-boot-ums512** | `ums512_rg_rotate_defconfig` / plorpos U-Boot，用于 SD 卡启动方案探索 | https://github.com/thwonp/u-boot-ums512 | GPL-2.0（U-Boot） |
| **external-mirrors/ums9230-mainline-linux** | Otto Pflüger 的 `ums9230-mainline` 早期主线 bring-up（镜像） | https://github.com/external-mirrors/ums9230-mainline-linux | GPL-2.0 |
| **Armbian build** | `sprd-ums512` 家族支持、`anbernic-rg-rotate` 目标与用户态基础镜像参考 | https://github.com/armbian/build | GPL-2.0 |
| **Linux mainline** | 内核基础及 `silead`、`bq256xx_charger`、`sc27xx`、`sprd` DRM/ASoC/IIO/MMC 等驱动 | https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git | GPL-2.0 |

### 补丁来源对应表

| 本仓库补丁 | 来源 | 说明 |
|---|---|---|
| `0001-arm64-dts-sprd-add-Jumper-Ezpad-M10.patch` | 本项目原创（基于 `ums512-rg-rotate.dts` 模板派生） | EZpad M10 设备树 + DTB Makefile |
| `0002-drm-sprd-program-mipi-drive-capability.patch` | 本项目原创（参考 vendor DSI 寄存器/上游讨论） | D-PHY 驱动强度 + DSI VIDEO_SIG_DELAY 手动覆盖 |
| `0003-power-supply-bq256xx-use-battery-limits.patch` | 本项目原创（基于主线 `bq256xx_charger`） | 电池限流/限压、`ti,no-battery-psy` |
| `0004-input-silead-add-reset-gpio-support.patch` | 本项目原创 | Silead reset-gpios 支持 |
| `0005-net-sprdwcn-fix-out-of-tree-include-paths.patch` | 本项目原创（参考 thwonp `e888cb9926` 同类修复） | O= 构建 include 路径 |
| `0006-drm-sprd-set-dpi-clock-from-mode.patch` | 本项目原创 | DPI 像素时钟按 mode pixelclock 设置 |
| `0007-net-wireless-unisoc-sc23xx-finish-scan-on-interface-down.patch` | thwonp/linux-mainline-sprd `67de9831b8` | 接口 down 时结束扫描 |
| `0008-net-wireless-unisoc-sc23xx-size-scan-after-counting-5ghz.patch` | thwonp/linux-mainline-sprd `2e67b3254c` | 扫描命令长度按 5 GHz 信道数计算 |
| `0009-net-wireless-unisoc-sc23xx-reopen-on-failed-connect.patch` | thwonp/linux-mainline-sprd `1410b6de93` | 固件拒绝连接后重开接口 |
| `0010-net-wireless-unisoc-sc23xx-power-off-while-idle.patch` | thwonp/linux-mainline-sprd `4cc45f9f23` | 无接口打开时关闭 Wi-Fi 侧供电 |
| `0011-bluetooth-btsprdsdio-stop-bt-on-power-off.patch` | thwonp/linux-mainline-sprd `e718956edd` | 关机时停止固件 BT 侧（0xfca1） |
| `0012-net-sprdwcn-quiet-loopcheck-and-ring-write.patch` | thwonp/linux-mainline-sprd `0b78b6c41a` | 降低 loopcheck/ring-write 日志刷屏 |
| `0013-mmc-sdhci-sprd-quiet-late-interrupt.patch` | thwonp/linux-mainline-sprd `02989600f5` | 错误后迟到中断静默确认 |
| `0014-net-wireless-unisoc-sc23xx-ignore-probe-req-ies-that-assert-fw.patch` | 本项目原创（EZpad 实机固件排查） | 忽略触发固件 assert 的 probe request extra IEs |
| `0015-net-sprdwcn-define-FLAG_WCN_USER-for-user-builds.patch` | 本项目原创 | 原厂 user 版 `FLAG_WCN_USER` 语义 |
| `0016-power-supply-bq256xx-hide-charger-from-UPower.patch` | 本项目原创 | 隐藏 BQ25601 在 UPower 中的假充电器 |
| `0017-net-wireless-unisoc-sc23xx-ignore-assoc-req-ies-that-assert-fw.patch` | 本项目原创 | 连接时先忽略 assoc request IEs（中间方案） |
| `0018-net-wireless-unisoc-sc23xx-send-only-rsn-wpa-ies-on-connect.patch` | 本项目原创 | 只发 RSN/WPA IE，过滤 0x7f/0x3b 等触发 assert 的 IE |

`research/2026-12-21-wcn-debug/patches/` 的原始上游补丁未直接包含在本仓库；对应提交哈希
即上表所列，可在 `thwonp/linux-mainline-sprd` `rotate-fixes` 分支查到。

---

## 2. 解锁 / Root / 固件提取（配套仓库）

**[xiaofami/ezpad-m10-root](https://github.com/xiaofami/ezpad-m10-root)**（MIT）记录并提供了
Jumper EZpad M10 的 Bootloader 解锁、Magisk Root 与完整分区备份流程；本仓库的设备固件
（`wcnmodem.bin`、`sprd/*.ini`、Silead 固件等）建议从其提取脚本/备份思路获得，不在本仓库
分发。该项目致谢了以下上游：

- **unisoc-unlock** (patrislav1) — https://github.com/patrislav1/unisoc-unlock
- **spd_dump** (ilyakurdyukov/spreadtrum_flash) — https://github.com/ilyakurdyukov/spreadtrum_flash（The Unlicense）
- **TomKing062/action_spd_dump_it** 与 **CVE-2022-38694_unlock_bootloader** — BROM/FDL 写入工具与 UMS512 绕过载荷
- **Magisk** (topjohnwu) — https://github.com/topjohnwu/Magisk（GPL-3.0）
- **TheGammaSqueeze/UnisocBypass** — https://github.com/TheGammaSqueeze/UnisocBypass（MIT），含 avbtool 拷贝与签名脚本
- **avbtool**（AOSP，Apache-2.0）

---

## 3. 构建 / 打包工具

| 工具 | 用途 | 来源 | 许可证 |
|---|---|---|---|
| **Android NDK LLVM/Clang 17** | macOS 上交叉编译 `aarch64-linux-gnu` 的编译器驱动（`docs/macos-host-build/bin` 中的 wrapper 调用它） | https://developer.android.com/ndk | Apache-2.0 / LLVM |
| **GNU Make 4.3**（NDK 自带） | 内核构建要求 GNU make ≥ 4 | NDK | GPL-3.0 |
| **dgibson/dtc** | 设备树编译器（macOS 主机） | https://github.com/dgibson/dtc | GPL-2.0 / BSD-2-Clause（libfdt） |
| **tytso/e2fsprogs** | 制作/修复 SD 卡 ext4 文件系统 | https://github.com/tytso/e2fsprogs | GPL-2.0 / LGPL-2.1 |
| **avbtool / rsa4096_boot.pem** | `boot_b` 的 AVB 签名（Android 11 需要） | 见 `xiaofami/ezpad-m10-root` 致谢 | Apache-2.0 / 公开测试密钥 |

---

## 4. 文档与代码片段

- `research/2026-12-20-display-touch/vendor-kernel-ums512/` 中的 `sprd_dpu.c`、`sprd_dsi.c`、
  `sprd_dsi_panel.c` 是展锐原厂 GPL 内核驱动相关摘录，用于显示 bring-up 对照；版权归
  Spreadtrum/Unisoc 及原厂，按 GPL-2.0 保留。
- `reference/stock-dts/` 中的 `dtb_real.dtb.dts`、`dtbo_01.dtb.dts` 由本机原厂固件中的 DTB
  反编译得到，仅作为互操作和移植参考，不属于本项目 MIT 授权范围。
- 部分文档（尤其 Wi-Fi 固件 assert、U-Boot/SPL 行为、sensor hub 说明）参考了
  thwonp/base618 的 `README.md`/`docs/quirks.md`（CC-BY-4.0）；本项目在独立实测后用自己的
  话记录，并在正文中注明了来源。
- 所有商标与硬件设计归各自厂商（Jumper、Unisoc、BOE、Silead、TI 等）所有，本项目与厂商
  无关联。

---

## 5. 说明

- 本仓库只包含原创或可再分发的源代码、补丁、脚本、文档和日志摘录，**不包含原厂固件本体、
  签名私钥、分区备份或整机镜像**。
- 如你是某上游项目的作者并希望调整署名方式或移除引用，请通过 Issue 联系。
- 各第三方项目的许可证以各自仓库为准；使用前请阅读。
