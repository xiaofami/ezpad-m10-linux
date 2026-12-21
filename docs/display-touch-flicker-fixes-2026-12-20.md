# EZpad M10 显示错位 / 闪烁 / 触控边缘失效定位记录（2026-12-20）

设备：Jumper EZpad M10（Unisoc T618 / UMS512，`ums512_1h10`），原厂 SPL + 原厂 U-Boot，
B 槽启动主线 Linux 7.1-rc1 + Debian 13（SD p3 rootfs），面板
`ek79208_cv101wum_40wp_wuxga_boe101`（1200×1920，4-lane MIPI-DSI，注意型号名里的
"wuxga" 与分辨率无关，实际是 1200×1920）。

本次共定位并修复三个独立问题：

1. 画面整体水平右移 600 px（半屏宽），在屏幕边缘环绕；
2. 屏幕严重闪烁（像素时钟只有应有值的 1/4）；
3. 触控四周（尤其上方约 200 px、左右各几十 px）点不到。

---

## 1. 显示整体右移 600 px：DSI `VIDEO_SIG_DELAY` 自动值错误

### 现象

- Xorg / XFCE 渲染出的桌面截图完全正常（见
  `research/2026-12-20-display-touch/screenshots/desktop_screenshot_450x720.jpg`）：
  图标在左、顶栏正常、壁纸老鼠在右边缘、dock 在底部。
- 直接停掉 lightdm 往 `/dev/fb0` 画绿(0,0)/红(450,810)/蓝(1050,1770) 色块，物理屏幕
  依旧错位，排除 Xorg / Panfrost / GL 合成层。
- 物理屏幕实际效果：整个画面以 1200 px 为周期向右循环平移 600 px——即左右半屏互换：
  - 图标列从 x≈20 移到 x≈600（屏幕中线）；
  - 右侧壁纸老鼠移到中线左侧并被中线切断；
  - 红色中心块分裂显示在左右边缘，绿色块在顶部中间偏右，蓝色块在底部中间偏左。
- 该现象与触控无关，之前“触控坐标不对”的表象是画面错位造成的。

### 已排除的方向

- 分辨率/朝向：`/dev/fb0` = 1200×1920，stride 4800，32bpp；DRM mode `1200x1920`。
- Xorg：停止 lightdm 后直接写 `/dev/fb0` 同样错位。
- DPU 图层几何：`PANEL_SIZE=0x078004b0`、`BLEND_SIZE=0x078004b0`、
  `LAY_SIZE=0x078004b0`、`LAY_PITCH=0x4b0`（1200 像素）、`LAY_POS=0`、
  `LAY_CROP_START=0`、`LAY_CTRL=0x10039`，都正确。
- DPI 时序：`DPI_H_TIMING=0x0500280a`（hsync=10、hbp=40、hfp=80）、
  `DPI_V_TIMING=0x01401104`（vsync=4、vbp=17、vfp=20），与 DTBO 原厂 timing
  `clock=153600, horizontal=1200,80,10,40, vertical=1920,20,4,17` 一致。
- DSI 视频参数：`DSI_MODE_CFG=0`、`DPI_VIDEO_FORMAT=5 (24-bit)`、
  `VIDEO_PKT_CONFIG=0x4b0`（1200 px burst、chunk=0）、
  `VIDEO_LINE_HBLK=0x00080023`（HSA=8、HBP=35）、`VIDEO_LINE_TIME=0x4ab`、
  `VIDEO_VBLK_LINES=0x00404414`、`VIDEO_VACTIVE=0x780`、`VID_MODE_CFG=0x3f02`
  （burst with sync pulses、LP 使能），与 vendor kernel / U-Boot 的
  `sprd_dsi_dpi_video()` 公式一致。
- 原厂 dtbo 的 panel 参数（`research/dts/dtbo_01.dtb.dts`）：work-mode=1（video burst）、
  4 lanes、rgb888、phy-bit-clock=1105000 kHz、DSI 初始化只有 `0x11` + `0x29`；
  主线 `panel_description` 已同样如此。
