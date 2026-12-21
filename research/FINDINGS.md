# EZpad M10 SD 卡启动路线：本地逆向发现

状态：仅研究与镜像逆向，未对平板刷写任何内容。

## 1. 设备与启动链

- 平板：Jumper EZpad M10，Unisoc T618 / UMS512，板型 `ums512_1h10`，Android 11 build 29540，4 GB RAM，128 GB eMMC，microSD（TF）卡槽。
- U-Boot：`U-Boot 2015.07-02450-gb7ed178a47-dirty (Jul 23 2021) SHARKL5PRO`，来自 `SPRD_11.0_U106_20210508` BSP。有 fastboot、AVB、A/B 槽位、FDT；**没有 `bootefi` / `extlinux` / `sysboot`**，不能直接跑 OpenCore。
- 启动链（参考同板型 UMS512 项目）：BootROM → SPL → ATF BL31 + TrustOS → U-Boot → Android bootimg。
- 本机分区：`sml_a/b` 是 BL31（`NOTICE: BL31`、`trusty` 字符串），`trustos_a/b` 是 Trusty OS，`uboot_a/b` 是 U-Boot。
- Bootloader 已解锁（`verifiedbootstate=orange`，`flash.locked=0`），有完整备份（GPT、SML、TrustOS、U-Boot、super），BROM 可回写。

## 2. 设备树来源与内容

提取路径（都在 `research/`）：

| 文件 | 来源 | 说明 |
| --- | --- | --- |
| `boot_a/dtb_real.dtb` | `boot_a.img` 内 DTBO 表唯一条目 | 主 DTB，152876 字节 |
| `boot_a/kernel` | `boot_a.img` | 内核，Linux 4.14.193+，内建屏/触摸驱动 |
| `boot_a/ramdisk.cpio` | `boot_a.img` | 20 MB ramdisk |
| `dtbo/dtbo_00.dtb` | `dtbo_a.img` 条目 0 | `sprd,ums512-1h10-go`，另一板型 |
| `dtbo/dtbo_01.dtb` | `dtbo_a.img` 条目 1 | **`sprd,ums512-1h10`，就是这台平板**（cmdline `dtbo_idx=1`） |
| `dtbo/dtbo_02.dtb` | `dtbo_a.img` 条目 2 | `sprd,ums512-2h10`，另一板型 |
| `dts/*.dts` | pyfdt 反编译 | 可读的 DTS |

`vendor_boot_a.img` 整个 100 MB 分区全零，本机没用标准 vendor_boot。

### 2.1 主 DTB 的显示节点

```dts
dsi@20400000 {
    compatible = "sprd,dsi-host";
    sprd,ip = "sprd,dsi-ctrl", "r3p1";
    sprd,soc = "sharkl5Pro";
    status = "okay";
    panel {
        compatible = "sprd,generic-mipi-panel";   /* 展锐下游专用 */
        reg = <0>;
        port@1 { endpoint { remote-endpoint = <dphy>; }; };
    };
};
dphy {
    compatible = "sprd,dsi-phy";
    sprd,ip = "sprd,megacores-sharkl5";
    sprd,mipi-drive-capability = <7>;
};
```

主线 Linux 没有 `sprd,generic-mipi-panel` 这个绑定，这是点屏要迁移的核心。

### 2.2 `dtbo_01`（本机 overlay）的屏与触摸

```dts
elink_lcm {
    compatible = "elink,lcm";
    dvdd-gpios  = <... 0x57 0>;
    avdd-gpios  = <... 0x1c 0>;
    vghl-gpios  = <... 0x82 0>;
    rst-gpios   = <... 0x32 0>;
    stby-gpios  = <... 0x33 0>;
    ts_rst-gpios= <... 0x91 0>;
};
/* i2c-3 上四个触摸候选，共用 irq=0x90、rst=0x91 */
goodix_touch@5d   { compatible = "goodix,gt9xx";     reg = <0x5d>; };
focaltech_touch@38{ compatible = "elink,focaltech";  reg = <0x38>; };
silead_touch@40   { compatible = "elink,silead";     reg = <0x40>; };
himax_touch@48    { compatible = "elink,himax";      reg = <0x48>; };
```

## 3. 屏与触摸的实际驱动（内核逆向）

