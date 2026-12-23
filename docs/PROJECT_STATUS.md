# EZpad M10 SD 卡启动 Debian：项目状态与驱动适配清单

> **归档说明（发布整理时加）**：这是开发期间的完整日志，记录从 2026-12-19 起的调研、计划和
> 逐步实机验证。文首几节写于早期，里面的“未验证/待办”后来很多已经完成（例如显示/触控、
> Wi-Fi/蓝牙、音频、充电模式）；最终、经过验证的成果与仍未完成的事项以仓库顶层
> [`README.md`](../README.md) 为准。原始工作站路径、设备序列号、MAC、SSID、IP 等已替换为
> 占位符。
>

更新时间：2026-12-20。设备：Jumper EZpad M10（Unisoc T618 / UMS512，板型 `ums512_1h10`，
Android 11 build 29540，4 GB RAM，128 GB eMMC，microSD 卡槽）。未在真机完成冷启动验证。
2026-12-20 最新补充见 §13（设备已恢复原厂 eMMC，open SPL 路线复核完成）。

## 0. 先回答三个问题

- **所有驱动都正常吗？** 没有。当前只完成了**启动到桌面所必需的一部分**：显示 panel/timing、
  FocalTech 触摸、充电器节点、按键、背光、音频路由、reserved-memory、GPU 模块可用。
  这些都是按 dtbo/stock DTB 配的，**没有一项在主线 Linux 真机上验证过**；Silead 触摸、摄像头、
  指纹、手电筒、霍尔/USB 键盘 dock、ToF、modem 等还未适配。逐项状态见 §3。
- **和 RK3566 什么关系 / rootfs 哪来？** 内核、DTB、U-Boot、SPL 全是给 T618 自己构建的，没有
  用 RK3566 的任何东西。**但 rootfs 用户态借用了 Armbian community 给另一台 RK3566 平板
  （Eltay-rm66）构建的 Debian 13 trixie XFCE 镜像**，我只取它的 ext4 分区当用户空间基础。
  这带来 Debian 13 + XFCE 现成桌面，但里面残留 RK3566 的 `/boot` 内核、`/usr/lib/modules/6.18.64-*`、
  `/etc/armbian-release`（BOARD=eltay-rm66、BOARDFAMILY=rk35xx、BOOT_SOC=rk3566）以及若干
  Armbian 板级服务。它们不参与这次启动，但确实不干净。详见 §4。
- **open SPL 写 eMMC 有风险吗？** 有，这是 boot 链第一环，写坏/不被接受会无法开机。
  boot1 保留原厂、有 `backup/mmcblk0boot0.img|boot1.img` 备份；macOS BROM 恢复工具
  `artifacts/dual-boot-prep/spd_dump_macos` 已构建并实测可写回 boot0（见 §12）。
  2026-12-19 写入 boot0 的 `spl_a_open.img` 是**未签名**旧产物（只有 DHTB 头），黑屏后已
  BROM 写回原厂恢复；随后生成并按原厂 `rsa2048_0` 格式正确签名的候选写入 boot0 测试，不插 SD
  卡冷启动仍黑屏，已再次自动恢复原厂，详见 [`openspl-route-research.md`](openspl-route-research.md)。另一条“签名的 `uboot_a`”
  路线三轮实测也能链式加载原厂 U-Boot，但跳转 Android 后黑屏，已全部写回原厂，详见 §12、§13。

## 1. 关键路径

| 路径 | 内容 |
| --- | --- |
| `sd-card/ezpad-m10-debian13-sd.img` | 8.3 GiB SD 卡镜像（GPT：p1 uboot / p2 bootfs / p3 rootfs） |
| `sd-card/make-sd-image.py` | 从 `artifacts/` 与 `rootfs-mod.img` 重建镜像 |
| `sd-card/flash-spl-open.sh` | 在已 root 的 Android 上检查/写 open SPL 到 boot0（默认只检查） |
| `sd-card/README.md` | 镜像布局、写卡、启动、登录、当前风险 |
| `artifacts/spl_a_open.img`, `spl_b_open.img` | 2026-12-19 的未签名旧 open SPL（4 MiB DHTB，payload 58420 B；无 sechdr/cert，不要直接刷入） |
| `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img` | 2026-12-20 带 `rsa2048_0` PSS 签名的 open SPL 候选（4 MiB，SHA-256 `e93e33e0...`；写入 boot0 测试仍黑屏，已回滚） |
| `artifacts/dual-boot-prep/sign-spl.py` | 按 EZpad 原厂格式生成/校验签名 SPL 的脚本 |
| `artifacts/uboot_dhtb.img` | DHTB U-Boot（609792 B payload，U-Boot plorpos 分支） |
| `artifacts/boot/` | `Image.uimg`（gzip uImage，0x80080000）、`initrd-fw.cpio.gz`、`ums512-ezpad-m10.dtb`、`Image`、`boot.fat` |
| `artifacts/fwroot/` | 从本机分区提取的固件：agdsp.bin、pm_sys.bin、pm_bootcode.bin、wcnmodem.bin |
| `artifacts/modstage/` | `make modules_install` staging + depmod-lite 生成的 modules.dep/alias/softdep |
| `rootfs-mod.img` | 改好的 8 GiB ext4 根文件系统（SD 镜像 p3 的来源） |
| `work-rootfs.img` | 从 Armbian 镜像切出的原始 rootfs（5.2 GiB） |
| `kernel-patches/board/0001-...patch` | 唯一的内核设备补丁（DTS + dtb Makefile），基于 beebono/linux-mainline-sprd `rg-rotate` @464b3e7bf（Linux 7.1-rc1） |
| `docs/macos-host-build/` | macOS 构建指南 + 临时 host 工具兼容补丁（与设备无关） |
| `research/` | 逆向材料：stock DTB/dtbo 反编译 DTS、boot/vendor_boot 解包、SPL 原厂 payload |
| `backup/` | 本机 79 个分区/区域的原厂镜像（含 GPT、boot0/boot1、super 等） |
| `build/` | 内核/SPL/U-Boot 构建目录（内核源码实体在 `cs.dmg` 大小写敏感卷里，`build/linux-mainline-sprd` 是软链接） |

## 2. 启动链与分区（本方案）

```
BootROM
  -> eMMC boot0: open SPL（待写入；dhtb，4 MiB）
  -> eMMC secure world: sml_a / trustos_a / teecfg_a（原厂保留）
  -> SD p1 "uboot": DHTB U-Boot (ums512_rg_rotate_defconfig, plorpos 分支)
  -> SD p2 "bootfs": extlinux -> Image.uimg (0x80080000) + ums512-ezpad-m10.dtb
                     + initrd-fw.cpio.gz（无 /init，只有 4 个固件）
  -> SD p3 "rootfs": ext4 Debian 13 trixie + XFCE, root=PARTUUID=6e7a4d2c-...
拔卡：SPL 回落 eMMC 原厂 uboot_a/b -> Android。
```

SD 分区：p1 LBA2048 / 16MiB；p2 LBA34816 / 256MiB FAT32；p3 LBA559104 / 8GiB ext4
（UUID `55031bd1-733e-4e53-8fc8-a4c232d4ddcc`，PARTUUID `6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a`）。

## 3. 驱动适配矩阵

依据：本机 Android 运行态（i2c/input/net/power_supply）、`research/dts/dtb_real.dtb.dts`、
`research/dts/dtbo_01.dtb.dts`。所有 "已配置" 项都没有真机验证。

| 子系统 | 硬件/标识 | 主线驱动与配置 | DTS 状态 | 适配状态 |
| --- | --- | --- | --- | --- |
| 显示 DPU/DSI | SPRD sharkl5Pro DPU + DSI | `CONFIG_DRM_SPRD=y`（beebono 补丁） | `&dpu`/`&dsi`/framebuffer_region | 已配参数（待点亮验证） |
| 面板 | `ek79208_cv101wum_40wp_wuxga_boe101`，4 lane RGB888，153.6MHz，1200×1920 | `rocknix,generic-dsi`（`panel-generic-dsi`） | panel_description：G/M/I 行；复位 GPIO50、供电 28/87、enable 51 | 参数来自 dtbo，**供电/复位/命令未实机验证**；vghl(130) 未控制 |
| 背光 | `sprd,sharkl5pro-backlight` PWM ch2，40µs，1023 级 | `PWM_SPRD` + `pwm-backlight` | `pwms=<&pwm 2 40000>`, max 1023, default 512 | 已按 stock 配，未验证 |
| 触摸(主) | FocalTech @i2c3 0x38，IRQ GPIO144/RST GPIO145 | `TOUCHSCREEN_EDT_FT5X06=y`，compatible `edt,edt-ft5506` | i2c3 节点 + always-on vdd | 已配，未验证（FT5x46 走 GENERIC_FT 路径） |
| 触摸(副) | Silead @i2c3 0x40（输入名 `silead_touch`，也报全屏 1200×1920） | 主线有 `silead.c` 但 `TOUCHSCREEN_SILEAD` 未开，且协议/固件未知 | 无节点 | **未适配** |
| 充电 | TI BQ2560x @i2c4 0x6b（Android `bq2560x_chg`） | `CHARGER_BQ256XX=y` | 节点 compatible `ti,bq25601` + monitored-battery + usb_otg_vbus | 已配，variant 假定为 bq25601，未验证 |
| 电量计 | SC2730 FGU | `FUEL_GAUGE_SC27XX=y` | `&sc2730_fgu` monitored-battery/power-supplies | 已配，电池参数取自 dtbo（5022mAh 等），未验证 |
| 电池参数 | stock battery 节点（OCV/温度表） | simple-battery | 已用 stock 表替换 | 已配，未验证 |
| 按键 | 音量- GPIO124、音量+ GPIO125、电源 GPIO1（低有效） | `gpio-keys`（gpio_keys） | 已按 dtbo 重写 `keypad` 节点 | 已配，未验证 |
| 音频 | SC2730 VBC v4 codec；外放使能 GPIO29；3.5mm jack | `SND_SOC_SPRD=y`、`SND_SOC_UNISOC_VBC_V4_SC2730=y`、`SND_SOC_UNISOC_VBC_V4_SC2730` 等 | 已用 stock 的 routing 与 `sprd,spk-ext-pa-gpio=<&ap_gpio 29 0>`；移除了 RG Rotate 的 aw87391@0x58 | 部分：路由/功放已按 stock 配；耳机检测(fragment@21 mic/lr-gpios 25/26)、音频固件已放 initrd，但**未验证** |
| Wi-Fi/BT | SC2355 (marlin3lite_sdio)，固件 wcnmodem.bin | `UNISOC_WCN_BSP=y`、`SPRD_WCN_REMOTEPROC=y`、`BT_SPRDSDIO=y`、`SPRD_WCN_BSP` 等 | 沿用 rg-rotate 的 `&sdio1`/`sprd_marlin3` 节点 | 框架在，固件已提取；**未验证**（射频校准/WiFi MAC/蓝牙未测） |
| GPU | Mali-G52 MP2 | `DRM_PANFROST=m` | `&gpu` 节点（ums512.dtsi） | 模块已编进 rootfs；未验证 |
| CPU DVFS/热 | 8 核 A75+A55、sc2730/thermal | beebono 的 sprd cpufreq/hwdvfs | RG Rotate 的 thermal 节点沿用 | 未验证 |
| USB | musb/typec sc27xx | musb-sprd / sc27xx typec | rg-rotate 沿用 | 未验证 |
| SDIO/eMMC | sdhci-sprd `&sdio0`/`&sdio1` | `I2C_SPRD`/sdhci 内置 | sdio0 4-bit + phy delay 沿用 | SD 卡启动链依赖它，未实机验证 |
| RTC/watchdog/vibrator | SC2730 | `RTC_DRV_SC27XX`、`SC27XX_WATCHDOG`、`INPUT_SC27XX_VIBRA` | sc2730/ums512 dtsi | 未验证 |
| 霍尔/USB键盘 dock | elink,hallsensor / elink,usbkeyboard / elink,intdev | 无主线驱动（2-in-1 键盘底座） | RG Rotate 的 sw-hall 已删；无对应节点 | **未适配（需逆向）** |
| 手电筒 | CP2155 (`elink,cp2155`) | 无主线驱动 | 无 | **未适配（需逆向）** |
| 指纹 | microarray AFS121 | 无主线驱动 | 无 | **未适配（需逆向）** |
| 摄像头 | sensor-main/sub（i2c0 0x20/0x5a）+ CSI | sprd camera 非主线；未配置 | 无 | **未适配（需逆向/大工程）** |
| ToF/距离 | ST VL53L0（Android `stmvl53l0` @i2c4 0x29） | 主线有 `VL53L0X` IIO（`CONFIG_VL53L0X_I2C`? 未查/未开） | 无 | 未适配 |
| 传感器 hub | SC27XX ADC/传感器（iio:device0/1） | `IIO_SPRD_SHUB_*`、`SC27XX_ADC=y` | ums512.dtsi 自带 | 未验证 |
| 4G LTE / VoLTE | 本机有 seth_lte* 网卡、l_modem* 固件、IMS/VoLTE 由 Android 侧实现 | 主线无 Unisoc modem/CP 驱动，也没有 Linux 侧 VoLTE/IMS 栈 | 无 | **未适配；当前做不到**（需要 Unisoc BSP 的 modem/remoteproc + SIPC/TrustOS + IMS 栈，工作量极大，主线无先例） |