- 曾怀疑 DPU `CFG2=0x14002` 与 U-Boot 的 0 不同、以及 DPU/DSI halt 握手：
  在线把 `CFG2` 改成 0 画面无变化；改 halt 位/直接改 DPU 图层寄存器会导致黑屏且
  不可靠恢复，不推荐再在线乱写 `LAY_*`/`CFG2`/`DSI_MODE_CFG`。
- 显存基址半行偏移测试（`LAY_BASE0 += 0x960`、高度减 18）在本机上电后直接触发异常
  黑屏，且随后发现同时叠加了 Xorg DPMS 熄灭，不复现、不作为结论。

### 根因与修复

DSI host 寄存器 `VIDEO_SIG_DELAY_CONFIG`（offset `0xD0`）：

- 原自动模式（bit24=0）下寄存器值为 `0x46f`（1135 byte clocks），由主线/vendor
  公式 `95 * hline * ratio_x1000 / 100000` 算出（≈0.95 行）。
- 该自动值在本面板上使 DSI 读像素缓存的相位偏半行，输出画面固定右移 600 px 环绕。
- 手动模式（bit24=1）写入 `0x2ad`（685 byte clocks，比 0x46f 小 450 byte clocks，
  正好等于 600 px × 3 B/px ÷ 4 lanes）后，画面立即完全对齐；`0x2ad` 相对
  `0x46f` 的差值 0x1c2=450 为精确半屏像素字节数。
- 已实现为 `&dsi` 设备树属性 `sprd,video-sig-delay-manual = <685>;`，
  `sprd_dsi.c` 解析该属性后以手动模式写 `VIDEO_SIG_DELAY_CONFIG`；没有该属性的
  其他板子仍走原自动公式（见 `drivers/gpu/drm/sprd/sprd_dsi.c` / `sprd_dsi.h`）。

实测寄存器前后：

```
0xD0 = 0x0000046f  (auto)         -> 画面右移 600 px
0xD0 = 0x010002ad  (manual, 685)  -> 画面完全正常
```

注意事项：在未打补丁的内核上，每次 Xorg 重启/modeset 都会重写 `0xD0=0x46f`，
所以临时在线修复会在 `systemctl restart lightdm` 或改 xrandr 后失效；必须写进
内核和 DTB 才能持久。

---

## 2. 屏幕闪烁：DPU DPI 像素时钟被写死为 38.4 MHz

### 发现过程

排查显示问题时读 `/sys/kernel/debug/clk/clk_summary`：

```
dispc0-dpi-clk   1 1 0 38400000 ... 20300000.dpu  dpi
dispc0-clk       1 1 0 384000000 ... 20300000.dpu  clk
```

`drivers/gpu/drm/sprd/sprd_dpu.c` 的 probe 里有一行：

```c
clk_set_rate(ctx->dpi_clk, 38400000);
```

这是 rg-rotate 分支给它自己 720×720 面板（pixel clock 38.4 MHz）写死的值。
本机 1200×1920@60Hz 模式时钟是 153.6 MHz（原厂 U-Boot 日志明确打印
`DPI_CLK_SRC = 153600000`、`the actual dpi_clk = 153600000`；DT 面板描述
`clock=153600`）。

- 时钟寄存器 `AP_CLK` offset `0xa0` 在线读到 `0x302`：mux=2（153.6 MHz 父时钟），
  分频字段=3（÷4）→ 38.4 MHz。
- 在线写成 `0x2`（÷1，153.6 MHz）后：用户确认**闪烁消失**，偏移仍在（偏移由上面的
  DSI 延迟单独造成，两个问题互相独立）。
- 38.4 MHz 下 DPU 实际刷新率只有约 15 Hz，是闪烁的直接原因；DSI 时序寄存器却是按
  DT 的 153.6 MHz 算的，也造成时钟关系不一致。
- 修复：`sprd_dpu.c` 的 `sprd_crtc_mode_set_nofb()` 里在
  `drm_display_mode_to_videomode(mode, &dpu->ctx.vm)` 之后执行
  `clk_set_rate(dpu->ctx.dpi_clk, dpu->ctx.vm.pixelclock)`，删除 probe 里的
  38.4 MHz 硬编码。这样 DPI 时钟始终等于当前显示模式的 pixel clock，换面板/分辨率
  不会再踩坑。