- 内核 `Linux version 4.14.193+`（clang 11.0.2，2021-07-23），屏和触摸驱动**内建**，不在模块里。
- 相关内核字符串：`sprd-mipi-panel-drv`、`sprd_panel_prepare`、`check_lcd_name`、`elink,lcm`、`elink,focaltech`、`lcm_init`、`sprd_panel_get_modes`。
- 内核配置 `/proc/config.gz`：`CONFIG_DRM=y`、`CONFIG_DRM_MIPI_DSI=y`；`CONFIG_TOUCHSCREEN_GOODIX` 等主线触摸驱动全部 `not set` —— 用的是展锐/elink 私有驱动。
- 内核里的面板名表只有 `tv101wum_ll2_wuxga`、`it6112_tv110xum_lbo_wqxga`；**没有** `ek79208_cv101wum_40wp_wuxga_boe101`。屏参数由 `check_lcd_name()` 依据 U-Boot 传来的 `lcd_name`/`lcd_id` 选择，初始化序列是二进制里的静态数组，需要进一步逆向。
- DRM sysfs：`/sys/class/drm/card0-DSI-1/modes` = `1200x1920`，`status=connected`，`enabled`；lcd pixel clock `153600000`（来自 cmdline），推测 60 Hz 刷新。
- 触摸固件：`/vendor/firmware/focaltech-FT5x46.bin`，51208 字节，SHA-256 `9dc3aaecf7072dc7dd3f6dd70a9893d3f4c20beea82950ea276867a1436b4985` —— 证实主触摸是 FocalTech FT5x46（I2C 0x38）。
- 运行中 I2C 设备：`3-0038/3-0040/3-0048/3-005d`；`3-0040` 绑定 `silead_touch` 驱动；input 设备有 `fts_ts`、`silead_touch`、`intdev`。加载模块含 `ssd20xx_ts`、`synaptics_dsx_td4310`。即这块平板有多颗触摸芯片（主触摸 + 可能的副触摸/笔），主线 bring-up 要先确认哪颗必须可用。

## 4. 结论与待办

已解决：找到与本机完全一致的设备树 overlay（`dtbo_01` / `ums512-1h10`），拿到屏供电/复位 GPIO 和触摸 I2C 地址与固件；确认屏是 1200x1920@60Hz、153.6 MHz MIPI-DSI。

仍需解决（真正的逆向与移植工作）：

1. **屏初始化序列**：从 4.14 下游内核二进制里逆向 `check_lcd_name()` 对应的 DSI DCS 初始化命令表（`ek79208_cv101wum_40wp_wuxga_boe101`），改写成主线 panel driver 的 init sequence。内核里暂时搜不到完整名字，可能按 `lcd_id=IDffff` 匹配，需要继续定位。
2. **主线 DRM/DSI 驱动**：确认主线 `sprd,dsi-host` / `sprd,dsi-phy` 绑定是否存在、需要哪些 Armbian `sprd-ums512` 补丁；把主 DTB 的 DSI/panel 节点改写成主线绑定。
3. **触摸驱动**：主线 `i2c-goodix`（gt9xx @0x5d）、`silead`（@0x40）、FT5x46 对应哪个主线驱动；`elink,focaltech` 是私有绑定，需要替换为通用驱动或新写；Silead 需要固件。
4. **电源/背光/时序**：`elink,lcm` 的 dvdd/avdd/vghl/rst/stby GPIO 需要映射到主线 regulator/consumer；`sprd,sharkl5pro-backlight` 需要主线 PWM backlight 绑定。
5. **启动链**：构建 open SPL + u-boot-ums512，放到 SD 卡；确认 EZpad M10 的 SPL 具体位置和替换风险（有 BROM 备份可回退）。

参考项目（网络调研另行整理）：`thwonp/base618`、`beebono/u-boot-ums512`、`crackerjacques` 的 Armbian `sprd-ums512` 分支、`TheGammaSqueeze/ums512_spl`、`torvalds/linux` 的 `arch/arm64/boot/dts/sprd/ums512.dtsi`。

## 5. 网络调研补充结论（两路）

### 5.1 SD 卡启动链（已在 RG Rotate 跑通）

链路：`BootROM → SPL(eMMC boot0，DHTB) → ATF/TrustOS(eMMC，stock 保留) → U-Boot(SD 卡，DHTB) → extlinux → Linux(SD 卡)`；拔卡时 SPL 回落 eMMC `uboot_a/b` → 原厂 Android。

