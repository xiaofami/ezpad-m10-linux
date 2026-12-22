# 2026-12-22 调制解调器调试状态

## 已确认进展

1. 内核与 DTS 适配已构建并多次实机启动：
   - `sprd_modem.c` 增加 `sprd,ums512-modem`、T618 `MECPV1.0` 镜像头解析（bootcode @0xd0/0xd4、区域表 @0x1a0、8 个区域）、`cdsp` 区域。
   - 板级 DTS 增加 `modem@4400`（reg 0x4400、aon/pmu syscon、PUBCP reset/power-domain）、`sipc` 子节点（channel 4 lte_misc、6 AT atcmd0..5、21 diag、7/8/9/18/19/20/24..31 共 14 路 seth）、`sipc-mem` 加 `shared-dma-pool`，并启用 `pmsys@800000`。
2. 内核能加载全部 modem 区域并让 `remoteproc0`（modem）进入 `running`，`pmsys` 也显示 running：
   - MECP 区域：modem 0x8b000000/0x1380000、cpcmdline 0x8af20000/0x800、deltanv 0x8af30000/0x20000、fixnv 0x8cea0000/0x100000、runnv 0x8cfa0000/0x120000、gdsp 0x89620000/0x440000、ldsp 0x89aa8000/0xb00000、cdsp 0x8dc00000/0x100000。
   - 通过 `/dev/mem` 回读确认 0x4400 写入的就是 MECP bootcode，各区域数据正确。
   - 当前 AON/PMU 寄存器回读：PMU 0x58=0x00010101、0xcc=0x0002800e、0xb0=0x0000c005、AON 0x174=0；日志确认 SIPC 已实例化（`remoteproc0:sipc: assigned reserved memory node sipc-mem@87800000`）。
3. cpcmdline：原厂由 U-Boot 的 `chosen/bootargs` 携带 CP 参数（`modem=<mode>` 后的 token 序列）。驱动已改为从 `chosen/bootargs` 提取并写入 cpcmdline 区域；实测区域内容为 `androidboot.mode=charger ltemode=lcsfb rfboard.id=0 ... androidboot.serialno=... bootcause="Charger connected"`。
4. 仍未打通：AP→CP 的 mailbox 消息有 inbox IRQ（说明硬件侧被取走），但 AP outbox 没有来自 core 2 的任何回包，`/dev/wwan*` 不出现，SIPC 频道停在未打开状态。

## 2026-12-22 17:15 实际情况更正（无需刷机）

- 第 4 次测试镜像（内核 `#22`，Image `6dfcd03e...`，打包后 `boot_b` 5dcceb64...）在
  `sprd_modem_load()` 里新增的“加载前保持复位/PMU 状态”块**并没有导致启动失败**。
- 13:34 的 `systemctl reboot` 之后平板实际进入了关机/充电模式等待状态，串口 USB gadget 没有
  立即枚举；用户长按电源后平板正常启动到 `#22`（`remoteproc0 modem running`、
  `remoteproc1 pmsys running`），网络、串口恢复，`artifacts/stockuboot/boot-v0-avb.img`
  已重新对齐为当前可启动的 `5dcceb64...`。无需 BROM 恢复。
- 当前结论：`#22` 可启动；SIPC 仍无回包（`/dev/wwan*` 不存在），下一步继续排查 CP 为何
  不响应 OPEN。PMU 复位位等改动本身不影响启动。
- 亮度：正常启动后 `backlight` 为 124/2499（偏低，来自之前保存的 0 值）。已调到 1700/2499，
  并把 `/var/lib/systemd/backlight/platform-backlight:backlight:backlight` 写成 1700 持久化。
- 主机经 Wi‑Fi ping/SSH <device-ip> 暂时不通（平板能 ping 通网关 <gateway-ip>，wlan0 已连
  <5g-ssid>）；当前通过 USB 串口 `<serial-device>` 操作终端。

## 2026-12-22 20:50 Trusty 驱动编译通过

- 主线内核 `drivers/trusty` 适配到 7.1 API 后编译通过（`build-trusty3.log`）：
  - 去掉 `trace/events/smccall.h` 依赖；
  - `trusty-log.c` 补 `panic_notifier.h`/`of_device.h`；
  - `trusty-ipc.c` 改用 `virtio_find_vqs`/`vq_info`、`class_create(name)`，补齐 `VIRTIO_ID_TRUSTY_IPC`；
  - 去掉依赖未导出符号的 `trusty-pm.o`。
- 新内核 `Image` SHA-256 `a9bd506f...`，DTB `98d5cb2f...`，已打包 `artifacts/stockuboot/boot-v0-avb.img` = `9a1e9add...`；
  `CONFIG_TRUSTY*` 与 `CONFIG_UHID=y` 均已编入 Image。