---

## 3. 触控四周点不到：设备树量程写成屏幕分辨率，实际固件原始量程是 1728×1152

### 现象与测量

显示修好后触控方向/中心基本对，但屏幕上方约 200 px、右方约 70 px、左方一小条
点不到。用 `evtest /dev/input/event2` 记录用户贴边滑动四条边的原始事件：

```
上边滑动: event X 21..1130, event Y 198..206
下边滑动: event X 18..1135, event Y 1886..1910
左边滑动: event X 15..79,   event Y 204..1909
右边滑动: event X 1118..1141, event Y 203..1902
```

当前 DTS 映射：`touchscreen-size-x=1920; size-y=1200; swapped-x-y; inverted-x;`
经 `touchscreen_set_mt_pos()` 后：

```
event ABS_X = raw_y            (芯片短轴，0..size_y-1)
event ABS_Y = (size_x-1) - raw_x (芯片长轴，反向)
```

反推芯片原始坐标：

- `raw_y`：贴左边≈15、贴右边≈1141；考虑手指中心距边约 10~15 单位，真实范围
  **0..1152**（1152 = 0x480）。
- `raw_x`：贴下边≈9、贴上边≈1721；真实范围 **0..1728**（1728 = 0x6c0，0x6c0=1728）。
  按 1728 线性映射物理 y：y=10px → raw_x≈1719，y=1910px → raw_x≈9，与实测吻合。

结论：该触控芯片（Silead，chip ID `0x80360000`）实际输出量程是长轴 1728、
短轴 1152，而主线 DTS 按屏幕分辨率写了 1920×1200。此前输入子系统把 1728 等当成
0..1919 里的一段、1152 当成 0..1199 里的一段，经 libinput 归一化后无法铺满屏幕，
所以顶/左/右出现够不到的死边；底部因为反向映射接近满量程，死边很小。

### 修复

DTS 改为：

```dts
touchscreen-size-x = <1728>;
touchscreen-size-y = <1152>;
touchscreen-swapped-x-y;
touchscreen-inverted-x;
```

Xorg 用 libinput 驱动触屏，会按输入设备 absinfo 的 min..max 线性映射到整个输出；
量程改对后四边即可点到。临时在线验证用的是 udev 规则
`LIBINPUT_CALIBRATION_MATRIX="1.0408 0 0 0 1.1105 -0.1105 0 0 1"`（设备上
`/etc/udev/rules.d/99-silead-cal.rules`），**新内核启动前必须删除**，否则会二次拉伸。

### 触控固件变体

5 个从原厂 4.14 提取的 Silead 固件里（文件偏移 0x470 起是寄存器写表，
page3 reg `0x24`=X res、`0x28`=Y res）：

| 固件 | 配置分辨率 | 说明 |
| --- | --- | --- |
| `X107_CJHY_GG_10.fw` | 800×1280 | 之前误装为 `X107_10.fw` |
| `X107_DFL_GG_10.fw` | 800×1280 | |
| `X107_DFL_E48_GG_10.fw` | 800×1280 | |
| `X107_CJ_GG_10.fw` | 1200×1920 | 现用，实时重绑定加载成功 |
| `X107_DFL_GFF_10.fw` | 1200×1920 | 备用 |

注意：切换固件前后实测触控事件的原始量程都约为 1728×1152，可能该芯片原始量程
与固件分辨率配置不是同一套坐标；但正确固件仍应使用 1200×1920 配置的两个之一。
新 initrd 计划预置 `silead/X107_10.fw` = `X107_CJ_GG_10.fw`，让驱动开机直接 probe
成功，不再依赖 `ezpad-silead-bind.service` 兜底。

---

## 4. 临时故障与恢复经验（避免重复踩坑）

