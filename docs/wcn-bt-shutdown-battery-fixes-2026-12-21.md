# 2026-12-21 晚：Wi‑Fi 连接失败复位、蓝牙/关机修复、假电池去除

上一阶段见 [`wcn-bt-boot-and-linux-flash-2026-12-21.md`](wcn-bt-boot-and-linux-flash-2026-12-21.md)
（启用 WCN、免 BROM 更新 `boot_b`、启动耗时 17 s、显示/触控修复）。

## 1. 现象与根因

### 1.1 Wi‑Fi 能扫描但连不上，失败一次后堵死

`sc23xx`（UWE5622）固件在一次连接失败后会持续拒绝所有新连接（status 16 / auth
timeout），直到接口 `dev_close` 再 `dev_open` 才恢复。主线驱动把失败直接交回
cfg80211，不重置固件状态，所以 NetworkManager 后续每次尝试都被固件拒绝，表面上
像“彻底连不上”。

同芯片、同模块的 `thwonp/linux-mainline-sprd` `rotate-fixes` 分支已有修复
（补丁保存在 `research/2026-12-21-wcn-debug/patches/`，背景见同目录
`quirks.md`/`README.md`）：在连接被固件拒绝时用 delayed work 自动
`dev_close`/`dev_open`（`0009`），并修正扫描命令长度按 5 GHz 信道数计算（`0008`）
和接口 down 时结束扫描（`0007`），避免残留扫描/长度错误再触发连接失败。

### 1.2 蓝牙搜不到设备，本机也不可见

- 设备上 `hci0` 处于 rfkill 软阻塞：`bluetoothctl show` 为
  `Powered: no` / `PowerState: off-blocked`，`hciconfig` 为 `DOWN`；
  `rfkill unblock bluetooth` 后立刻 `UP RUNNING PSCAN ISCAN`。
- `bluetoothctl` 扫描实测可以正常发现周边设备（`midea` 等），发现功能本身
  正常；问题在于开机没有保证解除软阻塞并把控制器设为 powered / pairable /
  discoverable。
- 设备 `hci0` `Class` 初始为 `0x00000000`、`Discoverable: yes` 仅是配置状态；
  执行 `discoverable on` 后 Class 变为 `0x000c0000`（Audio/Video/Computer 类），
  其他设备才能发现本机。
- 设备端 `bluetoothd` 未配置 `AutoEnable`，且默认 DiscoverableTimeout=0 虽表示
  永久，但需要显式 `discoverable on`。

### 1.3 关机慢 / 卡在 WCN / 蓝牙日志

- rootfs 里有 `plymouth-poweroff.service`，但系统未跑 Plymouth 关机画面，
  该服务会等待约 90 秒超时才退出，拖慢 `systemctl poweroff`。
- `btsprdsdio` 关机时向固件发送停止命令的流程不完整（上游修复 `e718956edd`：
  关机时补发 `0xfca1 {0,9,0}` 并设置 `HCI_QUIRK_NON_PERSISTENT_SETUP`，把蓝牙
  关机阻塞从约 30 s 降到约 1.4 s）。
- 用户照片中的 `Bluetooth: hci0: sending frame failed (-16)`、
  `Opcode 0x0c52 failed: -16`、`wlan0: failed to set multicast list` 都发生在
  关机下电阶段（其余部分已关，控制器/RF 已断电）。
- WCN 调试日志（`WCN BASE mdbg_ring_write`、`WCN SLP_MGR`、`WCN SDIO
  loopcheck_ack`、`mdbg_tx_cb`）每 5 s 刷满控制台/串口；`000...` 补丁降低日志
  级别（`0b78b6c41a`，补丁 `0012`），SDHCI 迟到中断日志同时静默（`02989600f5`，
补丁 `0013`）。

### 1.4 系统出现两块电池，一块电量为 0

根因在 `drivers/power/supply/bq256xx_charger.c`：驱动除了注册充电器
`bq256xx-charger`，还会额外注册 `bq256xx-battery`（类型 `BATTERY`），但它只
暴露 `CONSTANT_CHARGE_CURRENT_MAX` / `CONSTANT_CHARGE_VOLTAGE_MAX` 两个充电限值
属性，没有 `STATUS`/`CAPACITY`/电压，也不是真实电池。UPower 会把它当作第二块
电池并显示为 0% / `Technology Unknown`。

真实电量来自 `sc27xx-fgu`（`bat_info` 的 simple-battery 参数）。修复：