**内置固件来源**：`<workspace>/backup/l_agdsp_a/b.img` (5 MiB, magic
`SharkL5_AUDCP_`)、`pm_sys_a/b.img` (1 MiB, magic `df f8 0c d0`)、`wcnmodem_a/b.img`
(947200 B, magic `a0 0a 1a 00`)、`pm_bootcode.bin`（从 U-Boot GPL 源码 31 words 生成）。
已同时放入 initrd（启动早期用）和 rootfs `/usr/lib/firmware/`。

## 4. rootfs 的准确来源与残留

- 原始文件：`downloads/armbian-trixie-xfce.img.xz`（1.0 GB）←
  `Armbian_community_26.11.0-trunk.137_Eltay-rm66_trixie_current_6.18.64_xfce_desktop.img.xz`
  （Armbian community release `26.11.0-trunk.137`）。
- 该镜像只有一个 ext4 分区（起始 LBA 32768，5.56 GB），内容是 **Debian 13.7 trixie arm64 +
  XFCE + lightdm + Armbian 板级配置**。解出为 `work-rootfs.img`。
- 已做的修改（`rootfs-mod.img`）：建 `ezpad`(uid1000) 与组、设 `ezpad`/root 密码为 `ezpad`、
  `ezpad` 加入 sudo/video/render/input/audio/plugdev/netdev 等组、`sudoers.d/ezpad` 免密；
  主机名 `ezpad-m10`；启用 lightdm 自动登录（`/etc/lightdm/lightdm.conf.d/12-ezpad-autologin.conf`）、
  `display-manager.service`→lightdm、`default.target`→graphical.target；删除
  `/root/.not_logged_in_yet`；禁用 `armbian-firstrun.service`、`armbian-firstrun-gui.service`、
  `armbian-resize-filesystem.service`；放入本内核模块（`/usr/lib/modules/7.1.0-rc1-sprd-ums512+`）、
  depmod 索引和 4 个固件；ext4 扩到 8 GiB 并 e2fsck。
- **残留（未清）**：`/boot/vmlinuz-6.18.64-current-rockchip64`、`uInitrd-*`、`boot.scr`、
  `armbianEnv.txt`、`/usr/lib/modules/6.18.64-current-rockchip64`（RK3566 内核模块）、
  `/etc/armbian-release`（BOARD=eltay-rm66, BOARDFAMILY=rk35xx, BOOT_SOC=rk3566）、
  `/etc/armbian/` 脚本、`/usr/lib/armbian/armbian-firstlogin` 等。它们不被 extlinux 使用，
  但 `armbian-*` 包/脚本仍可能在首次启动时访问不存在的 rockchip 设备/文件。
  **这是一个临时可用的用户态基础，不是干净的 Debian 移植**。建议后续二选一：
  (a) 换 Debian 官方 `debian-13-generic-arm64.tar.xz` 最小根文件系统，再离线装入桌面包；
  (b) 继续清理此 rootfs：删 rockchip 内核/模块/armbian-release/armbian 服务脚本。

## 5. 改 U-Boot 启动链的风险（两条路线均未在真机成功进入 Android/Linux）

- 原厂 SPL 会 RSA-2048 PSS 校验 `uboot_a/uboot_b`，校验用的 `rsa2048_1` 私钥已公开，因此可以
  保持原厂 SPL 不动，把自编译 U-Boot 按原厂 SIMGHDR 签名后写入 `uboot_a`（见 §12 与
  `uboot-signed-stock-spl.md`）。但三轮实测中，自编译 U-Boot 能加载原厂 U-Boot 并走完
  AVB/面板初始化，之后 Android 黑屏、无 adb；已通过 BROM 全部写回原厂 `uboot_a`。
- 旧 open SPL（`spl_a_open.img`）写 boot0 后黑屏是**未签名镜像 + 插着旧 SD U-Boot** 的
  测试，变量不唯一；2026-12-20 复核见 [`openspl-route-research.md`](openspl-route-research.md)。
  已生成按原厂 `rsa2048_0` 格式签名的候选并实际写入 boot0 测试；不插 SD 卡冷启动仍黑屏，已
  自动恢复原厂并确认 Android 正常（见 §13）。
- **风险**：写 `boot0` 或 `uboot_a` 都属于改启动链；当前设备已全部写回原厂，boot0/boot1/
  uboot_a/b/misc 均保持原厂。
  `backup/uboot_a.img`、`backup/mmcblk0boot0.img`、`backup/mmcblk0boot1.img` 是原厂备份。
  真正恢复靠 BROM 下载模式 + FDL + `spd_dump_macos`（USB id `1782:4d00`；FDL 地址
  `0x5500` / `0x9EFFFE00`），已实测能写回 boot0，针对 `uboot_a` 的脚本也已备好
  （`brom-restore-uboot-a.sh`）。

## 6. 构建与部署步骤（当前）

1. 写 SD 卡：`sudo dd if=sd-card/ezpad-m10-debian13-sd.img of=/dev/rdiskN bs=8m conv=fsync`
   （确认目标卡，不是系统盘）。
2. （待 BROM 恢复路径确认后）写 open SPL 到 boot0：`sd-card/flash-spl-open.sh --write artifacts/spl_a_open.img`。
3. 完全关机，插卡，开机。要恢复 Android：拔卡或写回 boot0 备份。
4. 登录：`ezpad`/`ezpad`（自动登录 XFCE），`root`/`ezpad`（串口/终端）；串口 `ttyS1 115200`。

## 7. 本轮对 DTS 的修改（都在 `kernel-patches/board/0001-...patch` 内）

- 设备名：`Jumper EZpad M10`，compatible `jumper,ezpad-m10` + `sprd,ums512-1h10`。
- memory 修正为 `<0x0 0x80000000 0x1 0x0>`（4 GiB；此前写法被 DTC 截断为 0，是严重 bug）。
- reserved-memory：完全替换为 stock 主 DTB + dtbo_01 的 17 个区域
  （ddrbist/rebootescrow/audio/sipc/sensorhub/audiodsp/cp/iq/sml/tos/logobuffer/
  framebuffer_region(+tail)/faceid/vdsp/framebuffer/writeback/ramoops/debug）+ CMA 128 MiB。
- 面板：`hs_rate=1105000000`（由 phy-bit-clock 0x10dc68×1000）、size 136×217、4 lane RGB888、
  `clock=153600`、`horizontal=1200,80,10,40`、`vertical=1920,20,4,17`、DCS `78=11`、`14=29`；
  复位 GPIO50 ACTIVE_LOW、enable GPIO51、vdd GPIO28、iovcc GPIO87。
- 触摸：i2c3@0x38 `edt,edt-ft5506`，中断 `<&ap_gpio 144 IRQ_TYPE_EDGE_FALLING>`，reset GPIO145，
  touch_vdd 为 always-on fixed regulator；删除 RG Rotate 的 goodix@0x14。
- 充电：i2c4@0x6b `ti,bq25601`（stock 为 `ti,bq2560x_chg`），带 monitored-battery 和
  `usb_otg_vbus` 子节点（sc2730.dtsi 需要该 label）。
- 电池：simple-battery 参数与 OCV/温度表替换为 stock 值。
- 按键：`gpio-keys`，音量- GPIO124、音量+ GPIO125、电源 GPIO1，均 ACTIVE_LOW；删除 RG Rotate 的
  gamepad/hall 节点。
- 背光：`max-brightness=1023`、`default-brightness-level=512`。
- 音频：`sprd-audio-card,routing` 换成 stock 的 7 路映射，`sprd,spk-ext-pa-gpio=<&ap_gpio 29 0>`；
  删除 i2c2 的 RG Rotate 功放节点 `aw87391`/`rgds-amp`。