- **不要在线用 `/dev/mem` 改 DPU 图层寄存器（`LAY_BASE0=0x30`、`LAY_SIZE=0x44`）
  或 `DPU_CTRL` 更新脉冲**：本次两次导致黑屏；一次恢复后也需 `systemctl restart
  lightdm` 重新 modeset 才恢复（直接写回原值不会让已停用的图层/CRTC 自动恢复）。
- 排查时先 `DISPLAY=:0 XAUTHORITY=/var/run/lightdm/root/:0 xset s off -dpms`，
  防止 10 分钟 DPMS 熄灭（会清 LAY_CTRL / INT_EN，误判为代码问题；恢复需重启
  lightdm）。
- 未打内核补丁前，任何 Xorg 重启/modeset 会把 `DSI 0xD0` 重置回 `0x46f`（画面又
  偏移）；DPI 时钟寄存器 0x202000a0 不会被 clk 框架自动重写（其缓存 rate 仍是
  38.4 MHz），仍保持在线写的 0x2，直到新内核。
- **不要设置 XFCE/显示缩放 1.25 倍**：用户曾设置 1.25×，Xorg 日志出现两次
  `Allocate new frame buffer 960x1536`、`768x1229`，`xrandr` 显示 DSI-1 带
  `Transform 0.799988`、Screen 变成 768×1229，同时 modeset 重置了 DSI 延迟；
  用 `xrandr --output DSI-1 --mode 1200x1920 --transform none --scale 1x1
  --pos 0x0 --fb 1200x1920` 恢复，并重新写 `0xD0=0x10002ad`。修复进入内核后，
  仍建议保持 100% 缩放。

## 5. 调试/取证脚本与产物

已从 `/tmp` 持久化到 `research/2026-12-20-display-touch/`：

- `scripts/ezpad_cmd.py`（串口 root 命令助手，同时复制到 `tools/ezpad_cmd.py`）、
  `ezpad_sh.py`、`usbserial_io.py`、`serial_send_text_file.py`、`ezpad_apply_boot_b.py`
- `scripts/fbdraw.py`、`xybox_fixed.py`、`regread.py`、`regw.py`、`halt.py`、
  `halt2.py`、`halttest.py`、`cfg2test.py`、`dphy_poke.py`、`ximgcheck.py`、
  `bands.py`、`misc_to_stock.py`
- `screenshots/desktop_screenshot_450x720.jpg`（正常 X 桌面内容，证明渲染层无误）、
  `desktop_screenshot_after_fix_300x480.jpg`
- `logs/touch_edge_swipes_evtest.log`（四边滑动原始触控事件，180 KB）
- `logs/display_diag2.txt`、`dmesg_disp_touch.txt`、`drm_state_xorg.txt`、
  `xorg0.log`、`touch_diag*.txt`、`state_fbcon.txt`、`state_fbdev_xorg.txt` 等
- `references/`：rg-rotate 的 `DISPLAY-BRINGUP.md`、base618 文档、
  encipherdev 的 GTA8 参考（同 UMS512 + 1200×1920 面板，但用自定义 native DPU
  KMS 驱动并继承 bootloader DSI，不适用本机问题）
- `vendor-kernel-ums512/`：从 `marohinmark/kernel_ums512_5.4` 取的原厂内核参考
  （`sprd_dpu.c`、`sprd_dsi.c`、`sprd_dsi_panel.c`、`dpu/dpu_r4p0.c`、
  `dpu/dpu_r5p0.c`、`dsi/sprd_dsi_api.c`、`dsi/core/dsi_ctrl_r1p0.[ch]`），用于
  逐项核对寄存器公式与 halt/CFG2 行为。

## 6. 内核改动与后续

- `drivers/gpu/drm/sprd/sprd_dpu.c`：模式设置时按 `vm.pixelclock` 设置 DPI 时钟。
- `drivers/gpu/drm/sprd/sprd_dsi.c`、`sprd_dsi.h`：解析
  `sprd,video-sig-delay-manual`，手动模式写 `VIDEO_SIG_DELAY_CONFIG`（bit24=1）。
- `arch/arm64/boot/dts/sprd/ums512-ezpad-m10.dts`：
  - `&dsi { sprd,video-sig-delay-manual = <685>; }`
  - 触控 `touchscreen-size-x = <1728>; touchscreen-size-y = <1152>;`