- DTS `bq25601@6b` 节点增加 `ti,no-battery-psy;`；
- `bq256xx_power_supply_init()` 检测到该属性时跳过 `bq256xx_battery_desc` 注册，
  只保留 `bq256xx-charger` 充电器及限流/限压控制项。

### 1.5 UPower 里还有一个假充电器（两条 Line power）

`upower -d` 和 xfce4-power-manager 里有两个 `line-power` 设备：

- `line_power_bq256xx_charger`（native-path `bq256xx-charger`）
- `line_power_tcpm_source_psy_sc2730_pdx6xauto`（native-path
  `tcpm-source-psy-sc2730-pd.6.auto`）

`bq256xx-charger` 是 BQ25601 充电驱动的限流/限压控制接口，但它的
`power_supply_desc` 声明 `POWER_SUPPLY_TYPE_USB` 且暴露了 `ONLINE`、`USB_TYPE`。
UPower 1.90.9 的 `up_device_supply_guess_type()` 把 `type=USB` 且同时有
`usb_type` + `online` 的设备识别为 `UP_DEVICE_KIND_LINE_POWER`（因此显示为第二个
AC adapter）；它的 `online` 也不可靠（曾显示 Not plugged in，而实际插着充电器）。
真正的输入存在检测由 SC2730 TCPM 的 `tcpm-source-psy` 提供。

修复（补丁 `0016`）：从 `bq256xx_power_supply_props[]` 移除
`POWER_SUPPLY_PROP_ONLINE`，`bq256xx_power_supply_desc.type` 改为
`POWER_SUPPLY_TYPE_UNKNOWN`。UPower 对 type 不识别且没有 `online` 属性的
power_supply 直接忽略（`up_device_supply_coldplug()` 返回 FALSE）。`bq256xx-charger`
仍注册，保留 `input_current_limit`、充电电流/电压、状态等控制；内核的
`power_supply_get_battery_info(bq->charger, ...)` 不依赖 ONLINE，不受影响。
UPower 中只剩 `sc27xx-fgu`（真实电池）与 `tcpm-source-psy`（真实输入）。

## 2. 本次合入的内核补丁

来源：`thwonp/linux-mainline-sprd` `rotate-fixes`，本地原始补丁在
`research/2026-12-21-wcn-debug/patches/`；已按本项目纯 `git diff` 格式放入
`kernel-patches/board/`：

| 编号 | 上游提交 | 内容 |
| --- | --- | --- |
| 0007 | `67de9831b8` | 接口 down 时结束扫描（`sc23xx`） |
| 0008 | `2e67b3254c` | 扫描命令长度按实际 5 GHz 信道数计算 |
| 0009 | `1410b6de93` | 固件拒绝连接时自动 close/open 复位（修 connect wedge） |
| 0010 | `4cc45f9f23` | 无接口打开时关闭芯片 Wi‑Fi 侧供电（`dev_close` 下电、首次 open 上电） |
| 0011 | `e718956edd` | 关机时停止固件蓝牙侧（0xfca1） |
| 0012 | `0b78b6c41a` | 降低 5 s loopcheck / ring-write 日志刷屏 |
| 0013 | `02989600f5` | SDHCI 错误后迟到中断静默确认 |
| 0014 | 自有 | `sc23xx` 忽略 probe request extra IEs（固件收到 wpa_supplicant 的 24 字节 IEs 会 assert） |
| 0015 | 自有 | `sprdwcn` 定义 `FLAG_WCN_USER`（原厂 user 构建语义：assert 走 reset 而非只 dump） |
| 0016 | 自有 | `bq256xx-charger` 从 UPower 隐藏（去 ONLINE、type=Unknown），消除重复假充电器 |
| 0017 | 自有 | `sc23xx` 连接时忽略 assoc request extra IEs（`CMD_SET_IE(ASSOC_REQ)` 同样触发固件 assert） |
| 0018 | 自有 | 改为只向固件发送 RSN IE（0x30）与 WPA vendor IE（00:50:f2 type 1），过滤 0x7f 扩展能力等未知 IE，AP 不再拒绝关联 |

另更新：

- `0001` DTS 增加 `ti,no-battery-psy;`；
- `0003` 增加 `ti,no-battery-psy` 属性判断，跳过假电池注册；
- 之前测试中把设备端 `/usr/local/sbin/ezpad-flash-bootb` 保留，未变。

## 3. 设备端系统配置（SD 卡 rootfs）