- 内核配置变更：`TOUCHSCREEN_EDT_FT5X06=y`、`CHARGER_BQ256XX=y`（其余沿用 ums512_defconfig）。

## 8. 待办（按优先级）

1. 新方案真机验证（待用户确认）：BROM 只读预检 → 写签名后的 `uboot_a` → 插卡不按键进
   Debian / 按键或拔卡经原厂 `uboot_b` 回 Android；失败用 `brom-restore-uboot-a.sh` 写回
   原厂 `uboot_a`。详见 `uboot-signed-stock-spl.md` 与 §12。
2. 逐项 bring-up 并记录 dmesg：显示 → 触摸（FocalTech，再 Silead）→ 按键 → 背光 →
   充电/电量 → 音频 → Wi-Fi/BT → GPU/panfrost → USB/type-c → 传感器。
3. 清理 rootfs 的 RK3566/Armbian 残留（或换纯 Debian 13 + 桌面重打）。
4. 未适配硬件逆向：Silead 触摸协议、霍尔/USB 键盘 dock（elink,intdev）、CP2155 手电筒、
   AFS121 指纹、摄像头（sprd camera）、VL53L0 ToF、modem。
5. U-Boot 独立板级 DTS（当前仍用 RG Rotate 的 defconfig/DTS），让 U-Boot 阶段显示/按键/充电
   都匹配 EZpad。
6. （可选）把 rootfs 换成纯 Debian 官方 rootfs，或做好清理脚本。


## 9. 零写入安全启动路线：stock U-Boot 的 `fastboot boot`

> **已作废（2026-12-19 晚）**：原厂 fastboot 命令表里没有 `boot` 命令，`Booting OKAY` 只是误报，
> 镜像从未被执行。详见 §11 与 [`stock-uboot-boot.md`](stock-uboot-boot.md)。以下保留为历史记录。

如果不想动 eMMC（不写 boot0、不写任何分区），可以用原厂 U-Boot 的 `fastboot boot` 从 RAM
临时启动 Linux。**已做的探测（非破坏性）**：

- `adb reboot bootloader` → 原厂 U-Boot fastboot（USB `18d1:4ee0`）；
- `fastboot boot /tmp/dummy.img`：原厂 fastboot **接受并执行了 boot 命令**（输出 Booting OKAY），
  随后设备自动回到 Android；
- 结论：fastboot boot 可用；没有写闪存，不会变砖。
- 另：Android 内核 `CONFIG_KEXEC is not set`，kexec 路线不可用。

已构建好可发送的启动镜像 `artifacts/fastbootboot/boot-avb.img`（64MB）：

- AOSP mkbootimg.py，v2 boot header，字段与原厂 boot_a 一致：pagesize 2048、
  kernel_addr 0x8000、ramdisk_addr 0x5400000、tags 0x100、dtb_addr 0x1f00000、
  os_version 11.0.0/2021-08；
- kernel = `artifacts/boot/Image`（主线 7.1.0-rc1-sprd-ums512+），
  ramdisk = `initrd-fw.cpio.gz`，dtb = `ums512-ezpad-m10.dtb`；
- cmdline：`console=ttyS1,115200n8 console=tty0 root=PARTUUID=6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a rootwait rw`；
- 用原项目 `avbtool` + `rsa4096_boot.pem` 签名（同 salt `6e7a76be...`、rollback 0、
  fingerprint/os_version props），`avbtool info_image` 校验通过。

用法（**前提：microSD 卡已写入 `ezpad-m10-debian13-sd.img` 并插在平板上**）：

```sh
./sd-card/safe-fastboot-boot.sh
# 或手动：adb reboot bootloader; fastboot boot artifacts/fastbootboot/boot-avb.img
```

- **不写任何闪存**：不改 boot0/SPL、不改 boot_a/b、不改 vbmeta，也不改 Android 数据。
- 启动失败/没插卡：等几秒或长按电源 10 秒强制重启，会回到原厂 Android。
- 限制：每次启动都要先进入 fastboot 发送一次镜像（不是永久 SD 卡自启动）；
  想要「插卡即开机进 Linux」的永久方案仍需要写 boot0 SPL（有风险，见 §5）或改 boot_b 槽。
- 安全验证顺序建议：先按 §9 用 fastboot boot 在 RAM 里把 Debian 跑通（屏幕/触摸/音频/WiFi
  逐项验证）→ 确认稳定后再考虑是否写 SPL 做永久启动；写 SPL 前先在另一台能跑 BROM 的机器
  上验证 spd_dump 能识别/读取设备作为救砖保险。


## 10. 实测结论更新：fastboot boot 零写入路线不可用（2026-12-19 晚）

> 本节“金丝雀/ramoops”推断证据不充分（Android 新启动会覆盖 ramoops；写 `/dev/kmsg` 在
> devtmpfs 未挂载时也会失败）。`fastboot boot` 不可用的确切证据是原厂 U-Boot 二进制命令表里
> 没有 `boot` 命令，完整分析、正确镜像格式与 B 槽方案见 §11 和
> [`stock-uboot-boot.md`](stock-uboot-boot.md)。

- `fastboot boot boot-avb.img`（36MB/64MB，已用 Unisoc key 正确签名）发送成功、显示 Booting OKAY，
  但设备 ~18s 后回到 Android，内核没有真正运行：
  - 给主线内核开了 `CONFIG_PSTORE_RAM/CONSOLE`，并用「/init 静态金丝雀（写 /dev/kmsg 后重启）」
    做启动镜像，重启回 Android 后 pstore 里没有 `EZPAD_MAINLINE_CANARY_OK`，`console-ramoops-0`
    仍是 Android 旧日志；
  - 用改过 cmdline 标记的原厂 boot_a 做金丝雀，`/proc/cmdline` 无标记；并且正常 Android 的
    `/proc/cmdline` 里也没有 boot 头里的 `buildvariant=user`，说明原厂 U-Boot 本来就忽略
    boot 镜像头 cmdline、使用自己的 bootargs。
- 结论：这条 Unisoc U-Boot 的 `fastboot boot` 只是接受命令后走普通重启，不执行 RAM 内镜像；
  零写入 fastboot boot 路线放弃。
- 剩余可选路线（均需写少量 eMMC，或先具备 BROM 恢复能力）：
  1. 只写 **boot_b（未使用的 B 槽）+ 改 misc 的 A/B 元数据**切到 B 槽启动；boot0/SPL/U-Boot 与
     boot_a 完全不动，失败可回 A 槽；内核需用 `CONFIG_CMDLINE_FORCE=y` 把 `root=PARTUUID=...`
     等 cmdline 编进内核（因为原厂 U-Boot 不传 boot 头 cmdline）。需要先验证 A/B 元数据格式与
     U-Boot 的 `ab_select_slot` 行为。
  2. 走 **BROM + spd_dump** 验证能回读/写回 boot0（恢复保险）后再写 open SPL 做永久 SD 启动。
     这是完整目标方案，但前提是先在 macOS（编 libusb+spd_dump）或 Windows 上验证 BROM 可读。
  3. Android 内核 `CONFIG_KEXEC` 关闭，kexec 路线不可用。
- 文档与镜像：主线内核现启用了 PSTORE（取证用），`artifacts/fastbootboot/` 内含
  `boot-avb.img`、`boot-canary.img` 及 `mkbootimg.py`，仅作记录（fastboot boot 不可用）。


## 11. 原厂 U-Boot 行为查清与当前启动方案（2026-12-19 晚，实现中）

完整源码/二进制分析见 [`stock-uboot-boot.md`](stock-uboot-boot.md)，这里记结论与产物。

- **`fastboot boot` 确定不可用**：`backup/uboot_a.img` 内 fastboot 命令表只有 `getvar:`、
  `download:`、`flash:`、`erase:`、`powerdown`、`continue`、`reboot-bootloader`、
  `reboot-fastboot`、`reboot-recovery` 等，没有 `boot` 命令（也无 `fb_cmd_boot`）。
  `fastboot boot` 显示的 `Booting OKAY` 是假的，镜像没有执行。之前金丝雀用 pstore 取证不成立
  （Android 启动会覆盖 ramoops），真正依据是命令表。
- **原厂 cboot 加载行为**（`build/u-boot-ums512` 源码）：
  - `ab_select_slot()` 读 `misc+0x800` 的 32 字节 `bootloader_control`（magic `BCAB`、CRC32
    前 28 字节）。当前 stock：A priority 15/tries 7/success 1；B priority 15/tries 0/success 0。
    **危险点**：若某槽 tries 为 0 或“未成功且 tries==1”且 priority 比选中槽高，会走
    `ab_slot_rollback_spl()` 写 `splloader`（boot0）。新 misc 必须让 A/B 都 `successful_boot=1`
    且不出现 tries==0/1，才能绕过该分支。
  - `vlx_nand_boot()` 按 `slot` 环境变量读 `boot_a`/`boot_b`；内核固定加载到 `0x80080000`，
    ramdisk 到 `0xa0000000`，FDT 到 `0x9df00000`。
  - **boot header v2 的坑**：v2 走新式 Unisoc DT table（magic `0xd7b7ab1e`），会调用
    `merge_dtbo()`（按 U-Boot 自己的 `ums512 1h10 1000` 选 `dtbo_*` 并 overlay 到内核 DTB；
    stock dtbo 的 phandle 针对原厂 DTB，不能用于主线 DTB）和 `merge_bootargs()`；且 cboot
    不把 boot 头 cmdline 传给内核（Android `/proc/cmdline` 里没有 boot 头的 `buildvariant=user`）。
  - **boot header v0 的路径**：`boot_img_offset_v01` 不调用 `check_img_os_version`，
    `load_fixup_dt_img()` 读旧式 `SPRD` dt_table（12 字节头 + 20 字节 entry；本板常量
    `platform_id=512, variant_id=1, soc_rev=0x20000`），且 `merge_dtbo`/`merge_bootargs`
    的 `#ifdef` 块没有 v0 分支——DTB 原样加载、不叠加 stock dtbo。stock U-Boot 二进制里
    保留了旧式 DT table 的报错字符串，确认路径被编入。
  - 内核必须 `CONFIG_CMDLINE_FORCE=y` 内置 cmdline：
    `console=tty0 console=ttyS1,115200n8 loglevel=7 root=PARTUUID=6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a rootwait rw`
    （rootfs = SD 卡 p3）。当前 `<kernel-out>/.config` 已改为该配置并重编 Image。
  - AVB 密钥确认：`rsa4096_boot.pem` 公钥 SHA-1 `ea410c1b46cdb2e40e526880ff383f083bd615d5`，
    与 `vbmeta_a/b.img` 中 `boot` 链分区公钥一致；stock boot_a 的属性名是
    `com.android.build.boot.fingerprint` / `com.android.build.boot.os_version`，salt
    `6e7a76be...`，rollback index/location 0。新镜像按此签 64MiB footer。