- `artifacts/boot/initrd-fw.cpio.gz`：加入
  `lib/firmware/silead/X107_10.fw`（`X107_CJ_GG_10.fw`，1200×1920 配置）。
- 设备上删除 `/etc/udev/rules.d/99-silead-cal.rules` 后再用新内核重启。
- 重新打包 `artifacts/stockuboot/boot-v0-avb.img`（写入 `boot_b` 前需用户确认；
  写前先归档当前镜像与记录 SHA-256）。

上游化（mainline issue / MR）可拆成：
1. `drm/sprd`: DPI clock 不应在 probe 写死 38.4 MHz，应按 mode pixel clock 设置
   （对其它用户/面板是通用 bug）。
2. `drm/sprd`: `VIDEO_SIG_DELAY` 自动值对部分面板相位错误，需要支持手动/面板
   校准值（可通过 DSI/panel 属性或显式 quirk）。
3. `arm64: dts: sprd`: 新增 Jumper EZpad M10 支持（含本机面板、Silead 量程、
   BQ25601、霍尔、后续 Wi-Fi/蓝牙等）。

## 7. 横屏、多点触控、充电、Wi-Fi、双击/长按右键现状（2026-12-21 凌晨）

### 横屏测试

- `DISPLAY=:0 XAUTHORITY=/var/run/lightdm/root/:0 xrandr --output DSI-1 --rotate right`
  可正常切到横屏逻辑屏幕 1920×1200；桌面截图见
  `research/2026-12-20-display-touch/screenshots/desktop_landscape_right_480x300.jpg`。
  用户确认物理横屏方向和画面均正确。
- 该命令触发了 modeset，DSI `0xD0` 会被重写成自动 `0x46f`（画面又偏移 600 px），
  旧内核下需立即重新写回 `0xD0=0x010002ad`；DPI 时钟寄存器 `0xa0=0x2` 保持。
  新内核打补丁后重启/Xorg 重启/旋转都不会再丢。
- 横屏触控：Xorg libinput 不会自动跟随 RandR 旋转更新触屏坐标，需要校准矩阵。
  旧内核（DT 量程未修正、且带竖屏拉伸）横屏 `--rotate right` 下可用的
  `LIBINPUT_CALIBRATION_MATRIX` 为
  `"0 1.1105 -0.1105 -1.0408 0 1 0 0 1"`（先试的 `0 -1.1105 1.1105 1.0408 0 0`
  会 180° 反向）。逆矩阵/竖屏矩阵记录在
  `research/2026-12-20-display-touch/landscape-touch-udev-rule.txt`。
  新内核 DT 量程改为 1728×1152 后，竖屏无需矩阵；横屏则需要纯旋转矩阵
  `"0 1 0 -1 0 1 0 0 1"`（按 `--rotate right` 方向；其它旋转方向对应换矩阵）。
- 横屏设置是 xrandr 临时状态，重启后回到竖屏；若需开机横屏可在 Xorg/xfrandr 或
  桌面会话里保存（或等霍尔/旋转方案统一处理）。

### 多点触控

- 驱动 `silead.c` + DTS `silead,max-fingers = <5>` 支持 5 指，`evtest` 能力表
  `ABS_MT_SLOT 0..9`。
- 实测日志 `logs/touch_landscape_twofinger_evtest.log` 中同一时间戳同时出现
  slot 0 (`tracking id 5`, x=689,y=587) 与 slot 1 (`tracking id 6`, x=873,y=484)
  且后续持续更新 → **内核/固件多点触控正常**，可同时上报两根手指。
- 用户感知“没有多点”：XFCE/X11 + libinput 默认不把双指触摸映射成缩放/滚动/手势，
  只把第一根手指当指针。需要手势层（如 touchegg / libinput-gestures 或自定义
  evdev 手势守护进程）或改用支持触摸手势的 Wayland 合成器。

### 双击与长按右键

