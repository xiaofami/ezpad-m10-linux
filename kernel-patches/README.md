# EZpad M10 内核补丁栈

## 基线

- 仓库：`beebono/linux-mainline-sprd`，分支 `rg-rotate`，提交
  `464b3e7bf45bb300e190339977abba36c8078e1f`（基于 Linux 7.1-rc1 主线）。
- 这是主线内核 + 展锐 SPRD 驱动补丁（DRM/DPU/DSI、时钟、IOMMU、Goodix 触摸等）
  的 fork，不是 Android 4.14 下游内核。rg-rotate 分支还带一台掌机
  (Anbernic RG Rotate) 的设备树与板级配置，我们以它为模板派生 EZpad 的。

## 补丁（只含目标内核，Linux 上直接用）

```
kernel-patches/
├── board/
│   ├── 0001-arm64-dts-sprd-add-Jumper-Ezpad-M10.patch           # DTS + dtb Makefile
│   ├── 0002-drm-sprd-program-mipi-drive-capability.patch         # D-PHY 0x25 驱动强度 + DSI VIDEO_SIG_DELAY 手动覆盖（EZpad 0x2ad）
│   ├── 0003-power-supply-bq256xx-use-battery-limits.patch         # BQ25601 用电池限流/限压；ti,no-battery-psy 跳过无数据假电池注册
│   ├── 0004-input-silead-add-reset-gpio-support.patch            # silead reset-gpios
│   ├── 0005-net-sprdwcn-fix-out-of-tree-include-paths.patch      # O= 构建 include 路径修复
│   ├── 0006-drm-sprd-set-dpi-clock-from-mode.patch               # DPI 像素时钟按 mode pixelclock 设置（修 38.4MHz 硬编码）
│   ├── 0007-net-wireless-unisoc-sc23xx-finish-scan-on-interface-down.patch   # 接口 down 时结束扫描
│   ├── 0008-net-wireless-unisoc-sc23xx-size-scan-after-counting-5ghz.patch   # 计 5GHz 信道后确定扫描命令长度
│   ├── 0009-net-wireless-unisoc-sc23xx-reopen-on-failed-connect.patch        # 固件拒绝连接后 dev_close/dev_open 复位（修 connect wedge）
│   ├── 0010-net-wireless-unisoc-sc23xx-power-off-while-idle.patch            # 无接口时关闭 Wi-Fi 侧供电
│   ├── 0011-bluetooth-btsprdsdio-stop-bt-on-power-off.patch                  # 关机时停止固件 BT 侧（0xfca1，修 30s 阻塞）
│   ├── 0012-net-sprdwcn-quiet-loopcheck-and-ring-write.patch                 # 降低 5s loopcheck / mdbg_ring_write 控制台刷屏
│   ├── 0013-mmc-sdhci-sprd-quiet-late-interrupt.patch                        # 错误后迟到的中断静默确认
│   ├── 0014-net-wireless-unisoc-sc23xx-ignore-probe-req-ies-that-assert-fw.patch  # 忽略 probe req IEs（固件收到 24B extra IEs 会 assert cmd_tx.c:3803）
│   ├── 0015-net-sprdwcn-define-FLAG_WCN_USER-for-user-builds.patch            # 原厂 user 版语义：assert 走 reset 而非只 dump
│   ├── 0016-power-supply-bq256xx-hide-charger-from-UPower.patch              # 去掉假充电器：bq256xx-charger 不再被 UPower 当作 line power
│   ├── 0017-net-wireless-unisoc-sc23xx-ignore-assoc-req-ies-that-assert-fw.patch  # 连接时忽略 assoc request IEs（同样触发固件 assert）
│   ├── 0018-net-wireless-unisoc-sc23xx-send-only-rsn-wpa-ies-on-connect.patch  # 只发 RSN/WPA IE，过滤 0x7f 等导致 assert 的 IE，避免 AP 拒绝关联
│   ├── 0019-arm64-dts-sprd-ezpad-m10-add-modem-pmsys-sipc-nodes.patch         # EZpad DT：modem/sipc/pmsys/Trusty 节点补充
│   ├── 0020-remoteproc-sprd-modem-add-ums512-t618-mecp-support.patch         # sprd_modem：UMS512 匹配、MECPV1.0 加载、cpcmdline
│   ├── 0021-drivers-trusty-add-trusty-driver-stack.patch                     # Linux 7.1 适配的 Trusty 驱动栈（TIPC/virtio/IRQ/log）
│   └── 0022-dma-sprd-honor-port-window-step-and-force-interleaved-audio.patch # 音频：恢复 DMA 步长语义（S16=4/S24=8）、非交错按样本宽、强制 interleaved
├── apply.sh
└── README.md
```