- SPL：`crackerjacques/ums512_spl` 分支 `armbian`（commit `3c5f354`），`CONFIG_SPL_SKIP_IMG_VERIFY` 跳过四段 RSA 校验但保留 `CONFIG_SECBOOT` 安全世界；`CONFIG_SD_BOOT` 自己初始化 SDIO0（SC2730 LDO、时钟、pinmux、PHY delay）；hybrid 模式从 eMMC 读安全世界、从 SD 读 U-Boot。
- U-Boot：`thwonp/u-boot-ums512` 分支 `plorpos`，基于厂商 BSP（主线 U-Boot 没有 ums512 支持）。需要 `CONFIG_FS_FAT`、extlinux 扫描、`CONFIG_SYS_BOOTM_LEN=64<<20`、4-bit SD、开机按住音量上键可以 chainload 回 eMMC 的 stock U-Boot。
- DHTB 容器：`DHTB` magic + 版本 1 + 32 字节 SHA256 + mImgSize，payload 从 `0x200` 开始。本机 `mmcblk0boot0/boot1` 确认是 DHTB，payload 61232 字节，已解出到 `research/mmcblk0boot0_spl.bin`（注意头里的 SHA256 字段是零，可能是不校验变体）。
- eMMC boot0/boot1 两个槽都要先备份；只写 boot0、保留 boot1 原厂作为回退；必须**完全断电冷启动**验证。
- FDL1/FDL2：本机 root 流程用的 `0x5500` / `0x9EFFFE00` 已在本机验证可读写，可直接用；不要照抄 Tab A8 的地址。
- 风险：BootROM 是否校验 SPL 的 RSA 签名未知（RG Rotate 不校验）；安全世界内存防火墙交接（SEG_0/SEG_7）敏感；不要发 TrustOS SIPCALL；4 GB 内存的 reserved-memory 要逐条从 stock DTB 抄（漏 widevine/vdsp 会表现为内存损坏）。
- 回退：BROM 下载模式永远可用（掩膜 ROM 不可覆盖），把备份写回 `splloader`。

### 5.2 主线 DRM / 面板 / 触摸

- 主线 `drivers/gpu/drm/sprd/` 只认 `sprd,sharkl3-dpu` / `sprd,sharkl3-dsi-host`，`ums512.dtsi` 没有显示节点；UMS9230 的 15 个补丁（DSI bridge、DPU 版本泛化、IOMMU GEM）还没合并。可用两条路：
  - `beebono/linux-mainline-sprd` 的 `rg-rotate` 分支：冷启动原生点亮，用 `rocknix,generic-dsi` 面板 + `panel_description` 文本描述，把 DCS 命令写成 `I dcs=.. data=..` 行——**这条最适合我们**，无需写新 C 面板驱动。
  - `encipherdev/linux-7.1-ums512`（Tab A8，同为 1200x1920 T618）：`sprd,ums512-dpu-kms` 继承 bootloader 已初始化的 DSI，省事但依赖 LK。
- 关键驱动修复：`panel-generic-dsi.c` 的 `prepare_prev_first=true`；DSI `AUTO_CLKLANE_CTRL_EN` 提前置位；DPU 清 `BIT_DPU_DPI_HALT_EN` 且 DSI `DSI_MODE_CFG=0`；DPHY 模拟上电；关掉 `CONFIG_ARM_SPRD_TOP_DVFS` 避免显示 FIFO underflow。
- 面板节点 `ek79208_cv101wum_40wp_wuxga_boe101` 已从本机 dtbo 完整逆向（4 lane、rgb888、153.6 MHz、1200×1920、时序和 DCS 命令），可直接转成 `panel_description`。
- 触摸：主线 `goodix.c`（gt9xx）、`edt-ft5x06.c`（FocalTech）可用；NT36xxx SPI TDDI 主线不支持。本机 dtbo 有四个候选，实际加载 `silead_touch`、`fts_ts`、`ssd20xx_ts`、`synaptics_dsx_td4310`，并有 `focaltech-FT5x46.bin` 固件，需要先确认哪颗是主触摸。Goodix 的 GPIO 极性必须 `GPIO_ACTIVE_HIGH`。

## 6. 针对 EZpad M10 的最小实施顺序（尚未执行）