- **当前落盘的构建脚本/产物**：
  - `sd-card/make-stock-uboot-bootimg.py`：v0 boot header + 旧式 `SPRD` dt_table（包裹
    `ums512-ezpad-m10.dtb`）+ `avbtool add_hash_footer`（64MiB、stock 密钥/salt/props），
    输出 `artifacts/stockuboot/boot-v0-avb.img`。
  - `sd-card/make-misc-select-b.py`：基于 `backup/misc.img` 生成
    `artifacts/stockuboot/misc-select-b.img`：suffix `_b`，A priority 14/tries 7/succ 1，
    B priority 15/tries 7/succ 1，重算 CRC；选 B 且不递减 tries、不触发 rollback_spl。
  - 计划写入顺序：先 `fastboot flash boot_b .../boot-v0-avb.img` 并重启回 Android 验证读回；
    再 `fastboot flash misc .../misc-select-b.img` 并重启进 Linux。boot_a、boot0/1、U-Boot、
    dtbo、vbmeta 全都不动；回 Android 只需 `fastboot flash misc backup/misc.img`。
    硬件按键进 fastboot 依据源码是音量下（或 hw v1.0 音量上），实机尚未验证，需分别试音量下、音量上
    （同时按会固定上报音量下，不能覆盖两种 sw_key）。
  - **以上写入尚未执行**，执行与真机结果记到 [`stock-uboot-boot.md`](stock-uboot-boot.md) §6 与此处。
- 待办更新：写 boot_b 验证 → 切 B 槽启动主线内核、看屏幕/pstore 日志 → 验证 SD 卡 rootfs 挂载
  （MMC 驱动）→ 逐项驱动真机验证；B 槽成功后清理 rootfs 的 Armbian/RK3566 残留，再考虑永久
  open SPL 方案与 modem/4G 逆向。


## 12. boot0 尝试失败、回退与改用原厂 SPL + 签名 U-Boot（2026-12-19 深夜）

### 已发生的事

- 经用户明确确认后，曾把 `artifacts/spl_a_open.img`（open SPL，SHA-256
  `0d80391f2acf9761e579473804c3c29c87f79915a927ec862bc50fa9c1e29a48`）写入
  `/dev/block/mmcblk0boot0`；读回校验一致，但插 SD 卡冷启动后**黑屏无响应、长按电源无效**。
- 用户断开电池彻底断电后从 BROM 进入下载模式，使用 `spd_dump_macos` +
  `artifacts/dual-boot-prep/brom-restore-boot0.sh` 成功写回原厂 boot0，读回校验输出
  `BOOT0 RESTORED: MATCHES STOCK BACKUP`，设备恢复 Android。
- 另做过两次 BROM 向 SRAM 0x5500 注入 `spl_open_ram.img` 的测试，均无 FDL1 握手，
  且读回 `uboot_log` 只有 2021 年原厂旧日志，不能判定 U-Boot 运行。
- 当前（2026-12-19 深夜，adb 只读核对）设备 Android 在线，`ro.boot.slot_suffix=_a`；
  eMMC 哈希均匹配原厂备份：
  - `mmcblk0boot0` / `mmcblk0boot1`：`a92a5c3d078c390eb721d8e538cf9e59ca6189cc5afb70e21a601db8c8443bad`
  - `uboot_a` / `uboot_b`：`8cb9ae490c90d7b3057a6090fea4851ab80066c6d8e68389e841947fc6ddf8f1`
  - `misc`：`53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477`

### 新路线：不写 boot0，只写签名的 `uboot_a`

- 通过 `TheGammaSqueeze/UnisocBypass` 的 `keys/rsa2048_{0,1}.pem` 与
  `beebono/ums512_spl` 的 `tools/sign-config/` 核对：
  - 原厂 SPL（boot0）证书用 `rsa2048_0`；其 `hash_key` 固定 `rsa2048_1` 公钥结构哈希
    `d3d6c6fea9467bee66a8cb3f9eb095ff5c8f197dfd895290f8aef097e24d681c`。
  - 原厂 `uboot_a/b` 用 `rsa2048_1` 签名（私钥公开，三处副本 SHA-256 一致
    `bb5aa8de...`），证书 `hash_key = 7728e30f...`（`rsa4096_vbmeta_pub.bin` 哈希）。
  - `backup/uboot_a.img` 与 `backup/mmcblk0boot0.img` 的 RSA-2048 PSS(salt=32) 已用
    PyCryptodome 离线验签通过；源码见 `chipram/secure/sprd/sprd_verify.c`。
- 因此可以保持 boot0/boot1 原厂不动，把自编译 U-Boot 按 SIMGHDR 重新签名写入 `uboot_a`，
  由原厂 SPL 校验后加载；U-Boot 再按按键/无卡/无 extlinux 从 `uboot_b` 链式加载原厂 U-Boot 回
  Android。
- 已完成离线准备：
  - `extlinux_diag.c` 的 `STOCK_UBOOT_PARTITION` 从 `uboot_a` 改为 `uboot_b` 并重编 U-Boot；
    未签名 DHTB `artifacts/uboot_dhtb_ezpad.img` SHA-256
    `8ee4a188beb6baa0b4972284ced761d951e8a9fa0865941e6629a956d7b43524`。
  - 签名镜像 `artifacts/dual-boot-prep/uboot_a_signed_ezpad.img`（1 MiB）SHA-256
    `64756703dfd813141eb23e7fc079eb1ef400b2f6a282818d8c9f055e9a6dda7f`，
    已通过 `artifacts/dual-boot-prep/sign-dhtb.py verify`。
  - BROM 脚本：`brom-preflight-read.sh`（只读核对 splloader/uboot_a/uboot_b/misc）、
    `brom-flash-uboot-a-signed.sh`（写 `uboot_a` + 读回；需
    `CONFIRM_WRITE_UBOOT_A=YES`）、`brom-restore-uboot-a.sh`（写回原厂 `uboot_a`）、
    `brom-read-uboot-a.sh`。
- 详细签名格式、产物与测试顺序见 [`uboot-signed-stock-spl.md`](uboot-signed-stock-spl.md)。

### 下一步（写入前需用户再次明确确认）

1. 用户配合让设备进入 BROM，先跑只读 `brom-preflight-read.sh` 确认四个分区匹配备份。
2. 明确确认后，再执行 `CONFIRM_WRITE_UBOOT_A=YES ./brom-flash-uboot-a-signed.sh` 写
   `uboot_a`（唯一 eMMC 写入），并按 `uboot-signed-stock-spl.md` 测试 SD 启动 / 回 Android。
3. 失败则由 BROM 执行 `brom-restore-uboot-a.sh` 写回原厂 `uboot_a`；`boot0` 全程不动。

## 13. 2026-12-20 最新状态：签名 uboot_a 三轮黑屏、全部恢复；open SPL 复核

- 签名 `uboot_a` 路线后续实测：
  - 轮次 1：首版签名 U-Boot 在 `cleanup_before_linux()` 崩溃，根因是 macOS clang 对
    `dcache_disable()` 的 shrink-wrapping 导致清缓存后栈帧脏 cache line 覆盖返回地址；
    已改为先 flush 再清 SCTLR.M/C，并确认反汇编。
  - 轮次 2：缓存修复版 SHA-256 `0ff42df3...` 写入 `uboot_a`，原厂 U-Boot 被成功链式加载，
    `sprd_get_vboot_key`/AVB/`set_root_of_trust`/EZpad 面板初始化/`enter mode normal` 全部
    与正常启动一致，但之后 Android 黑屏、无 adb；BROM 写回原厂恢复。
  - 轮次 3：换用从原厂 `uboot_a` 提取的 EZpad 原厂 U-Boot DTB 重新编译签名
    （SHA-256 `2ff01bf9...`），仍然同样黑屏；2026-12-20 08:12 通过 BROM 写回原厂 `uboot_a`，
    读回 `UBOOT_A RESTORED: MATCHES STOCK BACKUP`，设备已关机（恢复后尚未上电确认 Android）。
  - 轮次 2 的链式启动日志 `artifacts/dual-boot-prep/uboot_log_run2_chainfix.bin` 已保存；
    详细分析见 [`uboot-chainload-black-screen-analysis.md`](uboot-chainload-black-screen-analysis.md)。
- open SPL 路线复核：
  - 发现 2026-12-19 写入 boot0 的 `artifacts/spl_a_open.img` 只有 DHTB 头，没有安全头/RSA
    证书（未签名）；原厂 EZpad boot0 实际是完整的 `rsa2048_0` PSS 签名镜像（证书已用
    `artifacts/dual-boot-prep/sign-spl.py verify` 验签通过，payload 61232 字节）。
  - 已用 Armbian `open` payload（58420 字节，`CONFIG_SECBOOT` + `CONFIG_SPL_SKIP_IMG_VERIFY`
    + SD 卡 GPT 启动；本地 23 个修改仅为 clang/macOS 构建兼容）按原厂 EZpad 证书布局重签，
    生成候选 `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img`
    （SHA-256 `e93e33e01cbc848cb7adc898e549a084dba850bc3e943ba45ed144b773528269`），
    随后在 2026-12-20 写入 boot0 进行不插卡冷启动测试仍黑屏，已自动回滚（见本节下文）。
  - 离线核对 misc：BCB 槽位解析选 `_a`，与 Android 一致；SD GPT p1 名 `uboot` 匹配源码
    查找路径，但现有 SD 镜像/物理卡 p1 仍是旧版 RG 风格 U-Boot，插卡测试前需更新。
  - 若以后验证，先只测“不插 SD 卡冷启动回原厂 Android”，失败即用
    `brom-restore-boot0.sh` 写回原厂 boot0 并校验；操作前提与步骤见
    [`openspl-route-research.md`](openspl-route-research.md) §7，仍须用户明确确认后才写。

### open SPL 签名候选实测（2026-12-20，已回滚）

- 用户确认后写入 `spl_a_open_signed_rsa2048_0.img`（SHA-256 `e93e33e0...`）到
  `/dev/block/mmcblk0boot0`，设备内读回一致；`boot1`、`uboot_a`、`uboot_b`、`misc`
  保持原厂哈希。
- **不插 SD 卡冷启动仍黑屏无反应、adb 未上线**，未保存到本次 `uboot_log`，因此仍不能
  区分 BootROM 拒绝和源码 SPL 在 EZpad 的 DDR/PMIC/secure-world 初始化失败。