- 待刷入验证 `/dev/trusty-ipc-dev0` 是否出现、Trusty 是否初始化；随后用 `tipc_kbc.py` 调 `com.android.trusty.kernelbootcp` TA。
- 注意：串口控制台在 `printk` 级别 7 时可能被内核日志（如 ASoC）淹没，推送前先
  `echo 1 4 1 7 > /proc/sys/kernel/printk`；`/dev/cu.usbmodem14505` 是另一台 Ingenic 设备，不是本机平板。
- 实际写回旧镜像（通过 BROM 脚本，读回 SHA-256 `5dcceb64...` 完全一致），随后开机恢复 `#22`、SSH 正常。
- 首次实机启动 Trusty 版（`9a1e9add...`）失败：U-Boot 停在 Jumper 开机 Logo，串口/网络不出现。
  ramoops 拷出 `/var/lib/systemd/pstore/dmesg-ramoops-0`（已存 `dmesg-ramoops-trusty-hang.txt`），根因有两条：
  1. `trusty-log.c` 没 include `<linux/vmalloc.h>`，7.1 下 `vm_map_ram` 被当成隐式返回 `int`，
     返回的 vmalloc 指针被 `sxtw` 截断成 `0xffffffff84c00000`，`trusty_dump_logs` 立刻 Oops（空指针解引用级别）。
     已补 include，改为 3 参数 `vm_map_ram(pages, n, -1)`。
  2. `trusty-irq.c` 映射 DT 里的 `interrupt-templates` 时，`android,CustomIPI` 节点没有 irq domain
     （主线没实现原厂 `arch/arm64/kernel/smp.c` 的自定义 IPI 域），`irq_create_of_mapping` 返回 0 →
     `trusty-irq` 放弃 IRQ 13（Trusty 靠 SGI 13 通知 Linux）。已改为对 `CustomIPI` 直接构造
     GICv3 的 `irq_fwspec`（param[0]=13）映射到 SGI 13。
  3. 另外修正 `trusty-virtio.c` 的 `find_vqs` 签名（7.1 改为 `virtqueue_info` 数组）、平台驱动 `remove`
     返回值改 `void`，避免回调/ABI 不匹配。
- 新镜像：Image `bb7e1c1d...`，DTB 不变 `98d5cb2f...`，打包 `boot-v0-avb.img` = `784ecf41...`
  （初始化 pstore 时注意下次若仍挂，日志在 `/var/lib/systemd/pstore` 或 ramoops console）。

## 后续思路

- 先恢复到 803b9b04 启动并恢复 SSH/串口。
- 不用在 `sprd_modem_load()` 里碰 PMU force shutdown/deepsleep 位；如要 reset-hold，拆成最小改动（仅 reset_control_assert + corereset set，且加日志）逐项验证，避免一次改太多。
- CP 不回应 SIPC OPEN 的下一步排查方向：确认 CP 是否真正执行（读 CP 代码区/寄存器变化、内存日志）、mailbox core_id/源地址确认、是否缺 `spipe_lte` 之外的控制面（SP/pmsys 实际是否运行，不只是 rproc 报 running）、是否必须走正常（非 charger）启动参数。

## 2026-12-22 晚最终状态（整理）

- `#25` 已实机启动：Trusty 正常（`/dev/trusty-ipc-dev0`，API v2）；`verify(flags=3)` 返回
  `01 00 00 00`，TrustOS 释放 pmsys 复位，`remoteproc1:sipc: dfs channel 22: remote opened`。
- modem 核（`remoteproc0`）没有发出 SIPC OPEN，`/dev/wwan*`、`/dev/stty*` 不出现。
- 已确认的注意点：调用 TA 前在运行时禁用所有 CPU 的 `cpuidle/state1`（否则 TrustOS 的
  `msleep(50)` 可能不返回）；`l_modem` 的 vbmeta 必须在 `0x8c740000` 且表项 `maplen`
  覆盖它；CP 已启动后不要再调 `verify`，否则校验失败会使 TrustOS panic/冻结。
- `unlock`（TA cmd2，`STOP_CP(flag=0)+SEC_FIREWALL_UNLOCK_CP_DDR`）与 `verify` 的正确
  组合顺序（`insmod kbcvb.ko → unlock(空表) → verify(flags=3)`）仍待下一轮干净启动验证。
- 自动化的 `cpuidle` 禁用/vbmeta 加载与启动脚本尚未持久化；下一步优先对照 vendor 与主线
  mailbox/SIPC 配置及共享内存映射，查明 modem 不回应 SIPC OPEN 的原因。