1. 从备份确认 SPL/DHTB、分区表、下载模式；保留双槽备份。
2. 以 `ums512_1h10` 为基础构建 open SPL（先只写 boot0），验证冷启动后 Android 仍正常。
3. 制作 SD 卡（p1 `uboot` 16 MiB DHTB、p2 FAT bootfs/extlinux、p3 ext4 rootfs），用 `thwonp/u-boot-ums512` 新建 `ums512_ezpad_m10_defconfig` 和板 DTS，屏幕用逆向出的 DCS 参数。
4. 主线内核用 `beebono/linux-mainline-sprd` 分支，新建 `ums512-ezpad-m10.dts`，挪用本机 dtbo 的屏/触摸节点、reserved-memory 和 Wi-Fi/BQ2560x 充电器节点。
5. 从本机 eMMC 提取 AGDSP / pm_sys / WCN modem 固件，做 firmware-only initrd（无 `/init`，用 `root=PARTUUID=`）。
6. 逐项 bring-up：显示 → 触摸 → Wi-Fi/蓝牙 → 音频 → 电源管理；每步保留回退镜像。

全部工作尚未刷机；所有原始材料在 `<workspace>/backup/` 和 `<workspace>/research/`。

## 7. 2026-12-20 晚：显示错位 / 闪烁 / 触控边缘的根因与修复

详见 `docs/display-touch-flicker-fixes-2026-12-20.md`，要点：

- 画面右移 600 px 环绕 = DSI `VIDEO_SIG_DELAY_CONFIG (0xD0)` 自动值 `0x46f` 相位错；
  手动模式 bit24=1 写 `0x2ad` (685) 后完全对齐。DTS 属性
  `sprd,video-sig-delay-manual = <685>`。
- 闪烁 = `sprd_dpu.c` probe 把 `dpi_clk` 硬编码 38.4 MHz（rg-rotate 720×720 遗留），
  本机需按 mode pixel clock 153.6 MHz 设置；改为 `sprd_crtc_mode_set_nofb()` 里
  `clk_set_rate(dpi_clk, vm.pixelclock)`。
- 触控四周点不到 = 芯片原始量程 1728×1152，而 DTS 写成 1920×1200；改为
  `touchscreen-size-x=<1728>; touchscreen-size-y=<1152>;`（保持 swapped-x-y +
  inverted-x）。固件应使用 1200×1920 配置的 `X107_CJ_GG_10.fw`（或
  `X107_DFL_GFF_10.fw`），不是 800×1280 配置的 `X107_CJHY_GG_10.fw`。
- 取证脚本、日志、参考源码已从 `/tmp` 持久化到 `research/2026-12-20-display-touch/`。

## 8. 2026-12-21 中午：Wi-Fi/蓝牙、免 BROM 刷 boot_b、启动耗时

详见 `docs/wcn-bt-boot-and-linux-flash-2026-12-21.md`：

- 启用 `&sdio1`/`sprd_marlin3`，修正 WCN GPIO（wakeup 32、coexist 119、permit 121），
  initrd/rootfs 放原厂 `wcnmodem.bin` 与 `sprd/*.ini`；实测 `wlan0` 可扫描、
  `hci0` UP RUNNING，用户确认 Wi-Fi/蓝牙可用。
- 免 BROM：`tools/ezpad_push.py`（分块校验串口推送）+ 设备端
  `/usr/local/sbin/ezpad-flash-bootb`（备份 + dd + 读回 sha256）；已把 boot_b 更新为
  `54dfea47...`。
- 启动耗时：旧内核 `systemd-analyze` kernel 2m9s（SDHCI/mcc0 重试，卡在 SD 根文件系统
  枚举）；新镜像（cmdline `log_buf_len=8M`）本次热启动 kernel 6.664s + userspace
  10.414s = 17.079s，需冷启动复测。
- 输入修正：`key-power` -> `pmic_eic 1`；`hall-switch` -> `eic_debounce 5` + pinctrl。

## 9. 2026-12-21 晚：Wi‑Fi 连接 wedge、蓝牙/关机、WCN 日志、假电池

详见 `docs/wcn-bt-shutdown-battery-fixes-2026-12-21.md`：

- **Wi‑Fi 连接失败后堵死**：UWE5622 固件在 connect 失败后持续返回 status 16，直到
  接口 close/open。移植 `thwonp/linux-mainline-sprd` `rotate-fixes` 补丁：
  `1410b6de93`（固件拒绝连接后自动 dev_close/dev_open）、`2e67b3254c`（扫描命令长度）、
  `67de9831b8`（接口 down 结束扫描）、`4cc45f9f23`（空闲关闭 Wi‑Fi 侧供电）。