- 已通过 BROM 运行 `brom-restore-boot0.sh`，读回输出
  `BOOT0 RESTORED: MATCHES STOCK BACKUP`，设备自动断电；重新上电后原厂 Android 正常启动
  （`sys.boot_completed=1`、`slot=_a`），当前 `boot0/boot1` = `a92a5c3d...`，
  `uboot_a/uboot_b` = `8cb9ae49...`，`misc` = `53921b77...`，全部为原厂状态。
- 该路线目前停止继续盲试；完整离线分析和本次结果见
  [`openspl-route-research.md`](openspl-route-research.md)。

### 2026-12-20 补充：原厂启动机制静态核对与 B 槽方案就绪度

- 原厂启动主干已逐段对上：BootROM 用 `rsa2048_0` 验 SPL；SPL 的证书固定
  `rsa2048_1` 哈希并加载/校验 `trustos`/`teecfg`/`sml`/`uboot_<slot>`；原厂 U-Boot
  再按 `misc+0x800` 的 BCB 选槽、用 `rsa4096_boot` 链验 `vbmeta`/`boot`/`dtbo`
  等并启动内核（v2 会叠 dtbo/合并 bootargs，v0 走旧式 SPRD dt_table 且不叠 dtbo，
  cboot 不使用 boot 头 cmdline）。
- 新增源码级卡点：`build/u-boot-ums512` 的 `board_init()` 会执行 `misc_init()`→
  `pmic_misc_init()`，读取并清除 `ANA_REG_GLB_POR_SRC_FLAG` 的 7s 复位标志和
  `ANA_REG_GLB_POR_OFF_FLAG`。因此链式加载原厂 U-Boot 前这些硬件标志已被我们的
  U-Boot 消耗，原厂 U-Boot 从正常的 `is_7s_reset=0x1000 → reset_mode normal →
  boot_reason 7s reset` 变成链式日志中的 `reset_mode 0 → USB 校准 15s 超时 →
  Pbint triggered`。这解释了链式路径与正常启动的一个确定差异；是否同时导致内核/
  显示/USB 不工作仍需 UART 日志确认。详见
  [`uboot-chainload-black-screen-analysis.md`](uboot-chainload-black-screen-analysis.md)。
- 已重新静态验证 B 槽路线：`vbmeta_a/b` 的 boot 链公钥 SHA-1
  `ea410c1b...` 与公开 `rsa4096_boot.pem` 一致；`make-stock-uboot-bootimg.py`
  用现有 Image 试跑生成的 v0+legacy SPRD dt_table 镜像通过 `avbtool info_image`
  （公钥、salt、props、hash 描述符正确），`misc-select-b.img` 已离线生成并校验
  仅改 0x801–0x81f、CRC `0xf06d5163`、不会触发 `rollback_spl`。
- 2026-12-20 14:41 已把 `<workspace>/cs.dmg` 挂到 `<case-sensitive-volume>`，重编
  `artifacts/boot/Image`（SHA-256 `da4f1b3f...`，已带强制 cmdline）并生成/验签
  `artifacts/stockuboot/boot-v0-avb.img`（SHA-256 `3d62602b...`）：`avbtool verify_image`
  验证 footer/vbmeta 与 boot hash 通过，header v0 + legacy SPRD dt_table 与输入镜像
  逐字节匹配。`misc-select-b.img` 为 `cad477bf...`。
- 2026-12-20 阶段 1 已执行：`slot-b-write-boot-b.sh` 写入未激活 `boot_b` 并读回
  SHA-256 `3d62602b...` 匹配；`misc` 仍原厂 `53921b77...`，`boot0/1`、`uboot_a/b`、
  `boot_a` 均原厂；Android A 槽重启正常（`sys.boot_completed=1`）。
- 2026-12-20 用户插入 SD 卡并确认后，阶段 2 已执行：`slot-b-switch-misc.sh` 写入
  `misc-select-b.img`，读回 `misc`=`cad477bf...`；`boot_b`=`3d62602b...`、
  `boot0/1`/`uboot_a/b`/`boot_a` 仍原厂。已 `sync; reboot -p` 完全关机，等待冷启动测试；
  尚未得到 B 槽启动结果。
- 回退脚本已备好：`brom-restore-slot-b-stock.sh`（单次 BROM 会话保存 uboot_log +
  写回原厂 misc/boot_b + 读回校验）。详见
  [`slot-b-plan-and-rollback.md`](slot-b-plan-and-rollback.md)。
- 完整逐段证据（含 BootROM/SPL/SML-TrustOS/U-Boot/AVB/证书链/已证实与推断边界）汇总在
  [`stock-boot-chain-static-analysis.md`](stock-boot-chain-static-analysis.md)。

## 14. 2026-12-20 晚：B 槽实机运行后的修复与新镜像（待验证）

已实机确认（此前串口日志）：B 槽启动主线内核进入 Debian 桌面，ttyGS0 USB 串口自动登录
root，SD 卡 `mmc0` 启动、Xorg/Panfrost 加载；Linux 内经 `/dev/mmcblk3p3` 写回原厂 misc
并重启成功回到 Android。仍**未在新镜像上验证**的修改：

- D-PHY 驱动强度：`megacores_pll.c` 在 `dphy_pll_config()` 写 D-PHY `0x25` 低 3 位，
  DSI probe 读 DT `sprd,mipi-drive-capability = <7>`，用于修灰阶黑线闪烁。
- BQ25601 充电：DTS 电池属性改为主线名；驱动 `bq256xx_hw_init()` 优先采用 battery-info
  的充电电压/电流/预充/截止电流。需上机看 `BAT_FAULT`/`Over voltage` 是否消失。
- 触摸：DTS 改 Silead GSL3616（i2c3 0x40，`silead,gsl1680`，IRQ 144，reset 145 低有效，
  pinctrl EXTINT0/1 func4，vddio/avdd 接 always-on `touch_vdd`）。驱动增加 reset-gpios
  脉冲。固件从原厂 4.14 内核 `fw_X107_*` 数组提取（`artifacts/firmware/silead/`）：
  `X107_CJHY_GG_10` / `X107_DFL_GG_10` / `X107_DFL_E48_GG_10` / `X107_DFL_GFF_10` /
  `X107_CJ_GG_10`，rootfs `/lib/firmware/silead/X107_10.fw` 默认装第一个（原厂无匹配时的
  回退项）；rootfs 提供 `ezpad-silead-fw` 切换。驱动 probe 时会在 dmesg 打印
  `Silead chip ID: 0x...`；若不对再按需换变体或调整寄存器读取。
- 霍尔：`gpio-keys/hall-switch`（`pmic_eic` gpio5 低有效，`EV_SW`/`SW_LID`，64ms 消抖）。
- Wi-Fi/蓝牙：本版本 DT 仍禁用 `&sdio1`/`sprd_marlin3`；rootfs 已补原厂
  `/usr/lib/firmware/sprd/{wifi_board_config.ini,bt_configure_pskey.ini,bt_configure_rf.ini}`。
  `/lib/firmware/wcnmodem.bin` 指向 Armbian 自带 `uwe5622/wcnmodem.bin`。启用前需确认
  `sprd_wcn`/`unisoc` 驱动与固件匹配，避免再次 mmc1 卡死。
- FGU 电量计：尚未改代码；上次 Linux 报 91%/4.218V 与实际低电量不符，怀疑带 USB 充电
  启动时 POCV 被抬高，待新镜像插/拔 USB 分别观察 `sc27xx-fg` 的 `voltage_now`、
  `capacity` 与 `health` 后再决定是否修驱动/策略。
- rootfs 新增切换工具：`/usr/local/sbin/ezpad-switch-android`（校验原厂 misc 后
  `dd` 到 `mmcblk3p3` 并重启），配套 `misc-stock.img`/`misc-select-b.img` 放在
  `/usr/share/ezpad-m10/`。
- 新产物：`artifacts/boot/Image` `adfa4c0e...`、DTB `01654f8d...`、
  `boot-v0-avb.img` `b5bc57f6...`（AVB 验签通过，64MiB）、`sdp3-live3.img`
  `e4ff744d...`（8GiB，e2fsck 干净）。旧版 `boot-v0-avb.img` 已存档在
  `artifacts/stockuboot/archive/`。
- 内核补丁栈更新为 `kernel-patches/board/0001..0005-*.patch`（DTS+dtb Makefile、
  D-PHY、BQ256xx、Silead reset GPIO、sprdwcn O= include 修复）。
- 未改变：`boot_a`、`boot0/1`、`uboot_a/b`、`vbmeta*` 均未动；`misc` 原厂
  `53921b77...`；当前设备上 `boot_b` 仍是旧版 `22d96e91...`，新 `boot_b` 尚未写入。

## 15. 2026-12-20 深夜：显示错位 / 闪烁 / 触控量程根因已定位并在线验证

详细过程、寄存器数值和调试脚本见
[`display-touch-flicker-fixes-2026-12-20.md`](display-touch-flicker-fixes-2026-12-20.md)，
取证与参考源码持久化在 `research/2026-12-20-display-touch/`。

- **画面右移 600 px 环绕**：根因是 DSI `VIDEO_SIG_DELAY_CONFIG (0xD0)` 自动值
  `0x46f` 相位不对；手动模式（bit24=1）写 `0x2ad`（685 byte clocks）后画面完全
  正常。DTS 已加 `&dsi { sprd,video-sig-delay-manual = <685>; }`，驱动按属性写
  `VIDEO_SIG_DELAY_CONFIG`。`/dev/fb0`、Xorg 截图、DPU 图层参数、DPI/DSI timing
  均已排除；与触控无关。
- **屏幕闪烁**：`sprd_dpu.c` probe 硬编码 DPI 时钟 38.4 MHz（rg-rotate 720×720
  面板遗留），本机需 153.6 MHz；在线把 AP_CLK `0xa0` 从 `0x302`(÷4) 改为 `0x2`(÷1)
  后闪烁消失。驱动改为在 `sprd_crtc_mode_set_nofb()` 里按
  `vm.pixelclock` 设置 `dpi_clk`，删除 38.4 MHz 硬编码。
- **触控四边点不到**：芯片原始量程实测为长轴 0..1728、短轴 0..1152，而 DTS 按
  1200×1920 写成 1920×1200，导致上方约 200 px、左右各几十 px 够不到。DTS 已改为
  `touchscreen-size-x = <1728>; touchscreen-size-y = <1152>;`（保持 swapped-x-y、
  inverted-x）。设备上临时加了 `/etc/udev/rules.d/99-silead-cal.rules` 做拉伸验证，
  新内核写入 `boot_b` 并重启前需要删除该规则。