这些改动不在 `boot_b` 里，刷内核后仍保留：

- 屏蔽拖慢关机的 Plymouth 服务：
  `systemctl mask plymouth-poweroff.service`
  （`/etc/systemd/system/plymouth-poweroff.service -> /dev/null`）。
- 新增 `/usr/local/sbin/ezpad-bt-ready` + `ezpad-bt-ready.service`（源文件在
  `tools/ezpad-bt-ready.sh`、`tools/ezpad-bt-ready.service`）：开机尝试
  `rfkill unblock bluetooth`，循环 `bluetoothctl power on` 直到 `Powered: yes`，
  然后 `pairable on`、`discoverable on`。
- `/etc/bluetooth/main.conf`（备份 `.orig`）：`AutoEnable=true`、
  `DiscoverableTimeout = 0`、`PairableTimeout = 0`。
- 实测：解除软阻塞后 `hci0 UP RUNNING PSCAN ISCAN`，`bluetoothctl scan on`
  发现多个周边 BLE 设备。

## 4. 新镜像（2026-12-21 晚）

- 构建：`Image`（SHA-256
  `e90122f32d5773e438724baa6efef4ff06ee9c9373bda3cf1937ea217c991627`）
  + DTB `ums512-ezpad-m10.dtb`（
  `caae31373cdd555af5509d376742eabc6e6ce0df593e534989b7360cc264db1f`）
  + 原 initrd（`f16bafed2b379426fd950ec518dc62f7efb86d014c2af59978e1d88a2dcc6cbd`）。
- `boot-v0-avb.img`（64 MiB）SHA-256
  `56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7`；
  AVB 验签与内容校验通过。
- 旧镜像 `54dfea47...` 已归档到
  `artifacts/stockuboot/archive/boot-v0-avb-54dfea47.img`。
- 推送与刷入记录见下节（刷入前必须获得用户明确确认）。

## 5. 串口推送工具改进

本次推送 1 MiB 分块时在第 13 块连续失败，设备端 `p12` 比目标少 381 字节：
ttyGS0 无硬件流控，长块传输偶发丢字节后 `head -c N` 永远等不满，下一次重试的
命令文本又被残留的 `head` 吃掉。`tools/ezpad_push.py` 已改进：

- 发送命令后等待设备回显 `__RDY_<块>_<次>__`（`stty raw -echo` 生效后才发数据）；
- 设备端 `stty raw -echo min 0 time 10`：读空闲 1 s 时 `head` 自动结束，重试不再
  卡死；
- `--resume`：先校验设备上已存在的分块，只补传缺失/损坏的块；
- 块内延时从 0.004 s 提高到 0.007 s，重试次数 6，单块超时 40 s；
- 传输前在设备端 `dmesg -D` 关闭控制台打印，减少 WCN 日志占用 USB 带宽。

## 6. 刷机后实测与追加定位（2026-12-21 晚，镜像 `56bec781...`）

写入 `boot_b` 并重启后（`ezpad-flash-bootb` 校验通过，备份
`/root/boot_b-backup-54dfea47d0136fd340b132c8261e0ac78cbd54fcc75fb293fd07c6d85f0aec13.img`）：

- 启动 `systemd-analyze` 15.284s（kernel 6.685 + userspace 8.599，某次 17.492s）。
- UPower 只剩 `battery_sc27xx_fgu`（真实电量 93%），假电池消失；`line_power`
  仍有 `bq256xx-charger` 与 `tcpm-source-psy-sc2730-pd.6.auto` 两个在线源。
- `rfkill` 无软阻塞，`hci0 UP RUNNING PSCAN ISCAN`，`Class 0x000c0000`，
  `Powered/Discoverable/Pairable: yes`；`bluetoothctl scan` 发现 `midea`、
  `Mijia Scale S400`、`615303649的MIX 2S` 等周边 BLE 设备。
- `mdbg_ring_write`/`mdbg_tx_cb`/`loopcheck_ack` 在 dmesg 计数为 0（降噪生效），
  控制台不再刷屏；`SLP_MGR` 仍偶发（约每几秒一次）。

### 6.1 发现：Wi‑Fi“失败后堵死”的直接原因是固件 assert

用错误密码连接 `<ssid>` 做复现时，固件立即 assert（不是 status 16 连接拒绝）：

```
WCN Assert in cmd_tx.c line 3803, 0
```

