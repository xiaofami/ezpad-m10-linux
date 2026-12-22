# 2026-12-22 晚：Trusty 驱动、kernelbootcp TA 与 4G modem 启动进展

> 结论先行：主线内核已经能通过 Trusty 的 `com.android.trusty.kernelbootcp` 服务完成
> 5 个 modem 镜像的 AVB 校验，并让 TrustOS 释放 `pmsys`（Cortex-M4）复位、打开
> pmsys SIPC DFS 通道；**modem 核仍没有发出任何 SIPC OPEN，AT/数据/VoLTE 尚未打通**。
> 原厂 Android 仍是唯一能使用 4G/VoLTE 的系统。

## 1. 已打通的链路

```
Linux 用户态/内核
  └─ /dev/trusty-ipc-dev0 (TIPC)
       └─ com.android.trusty.kernelbootcp TA
            └─ TrustOS SMC / SEC_KBC_* (AVB2 校验 + 释放 CP 复位/内存防火墙)
                 └─ pmsys M4 (remoteproc1，SIPC DFS 通道 22 已 opened)
                 └─ modem CP (remoteproc0，尚未回 SIPC OPEN)
```

- `drivers/trusty/`、`include/linux/trusty/` 已移植到 Linux 7.1：Trusty 版本
  `sharkl5pro, Built: 20:24:59 Nov 4 2020`，API version 2（requested 3），
  `/dev/trusty-ipc-dev0` 创建成功，TIPC/virtio 在线。
- 构建 `#25`（`boot_b` 为 `784ecf41…95b5ccd`）可启动；启动后需先：
  1. 禁用所有 CPU 的 `cpuidle/state1`；
  2. 加载测试模块 `kbcvb.ko`（把 `l_modem` 的 vbmeta 写到 `0x8c740000`）；
  3. 通过 `tipc_kbc.py` 调 `verify`（cmd 0）或 `unlock`（cmd 2）。
- 5 个镜像条目 `modem / ldsp / gdsp / pm_sys / cdsp` 均已通过 TrustOS 的 AVB 校验；
  `verify` 返回 4 字节 `01 00 00 00`（rc=0）。
- 构建产物（`#25`）：`Image` `bb7e1c1de6a2d4822dff48c01980b2846fab277fc3fb444a705bf85732d1c096`，
  DTB `98d5cb2f9e73d403a0403c091a4ae7f77c628e9e1bebed05a7abe5c236c09872`，
  initrd `f16bafed2b379426fd950ec518dc62f7efb86d014c2af59978e1d88a2dcc6cbd`，
  `boot_b` `784ecf41910763c23c6b707449793e88ee011b92fe86059ac8798c99995b5ccd`。
- 调用 `verify(flags=3)` 后 pmsys 启动，日志出现
  `remoteproc1:sipc: dfs channel 22: remote opened`。

## 2. kernelbootcp 表格式（从 `modem_control` 与 TA 逆向）

- TA 端口名：`com.android.trusty.kernelbootcp`；消息为 `u32 cmd + payload`，
  响应首 `u32` 为 `cmd | 1`。
- 命令：`0 = VERIFY_ALL`、`2 = UNLOCK_DDR`（TA 内部先 `STOP_CP(flag=0)`，
  再 `SEC_FIREWALL_UNLOCK_CP_DDR`）、`4 = VERIFY_VDSP` 等。
- `VERIFY_ALL` 表大小 `0x240`，5 个 `0x70` 字节条目（modem / ldsp / gdsp / pm_sys / cdsp）：
  - `+0x00 u64 addr`、`+0x08 u32 len`、`+0x0c u32 maplen`；
  - `+0x10..+0x4f`：该分区镜像末尾 64 字节 AVB footer（`AVBf`）；
  - `+0x50..+0x6f`：去掉 `_a/_b` 后缀的分区名（如 `l_modem`）。
- 表尾：`+0x230 u32 flags`（bit0 启动 pmsys、bit1 启动 modem）、`+0x234 is_packed`、
  `+0x238 packed_offset`。