- **触控固件更正**：`X107_CJHY_GG_10.fw`/`X107_DFL_GG_10.fw`/`X107_DFL_E48_GG_10.fw`
  固件配置是 800×1280；`X107_CJ_GG_10.fw`/`X107_DFL_GFF_10.fw` 才是 1200×1920。
  设备 `/lib/firmware/silead/X107_10.fw` 已切换为 `X107_CJ_GG_10.fw` 并实时重绑定
  验证成功；主机 `artifacts/boot/initrd-fw.cpio.gz` 已更新为加入
  `lib/firmware/silead/X107_10.fw`（= `X107_CJ_GG_10.fw`，新 SHA-256
  `3d138474...`，旧版存档 `archive/initrd-fw-97611984.cpio.gz`）。
- **临时踩坑提醒**：不要在线用 `/dev/mem` 改 DPU `LAY_BASE/LAY_SIZE/CFG2` 或
  `DSI_MODE_CFG`（会黑屏且需要重启 lightdm/整机才恢复）；排查时先
  `xset s off -dpms` 防 DPMS 熄灭；不要把 XFCE 缩放设成 125%（会改变 Xorg 逻辑
  分辨率到 768×1229 并触发 modeset 重置 DSI 延迟，恢复命令见详细文档）。
- **新镜像已构建（2026-12-21 00:11，尚未写入 `boot_b`，设备已由用户关机）**：
  `artifacts/boot/Image` = `0d25e60cf4ff7ee42ea5f2418147140c4586862c7399534120426bdfcacf8261`
  （30771712 B）、`artifacts/boot/ums512-ezpad-m10.dtb` =
  `043e1e60471a33f571d9852de8efe53dcf098033071dc9df42095d35a11a2bdd`
  （74066 B，已反编译确认含 `sprd,video-sig-delay-manual = <685>` 与
  `touchscreen-size-x=<1728>/y=<1152>`）、`artifacts/boot/initrd-fw.cpio.gz` =
  `3d1384742bb4adc801eabc6ac36fc85e94fc19d656f60e1076c9bad5b6af7a19`；
  `artifacts/stockuboot/boot-v0-avb.img` =
  `2aeb98c35c56eececcf97d7b7978dff57cd71edc4a073ec2a81ab16092f7ed38`
  （64 MiB，AVB 验签通过、kernel/ramdisk/dtb 逐字节匹配；旧镜像 `56f81d35...`
  已归档为 `archive/boot-v0-avb-56f81d35.img`）。
- **待完成**：等用户确认后再写 `boot_b`；写入前/首次用新内核启动前需在设备上删除
  临时 udev 校准规则 `/etc/udev/rules.d/99-silead-cal.rules`（新 DTB 量程已改对，
  保留会二次拉伸），且新内核默认恢复竖屏（横屏需要量的矩阵另存于
  `research/2026-12-20-display-touch/landscape-touch-udev-rule.txt`）。host rootfs
  镜像 `sdp3-live3.img` 需要同步触控固件与 systemd/udev 状态；Wi-Fi/蓝牙、霍尔、
  切换工具和文档哈希随后更新。

## 16. 2026-12-21：Wi-Fi/蓝牙启用、免 BROM 更新 boot_b、启动耗时与输入修正

详文见 [`wcn-bt-boot-and-linux-flash-2026-12-21.md`](wcn-bt-boot-and-linux-flash-2026-12-21.md)。

- **Wi-Fi/蓝牙已启用并可用**：`&sdio1`、`sprd_marlin3` 改 okay，按原厂 dtbo 修
  `m2-wakeup-ap-gpios=GPIO32` 并补 `coexist=GPIO119`、`permit-ap-send=GPIO121`；
  initrd 加入原厂 `wcnmodem.bin`（`e0cef3ad...`）及 `sprd/{wifi_board_config,
  bt_configure_pskey,bt_configure_rf}.ini`；rootfs `/lib/firmware/wcnmodem.bin`
  符号链接已替换为原厂固件。实测 `wlan0`（MAC `<wlan0-mac>`）可扫描到周边
  SSID，`hci0`（BD `<hci0-bdaddr>`）`UP RUNNING`、`bluetoothctl Powered yes`；
  用户确认 Wi-Fi/蓝牙可用。WCN 驱动仍有大量控制台调试日志待降噪。
- **免 BROM 更新 boot_b**：运行中的 Linux 可直接见
  `/dev/disk/by-partlabel/boot_b -> mmcblk3p43`。新增 `tools/ezpad_push.py`
  （gzip+1MiB 分块 base64+每块 sha256 校验重试，约 75–85 KB/s）和
  `tools/ezpad-flash-bootb.sh`（先备份当前 boot_b 到 `/root/boot_b-backup-<sha>.img`，
  再 dd+sync+读回 sha256 校验）。本日已实测把 `boot_b` 从 `56f81d35...` 更新为
  `54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13` 并校验通过，
  未写 misc/boot_a/boot0/uboot/vbmeta，未进下载模式。
- **新镜像（2026-12-21 12:31）**：`Image` `93b0b5d7...`、DTB `9d74cde3...`、
  initrd `f16bafed...`（含 Silead CJ_GG 固件 + WCN 固件/ini）、
  `boot-v0-avb.img` `54dfea47...`；cmdline 加 `log_buf_len=8M`。
- **启动耗时**：旧内核冷/慢启动 `systemd-analyze` 为 kernel 2m8.9s + userspace 8.3s
  （旧日志显示 mmc0 SD 卡识别拖到 131.2s，期间反复 SDHCI stale IRQ 重试，不是用户态
  服务堵塞）；新内核本次（`systemctl reboot` 热启动）为 kernel 6.664s + userspace
  10.414s = **17.079s**，mmc0 在 2.2s 识别、rootfs 6.5s 挂载、mmc1/WCN 7.1s 枚举；
  用户反馈开机很快、串口跑码不再错乱。彻底冷启动复测待用户晚间进行；若复现，
  8M dmesg 缓冲可保留完整早期日志定位 SDHCI 重试根因。
- **输入/传感器修正**：`key-power` 改为 `&pmic_eic 1`（原 ap_gpio1 错误）；
  `hall-switch` 改为 `&eic_debounce 5` + `hall_pin_func/misc`（原 pmic_eic5 错误），
  霍尔尚未用磁铁 evtest 验证；`sc27xx:vibrator` 已注册 event0；原厂 DTBO 没有
  加速度计/陀螺仪/磁力计/光感/距离传感器，摄像头无主线驱动，GNSS 主线裁剪未启用。
- **补丁与产物**：`kernel-patches/board/0001` 已更新为含上述 DTS 的最终版本；
  旧镜像 `56f81d35...`、`2aeb98c3...` 与旧 initrd `3d138474...` 已归档；
  新启动 dmesg（4892 行）和状态摘要保存于
  `research/2026-12-21-wcn-boot/{logs,scripts}/`。
- **仍待办**：冷启动耗时复测；触控新量程（竖屏 1728×1152，无 udev 校准规则）与
  霍尔实测确认；WCN 日志降噪；rootfs 主机镜像 `sdp3-live3.img` 同步；双击/长按
  右键等触摸手势守护进程；cp2155 闪光灯等。

## 17. 2026-12-21 晚：Wi‑Fi 连接复位、蓝牙/关机修复、假电池去除

详文见 [`wcn-bt-shutdown-battery-fixes-2026-12-21.md`](wcn-bt-shutdown-battery-fixes-2026-12-21.md)。

- **Wi‑Fi 连接失败后堵死**：UWE5622 固件在连接被拒绝后持续返回 status 16，直到
  接口 close/open；移植 `1410b6de93`（固件拒绝连接时自动 `dev_close`/`dev_open`），
  并补充扫描命令 5 GHz 计数（`2e67b3254c`）、接口 down 结束扫描（`67de9831b8`）、
  空闲时关闭 Wi‑Fi 侧供电（`4cc45f9f23`），新补丁编号 `0007`–`0010`。
- **蓝牙搜不到/不可见**：设备 `hci0` 处于 rfkill 软阻塞，且 bluetoothd 未自动上电。
  已解除软阻塞并实测 `hci0 UP RUNNING PSCAN ISCAN`、能扫描到周边设备；设备端
  新增 `/usr/local/sbin/ezpad-bt-ready` + `ezpad-bt-ready.service`（开机 unblock、
  power on、pairable、discoverable），`/etc/bluetooth/main.conf` 设
  `AutoEnable=true`。内核移植蓝牙关机修复 `e718956edd`（`0011`）。
- **关机慢/日志刷屏**：屏蔽 rootfs 中的 `/etc/systemd/system/plymouth-poweroff.service`
  （之前约 90 s 超时）；移植 WCN 日志降噪 `0b78b6c41a`（`0012`）和 SDHCI 迟到
  中断静默 `02989600f5`（`0013`）。
- **假电池（0%）**：根因是 `bq256xx_charger.c` 默认额外注册只含限流/限压项的
  `bq256xx-battery`（类型 BATTERY），没有容量/状态；DTS 加 `ti,no-battery-psy`，
  驱动见到该属性跳过注册。真实电量仍是 `sc27xx-fgu`。`0001`/`0003` 已更新。
- **新镜像（2026-12-21 晚）**：`Image` `e90122f3...`、DTB `caae3137...`、initrd
  `f16bafed...`，`boot-v0-avb.img` SHA-256
  `56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7`，AVB 校验通过；
  旧镜像 `54dfea47...` 归档到 `artifacts/stockuboot/archive/`。
- **串口推送**：`tools/ezpad_push.py` 增加 raw 模式握手、`min 0 time 10` 读超时
  防重试错位、`--resume` 跳过已校验分块、降低发送速率。
- **待验证**：新镜像已传到设备 `/root/boot-v0-avb-fix.img` 并校验（SHA-256
  `56bec781...`）；等待用户确认后写入 `boot_b` 重启；Wi‑Fi 实际连接及失败后自动恢复；蓝牙
  开机自动上电/可发现/配对；关机不再长时间卡住且能彻底断电；UPower 只剩一块
  真实电池；WCN 控制台降噪后的 dmesg。

## 18. 2026-12-21 深夜：镜像 56bec781 实测、Wi‑Fi 固件 assert 定位与 0014/0015

- 已确认写入并重启 `boot_b` = `56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7`
  （旧 `54dfea47...` 自动备份在设备 `/root/boot_b-backup-54dfea47...img`，并归档
  `artifacts/stockuboot/archive/boot-v0-avb-54dfea47.img`）。