assert 时 `reset_dump` 默认是 `dump`（`FLAG_WCN_USER` 未定义，`platform/Makefile`
的 `TARGET_BUILD_VARIANT=user` 条件在裁剪后的 kbuild 中不生效），所以只 dump 内存、
不复位固件；Wi‑Fi 随即失效，之后每次扫描/连接都失败，直到重启。这解释了用户最初的
“能扫描但连不上、失败一次后进入堵塞状态”。

收缩到复现条件（设备每次重启后测试，证据在
`research/2026-12-21-wcn-debug/logs/`）：

- 不触发：`iw dev wlan0 scan`（全信道 wildcard，28–35 个 BSS）、
  `iw dev wlan0 scan ssid <ssid>`、`iw dev wlan0 scan freq 2412` / `freq 5180`、
  `iw dev wlan0 scan ssid ""`、`iw dev wlan0 scan ies dd:04:00:50:f2:04`（6 字节 IE）。
- 必触发：`wpa_cli -i wlan0 scan`、`nmcli device wifi connect ...`。
- `wpa_supplicant` 日志显示触发那次 scan 带有 24 字节 extra IEs：
  `7f 0b 00 00 0a 02 00 40 40 00 00 01 20 72 00 dd 07 50 6f 9a 16 03 01 03`；
  用 `iw scan ies <同样 24 字节>` 可以稳定复现同一个 assert。
- 即 `sc23xx_scan()` -> `sc23xx_cmd_set_probe_req_ie()` 发送
  `CMD_SET_IE(PROBE_REQ, 24B)` 被固件 MARLIN3_20A_W21.15.3 拒绝并 assert；
  wpa_supplicant 的连接以一次带 extra IEs 的扫描开始，因此连接一开始就会把芯片搞死。

### 6.2 追加修复（0014、0015）

- `0014`：`sc23xx_cmd_set_probe_req_ie()` 不再把 probe request extra IEs 发给固件
  （`pr_debug` 后返回 0），让固件使用自己的 probe request 模板；不影响扫描/连接的
  SSID 列表和 assoc IEs。代价是 WPS/P2P 等扩展 IE 不再随 probe request 广播。
- `0015`：在 `drivers/net/wireless/sprdwcn/Makefile` 加 `ccflags-y += -DFLAG_WCN_USER`，
  与原厂 user 版一致：`is_reset` 默认 `WCN_ASSERT_ONLY_RESET`（1），以后若再出现
  固件 assert 会走 `wcn_reset_process`（断电复位、无巨型 dump），而不是只 dump 后卡死。
  注意该复位只是 `wcn_chip_power_off()`，mainline 暂无驱动重新初始化路径。

- 中间镜像（仅 0014/0015，2026-12-21 21:45，未刷入）：`Image` `19b92a47...`，
  `boot-v0-avb.img` `f31189e6...`，已归档为
  `artifacts/stockuboot/archive/boot-v0-avb-f31189e6.img`。
- 最终新镜像（含 0014/0015/0016，2026-12-21 22:17，内核 `#15`）：`Image` SHA-256
  `0d0ce6dd7657b3c279755f216905aed89698788b8bfcea8bf64907057196be5d`，DTB
  `caae3137...` 与 initrd `f16bafed...` 未变，`boot-v0-avb.img` SHA-256
  `ed21022f580155889b5c3fa1a5e0946261c2e6c3f0547facfef265b627896c93`（AVB 校验通过）。
  已获用户确认写入 `boot_b`（`BOOT_B WRITE VERIFIED: ed21022f...`），旧 `56bec781...`
  备份在设备 `/root/boot_b-backup-56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7.img`，
  本地归档在 `artifacts/stockuboot/archive/boot-v0-avb-56bec781.img`。

### 6.3 刷入 `ed21022f`（内核 `#15`）后的实测与 0017

- 假充电器：`upower -d` 只剩 `battery_sc27xx_fgu` 与
  `line_power_tcpm_source_psy_sc2730_pdx6xauto`；`/sys/class/power_supply/bq256xx-charger`
  仍在（`type=Unknown`，无 `online` 文件），`constant_charge_current/voltage`、
  `input_current_limit`、`status` 可用。0016 生效。
- `wpa_cli -i wlan0 scan` 返回 OK，`scan_results` 列出周边 AP，dmesg 中
  `fw assert|wcn_assert_interface` 计数 0。0014 生效（此前该命令必 assert）。