- **蓝牙**：`hci0` 原先被 rfkill 软阻塞（bluetoothd 未自动上电），`rfkill unblock
  bluetooth` + `bluetoothctl power on` 后 `UP RUNNING PSCAN ISCAN`，能发现周边设备；
  已加 `ezpad-bt-ready.service` 开机自动 unblock/power/pairable/discoverable，
  `main.conf` AutoEnable=true。关机阻塞修复 `e718956edd`（发 0xfca1）。
- **关机慢**：rootfs 的 `plymouth-poweroff.service` 无 Plymouth 会等约 90 s 超时，
  已 mask；WCN 日志降噪 `0b78b6c41a`，SDHCI 迟到中断静默 `02989600f5`。
- **假电池**：`bq256xx_charger.c` 默认额外注册只有限流/限压属性的
  `bq256xx-battery`（type BATTERY），UPower 显示第二块 0% 电池；DTS 加
  `ti,no-battery-psy;` 让驱动跳过注册，真实电量来自 `sc27xx-fgu`。
- 新镜像 `boot-v0-avb.img` `56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7`
  （Image `e90122f3...`、DTB `caae3137...`、initrd `f16bafed...`），待确认后写入
  `boot_b` 并实测。
- 串口推送：1 MiB 块传输在第 13 块丢 381 字节后 `head -c` 永久阻塞、重试被吞；
  `ezpad_push.py` 加 raw 握手、`min 0 time 10`、`--resume`、0.007 s 延时。

## 10. 2026-12-21 深夜：Wi‑Fi 固件 probe request IE assert（连接失败的真正根因）

- 镜像 `56bec781...` 实测：假电池消失、蓝牙自动上电且可扫描/可发现、WCN 日志降噪、
  启动约 15–17 s。
- `nmcli connect` / `wpa_cli scan` 会把 WCN 固件 `MARLIN3_20A_W21.15.3` 打到
  `WCN Assert in cmd_tx.c line 3803`；gw 里 `reset_dump` 默认 `dump` 只转储不复位，
  Wi‑Fi 从此失效到重启。`iw scan`（含全信道、定向 `ssid`、`freq`、6 字节 `ies`）均正常。
- 对照得出触发点是 wpa_supplicant scan 的 24 字节 extra IEs
  (`7f:0b:00:00:0a:02:00:40:40:00:00:01:20:72:00:dd:07:50:6f:9a:16:03:01:03`)；
  用 `iw scan ies` 原样带同样 24 字节可稳定复现。驱动 `sc23xx_cmd_set_probe_req_ie()`
  的 `CMD_SET_IE(PROBE_REQ)` 是触发路径。
- 修复 `0014` 忽略 probe request extra IEs；`0015` 给 `sprdwcn` 加
  `-DFLAG_WCN_USER`（原厂 user 版默认 `WCN_ASSERT_ONLY_RESET`）。
  新镜像 `f31189e6...`（Image `19b92a47...`），待刷入验证。
- 证据与脚本：`research/2026-12-21-wcn-debug/logs/`、`docs/wcn-bt-shutdown-battery-fixes-2026-12-21.md`。

## 11. 2026-12-21 深夜：0018 验证 Wi‑Fi 真正连上、关机 4.1 s、增量构建

- 连接 assoc IEs 里的 0x7f Extended Capabilities（及 0x3b）会触发固件
  `cmd_tx.c:3803` assert；全量忽略 assoc IEs 会被 AP 以 status 1/45 拒绝关联。
  `0018` 只透传 RSN IE / WPA vendor IE 后：错误密码可关联到 4-way 失败
  （`WRONG_KEY`，无 assert），正确密码得到 IP `<device-ip>`、ping 223.5.5.5 通过，
  断开重连也通过。连接配置由 NetworkManager 保存（密码不在工作区文档/日志里）。
- 轻微残留告警：连接时 `ieee80211 phy0: command 11 status: ARG_ERROR`（CMD_SCAN）
  一次、`timeout, some RX frames lost` 每次两条，待后续清理。
- 关机：`systemctl poweroff` 约 4.1 s 串口断开，日志干净到 `reboot: Power down`。
- 主机增量构建：根因是 `apply-host-compat.sh` 每次重写
  `arch/arm64/tools/gen-kernel-hwcaps.sh` 导致 `kernel-hwcap.h` 重生成（3572/3923
  对象依赖），已让脚本把 4 个 host 文件 mtime 归旧并把既有生成头时间归到
  2026-12-21 12:00；一轮改动 10 个 CC + 链接 1 分 18 秒。