- 实测结果：`systemd-analyze` 约 15–17 s；UPower 只剩 `sc27xx-fgu` 一块真实电池
  （93%，假 `bq256xx-battery` 消失）；`hci0` 开机自动 `UP RUNNING PSCAN ISCAN`，
  Class `0x000c0000`、`Powered/Discoverable/Pairable: yes`，扫描发现 `midea`、
  `Mijia Scale S400` 等；`mdbg_ring_write`/`mdbg_tx_cb`/`loopcheck_ack` dmesg
  计数为 0，串口不再被 WCN 调试日志刷屏。
- **Wi‑Fi 连不上的真正根因**：用 `nmcli connect` / `wpa_cli scan` 复现到固件
  `MARLIN3_20A_W21.15.3` 在 `cmd_tx.c:3803` assert。逐项对照发现 `iw scan`、
  `iw scan ssid`、`iw scan freq`、`iw scan ies`（6 字节）都不触发，而 wpa_supplicant
  扫描携带 24 字节 extra IEs（`7f 0b 00 00 0a 02 00 40 40 00 00 01 20 72 00
  dd 07 50 6f 9a 16 03 01 03`），用 `iw scan ies` 原样带这 24 字节也同现 assert。
  即 `sc23xx_cmd_set_probe_req_ie()` 的 `CMD_SET_IE(PROBE_REQ)` 触发固件缺陷；
  默认 `reset_dump=dump` 只 dump 不恢复，Wi‑Fi 直到重启都不可用。证据在
  `research/2026-12-21-wcn-debug/logs/`（`findings.md`、`wpa-extra-ies.txt` 等）。
- **修复**：`0014` `sc23xx_cmd_set_probe_req_ie()` 忽略 extra IEs（保留固件默认
  probe request 模板）；`0015` `sprdwcn/Makefile` 加 `ccflags-y += -DFLAG_WCN_USER`
  （原厂 user 版语义，assert 时不走 dump；实测 `platform/.sysfs.o.cmd` 含该宏）。
- 另加 `0016`（见第 19 节）隐藏假充电器。最终新镜像（内核 `#15`，2026-12-21
  22:17）：`Image` SHA-256
  `0d0ce6dd7657b3c279755f216905aed89698788b8bfcea8bf64907057196be5d`，DTB
  `caae3137...`、initrd `f16bafed...` 未变，`boot-v0-avb.img` SHA-256
  `ed21022f580155889b5c3fa1a5e0946261c2e6c3f0547facfef265b627896c93`（AVB 校验通过）。
  只含 0014/0015 的中间镜像 `f31189e6...` 未刷入，归档在
  `artifacts/stockuboot/archive/boot-v0-avb-f31189e6.img`；实际刷入过的
  `56bec781...` 归档在 `archive/boot-v0-avb-56bec781.img`。最终镜像正在串口推送
  `/root/boot-v0-avb-fix3.img`，等待用户确认刷入；下一步验证 Wi‑Fi 真实连接/
  失败恢复、蓝牙配对与可见性、关机速度及彻底断电。

## 19. 假充电器（重复 Line power，补丁 0016）

- 现象：假电池去掉后，`upower -d` 仍有两条 `line-power`：
  `bq256xx-charger` 与 `tcpm-source-psy-sc2730-pd.6.auto`，xfce4-power-manager
  显示两个 AC adapter。
- 根因：`bq256xx-charger` 是充电限值控制接口，却声明 `type=USB` 且暴露
  `ONLINE` + `USB_TYPE`；UPower 1.90.9 把 `USB` 且有 `usb_type`/`online` 的
  power_supply 识别为第二块 line power；它的 online 状态也不可靠。真实输入检测
  来自 SC2730 TCPM 的 `tcpm-source-psy`。
- 修复 `0016`：`bq256xx_power_supply_props[]` 移除 `POWER_SUPPLY_PROP_ONLINE`，
  `bq256xx_power_supply_desc.type` 改为 `POWER_SUPPLY_TYPE_UNKNOWN`。UPower 对
  type 未知且无 online 的 power_supply 直接忽略；`bq256xx-charger` 仍保留限流/
  限压/状态接口，`power_supply_get_battery_info()` 不受影响。
- 新镜像（含 0014–0016）构建及刷入后验证待补充；刷入前仍需用户确认。

## 20. 假充电器验证与第二处 Wi‑Fi 固件 assert（补丁 0017）

- 已获用户确认把 `ed21022f...`（#15，含 0014–0016）写入 `boot_b` 并校验；旧
  `56bec781...` 自动备份为设备 `/root/boot_b-backup-56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7.img`。
  重启启动 16.8s。
- 实测 `0016` 生效：UPower 只剩 `sc27xx-fgu` 电池与 `tcpm-source-psy` line power；
  `bq256xx-charger` 仍在 sysfs（`type=Unknown`、无 `online`），`input_current_limit`、
  `constant_charge_current/voltage`、`status` 正常可读。
- 实测 `0014` 生效：`wpa_cli -i wlan0 scan` 返回 OK 并有结果，dmesg
  `fw assert|wcn_assert_interface` 计数 0（此前该命令必 assert）。
- 但 `nmcli device wifi connect <ssid> password ...` 在
  `wpa_supplicant: Trying to associate with SSID '<ssid>'` 时再次触发固件
  `WCN Assert in cmd_tx.c line 3803`：这次是 `sc23xx_cmd_connect()` 发送
  `CMD_SET_IE(SC23XX_IE_ASSOC_REQ, sme->ie, sme->ie_len)`。对照
  `iw dev wlan0 connect <ssid> 2412 <ap-bssid-24g>`（无 assoc IEs）不 assert，
  并触发 `connect rejected by firmware, reopening` 后重新下载固件，`assert_count=0`
  （`0009` 复位路径生效）。证据：
  `research/2026-12-21-wcn-debug/logs/{connect-assert-after-probe-fix-journal,iw-connect-without-ie}.txt`。
- 修复 `0017`：连接时不再发送 assoc request IEs（`CMD_CONNECT` 已携带 WPA 版本、
  cipher、AKM、SSID、BSSID，由固件自建 assoc 模板）；`sc23xx_cmd_set_ie` 标记
  `__maybe_unused`。干净基线顺序应用 0001–0017 验证通过；正在编译新镜像，随后
  推送并请求用户确认写入 `boot_b`，再验证错误密码/正确密码连接（需用户提供热点密码）。

## 21. 0017 新镜像（内核 #16）

- `Image` SHA-256 `46f6eb694c91781e841ff78d2ba52bbeb0afc5c69eb8416a8de50543a980226c`
  （`#16 SMP PREEMPT Mon Dec 21 22:49:20 CST 2026`），DTB `caae3137...`、initrd
  `f16bafed...` 未变，`boot-v0-avb.img` SHA-256
  `5a927ea35b3b44d596e9e90ad531f6117c994748006b175f322b02006c4f5f8d`，AVB 校验通过。
- 已刷入的 `ed21022f...`（#15）及只含 0014/0015 的 `f31189e6...` 都已归档到
  `artifacts/stockuboot/archive/`；0017 镜像正在串口推送 `/root/boot-v0-avb-fix4.img`，
  待用户确认后写入 `boot_b` 并测试 Wi‑Fi 真实连接（用户已提供热点密码，不落盘）。

## 22. 0017 实测（AP 拒绝关联）与 0018（过滤 IE 只发 RSN）

- 已获确认刷入 `5a927ea3...`（#16，含 0017）并重启。错误密码连接不再触发固件
  assert（`fw assert|wcn_assert_interface` 计数 0），但 wpa_supplicant 报
  `CTRL-EVENT-ASSOC-REJECT status_code=1` / `45`，反复
  `connect rejected by firmware, reopening`，AP 拒绝关联（完全没发 assoc IEs，
  缺 RSN 等）。证据：`research/2026-12-21-wcn-debug/logs/wrongpw-after-0017.txt`。
- MSGDUMP 抓到 assoc IEs 共 58 字节（`logs/assoc-ies-hexdump.txt`）：RSN IE
  `30 14 ... 80 00`(22B) + Extended Capabilities `7f 0b 00 00 0a 02 00 40 40 00 00 01 20`(13B，
  与 probe req extra IEs 里导致 assert 的字节完全相同) + Supported Operating
  Classes `3b 15 ...`(23B)。触发 assert 的是 `0x7f` 扩展能力 IE（`3b` 也未知）。
- 补丁 `0018`：`sc23xx_filter_assoc_ies()` 只保留 RSN IE（0x30）与 WPA vendor IE
  （`dd ... 00:50:f2 01`），过滤其余（0x7f/0x3b 等），过滤后仍经
  `CMD_SET_IE(SC23XX_IE_ASSOC_REQ)` 发送；`0001`–`0018` 顺序应用验证通过，
  正在编译新镜像，待串口推送/用户确认刷入，再用错误密码与用户提供的正确密码测试
  （密码不落盘）。

## 23. 0018 镜像（#17）与增量编译修复

- 补丁 `0018`：连接时只透传 RSN IE（0x30）与 WPA vendor IE（00:50:f2 type 1），
  过滤 `0x7f` 扩展能力与 `0x3b` 等 IE；`0001`–`0018` 干净基线顺序应用通过。
- 增量编译修复：全量重编源于 `apply-host-compat.sh` 每次改写
  `arch/arm64/tools/gen-kernel-hwcaps.sh` → 生成 `kernel-hwcap.h`（3572/3923
  对象依赖）。脚本已改为 apply 后把 4 个宿主兼容文件 mtime 设为 2025-01-01，
  并把既有生成头 mtime 归到 2026-12-21 12:00；0018 构建实测 10 个 CC + 链接，
  `1:17.86`（之前 3160 个对象/约 13 分钟）。记录在 `docs/macos-host-build/README.md`。
- 0018 新镜像（内核 `#17`，2026-12-21 23:20）：`Image`
  `13b1984f4dc29396a6aa48a035ddf5f2772c006a9c50df3274337efb4d4c6351`，DTB
  `caae3137...`、initrd `f16bafed...` 未变，`boot-v0-avb.img`
  `234e2b816f87555bbdde042bc9efe3b3fb715c62315f912858238f5b50c658b5`（AVB 通过）。
  `5a927ea3...`（#16）已归档 `archive/boot-v0-avb-5a927ea3.img`。正在推送
  `/root/boot-v0-avb-fix5.img`，待确认写入 `boot_b` 后验证真实连接（用户密码不落盘）。

## 24. 0018 实测：Wi‑Fi 真实连接成功、断线重连、关机 4.1 秒