- 但 `nmcli -w 25 device wifi connect <ssid> password ...` 在
  `wpa_supplicant: Trying to associate with SSID '<ssid>'`（interface state
  inactive -> associating）时再次触发 `WCN Assert in cmd_tx.c line 3803`
  （`wcn_assert_interface 1` -> `wcn_reset_process` 断电、移除 SDIO 卡），随后
  `wpa_supplicant` 持续 `CTRL-EVENT-SCAN-FAILED ret=-19`，连接 25s 超时。
  日志：`research/2026-12-21-wcn-debug/logs/connect-assert-after-probe-fix-journal.txt`。
- 对照：`iw dev wlan0 connect <ssid> 2412 <ap-bssid-24g>`（不带 assoc IEs）
  不触发 assert；日志出现 `wlan0: connect rejected by firmware, reopening` 并
  重新下载 Wi‑Fi 固件（`connect wedge` 复位生效），`assert_count=0`。
  日志：`research/2026-12-21-wcn-debug/logs/iw-connect-without-ie.txt`。
- 结论：第二个触发点是 `sc23xx_cmd_connect()` 中
  `sc23xx_cmd_set_ie(SC23XX_IE_ASSOC_REQ, sme->ie, sme->ie_len)`；同一固件对
  assoc request 的 `CMD_SET_IE` 也会 assert。修复 `0017` 不再发送 assoc IEs
  （`CMD_CONNECT` 已携带 WPA 版本、pairwise/group cipher、AKM、SSID、BSSID，
  由固件自建 assoc 模板；`sc23xx_cmd_set_ie` 标 `__maybe_unused`）。
- 0017 新镜像（2026-12-21 22:49，内核 `#16`）：`Image` SHA-256
  `46f6eb694c91781e841ff78d2ba52bbeb0afc5c69eb8416a8de50543a980226c`，DTB
  `caae3137...`、initrd `f16bafed...` 未变，`boot-v0-avb.img` SHA-256
  `5a927ea35b3b44d596e9e90ad531f6117c994748006b175f322b02006c4f5f8d`（AVB
  校验通过）。已刷入的 `ed21022f...` 归档到
  `artifacts/stockuboot/archive/boot-v0-avb-ed21022f.img`。正在串口推送
  `/root/boot-v0-avb-fix4.img`，待用户确认写入 `boot_b` 后测试：错误密码连接应
  进入关联/4-way 阶段后失败但不再 assert，且 0009 自动重开可恢复扫描；用户提供的
  热点密码应能实际连上（密码不写入文档）。

### 6.4 刷入 0017（`5a927ea3`，#16）实测：AP 拒绝关联与 0018

- 0017 刷入后：错误密码连接不再触发固件 assert（`dmesg` 中 `fw assert|wcn_assert_interface`
  计数 0），但连接失败，wpa_supplicant 日志显示
  `Trying to associate` → `CTRL-EVENT-ASSOC-REJECT status_code=1`，重试一次
  `status_code=45` 后 `SSID-TEMP-DISABLED ... CONN_FAILED`；驱动每约 7 秒出现
  `connect rejected by firmware, reopening`（0009 的复位路径在反复重开）。
  证据：`research/2026-12-21-wcn-debug/logs/wrongpw-after-0017.txt`。
  说明完全不发 assoc IEs 时，固件生成的关联请求缺 RSN 等必要信息，AP 拒绝关联。
- 开启 wpa_supplicant MSGDUMP 抓取 assoc IEs
  （`logs/assoc-ies-hexdump.txt`）共 58 字节：
  - `30 14 ... 80 00`：RSN IE（22 字节）；
  - `7f 0b 00 00 0a 02 00 40 40 00 00 01 20`：Extended Capabilities IE（13 字节），
    与之前 24 字节 probe request extra IEs 里的字节**完全相同**；
  - `3b 15 53 51 52 53 54 73 74 75 76 77 78 79 7a 7b 7c 7d 7e 7f 80 81 82`：
    Supported Operating Classes IE（23 字节，旧固件未必认识）。
- 因而 `CMD_SET_IE` 触发 `cmd_tx.c:3803` assert 的元凶是这段 0x7f 扩展能力 IE
  （或 0x3b 等新 IE）；全量忽略又会丢 RSN 导致 AP 拒绝。`0018` 改为在
  `sc23xx_cmd_connect()` 中过滤 assoc IEs：只透传 RSN IE（0x30）和 WPA vendor IE
  （`dd ... 00:50:f2 01`），其余（0x7f、0x3b 等）全部丢弃；过滤结果（本机 RSN 22 字节）
  再经 `CMD_SET_IE(SC23XX_IE_ASSOC_REQ)` 发送，`CMD_CONNECT` 参数保持。补丁
  `0001`–`0018` 已在干净基线上顺序应用验证通过。