- TrustOS 会从 `addr + vbmeta_offset` 读 vbmeta。`l_modem` 的
  `vbmeta_offset = 0x1740000`，因此 `0x8c740000` 处必须有 `l_modem_a.img` 对应
  0x840 字节 vbmeta，且表项 `maplen` 需覆盖该地址（测试用 `0x1800000`）。

## 3. 已定位的坑

1. **隐式函数声明截断指针**：`trusty-log.c` 缺 `<linux/vmalloc.h>` 时
   `vm_map_ram` 按 `int` 返回，`0xffffffc0…` 被截成 `0xffffffff84c00000`，
   `trusty_dump_logs` 首次访问即 Oops。7.1 的签名是 3 参数
   `vm_map_ram(pages, n, -1)`。
2. **`android,CustomIPI` 无 IRQ domain**：主线未实现原厂自定义 IPI 域，
   `irq_create_of_mapping()` 返回 0，导致 Trusty 的 SGI 13 被忽略；改为直接构造
   GICv3 `irq_fwspec`（`param[0]=13`）映射。
3. **`trusty-virtio.c` 的 `find_vqs` 回调签名变化**：按 7.1 的
   `struct virtqueue_info[]` 适配，平台驱动 `remove` 改为 `void`。
4. **TrustOS 内部 `msleep(50)` 依赖定时器**：CPU 进入深度 `cpuidle/state1` 时
   Trusty 调用可能永不返回；调用 TA 前要禁用 `state1`。
5. **不要把 `verify`/启动测试放在 CP 已启动之后**：CP/pmsys 一旦运行可能改动
   内存中的镜像，再次校验失败会让 TrustOS `brk`/panic，表现为整机冻结，只能长按
   电源重启。每次实验从干净启动开始。

## 4. 当前阻塞与下一步

- **现象**：`remoteproc0`（modem）显示 running；`remoteproc1`（pmsys）running 且
  SIPC DFS channel 22 已 opened；但 modem 侧没有任何 SIPC OPEN，`/dev/wwan*`、`/dev/stty*`
  不出现。
- **下一步排查**：
  1. 对照 vendor `t618-sprd_mailbox_r1p2.c`、`t618-sipc.c` 与主线
     `drivers/mailbox/sprd-mailbox.c`、`drivers/rpmsg/sprd_sipc_core.c`，确认
     `mboxes=<&mailbox 2>` 的通道号、`sprd,dst=<5 2>` 的 dst/core-id 语义及 outbox
     ISR 路由是否匹配；
  2. 检查主线 SIPC/sbuf 共享内存映射是否非缓存（MU300 记录过非缓存映射是 modem
     正常工作的前提），以及 sipx 计数、sbuf 通道是否与 CP 期望一致；
  3. 若 SIPC 通道/AT 出现，再接 oFono `sprd` / `sprdmodem`（AT 口设备名以实际注册为准）；
     数据面还需补 `seth`/SIPA 等驱动；之后才谈 SIM 驻网、数据与 VoLTE。
- **持久化待办**：目前运行时手工禁用 `cpuidle/state1` 和 `insmod kbcvb.ko`；后续应把
  vbmeta 写入/加载与 Trusty 调用整合进启动流程或内核驱动，避免每次重启手敲。
- `kbcvb.ko` 的测试源码内嵌了从原厂镜像提取的 vbmeta，本仓库不收录该 blob 和 `.ko`；
  请从自有设备提取对应分区数据，详情见 `research/2026-12-22-modem-report/STATUS.md`。

## 5. 参考资料与路线对比

- **MU300（T760）**：目前最接近、已跑通数据/SMS 的路线；在 chroot 中运行 Android
  `modem_control`，由它调用 `kernelbootcp` TA。其记录的两个坑值得直接借鉴：mailbox
  队列唤醒缺陷、共享内存必须非缓存映射。
- **Jolla C2（T606，主线 7.1-rc1）**：纯主线 remoteproc + SIPC/rpmsg，不依赖本 TA
  流程，平台与启动链不同，只作驱动参考。
- **VXTux（同款 T618/UMS512）**：树内有同平台 vendor SIPC/modem/Trusty 驱动与 DTS，
  但作者只声明编译通过，未上真机验证；可用于逐项对照，不作“已验证可用”依据。