- 已获确认刷入 `234e2b81...`（#17，含 0018），旧 `5a927ea3...` 备份为设备
  `/root/boot_b-backup-5a927ea35b3b44d596e9e90ad531f6117c994748006b175f322b02006c4f5f8d.img`。
- 错误密码连接：关联成功 → 4-way handshake 失败（`WRONG_KEY`）；`fw assert|wcn_assert`
  与 `reopening` 计数均为 0。
- 正确密码（用户提供，不落盘）：`<ssid>` 激活成功，DHCP `<device-ip>/24`、网关
  `<gateway>`，`ping 223.5.5.5` 2/2、0% loss；断开再 `nmcli device connect wlan0`
  重连成功并再次 ping 通。证据：
  `research/2026-12-21-wcn-debug/logs/{wrongpw-after-0018,connect-real-0018,reconnect-after-0018}.txt`。
- 轻微未清告警（不影响上网）：连接时一次 `ieee80211 phy0: command 11 status: ARG_ERROR`
  （CMD_SCAN）和每次连接两条 `ieee80211 phy0: timeout, some RX frames lost`。
- 关机：`sync; systemctl poweroff` 后约 4.1 s 串口断开，日志
  `systemd-shutdown` → `Powering off.` → `WCN marlin_shutdown start/end` →
  `reboot: Power down`，无 90 s Plymouth 等待或 WCN dump/蓝牙超时；证据
  `logs/poweroff-0018.txt`。设备当前已关机，待按电源键冷启动复测开机耗时与
  NetworkManager 自动重连。
- 构建加速：`docs/macos-host-build/apply-host-compat.sh` 已内置时间戳归旧；一轮只改
  `cmd.c` 的构建为 10 个 CC + 链接 1 分 18 秒（详见第 23 节与
  `docs/macos-host-build/README.md`）。

## 25. 2026-12-22：5 GHz + SSH 快速信道、电池 93% Full、触控双击

- **快速通道**：已把平板 Wi‑Fi 切到 `<5g-ssid>`（5240 MHz，IP 仍 `<device-ip>`），
  并在 `~/.ssh/id_ed25519.pub` 写入设备 `/root/.ssh/authorized_keys`，SSH 免密可用；
  Mac 上加了 `~/.ssh/config` 别名 `ezpad-m10` 和 `tools/ezpad-ssh.sh`。实测
  5 GHz 上传 32 MiB 约 9.5 s（3.4 MB/s）、下载约 7.4 s（4.3 MB/s），比串口快
  40–50 倍；以后更新 `boot_b` 可用 `scp` 上传 + SSH 执行 `ezpad-flash-bootb`
  （仍需用户明确确认才写 eMMC），详见 `docs/network-access-2026-12-21.md`。
  NetworkManager 已设 `<5g-ssid>` priority 10、`<ssid>`（2.4G）priority 0 作备用。
- **电池 93% + Full**：`sc27xx-fgu` 当前 `status=Full`、`capacity=93`、
  `charge_now=4.692 Ah`、`charge_full_design=5.022 Ah`（93.4%）、静置
  `voltage_ocv=4.300 V`；BQ25601 `constant_charge_voltage=4.336 V`、
  `charge_term_current=240 mA`。充电器已满足终止条件（Full），但 FGU 电量百分比
  是按库仑计相对设计容量估算，且 240 mA 的终止电流（原厂参数）与 100% OCV 表项
  4.317 V 略有偏差，充满静置后 OCV 4.30 V 低于该表项，因此在充电/满电状态只显示
  93%。属于“未做满电校准”的表现，不影响充电安全；可后续做 FGU 满充满放校准、
  移植 `trust the boot OCV over a stale saved capacity` 或微调终止电流/OCV 表。
- **触控双击**：不是 `silead` 驱动问题。Xorg 日志显示 `silead_ts` 由 udev 标记为
  `Touchscreen`，由 `libinput` 驱动作为 `TOUCHSCREEN` 设备处理；内核只上报多点
  触控坐标/按键。双击、长按右键、双指手势属于用户态（libinput 配置/Xfce/手势
  守护进程），设备目前未装 `touchegg`/`libinput-gestures`/`xdotool`。如需特定手势，
  下一步在用户态加手势守护进程或按期望行为配置；若只是双击桌面图标，则应先实测
  Xfce/xfdesktop 的点击事件。

## 26. 2026-12-22：离线充电模式（charger bootargs → charger.target）

详见 [`charger-mode-2026-12-22.md`](charger-mode-2026-12-22.md)。

- 关机自动开机根因：原厂 U-Boot 在 USB/充电触发启动时于设备树
  `chosen/bootargs` 写入 `androidboot.mode=charger`、`bootcause="Charger connected"`；
  主线 cmdline 不解析它。纯电池关机不会自动开机；插 USB 或带着充电线关机会由
  PMIC 自动上电。
- 临时实现（rootfs systemd）：`/etc/systemd/system-generators/ezpad-charger-mode`
  检测 bootargs 后把 `default.target` 指向 `charger.target`；
  `ezpad-charger-ui.service` 运行 `/usr/local/sbin/ezpad-charger-ui`（Python）在
  `/dev/fb0` 画电池图标与百分比，不启动 lightdm/Xorg/NetworkManager；15 秒超时
  熄屏，熄屏后短按电源亮屏、亮屏短按熄屏、长按电源 ≥2 秒退出充电模式进入桌面
  （`EVIOCGRAB` 独占 event2 避免 systemd-logind 抢先 poweroff），拔线 3 秒后关机。
- 已实测：带线关机 → 6.7~6.9 秒断电 → 约 29 秒后充电启动，systemd 日志
  `default target charger.target`，UI 启动并显示 94%；用户确认画面；短按曾因
  logind 触发 poweroff 回充电界面，加入 EVIOCGRAB 后修复；15 秒超时熄屏实测
  （`screen off (timeout)`, backlight=0）。
- 待办（下次）：将充电模式下沉到 initrd 的静态 C `/init`，不挂载 Debian、不启动
  systemd/Python；正常启动 switch_root 到 SD rootfs。当前 Python/systemd 版文件在
  `tools/charger-mode/`，待 C 版验证后移除 rootfs 版。
- 其他本轮状态：Wi‑Fi 已切 5 GHz `<5g-ssid>` 并建立 SSH 免密（`ssh ezpad-m10`），
  上传/下载 3.4/4.3 MB/s；扬声器路由修复并出声；音量键快捷键修复并实测；
  UPower 假电池/假充电器去除；待后续：initrd C 充电模式、sensorhub/自动旋转、
  摄像头/基带/FM 无主线驱动、触控手势（xfdesktop 可改 single-click）。

## 27. 2026-12-22 晚：蓝牙遥控器、亮度、Trusty 驱动与 4G modem 启动

- **蓝牙遥控器**：`Télécommande`（BLE HID，电量约 46%）已配对/信任；内核 `#25` 起
  `CONFIG_UHID=y` 编入内核，不再依赖外置 `uhid.ko`，开机自动出现 Keyboard/Mouse 输入设备。
- **背光**：亮度调到 1800/2499 并由 systemd-backlight 持久化到
  `/var/lib/systemd/backlight/platform-backlight:backlight:backlight`，重启自动恢复。
- **4G modem / Trusty**：
  - `drivers/trusty/`、`include/linux/trusty/` 已适配 Linux 7.1；`#25` 上
    `/dev/trusty-ipc-dev0` 正常（Trusty `sharkl5pro, Built: Nov 4 2020`，API v2），
    `kernelbootcp` TA 可连接。
  - 反汇编 `modem_control`/TA 得到 0x240 表格式（5×0x70 条目 + 尾部 flags/is_packed）；
    TrustOS 校验 l_modem 会从 `0x8b000000 + 0x1740000 = 0x8c740000` 读 vbmeta。
  - 测试模块 `kbcvb.ko` 写入 vbmeta；运行时禁用 `cpuidle/state1` 后
    `verify(flags=3)` 返回 `01 00 00 00`，TrustOS 释放 pmsys 复位，日志出现
    `remoteproc1:sipc: dfs channel 22: remote opened`。
  - **未打通**：modem 核没有发出 SIPC OPEN，`/dev/wwan*`、`/dev/stty*` 不出现；
    AT/SIM/数据/VoLTE 仍未适配。下一步对照主线与 vendor mailbox/SIPC 与共享内存
    映射方式；详见 [`trusty-modem-2026-12-22.md`](trusty-modem-2026-12-22.md) 与
    `research/2026-12-22-modem-report/`。
  - 注意：每次重启后 `cpuidle state1` 禁用和 `kbcvb.ko` 加载尚未持久化；不要在 CP
    已启动后再调一次 `verify`，否则 TrustOS 校验失败会冻结整机。

## 28. 2026-12-23：扬声器修复验证、modem 诊断与项目暂时封存

- **音频**：补丁 0022（DMA 步长恢复 + 强制 interleaved）在 #27 实机验证，扬声器
  “嘟嘟嘟/破音”消失；耳机手动关闭 Speaker/Speaker1、打开 HeadPhone 可出声，自动
  插拔检测尚未移植。详见 [`audio-dma-fix-2026-12-23.md`](audio-dma-fix-2026-12-23.md)。
- **modem 诊断**（#30）：`flags=2` 单变量实验确认 CP 会改写 runnv、向 pmsys 发
  `OPEN22`；pmsys 已回包但 CP 不取；AP 注入 `OPEN22` 后 CP 也不出队；60 秒内存哈希
  不变、PMU/AON 睡眠计数不动，说明 CP 停在异常中而非睡眠。
- **崩溃原因修正**：`0x8b421eca` 的数据中止是断言处理函数 `0x8b8fdaec` 打印断言时的
  二次崩溃（`[0x8d188168]==0`，共享内存指针未初始化）；真正根因是更早的一条断言，
  发生在共享内存初始化 `0x8b0da78e` 之前。cpcmdline 与 Android E0 金标准逐字一致，
  按代码应走模式 0 的 `0x8b00e7b6` → `0x8b009110` → `0x8b0d4fa8` → `0x8b0da78e` 路径。
- **未完成**：已准备通过 CP 内存补丁把断言文本写到 AP 可读页，但测试发现
  `mfw.ko` 的 `MEMREMAP_WC` 写入未落盘，捕获实验尚未执行；旧 runnv 替换实验也可能
  因此无效，恢复调试后需重做。
- **封存**：modem 仍在 CP 早期初始化阶段，数据/SMS/AT/VoLTE 均未打通；项目暂时
  封存，已写回 stock misc 并重启回 Android A 槽。完整记录见
  [`modem-status-2026-12-23.md`](modem-status-2026-12-23.md)。