- 0018 新镜像（2026-12-21 23:20，内核 `#17`）：`Image` SHA-256
  `13b1984f4dc29396a6aa48a035ddf5f2772c006a9c50df3274337efb4d4c6351`，DTB
  `caae3137...`、initrd `f16bafed...` 未变，`boot-v0-avb.img` SHA-256
  `234e2b816f87555bbdde042bc9efe3b3fb715c62315f912858238f5b50c658b5`（AVB 校验通过）。
  已刷入的 `5a927ea3...`（#16）归档到 `artifacts/stockuboot/archive/boot-v0-avb-5a927ea3.img`。
  已获用户确认写入 `boot_b`（`BOOT_B WRITE VERIFIED: 234e2b81...`），旧 `5a927ea3...`
  备份到设备 `/root/boot_b-backup-5a927ea35b3b44d596e9e90ad531f6117c994748006b175f322b02006c4f5f8d.img`。
- 0018（#17）刷入后实测：
  - 错误密码：`Associated with <ap-bssid-24g>` 成功进入 4-way handshake，随后
    `4-Way Handshake failed - pre-shared key may be incorrect`（`WRONG_KEY`）；
    `fw assert|wcn_assert` 计数 0、`reopening` 计数 0。证据
    `research/2026-12-21-wcn-debug/logs/wrongpw-after-0018.txt`。
  - 正确密码（不落盘）：`Device 'wlan0' successfully activated`，`iw link` 显示
    Connected to <ssid>（2412 MHz），DHCP 得到 `<device-ip>/24`、默认路由
    `<gateway>`，`ping 223.5.5.5` 2/2 通过 0% loss；证据
    `logs/connect-real-0018.txt`（日志无密码）。
  - `nmcli device disconnect wlan0` 后 `nmcli device connect wlan0` 重连成功、再次
    ping 通过；证据 `logs/reconnect-after-0018.txt`。连接配置 `<ssid>` 被
    NetworkManager 保存用于自动重连。
  - 仍可见的轻微告警（不影响连接/上网，待查）：连接时 dmesg 有一次
    `ieee80211 phy0: command 11 status: ARG_ERROR`（command 11 = CMD_SCAN）和每次
    连接两条 `ieee80211 phy0: timeout, some RX frames lost`。
- 关机实测（0018，#17）：`sync; systemctl poweroff` 后约 4.1 秒串口断开；
  日志有 `systemd-shutdown: Syncing filesystems...`、`Powering off.`、
  `WCN BASE: marlin_shutdown start/end`、`panel-generic-dsi: Skipping ...`、
  `reboot: Power down`，无 `plymouth-poweroff` 90 秒等待、无固件 dump/蓝牙超时刷屏。
  证据 `research/2026-12-21-wcn-debug/logs/poweroff-0018.txt`。测试后设备处于关机
  状态，待用户按电源键做冷启动+自动重连验证。
- 编译速度：定位到 host-compat 每次改写 `gen-kernel-hwcaps.sh` 触发
  `kernel-hwcap.h` 重建（3572/3923 对象依赖），导致全内核重编；已在
  `apply-host-compat.sh` 中把 4 个宿主文件 mtime 归旧并修正生成头时间，0018 这轮
  实测仅 10 个 CC + 链接，1 分 18 秒（详见 `docs/macos-host-build/README.md`）。

## 7. 镜像传输与刷入记录

- 2026-12-21 21:06：`/root/boot-v0-avb-fix.img` 已通过串口传到设备并校验，本地与
  设备端 SHA-256 均为
  `56bec7813ee6c8a70358ea57074ecd7eaac9de328c3bef3ba388c10900d1eba7`（67,108,864 字节）。
  传输中途第 13 块（旧版脚本）因丢字节卡住；改进 `--resume`/读超时/握手后跳过
  已校验分块，只补传缺失块，最终 17/17 块校验通过。
- 写入 `boot_b` 前等待用户明确手动确认；刷入后用
  `/usr/local/sbin/ezpad-flash-bootb /root/boot-v0-avb-fix.img`（自动备份旧
  `boot_b` 并读回校验），随后重启实测。
