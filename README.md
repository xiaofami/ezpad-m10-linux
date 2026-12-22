# Linux on the Jumper EZpad M10 (Unisoc T618 / UMS512)

在 **Jumper EZpad M10** 上移植主线 Linux（7.1-rc1-sprd）的开发仓库：设备树、内核补丁栈、
启动链研究与工具、Debian 13 用户态适配记录、外设排查和后续路线。

本仓库只包含**源代码、补丁、脚本和文档**，不包含原厂固件、分区备份、签名私钥或整机镜像。
解锁 Bootloader / Root / 固件提取请配合配套仓库：
**[xiaofami/ezpad-m10-root](https://github.com/xiaofami/ezpad-m10-root)**。

> **当前状态（2026-12-22）**：主线 Linux 可以从 eMMC `boot_b` 启动，根文件系统在 microSD
> 卡 p3（Debian 13 + XFCE），原厂 SPL/U-Boot 和 Android `boot_a` 不动；显示、触摸、
> Wi-Fi 2.4/5 GHz、蓝牙（含 BLE HID 遥控器）、扬声器、音量键、电池/充电、GPU、关机与
> 离线充电模式已经实机验证。Trusty 驱动与 `kernelbootcp` TA 已打通，pmsys 可由 TrustOS
> 启动；**modem 核仍未响应 SIPC，4G/AT/VoLTE 尚未打通**。详细状态、已踩坑点和未完成路线见下文。

---

## 设备概况

| 项目 | 参数 |
| --- | --- |
| 设备 | Jumper EZpad M10（`EZpad_M10_EEA`） |
| SoC | Unisoc T618 / UMS512（`ums512_1h10`，8 核，Mali-G52 MP2） |
| 内存/存储 | 4 GB RAM，128 GB eMMC + microSD |
| 原厂系统 | Android 11，build 29540，固件 V1.1.2 |
| 显示 | 10.1" 1200×1920，BOE `ek79208_cv101wum_40wp_wuxga_boe101`，4-lane MIPI-DSI，153.6 MHz |
| 触摸 | Silead GSL3616（I²C3 `0x40`，IRQ GPIO144，reset GPIO145，固件 `X107_10.fw`） |
| Wi-Fi/BT | Unisoc SC2355 / UWE5622（`sprd-marlin3`，SDIO） |
| 充电/电量 | TI BQ25601（I²C4 `0x6b`）+ SC2730 FGU + SC2730 Type-C/TCPM |
| 音频 | SC2730 VBC v4 codec，外置扬声器功放使能 GPIO29 |
| 输入 | 电源键（PMIC EIC1）、音量-/音量+（AP GPIO124/125）、霍尔（EIC debounce 5） |
| 蜂窝 | 硬件支持 SIM/VoLTE/4G（原厂 Android 可用），主线无驱动（见“未完成”） |

## 当前成果 / 已验证功能

在已验证的测试镜像（内核 `7.1.0-rc1-sprd-ums512+ #17`，`boot_b` SHA-256
`234e2b816f87555bbdde042bc9efe3b3fb715c62315f912858238f5b50c658b5`；Trusty/modem 实验为
`#25`，见 `docs/trusty-modem-2026-12-22.md`）上实测：

| 子系统 | 状态 | 说明 |
| --- | --- | --- |
| 启动链 | ✅ | 保留原厂 SPL/U-Boot；`misc` 选 B 槽，启动 `boot_b` 内主线内核 + 自带 DTB + initrd（固件）；根文件系统为 SD 卡 p3 Debian 13；Android 留在 A 槽 |
| 显示 / GPU | ✅ | DSI 画面正确（修 DSI `VIDEO_SIG_DELAY` 相位和 DPI 时钟硬编码）；Panfrost 可用；背光可调并已持久化（1800/2499） |
| 触摸 | ✅ | Silead 固件 `X107_CJ_GG_10.fw`；量程 1728×1152；Xorg/libinput 触摸正常，支持基本点击/拖动；手势见“未完成” |
| Wi-Fi | ✅ | 2.4/5 GHz 扫描、连接、断线重连均验证；固件 `wcnmodem.bin`、`sprd/*.ini`。修复了实机固件收到 probe/assoc extra IEs 就 assert 的问题（补丁 0014–0018），5 GHz 实测 SSH 上传/下载约 3.4/4.3 MB/s |
| 蓝牙 | ✅ | `hci0` 自动上电、可发现/可配对（PSCAN ISCAN）；修复关机阻塞（0011）及 rfkill 软阻塞/开机自动上电（rootfs 服务）。BLE HID 遥控器 `Télécommande` 已配对/信任，开机出现 Keyboard/Mouse 输入设备（`CONFIG_UHID=y`） |
| 音频 | ✅（扬声器） | 修复默认关闭的 FE→BE 路由、codec 输出选择和外部 PA 使能；`alsactl store` 后重启自动恢复；PipeWire 正常出现 `Built-in Audio Stereo`。耳机插孔检测驱动仍是 stub，未完整验证 |
| 音量键 / 电源键 | ✅ | 内核 `gpio-keys` 正常上报；rootfs 增加 XFCE 快捷键调用 `wpctl` 调音量；电源键可正常开关机 |
| 电池 / 充电 | ✅ | FGU + BQ25601 正常显示充放电；修复 UPower 里 BQ25601 的“假电池”和“假充电器”（补丁 0003、0016）。满电显示 93% 为库仑计未校准/终止电流参数所致，后续可校准 |
| 关机 | ✅ | `systemctl poweroff` 约 4–7 秒断电；纯电池下保持关机 |
| 离线充电模式 | ✅（临时 systemd/Python 版） | 识别原厂 U-Boot 传入的 `androidboot.mode=charger`：不启动桌面，显示电池图标 + 百分比；15 秒自动熄屏、拔线约 3 秒后关机、由充电界面按电源键进入系统均已实测/使用；熄屏短按亮屏、亮屏短按熄屏、长按 ≥2 秒才进入系统的最终逻辑已写入并通过超时测试，完整按键组合待最终复测。计划下沉到 initrd 静态 C（见路线） |
| 串口 / 调试 | ✅ | USB gadget 串口 `ttyGS0` 自动登录 root；`tools/ezpad_cmd.py`、`tools/ezpad_push.py`、`tools/ezpad-flash-bootb.sh` 支持不依赖 BROM 的串口传输与在线更新 `boot_b` |
| 启动速度 | ✅ | 新内核热启动 kernel 6.7 s + userspace 10 s ≈ 17 s（旧内核因 SDHCI 重试约 2 分 9 秒）；SDHCI 迟到中断已静默 |

### 仓库里没有 / 未完成的方向

这些是**下一步可以继续探索**的路线，详细记录都在 [`docs/`](docs/)：

- **把充电模式下沉到 initrd 的静态 C `/init`**：当前充电界面复用 Debian rootfs 的
  systemd + Python，虽然不启动 Xorg/NetworkManager，但仍启动完整内核与 systemd。
  目标：initrd 里放一个静态 C 程序，正常启动 `switch_root` 到 Debian；充电启动时不挂载
  rootfs、只画 UI。见 [`docs/charger-mode-2026-12-22.md`](docs/charger-mode-2026-12-22.md)。
- **自动旋转 / 加速度计**：原厂 main DTB 有 `sprd-sensorhub` 节点和 16 MiB 保留内存，
  硬件存在（Android 能自动旋转）。主线内核其实已有 `CONFIG_IIO_SPRD_SHUB_ACCEL` 等
  `sprd_shub_*` 驱动，但它们走 RPMsg（DT 需要 `sprd,shub` 端点和 sensor hub 固件）；
  目前尚未把 CM4/pm_sys 的 sensor hub 通道和固件接起来。
- **摄像头 / 闪光灯**：原厂 DT 有 `sensor-main@20`、`sensor-sub@5a` 和 `cp2155` 闪光灯；
  主线没有展锐 DCAM/CAMSYS/ISP 驱动，暂不可用（大工程）。
- **4G / VoLTE 调制解调器（进行中）**：原厂 DTB 有 `sipc-lte`、`spipe_lte`、`cp-mem@89600000`
  等基带通道。当前已移植主线 Trusty 驱动与 `kernelbootcp` TA 客户端，能通过 TrustOS
  完成 5 个镜像的 AVB 校验并释放 `pmsys` 复位（`remoteproc1` 的 SIPC DFS channel 22 已 open）；
  `sprd_modem` 也已补 `ums512` / MECP 镜像加载。但 modem 核仍没有回应 SIPC OPEN，
  `/dev/wwan*`、`/dev/stty*` 尚未出现，AT、SIM 驻网、数据面与 VoLTE 都未打通；4G/VoLTE
  目前仍只能在原厂 Android 下使用。进度与下一步排查见
  [`docs/trusty-modem-2026-12-22.md`](docs/trusty-modem-2026-12-22.md) 和
  [`research/2026-12-22-modem-report/`](research/2026-12-22-modem-report/)。
- **FM 收音机 / GNSS**：硬件位于 WCN（SC2355）模块内；主线 `sprdwcn` 裁剪了 FM 和 GNSS
  （stub），需要从 vendor BSP 移植 FM 命令与用户态接口。
- **U-Boot / open SPL 路线**：本仓库默认不改启动链；已探索过的 open SPL 写入 boot0、
  签名自定义 `uboot_a` 链式加载原厂 U-Boot、原厂 U-Boot `fastboot boot`（无写入启动）、
  SD 卡 extlinux 启动等方案与失败原因见
  [`docs/slot-b-plan-and-rollback.md`](docs/slot-b-plan-and-rollback.md)、
  [`docs/openspl-route-research.md`](docs/openspl-route-research.md)、
  [`docs/uboot-signed-stock-spl.md`](docs/uboot-signed-stock-spl.md)、
  [`docs/stock-uboot-boot.md`](docs/stock-uboot-boot.md)、
  [`docs/zero-write-sd-boot.md`](docs/zero-write-sd-boot.md) 等。当前采用的 B 槽启动方案最可控。
- **触摸手势 / 双击**：`silead` 驱动只上报原始多点触控；双击、长按右键、双指手势需用户态
  守护进程或桌面配置（Xfce 可改 `single-click` 单击打开）。指纹（Microarray AFS121）、
  ToF（VL53L0）、cp2155 闪光灯、霍尔磁铁实测、FGU 满电校准、耳机检测、GNSS 均尚未完成。
- **向上游提交**：补丁栈中 0002/0004/0006 等是通用驱动修复，0007–0013 来自
  `thwonp/linux-mainline-sprd`，后续可拆分成主题补丁向 `beebono/linux-mainline-sprd`
  或 Linux 上游对应子系统提交；设备树需先稳定再提交。

## 启动方案与分区（当前默认）

不改原厂 SPL/U-Boot，也不写 `boot_a`/`boot0`/`uboot_*`/`vbmeta`：

```
BootROM -> 原厂 SPL (boot0) -> trustos/sml/teecfg -> 原厂 U-Boot
        -> 解析 misc 选 B 槽 -> 校验 boot_b (AVB) -> 主线内核 + DTB + initrd(固件)
        -> rootfs = microSD p3 (Debian 13, PARTUUID=6e7a4d2c-...)
```

- `misc` 切回原厂镜像即可回到 Android A 槽（设备上提供 `/usr/local/sbin/ezpad-switch-android`）。
- 写入 `boot_b` 前请先备份当前 `boot_b`；本仓库设备端脚本 `/usr/local/sbin/ezpad-flash-bootb`
  会自动备份 + `dd` + 读回 SHA-256 校验。更完整的备份/回退步骤见
  [`docs/slot-b-plan-and-rollback.md`](docs/slot-b-plan-and-rollback.md) 与
  [`docs/stock-boot-chain-static-analysis.md`](docs/stock-boot-chain-static-analysis.md)。
- 保留 BROM 回退脚本（见 root 仓库与 `docs/`）；BROM 下载模式需要拆后盖/按键等物理操作，
  本仓库的正常更新流程不需要 BROM。

## 目录结构

```
.
├── README.md                 本文件
├── ACKNOWLEDGEMENTS.md       上游来源、作者与许可证
├── DISCLAIMER.md             免责声明
├── LICENSE                   MIT（原创内容）+ 第三方/内核补丁许可说明
├── dts/
│   └── ums512-ezpad-m10.dts  EZpad M10 主线设备树（也可从 0001 patch 得到）
├── prebuilt/
│   └── ums512-ezpad-m10.dtb  与当前设备树对应的编译产物（参考用）
├── configs/
│   └── ezpad-m10-kernel.config  内核 .config 参考
├── kernel-patches/
│   ├── README.md             补丁栈说明、上游对应关系、验证状态
│   ├── apply.sh              顺序应用 board/*.patch
│   └── board/0001..0021-*.patch
├── docs/                     开发日志与专题文档（建议先读 docs/README.md）
│   ├── README.md             文档索引与阅读顺序
│   ├── PROJECT_STATUS.md     完整开发日志/早期状态矩阵（含历史计划，部分内容已过时）
│   ├── display-touch-flicker-fixes-2026-12-20.md
│   ├── wcn-bt-boot-and-linux-flash-2026-12-21.md
│   ├── wcn-bt-shutdown-battery-fixes-2026-12-21.md
│   ├── audio-volume-power-2026-12-22.md
│   ├── charger-mode-2026-12-22.md
│   ├── bt-remote-backlight-2026-12-22.md
│   ├── trusty-modem-2026-12-22.md
│   ├── network-access-2026-12-21.md
│   ├── slot-b-plan-and-rollback.md
│   ├── stock-boot-chain-static-analysis.md
│   ├── openspl-route-research.md / uboot-signed-stock-spl.md / ...
│   └── macos-host-build/     macOS 交叉编译 host 工具兼容说明与脚本
├── research/                 调研笔记、失败/成功证据、逆向脚本、vendor 显示驱动摘录
│   ├── FINDINGS.md
│   ├── extract_dt.py / dump_dts.py
│   ├── 2026-12-20-display-touch/
│   ├── 2026-12-21-wcn-boot/  device-summary、启动 dmesg、脚本副本
│   ├── 2026-12-21-wcn-debug/ 固件 assert、连接恢复、关机/充电测试日志
│   ├── 2026-12-22-modem-report/ 4G modem 调研报告、审阅意见、Trusty/TIPC 调试记录与脚本
│   └── book/                 按“可写成书”标准维护的时间线与证据原始记录
├── reference/stock-dts/      从本机原厂固件反编译的 DTB/DTS（仅供移植参考）
├── tools/
│   ├── ezpad_cmd.py / ezpad_push.py   串口命令与分块校验上传
│   ├── ezpad-flash-bootb.sh           设备端写 boot_b（备份 + 校验）
│   ├── ezpad-bt-ready.{sh,service}    开机解除蓝牙 rfkill、上电、可发现
│   ├── ezpad-ssh.sh                   Wi-Fi SSH 辅助脚本
│   └── charger-mode/                 离线充电模式（systemd generator + target + UI + 安装脚本）
├── sd-card/                  SD 卡/镜像打包与 misc 切换脚本（不含整卡镜像）
├── firmware/README.md        需要的原厂固件及从本机 Android 提取的说明（不随仓库分发）
└── .gitignore
```

## 构建与部署概览

### 1. 内核

基线：`beebono/linux-mainline-sprd` 分支 `rg-rotate`，提交
`464b3e7bf45bb300e190339977abba36c8078e1f`（Linux 7.1-rc1）。

```sh
git clone -b rg-rotate https://github.com/beebono/linux-mainline-sprd.git
cd linux-mainline-sprd
git checkout 464b3e7bf45bb300e190339977abba36c8078e1f
../ezpad-m10-linux/kernel-patches/apply.sh .
# 以 configs/ezpad-m10-kernel.config 为参考准备 .config（含 CONFIG_CMDLINE 的 log_buf_len=8M）
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O=../out Image dtbs
```

Linux 主机用系统 `aarch64-linux-gnu-gcc` 即可；macOS 上的 host 工具兼容问题（`uuid_t`、
`endian.h`、BSD sed 等）与可用的 wrapper 脚本在
[`docs/macos-host-build/README.md`](docs/macos-host-build/README.md)。
`kernel-patches/README.md` 列出了每个补丁的来源与作用；`0001`–`0018` 已在干净基线严格
验证，`0019`–`0021` 已对基线文件 `git apply --check` 并通过 `#25` 实机启动验证。

### 2. initrd 与 `boot_b` 镜像

- initrd 需要放入从**你自己的设备**提取的固件（`wcnmodem.bin`、`sprd/*.ini`、
  Silead `X107_CJ_GG_10.fw` 等）；提取方法见 [`firmware/README.md`](firmware/README.md)。
- `sd-card/make-stock-uboot-bootimg.py` 可把 `Image` + DTB（legacy SPRD dt_table）+ initrd
  打包成原厂 U-Boot 可加载的 64 MiB v0 boot 镜像，并用 `avbtool` 加 AVB 签名（签名密钥与
  avbtool 来自 root 仓库/公开测试密钥）。详细参数与已验证哈希见
  [`docs/wcn-bt-boot-and-linux-flash-2026-12-21.md`](docs/wcn-bt-boot-and-linux-flash-2026-12-21.md)。
- 根文件系统：Debian 13 arm64 + XFCE（我们的镜像最初借用 Armbian community 的 Eltay-rm66
  用户态作临时基础，清理步骤与残留见 `docs/PROJECT_STATUS.md` §4）；把 p3 放到 microSD 上。
- 部署：用 `tools/ezpad_push.py`（串口，约 80 KB/s，支持 `--resume`）或 Wi-Fi `scp` 上传，
  在设备上执行 `/usr/local/sbin/ezpad-flash-bootb <img>` 写入并校验 `boot_b`。
- **不要**把本仓库任何补丁/镜像直接刷到没有备份的机器上；不同批次/固件的 `persist`、
  屏幕/触控参数可能不同。

## 已定位的关键问题（给移植类似设备的参考）

1. **画面右移 600 px 环绕**：DSI `VIDEO_SIG_DELAY_CONFIG (0xD0)` 自动相位不对；写手动值
   `0x2ad`（DTS `sprd,video-sig-delay-manual = <685>`）修复。
2. **屏幕闪烁**：DPU probe 把 DPI 时钟硬编码为 38.4 MHz（RG Rotate 720p 遗留），改为按
   mode pixelclock（153.6 MHz）设置。
3. **触摸四周点不到**：芯片原始量程是 1728×1152，不是屏分辨率 1920×1200；固件应选
   1200×1920 配置的 `X107_CJ_GG_10.fw` 而不是 800×1280 的 `X107_CJHY_GG_10.fw`。
4. **Wi-Fi 扫描正常但连接一次后堵死**：实机 SC2355 固件 `MARLIN3_20A_W21.15.3` 在
   `CMD_SET_IE` 收到 probe request/assoc request 的 extra IEs（含 `0x7f` Extended
   Capabilities 等）时会在 `cmd_tx.c:3803` assert，默认只 dump 不复位芯片；补丁 0014–0018
   过滤这些 IE 只发 RSN/WPA IE，并启用 `FLAG_WCN_USER`。另外 `wpa_supplicant` 扫描/连接
   恢复也靠 0007–0010。
5. **关机慢 / 蓝牙关机 30 秒 / 日志刷屏**：`plymouth-poweroff.service` 无 Plymouth 时等
   90 秒（rootfs mask）；`btsprdsdio` 关机未发 `0xfca1`（0011）；WCN 5 秒 loopcheck 降噪
   （0012）；SDHCI 迟到中断静默（0013）。
6. **UPower 假电池/假充电器**：BQ25601 默认多注册 `bq256xx-battery`（只有限流/限压属性）
   且 `bq256xx-charger` 暴露 `ONLINE` + USB 类型，被 UPower 当第二块电池/第二个 AC 适配器；
   补丁 0003/0016 通过 DT `ti,no-battery-psy` 和去 ONLINE + type=Unknown 解决。
7. **扬声器无声**：不是驱动缺失，而是 mixer 默认全关（`S_NORMAL_AP01_P_CODEC SWITCH` 关
   导致 `no backend DAIs enabled`；`HPL EAR Sel` 默认 `EAR` 导致 `HP Pin`/外置 PA 不激活）；
   修正 mixer 并用 `alsactl store` 持久化。
8. **关机后插着充电线自动启动**：原厂 U-Boot 用 `androidboot.mode=charger` +
   `bootcause="Charger connected"` 标记充电启动；Android 会进充电界面，主线直接启动桌面。
   仓库 `tools/charger-mode/` 提供临时充电模式实现；后续计划放进 initrd 静态 C。
9. **充电界面按电源键被系统关机**：充电模式保留了 serial-getty，systemd-logind 收到同一
   KEY_POWER 并按默认 `HandlePowerKey=poweroff` 关机；UI 用 `EVIOCGRAB` 独占
   `/dev/input/event2` 后只有长按（≥2 s）才退出充电模式进入桌面。

更多细节、命令输出和失败尝试都在 `docs/` 与 `research/` 中。

## 上游与致谢

本项目建立在许多开源工作之上，完整列表和许可证见
[`ACKNOWLEDGEMENTS.md`](ACKNOWLEDGEMENTS.md)。主要有：

- [**beebono/linux-mainline-sprd**](https://github.com/beebono/linux-mainline-sprd) 与
  [beebono/rg-rotate-linux](https://github.com/beebono/rg-rotate-linux)：SPRD 主线 fork 与
  RG Rotate 的 bring-up；本仓库内核基线。
- [**thwonp/linux-mainline-sprd**](https://github.com/thwonp/linux-mainline-sprd)
  （`rotate-fixes`）、[**thwonp/base618**](https://github.com/thwonp/base618)、
  [thwonp/plorpOS](https://github.com/thwonp/plorpOS)：
  `0007`–`0013` 驱动修复、quirks 文档与 U-Boot/SPL 工具。
- [crackerjacques/linux-mainline-sprd](https://github.com/crackerjacques/linux-mainline-sprd)、
  [crackerjacques/ums512_spl](https://github.com/crackerjacques/ums512_spl)、
  [Armbian build](https://github.com/armbian/build)（`anbernic-rg-rotate` 支持）与
  [TheGammaSqueeze/UnisocBypass](https://github.com/TheGammaSqueeze/UnisocBypass)。
- 早期 `ums9230-mainline` 主线 bring-up（Otto Pflüger）及其镜像
  [external-mirrors/ums9230-mainline-linux](https://github.com/external-mirrors/ums9230-mainline-linux)。
- Linux 主线及 `silead`、`bq256xx_charger`、`sc27xx`、`sprd`、`libinput` 等驱动/项目作者。
- 解锁/Root/固件提取：配套仓库 [xiaofami/ezpad-m10-root](https://github.com/xiaofami/ezpad-m10-root)，
  以及其致谢中的 spd_dump、unisoc-unlock、Magisk、avbtool 等上游。
- 构建工具：Android NDK LLVM/Clang（交叉工具链）、`dgibson/dtc`、`tytso/e2fsprogs`、
  GNU make 等。

## 许可证

- 本仓库原创的文档与脚本：MIT，见 [`LICENSE`](LICENSE)。
- `kernel-patches/`、`dts/` 中的内核补丁与设备树：各自遵循 GPL-2.0（来自 Linux 内核及
  beebono/thwonp 等 GPL 代码）；`dts/ums512-ezpad-m10.dts` 文件头为
  `GPL-2.0 OR MIT`。
- 部分文档整理/复述了 thwonp/base618 的发现（其文档为 CC-BY-4.0），已在
  `ACKNOWLEDGEMENTS.md` 中署名。
- `reference/stock-dts/` 是从本机原厂固件反编译的设备树参考，仅用于互操作/移植研究，
  不属于本项目授权范围；`research/` 中引用的 vendor 代码/日志同样保留各自原始权利。
- 不包含任何原厂固件二进制、分区备份、签名私钥或设备个人数据。

## English summary

This repository documents porting mainline Linux (7.1-rc1-sprd) to the **Jumper EZpad M10**
(Unisoc T618 / UMS512). It keeps the stock SPL/U-Boot and Android slot A untouched; selects
the inactive `boot_b` slot via `misc`, and boots a custom kernel + DTB + firmware initrd with
a Debian 13 (XFCE) root filesystem on microSD p3. The companion repository
[xiaofami/ezpad-m10-root](https://github.com/xiaofami/ezpad-m10-root) covers bootloader
unlock/root/firmware extraction.

**Working and verified on the device**: 1200×1920 display and touch (Silead GSL3616),
Wi-Fi 2.4/5 GHz (after fixing an SC2355 firmware assert on probe/assoc extra IEs),
Bluetooth, speaker audio (after fixing the default-off mixer routing and external PA),
volume/power keys, battery/charger reporting, GPU (Panfrost), fast shutdown, and a basic
Android-style charger mode. Boot time is about 17 s.

**Still open**: moving charger mode into an initramfs static C `/init`; accelerometer/auto-rotate
via the sensor hub RPMsg channel and firmware; cameras (no mainline DCAM/CAMSYS driver);
4G/VoLTE modem (Trusty driver and kernelbootcp TA run, pmsys SIPC opened, but the modem core
still does not answer SIPC OPEN; no AT/data/VoLTE yet); FM/GNSS (trimmed from
`sprdwcn`); fingerprint/ToF; touch gestures; FGU full-charge calibration; U-Boot/open-SPL
boot-chain experiments (documented, not the default path).

Kernel patches (`0001`–`0018`), the board DTS, build/config reference, tools, lab notebooks
and raw evidence logs are under `kernel-patches/`, `dts/`, `configs/`, `tools/`, `docs/` and
`research/`. See `ACKNOWLEDGEMENTS.md` for upstream projects and licenses (beebono,
thwonp/base618, thwonp/linux-mainline-sprd, crackerjacques, Armbian, TheGammaSqueeze,
Linux mainline and contributors). Original documentation/scripts are MIT; kernel patches
and DTS remain GPL-2.0; no proprietary firmware or private keys are included.

---

**风险提示**：修改 `boot_b`/`misc` 有无法启动的风险；请先完整备份并确认能通过 BROM 回退。
本项目按“原样”提供，不保证适用于其他批次/固件。详见 [`DISCLAIMER.md`](DISCLAIMER.md)。