- X11 下 libinput/X server 把单指触摸模拟成 Button1 左键（按下/抬起），所以单点
  点击可用；长按弹右键是 Android 习惯，XFCE/X11 默认没有。
- 双击：系统层面是两次 Button1 点击；若实际双击不生效，可能是两次点击间隔/抖动
  超过阈值或桌面图标单击/双击设置问题，可先用 `xev`/事件日志确认两次完整
  press/release 是否都到达；不行再用用户态手势工具合成双击。
- 长按右键：需要额外用户态手势守护进程（读 `/dev/input/event2`，单指静止超过
  约 500–600 ms 时通过 XTest/uinput 注入 Button3 右键），尚未实现。后续可作为
  rootfs 小工具加入，并同时提供双指滚动/双击等触摸手势。

### 充电状态（2026-12-21 00:0x）

- `/sys/class/power_supply/bq256xx-charger`: `status=Full`, `charge_type=Trickle`,
  `health=Good`；`sc27xx-fgu`: `Full, 100%, 4323000 µV, current_now=1000 µA`。
- 电池满电，无 `BAT_FAULT`/`Over voltage` 报错；Trickle 字段在满电时与 Full 不一致
  只是 charge_type 展示，待低电量时再核对充电电流/类型。

### Wi-Fi / 蓝牙

- 当前运行的 DT 里 `&sdio1` 与 `sprd_marlin3` 仍 disabled，只看到 `lo`/`sit0`；
  **现在不能直接激活**，需要改 DTB（修正 `m2-wakeup-ap-gpios` 为 GPIO32、补
  `m2-to-ap-coexist-gpios` GPIO119、`permit-ap-send-gpios` GPIO121，启用
  `&sdio1`/`sprd_marlin3`）并把 `wcnmodem.bin` + `wifi_board_config.ini` +
  `bt_configure_pskey.ini` + `bt_configure_rf.ini` 放进 initrd，再随下一次
  `boot_b` 写入验证；本轮显示修复镜像暂未包含 WCN 启用。

## 8. 新内核镜像构建结果（2026-12-21 00:11，未写入设备）

- `artifacts/boot/Image`：`0d25e60cf4ff7ee42ea5f2418147140c4586862c7399534120426bdfcacf8261`
  （30771712 B，7.1.0-rc1-sprd-ums512+，含 `0001` DTS、`0002` D-PHY + DSI 延迟覆盖、
  `0006` DPI 时钟修复）
- `artifacts/boot/ums512-ezpad-m10.dtb`：
  `043e1e60471a33f571d9852de8efe53dcf098033071dc9df42095d35a11a2bdd`
  （74066 B）
- `artifacts/boot/initrd-fw.cpio.gz`：
  `3d1384742bb4adc801eabc6ac36fc85e94fc19d656f60e1076c9bad5b6af7a19`
  （2503500 B，新增 `lib/firmware/silead/X107_10.fw` = `X107_CJ_GG_10.fw`）
- `artifacts/stockuboot/boot-v0-avb.img`：
  `2aeb98c35c56eececcf97d7b7978dff57cd71edc4a073ec2a81ab16092f7ed38`
  （67108864 B，`avbtool verify_image` 通过，kernel/ramdisk/dtb 逐字节匹配）
- 旧镜像 `artifacts/stockuboot/archive/boot-v0-avb-56f81d35.img` 已归档。
- **尚未写入设备 `boot_b`**（设备已关机）。写入/重启前必须在设备上删除
  `/etc/udev/rules.d/99-silead-cal.rules`；新内核默认竖屏。

## 9. 2026-12-21 后续镜像

在 2026-12-21 的 Wi-Fi/蓝牙启用构建中，`0001`/`0002`/`0006` 补丁仍有效并已编入
新镜像 `54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13`
（DTB `9d74cde3...` 已含 `sprd,video-sig-delay-manual=<685>` 与触控
`touchscreen-size-x=<1728>; size-y=<1152>`；仍保留 `hall-switch` 用
`eic_debounce 5`、`key-power` 用 `pmic_eic 1`）。详见
`wcn-bt-boot-and-linux-flash-2026-12-21.md`。