`apply.sh` 按顺序应用 `board/*.patch`。`0001` 的 DTS 已包含：Silead GSL3616 触摸
（i2c3 0x40、IRQ 144、reset 145、EXTINT0/1 func4、firmware-name `X107_10.fw`，
`touchscreen-size-x=<1728>; size-y=<1152>`）、BQ25601 充电（`ti,no-battery-psy`，
不注册无数据的 `bq256xx-battery` 假电池）、simple-battery 参数、
`&dsi { sprd,video-sig-delay-manual = <685>; }`、霍尔 `hall-switch`
（`eic_debounce` gpio5 + `hall_pin_func/misc`）、`key-power`（`pmic_eic` gpio1）、
`&sdio1`/`sprd_marlin3` Wi-Fi/蓝牙启用（`m2-wakeup-ap-gpios=GPIO32`、
`coexist=GPIO119`、`permit-ap-send=GPIO121`）等。触摸固件 `X107_10.fw` 使用
1200×1920 配置的 `X107_CJ_GG_10.fw`（原 `X107_CJHY_GG_10.fw` 是 800×1280 配置）；
WCN 固件/ini 放入 initrd。

### 设备补丁

`arch/arm64/boot/dts/sprd/ums512-ezpad-m10.dts` 以 `ums512-rg-rotate.dts`
为模板派生，改动：

- `model = "Jumper EZpad M10"`，`compatible = "jumper,ezpad-m10", "sprd,ums512-1h10", "sprd,ums512"`
- 内存 4 GB（`0x80000000` 起 `0x100000000`）
- framebuffer region 1920x1200x4
- 面板参数按本机 dtbo_01 逆向值：
  - 4 lanes、rgb888、hs_rate=1104584000、size=136mm,217mm
  - `M clock=153600 horizontal=1200,80,10,40 vertical=1920,20,4,17`
  - 初始化命令：`I dcs=78 data=11`、`I dcs=14 data=29`

`arch/arm64/boot/dts/sprd/Makefile` 增加 `ums512-ezpad-m10.dtb`。

## 应用（Linux 开发机）

```sh
cd <linux-mainline-sprd 树>
git checkout 464b3e7bf45bb300e190339977abba36c8078e1f
../kernel-patches/apply.sh .          # 或 git apply kernel-patches/board/*.patch
```

## 跟随主线更新

1. 把 `beebono/linux-mainline-sprd` `rg-rotate` 的 SPRD 驱动提交 rebase/merge 到新的
   上游 tag（它本来就是主线 fork）。这一步与 EZpad 无关，是芯片支持层。
2. `git apply board/0001-*.patch` 把 EZpad 设备补丁打到新基线上。
3. 若上游 DTS 绑定/驱动有变，只需调整这一个设备 DTS 补丁。

## 构建环境说明

macOS 上编译时需要额外处理 host 工具（`uuid_t`、`endian.h`、`sed`、`libc` 差异），
这些与目标内核无关，不放在本补丁栈里；见 `../docs/macos-host-build/`。
Linux 构建机不需要这些。

## 已验证状态（2026-12-22 整理）

- 补丁前 `0001`–`0018` 已在干净基线 `464b3e7bf45bb300e190339977abba36c8078e1f`
  上按顺序严格 `git apply` 验证通过；`0019`–`0021` 已单独对基线对应文件
  `git apply --check` 通过，并已编入 `#25` 内核实机启动；`0022` 已编入 `#27` 并在
  EZpad M10 上实机验证扬声器恢复正常（DMA 步长 = 帧宽）。
- 最终测试镜像内核 `#17`（`7.1.0-rc1-sprd-ums512+ #17`，2026-12-21 23:20:32）：
  - `Image`: `13b1984f4dc29396a6aa48a035ddf5f2772c006a9c50df3274337efb4d4c6351`
  - DTB: `caae31373cdd555af5509d376742eabc6e6ce0df593e534989b7360cc264db1f`
  - initrd: `f16bafed2b379426fd950ec518dc62f7efb86d014c2af59978e1d88a2dcc6cbd`
  - `boot-v0-avb.img`: `234e2b816f87555bbdde042bc9efe3b3fb715c62315f912858238f5b50c658b5`
- 已实机验证：显示/触控、Wi-Fi 2.4/5 GHz 扫描/连接/失败恢复/断线重连、蓝牙上电/发现/
  配对、扬声器路由、音量键、假电池/假充电器去除、关机与离线充电模式、启动约 17 s。
- 其中 `0007`–`0013` 直接来自 `thwonp/linux-mainline-sprd` 的 `rotate-fixes`；
  `0014`–`0018` 是为本机原厂固件 `MARLIN3_20A_W21.15.3` 新增的修复与规避
  （详见 `../docs/wcn-bt-shutdown-battery-fixes-2026-12-21.md`）。
- `0019`–`0021`（2026-12-22 晚）：`#25` 内核加入 Trusty 驱动栈、UMS512 MECP modem
  加载与设备树 modem/sipc/pmsys 节点；Trusty/TIPC 可连 `kernelbootcp` TA，`verify(flags=3)`
  通过后 pmsys 启动（SIPC DFS channel 22 opened），modem 仍未回 SIPC OPEN。镜像哈希与
  失败排查见 `../docs/trusty-modem-2026-12-22.md`。
- 仍未完成：initrd 静态 C 充电模式、sensorhub/自动旋转、摄像头、4G/AT/数据/VoLTE、FM/GNSS、
  触摸手势、FGU 完整校准、耳机检测、指纹/ToF 等；详见顶层 `README.md`。
