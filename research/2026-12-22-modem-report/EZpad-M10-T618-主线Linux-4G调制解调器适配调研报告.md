# EZpad M10（Unisoc T618 / UMS512）主线 Linux 4G 调制解调器适配调研报告

> **调研日期**：2026-12-22
> **目标设备**：Jumper EZpad M10（`ums512_1h10`，T618 / UMS512，Android 11 固件 V1.1.2）
> **目标项目**：`xiaofami/ezpad-m10-linux`（主线 Linux 7.1-rc1-sprd，从 `boot_b` 启动，Debian 13 rootfs）
> **调研目标**：让 4G 数据、SMS，进而 VoLTE/通话在主线 Linux 下工作
> **调研方法**：源码级阅读社区移植项目 + 原厂 DTB 逆向节点提取 + 内核配置项比对

---

## 0. 结论摘要

**核心结论：这件事现在有明确可行的技术路径，不再是"无从下手"。**

1. 你的仓库 `docs/PROJECT_STATUS.md` 里写的"主线无 Unisoc modem/CP 驱动、没有先例、工作量极大"这一判断，在 2025–2026 年已经被三个社区项目推翻：

   | 项目 | 平台 | 内核 | 已达成 |
   |---|---|---|---|
   | **Jolla C2**（手机） | T606 / UMS9230 | 7.1-rc1 | 4G 数据、SMS、后期**收发电话可用** |
   | **MU300 / ZTE F50**（5G 路由） | T760 / UMS9620 | 6.18 / 7.3 | 数据、SMS、AT 全通；明确不支持语音 |
   | **VXTux / Advan Tab VX Lite T1030** | **T618 / UMS512（与你同款）** | 6.18.52 | `seth`、`ims_bridge`、SIPC/Modem 共 12 个 vendor 驱动已移植入树 |

2. 展锐集成 modem 不是 USB 网卡，而是一颗独立 CP。Linux 侧需要三件东西：**内核驱动栈（SIPC/SPIPE/SIPA/seth/modem_loader）+ 厂商固件 blob + 用户态协议栈（oFono 的 `sprd` 插件）**。ModemManager 在这条路上目前不可用。固件加载既可走 MU300 的 Android chroot 方案，也可用 Linux 原生 loader 直接加载 blob（见 4.5 节）。

3. 你设备的原厂 DTB 里 modem 节点是**齐全的**（`sipc-lte`、`spipe_lte`、`stty_lte`、`sipx_lte`、`seth@0..13`、`cp-mem@89600000`），缺的是把它们接进主线设备树并启用对应驱动。

4. **建议路线**：数据 + SMS 为第一阶段目标（高可行性），通话/VoLTE 为第二阶段（依赖 IMS bridge 适配，有同平台先例但未在真机验证）。

5. **纯 Linux 加载固件 blob 比预想的乐观**（补充调研）：MU300 FINDINGS §5 证实"290 秒断电"只是 CP 未加载的连锁反应，CP 加载成功后看门狗自动解除；`sprd_modem_loader` 的 `current->comm == "modem_control"` 检查可用 `prctl(PR_SET_NAME)` 绕过。因此可以写 Linux 原生 loader 直接调 `/dev/modem` ioctl 加载 blob，省掉整套 Android chroot（约 135–185 MiB RAM）。详见 4.4–4.6 节。

6. **用户态选型**（补充调研）：不必换发行版——Debian 13 官方源直接有 `task-phosh-desktop` / `phosh-full`，装完即得触摸 UI（Phosh），内核/驱动/修复全保留；postmarketOS 官方 Wiki 有 UMS512 SoC 支持页且已切 systemd/推通用主线内核，是更"移动原生"的备选。Halium 系（Ubuntu Touch/Droidian）与主线内核路线冲突，不推荐。详见第 8 节。

7. **GPU 与多媒体**（补充调研）：Mali-G52 MP2 + Panfrost 跑 Wayland 没问题（PineTab2 同款 GPU + Mobian Plasma Mobile 是实机先例，Mali-G52 通过 GLES 3.1 一致性认证），性能接近安卓厂商驱动；但 **VDSP 视频硬解驱动只存在于 Android vendor 内核，主线缺失**，1080p 靠 CPU 软解、4K 别指望。VDSP 源码公开且完整（GPL），可移植不需逆向，详见第 9–10 节。

---

## 1. 现状与问题定义

### 1.1 仓库当前状态

`xiaofami/ezpad-m10-linux` 当前已验证：显示、触摸、Wi-Fi 2.4/5 GHz、蓝牙、扬声器、音量/电源键、电池充电、GPU、关机、离线充电。蜂窝网络在 README 与 `PROJECT_STATUS.md` 中均明确标注为"未完成"：

- 原厂 DTB 有 `sipc-lte`、`spipe_lte`、`cp-mem@89600000` 等基带通道；
- 原厂 Android 支持 SIM/VoLTE/4G；
- 主线内核无 Unisoc modem/CP 驱动与 Linux 通话/IMS 栈。

`PROJECT_STATUS.md` 中的硬件记录还给出了更细的线索：

- 本机存在 `seth_lte*` 网卡、`l_modem*` 固件；
- IMS/VoLTE 由 Android 侧实现；
- 固件分区含 `l_modem`、`pm_sys`、`l_ldsp`、`l_gdsp`、`l_agdsp`、`l_cdsp`；
- 保留内存列表含 `sipc`、`sensorhub`、`audiodsp`、`cp`、`iq`、`sml`、`tos`。

### 1.2 为什么"主线没有驱动"——架构上的坎

展锐 T618 的蜂窝子系统是**集成 CP（Communication Processor）**，不是挂在外面的 USB modem：

```
应用处理器（AP，跑 Linux）
        │
        ├── SIPC  : 共享内存 IPC（sipc-lte，8 MiB smem）
        ├── SPIPE  : 管道通道（spipe_lte / stty_lte / sdiag_lte）
        ├── SIPX   : 数据报通道（sipx_lte）
        ├── SETH   : 虚拟以太网（seth0..seth13，承载 IP 数据）
        └── Trusty/TEE : 固件加载与鉴权
        │
通信处理器（CP，跑 modem firmware）
        ├── PM / PS / CH / PHY 多镜像
        └── AT、RIL、IMS/VoLTE 协议栈在 CP 侧
```

因此"让 modem 工作"不是一个驱动问题，而是**三层同时就位**：

| 层 | 缺什么 | 来源 |
|---|---|---|
| 内核 | SIPC/SPIPE/SIPA/seth/modem_loader/ims_bridge 驱动 + DTS 节点 | 厂商 BSP（GPL 部分）/ 社区移植 |
| 固件 | `l_modem*`、`pm_sys*`、NV/校准（`persist`/`prodnv`） | 从本机 Android 提取 |
| 用户态 | `modem_control`（启动 CP）+ oFono `sprd` 插件（AT 栈） | 从 Android 提取 / 社区分支 |

### 1.3 关键认知修正

- **修正 1**：不是"没有先例"。Jolla C2 用的 **7.1-rc1** 与你基线相同，且已完成主线 bring-up。
- **修正 2**：不是"必须从零写驱动"。MU300 已把完整 out-of-tree 模块栈开源在 `upstream/modules/sprd_modem/`，VXTux 已把同平台 `seth`/`ims_bridge` 移进内核树。
- **修正 3**：Linux 侧并不"重启整个 modem 协议栈"。CP 里的 radio 协议照跑，Linux 只是通过 AT/SIPC 控制它——MU300 的做法是**在 Linux 的 chroot 里直接运行 Android 的 `modem_control`**。

---

## 2. 硬件 / 固件架构分析

### 2.1 原厂 DTB 中的 modem 节点（实测提取）

从 `reference/stock-dts/dtb_real.dtb.dts` 提取的关键节点如下（数值为反编译后的原始值，`dst = <5>` 即 CP 目标 ID，与 MU300 日志 `smsg_recv, dst=5, chan=120` 一致）：

```dts
/* 行 3541–3555：SIPC 控制器，LTE 用 8 MiB 共享内存 */
sprd-sipc {
        compatible = "sprd,sipc";
        sipc@87800000 {
                sprd,name = "sipc-lte";
                sprd,dst = <0x5 0x2>;
                sprd,smem-info = <0x87800000 0x87800000 0x00800000>;
        };
        sipc@d000 {
                sprd,name = "sipc-pmsys";
                sprd,dst = <0x6 0x1 0x6>;
                sprd,smem-info = <0x0dc00 0x2000bc00 0x00002000
                                  0x88000000 0x18000000 0x00040000>;
        };
};

/* 行 3556–3615：SPIPE 通道，注意 stty_lte 是 AT 通道 */
sprd-spipe {
        compatible = "sprd,spipe";
        spipe@3 {                      /* 数据管道 */
                sprd,name = "spipe_lte";
                sprd,dst = <0x5>;
                sprd,channel = <0x4>;
                sprd,ringnr = <0xf>;
                sprd,size-rxbuf = <0x1000>;
                sprd,size-txbuf = <0x1000>;
        };
        spipe@4 {                      /* 诊断 */
                sprd,name = "sdiag_lte";
                sprd,dst = <0x5>;
                sprd,channel = <0x15>;
                sprd,ringnr = <0x1>;
        };
        spipe@5 {                      /* AT 串口：对应 Linux 的 /dev/stty_nr1 */
                sprd,name = "stty_lte";
                sprd,dst = <0x5>;
                sprd,channel = <0x6>;
                sprd,ringnr = <0x20>;
                sprd,size-rxbuf = <0x800>;
                sprd,size-txbuf = <0x800>;
        };
        ...
};

/* 行 3626–3634：SIPX */
sprd-sipx {
        compatible = "sprd,sipx";
        sprd,name = "sipx_lte";
        sprd,dst = <0x5>;
        sprd,dl-pool = <0x800>;  sprd,dl-ack-pool = <0x40>;
        sprd,ul-pool = <0x800>;  sprd,ul-ack-pool = <0x400>;
};

/* 行 3635+：SETH 虚拟网卡，共 14 路 */
seth@0 {
        compatible = "sprd,seth";
        sprd,dst = <0x5>;
        sprd,channel = <0x7>;
        sprd,blknum = <0x100>;
};
/* ... seth@1 .. seth@13 */

/* 行 4888–4903：保留内存 */
reserved-memory {
        sipc-mem@87800000 {
                reg = <0x0 0x87800000 0x0 0x00800000>;   /* 8 MiB SIPC 共享内存 */
        };
        cp-mem@89600000 {
                reg = <0x0 0x89600000 0x0 0x04900000>;   /* 约 73 MiB CP 运行内存 */
        };
};

/* 行 5573–5607：aliases */
aliases {
        sipc0 = "/sprd-sipc/sipc@87800000";
        sipc1 = "/sprd-sipc/sipc@d000";
        seth_ch7  = "/seth@0"; ... seth_ch31 = "/seth@13";
        smem_reserved = "/reserved-memory/sipc-mem@87800000";
        cp_reserved   = "/reserved-memory/cp-mem@89600000";
};
```

**结论**：节点结构完整。主线 DTS 需要补齐的是 `sprd-sipc`、`sprd-spipe`、`sprd-sipx`、`seth@*`、`reserved-memory` 中 cp/sipc 段，以及对应 mailbox / 中断 / phandle 引用。

### 2.2 固件与分区

从原厂 DTB 的分区表（行 4852）可见：

```
vbmeta, socko, odmko, boot, dtbo, l_modem, pm_sys, l_ldsp, l_gdsp, l_agdsp, l_cdsp
```

MU300 从 Android 提取的 modem 相关文件清单（`android-vendor/subset-files.txt`）可直接借鉴：

```
vendor/bin/modem_control          # 启动/控制 CP 的核心二进制
vendor/bin/cp_diskserver
vendor/etc/modem_cp_info.xml
vendor/etc/modem_sp_info.xml
vendor/etc/modem_ch_info.xml
vendor/etc/cp_dump_info.xml
```

**必须备份、且绝不能提交进仓库**：`persist`、`prodnv`（含 IMEI、射频校准）。这类分区一旦丢失，无法通过通用固件包恢复。

### 2.3 启动链路（来自 MU300 实测）

```
Linux 启动
  → 内核模块创建 /dev/modem、/dev/pmsys、/dev/stty_nr*
  → chroot 到 Android 文件系统
  → 运行 vendor/bin/modem_control
       → 通过 Trusty/TEE 加载 pm_sys / modem / CH 镜像进 cp-mem
  → CP 起来，AT 通道 /dev/stty_nr1 可用
  → 检测 AT+CGATT? == 1（分组域附着）
  → insmod sipa-dele.ko（SIPA delegate，应答 channel-120 请求）
  → PDP 上下文激活，seth 网卡出数据
```

MU300 的注释明确指出两个关键时序陷阱：

- **PM 协处理器看门狗**：没有 Android 的 `modem_control`，板子会在开机约 290 秒后断电；
- **SIPA delegate 时机**：过早 `insmod sipa_dele.ko` 会因 channel-120 握手未就绪而永久 hang，或触发 CFI panic；且该模块 `[permanent]` 无法卸载重试。必须以 `AT+CGATT?` 返回 `1` 为准。

---

## 3. 社区先例深度对比

### 3.1 Jolla C2 —— 最接近目标场景（手机 + 通话）

| 项目 | 内容 |
|---|---|
| 平台 | Unisoc Tiger T606 / UMS9230（QoqirL6） |
| 内核 | 7.1-rc1（`linux-postmarketos-unisoc-ums9230`，Nura pmaports） |
| 用户态 | **oFono 改造版**：`github.com/affenull2345/ofono` 的 `unisoc` 分支 |
| 官方说明 | Nura Wiki 明确："ModemManager is not supported yet" |
| 通话 | 早期版本受网络制式切换限制；后期镜像 incoming/outgoing calls 均可用 |
| 架构 | FOSDEM 2026 幻灯片给出框图：`Modem firmware → sipc → oFono`，主线子系统含 remoteproc |

**oFono `sprd` 插件关键实现**（`ofono/plugins/sprd.c`，612 行，已逐行核对）：

```c
/* 通过 tty 打开 AT 通道 —— 就是 SIPc 暴露出来的 stty_lte */
static GAtChat *open_device(struct ofono_modem *modem, const char *key)
{
        const char *device = ofono_modem_get_string(modem, key);   /* "AT" */
        GIOChannel *channel = g_at_tty_open(device, NULL);
        ...
}

static int sprd_enable(struct ofono_modem *modem)
{
        data->at = open_device(modem, "AT");
        g_at_chat_send(data->at, "ATE0Q0V1", ...);
        g_at_chat_send(data->at, "AT+CMEE=1", ...);
        g_at_chat_send(data->at, "AT+CGPIAF=1", ...);
        g_at_chat_send(data->at, "AT+SMMSWAP=0", ...);
        return -EINPROGRESS;
}

/* 上下线用展锐私有命令 */
online   ? "AT+SFUN=4" : "AT+SFUN=5"
disable  : "AT+SFUN=5"
identity : "AT+CGSN"、"AT+SGMR=0,0,2"

/* 注册的能力（决定你能用什么） */
ofono_devinfo_create       (..., "atmodem", data->at);
ofono_sim_create           (..., "atmodem", data->at);
ofono_voicecall_create     (..., "atmodem", data->at);   /* 通话 */
ofono_ussd_create          (..., "atmodem", data->at);
ofono_sms_create           (..., "atmodem", data->at);
ofono_radio_settings_create(..., "sprdmodem", data->at);
ofono_netreg_create        (..., "atmodem", data->at);
ofono_gprs_create          (..., "atmodem", data->at);
ofono_gprs_context_create  (..., "sprdmodem", data->at);  /* 数据拨号 */
```

**对你的意义**：`sprd.c` 就是一份"需要哪些 AT 命令"的完整清单。T618 属 SharkL5 平台，私有命令集可能与 T606 不同，需在真机上逐条验证 `AT+SGMR`、`AT+SFUN` 是否存在。

#### 3.1.1 硬件配置（补充调研）

| 项目 | 规格 |
|---|---|
| 平台 | Unisoc Tiger T606 / UMS9230（QoqirL6），8 核 2×A75 + 6×A55 |
| 内存 / 存储 | 8 GB RAM + 128 GB（microSD 扩展） |
| 屏幕 | 6.52" IPS LCD，720×1600 |
| 电池 | 4000 mAh |
| 发布 / 系统 | 2024 年，Sailfish OS 5.0（可选 Android 应用支持，API 33） |
| 主线状态 | 内核 **7.1-rc1**（与 EZpad M10 基线相同）；显示/触摸/存储/电池/蓝牙 Works；Wi-Fi/音频/相机/通话/短信/移动数据 Partial；GPS/USB Host Broken；无 FOSS bootloader |

#### 3.1.2 modem 完整驱动链路（补充调研，FOSDEM 2026 幻灯片 + 源码核对）

Jolla C2 的路线与 MU300 的"chroot 跑 Android `modem_control`"**完全不同**：它用主线 remoteproc 加载从 Android 提取的 firmware，是新写的 SIPC/rpmsg 驱动打通通道，正好是"纯 Linux 加载 blob"路线的真实实例。

```
Linux 内核（7.1-rc1）
  ├─ remoteproc   ← 加载 modem firmware（从 Android 提取的 blob）
  ├─ SIPC/rpmsg   ← 新写驱动，共享内存 ring buffer（字符型 + 包型）
  │    └─ 暴露 AT 字符设备 + 数据通道
  └─ PMSYS(Cortex-M33) ← 管理 PMIC 看门狗（"watchdog on command"）
用户态（Sailfish OS，libhybris 带 Android vendor HAL）
  └─ oFono（unisoc 分支）：plugins/sprd.c + drivers/sprdmodem/ + atmodem
UI：Phosh / Plasma Mobile / Sailfish UI
```

**固件加载**：modem 硬件是 SoC 内 **Cortex-R5（PUBCP）+ 两颗 TeakLite4 DSP**（GSM DSP + LTE DSP）。主线 remoteproc 加载 Android firmware，通过 SIPC 共享内存 ring buffer 通信；作者新写了 rpmsg 驱动。PMSYS（Cortex-M33，sensor hub）负责 PMIC 看门狗——需要"watchdog on command"，还会拦截 AP watchdog 触发 crash dump。另有开源 CP firmware 原型项目 `codeberg.org/affenull2345/opencp`。

**4G 数据：PDP 激活序列**（`drivers/sprdmodem/gprs-context.c`）：

```
AT+CGDCONT=<cid>,"IP"(或"IPV6"/"IPV4V6"),"<APN>"   # 设置 PDP 上下文
AT+CGPCO=0,"<user>","<pass>",<auth>,<cid>          # 鉴权（展锐私有）
AT+CGACT=1,<cid>                                    # 激活上下文
AT+CGDATA="M-IP",<cid>                              # 进入数据模式（"M-IP" 展锐私有）
AT+CGCONTRDP=<cid>                                  # 查询 IP/网关/DNS（展锐私有扩展）
```

解析 `+CGCONTRDP:` 得到 IPv4/IPv6 地址、网关、DNS 后，用 `ofono_modem_get_string(modem, "NetworkInterface%d")` 取接口名并 `ofono_gprs_context_set_interface()`——**oFono 只管控制面，数据面由内核 netdev（seth/IPA 类）承担**，NetworkManager/connman 接管路由 DNS。这与第 2 章、4.2 节的 SIPA/seth 分析吻合。

**通话与网络模式**：

- 通话：`ofono_voicecall_create(modem, OFONO_VENDOR_SPRD, "atmodem", data->at)`，标准 ATD/ATA/ATH 由 oFono voicecall API 统一暴露给 UI。
- 网络模式：`drivers/sprdmodem/radio-settings.c` 用 **`AT+SPTESTMODE?`** 查询、**`AT+SPTESTMODE=<val0>,<val1>`** 设置，对应 2G-only / prefer-3G / prefer-4G 切换（正是 Sailfish 论坛所说的"制式切换"）。

**对你项目的可借鉴点**：

| Jolla C2 做法 | EZpad M10 适用性 |
|---|---|
| remoteproc 加载 Android firmware | ⚠️ 需确认 UMS512 的 remoteproc 驱动是否已在 7.1 主线 |
| SIPC/rpmsg → AT tty | ✅ 机制通用，MU300 的 `sprd-sipc` 补丁栈可参考 |
| oFono `sprd` + `sprdmodem` 插件 | ✅ **直接可用**（纯用户态），编译 `unisoc` 分支即可 |
| `AT+SFUN` / `AT+CGDATA="M-IP"` / `AT+CGCONTRDP` | ✅ 展锐通用 AT 扩展，大概率同样适用于 T618 的 CP |
| PMSYS 看门狗管理 | ⚠️ 对应 MU300 的 290 秒断电问题，Jolla 用 PMSYS remoteproc 解决 |

### 3.2 MU300 / ZTE F50 —— 完整内核模块栈（可移植性最高）

| 项目 | 内容 |
|---|---|
| 平台 | Unisoc T760 / UMS9620 |
| 内核 | 主线 6.18.67 / 7.3.1，verified 真机；7.x 曾实测移动数据 18.7 MB/s |
| 模块栈 | `upstream/modules/sprd_modem/`（out-of-tree） |
| 结果 | 数据上下行、SMS、AT、5G NSA 注册；语音不支持 |

**`upstream/modules/sprd_modem/` 目录结构**（这就是一份现成的移植蓝图）：

```
Kbuild / kinclude
mailbox/            邮箱（AP↔CP 中断）
misc/               杂项
modem_loader/       CP 固件加载器 → /dev/modem（sprd_modem_loader.c，1436 行）
power_manager/      电源管理
seth/               虚拟以太网网卡（seth.c）
sipa_sys/           SIPA 系统层
sipa_v3/            SIPA v3 数据面
sipa_delegate/      SIPA 委托（channel-120 握手，下行关键）
sipc/               SIPC 核心
sipc_virt_bus/      SIPC 虚拟总线（sprd-sipc-virt-bus.c）
trusty/             TEE 加载通道
```

`sprd_modem_loader.c` 提供字符设备 `/dev/modem`，ioctl 包括 `MODEM_START_CMD`、`MODEM_STOP_CMD`、`MODEM_GET_LOAD_INFO_CMD`、`MODEM_READ_ALL_MEM` 等，并按 v2/v3/v4 modem 结构（PM/PS/CH/PHY 镜像）分别处理。

**内核配置项（从 MU300 `kernel/linux.config` 提取，可直接作为你的 .config 参考）**：

```ini
CONFIG_SPRD_CORE_CTL=y
CONFIG_SPRD_SIP_FW=m
CONFIG_SPRD_SIPC_SETH=m
CONFIG_SPRD_NET_HELPER=m
CONFIG_SPRD_IMS_BRIDGE=m
CONFIG_SPRD_IMS_BRIDGE_TRANSIT=m
CONFIG_SPRD_IPA_SYS=m
CONFIG_SPRD_IPA_V3=m
CONFIG_SPRD_IPA_ETH=m
CONFIG_SPRD_IPA_USB=m
CONFIG_SPRD_IPA_DELEGATE=m
CONFIG_USB_NET_QMI_WWAN=m
```

MU300 还维护了一份 `parity-5.4.txt`，逐项追踪 vendor 5.4 与主线 6.18/7.3 的能力对等性，并用 `check-parity.py` 在构建时强制检查——这套工程方法非常值得你的项目借鉴。

### 3.3 VXTux —— 同平台 UMS512/T618（最高参考价值，但多为编译验证）

| 项目 | 内容 |
|---|---|
| 仓库 | `github.com/archanaberry/advan-vxtux-6.18.52` |
| 设备 | Advan Tab VX Lite T1030，**SoC 同为 UMS512 / T618** |
| 内核 | 6.18.52-VXTux-UMS512 |
| 相关驱动 | `drivers/soc/sprd/sipc/seth.c`（Tier A）、`net/ims_bridge/`、SIPC/Modem 共 12 个 vendor 可行匹配 |
| donor | `cdpkp/android_kernel_tree_samsung_t618`（Samsung Tab A8，同 SoC，67 个 vendor 文件逐字节一致）、`iscle/android_kernel_unisoc_ums512`、`Bocchi-The-Dev/kernel_unisoc-5.4`、`marohinmark/kernel_ums512_5.4` 等 |
| 逆向资料 | `donors/ghidra_out/`、`docs/DRIVERS_VENDOR_CROSSCHECK.md`、`docs/MASTER.md` |
| 限制 | 多数驱动只验证到 **DTB/模块编译通过**，尚未在真机 `insmod`/boot（README 自己反复声明"belum boot/insmod di hardware"） |

**对你的意义**：这是唯一和你**完全同 SoC** 的内核源码库。即使不能直接启动，`seth.c`、`ims_bridge/`、SIPC 节点写法和 donor 的 5.4 vendor 源码都是现成的移植素材。

### 3.4 三者对比

| 维度 | Jolla C2 | MU300 | VXTux |
|---|---|---|---|
| SoC | T606/UMS9230 | T760/UMS9620 | **T618/UMS512（同款）** |
| 内核 | 7.1-rc1（同款） | 6.18/7.3 | 6.18.52 |
| 数据 | ✅ | ✅（18.7 MB/s） | ⚠️ 编译验证 |
| SMS | ✅ | ✅ | 未提及 |
| 通话 | ✅（后期） | ❌ 明确不支持 | 未验证 |
| 用户态 | oFono sprd | Android vendor + 自研脚本 | 未落地 |
| 可复用资产 | `sprd.c` AT 清单 | 全套 out-of-tree 模块 + 启动脚本 | 同平台驱动源码 |

---

## 4. 详细技术路径

### 4.1 第一阶段：让 AT 通道活起来（数据 + SMS 的前置条件）

**步骤 1：补齐内核驱动与 DTS**

1. 在 `dts/ums512-ezpad-m10.dts` 中按第 2.1 节补入 `sprd-sipc`、`sprd-spipe`、`sprd-sipx`、`seth@*`、`reserved-memory` 的 `sipc-mem`/`cp-mem` 段。
2. 启用配置：`CONFIG_SPRD_SIPC*`、`CONFIG_SPRD_SIPA*`、`CONFIG_SPRD_IPA*`、`CONFIG_SPRD_SIP_FW`、`CONFIG_SPRD_SETH`、`CONFIG_SPRD_MUX`/mailbox、`CONFIG_SERIAL_SPRD`（若主线有）。
3. 从 MU300 `upstream/modules/sprd_modem/` 挑选模块作为 out-of-tree 起步：`sipc/`、`sipc_virt_bus/`、`mailbox/`、`modem_loader/`、`seth/`、`sipa_sys/`、`sipa_v3/`、`sipa_delegate/`、`trusty/`、`power_manager/`。7.1 内核 API 与 6.18/7.3 的差异用兼容头解决（MU300 用 `mu300_compat.h` + `linux/of_gpio.h` shim）。
4. 验证标准：`/dev/modem`、`/dev/pmsys`、`/dev/stty_nr1` 出现；`dmesg` 有 `sprd-sipc`、`sbuf ready` 类日志。

**步骤 2：从 Android 提取固件与厂商二进制**

- 用配套仓库 `xiaofami/ezpad-m10-root` 的方法提取 `/vendor/bin/modem_control`、`/vendor/bin/cp_diskserver`、`/vendor/etc/modem_*_info.xml`、`/vendor/etc/cp_dump_info.xml`。
- 确认 `l_modem*`、`pm_sys*` 分区可读；**备份 `persist`/`prodnv`**。
- 参照 MU300 `android-vendor/subset-files.txt` 与 `extract_subset.py` 的提取脚本。

**步骤 3：chroot 启动 CP**

参照 MU300 `rootfs/overlay/opt/mu300/bin/android-vendor-start`：

- 把 Android 文件系统放到 `/opt/mu300/android`；
- bind mount `/dev`、`/proc`、`/sys`、`/dev/__properties__`（Android property area，约 85 MiB，**必须用 bind mount 而不是复制**，否则 tmpfs 上会变成空文件导致 `modem_control` 失败）；
- 建立 eMMC `by-name` 分区符号链接；
- 以 uid 1000 运行 `modem_control`；
- 等待 `/dev/modem` 或 `/dev/pmsys` 出现后再启动 daemon。

**步骤 4：AT 握手验证**

```
AT            → OK
AT+CGMI       → 厂商标识
AT+CGSN       → IMEI
AT+CPIN?      → READY
AT+CCID       → ICCID
AT+CSQ        → 信号强度
AT+COPS?      → 注册运营商
AT+CGATT?     → 1（分组域附着）
```

AT 设备节点预计为 `/dev/stty_nr1`，对应原厂 DTB 的 `stty_lte`（`dst=5, channel=6`），与 MU300 脚本中 `/dev/stty_nr1` 的命名一致。

### 4.2 第二阶段：数据面打通

**SIPA delegate 的 channel-120 握手**

MU300 `sipa-dele-start` 脚本揭示了最容易踩的坑：

- modem 在 sending 任何下行数据前，通过 SIPC `dst=5, chan=120` 向 AP 请求许可；
- AP 侧 `sipa_dele` 应答 `SIPA_RM_RES_CONS_WWAN_DL` 后才放行；
- 不应答的现象：拨号成功、地址正确，但 `rx_packets` 始终为 0；
- **必须在 `AT+CGATT?` 返回 1 之后再 `insmod sipa_dele.ko`**；
- 过早加载 → `smsg_ch_open(dst, chan, -1)` 永久等待或线程退出；过晚（PDP 已激活）→ 可复现的 CFI panic；模块 `[permanent]` 不能卸载重试。

建议直接移植 MU300 的 `sipa-dele-start` 逻辑（等待 `AT+CGATT?`、检查 sysfs `sipa_dele_wait`、再加载）。

**用户态选择**

- **首选**：编译 `affenull2345/ofono` 的 `unisoc` 分支。它已经把 SIM、SMS、GPRS context、netreg、radio settings 都按展锐 AT 命令接好了，只需把 modem 配置里的 `AT` 设备指向 `/dev/stty_nr1`。
- 备选：先用 MU300 的 `mu300-at` 工具手工验证 AT，再用 ModemManager 的 `AT` 驱动尝试裸拨号（`ATD*99#`）。但 Jolla C2 明确说 ModemManager 不支持，不要在这条路上耗太久。
- 拨号与路由：成功后会出现 `seth`/`sipa_eth0` 类网卡，用 NetworkManager 管理即可。

### 4.3 第三阶段：通话 / VoLTE

这是最难的一块，但**不是没有先例**：

- Jolla C2 已经实现收发电话，依赖 oFono `sprd` 插件里的 `ofono_voicecall_create()` 与 `ofono_radio_settings_create(..., "sprdmodem", ...)`；
- VXTux 在**同平台 UMS512** 上有 `net/ims_bridge/` 驱动（其 README 把它列为 Tier A、vendor 129 个模块中的 `ims_bridge` 一项）；
- MU300 的 `.config` 里有 `CONFIG_SPRD_IMS_BRIDGE=m` 与 `CONFIG_SPRD_IMS_BRIDGE_TRANSIT=m`，但该项目明确说语音不支持——说明 IMS bridge 模块本身可以编译加载，缺的是用户态 IMS/VolTE 控制。

**实施建议**：

1. 先移植 `net/ims_bridge/`（`drivers/soc/sprd/sipc/` 相关依赖一并带上），确保模块能 probe；
2. 在 oFono `sprd.c` 基础上补齐 VoLTE 相关 AT 命令与 IMS 注册状态上报；
3. 逐项验证：`AT+CFGATT`、IMS 注册 URI、VoLTE 开关命令是否存在于 T618 的 CP；
4. 预期：这一阶段可能因为 T618 的 CP 固件 AT 命令集与 T606 不同而需要大量适配，建议作为 stretch goal。

---

### 4.4 Android 依赖的真相：需要拉起整个系统吗

**结论：不需要启动完整 Android（zygote / framework / UI / APK 一个都不跑），但目前社区项目也都没做到"零 Android 依赖"——它们借的是 Android 的 vendor 运行时。**

MU300 的 `wiki/Hardware-Notes.md` 原文：

> The modem and a power-management co-processor are started by Android's own `modem_control` program, which checks its own process name and expects Android's surroundings. Linux runs it, with `refnotify` and `cp_diskserver`, in a **small Android sandbox (a chroot)** with Android's libraries copied from **your** device.

它实际跑的只有三个 daemon：`modem_control`、`refnotify`、`cp_diskserver`。chroot 目录 `/opt/mu300/android` 里只有 `/vendor`、`/system`、`/apex/com.android.runtime/lib64/bionic`、`/dev-properties`，加上 bind 进来的 `/dev`、`/proc`、`/sys`。环境变量 `LD_LIBRARY_PATH=/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64`。以 Android 的 uid 1000（或专用 `mu300vnd` 账号）运行，只保留 `chown,block_suspend` / `sys_time` 等极少数 capability。

MU300 FINDINGS §5 记录的五条 chroot 需求（每条都是踩坑得来的）：

1. 从运行中的 Android 复制 `/dev/__properties__`，让 property 读取可用；
2. 建立 `/dev/block/by-name` 链接并套用 Android 节点所有权（`ueventd.rc` + vendor `init*.rc`），因为 daemon 会降到 uid system (1000)；
3. bind-mount 一份带 `androidboot.slot_suffix=_a` 的 `/proc/cmdline` 副本，让它加载 `_a` modem 镜像；
4. **直接 exec 二进制**——`sprd_modem_loader` 拒绝所有 ioctl/write，除非 `current->comm` 恰好是 `modem_control`；
5. 给 liblog 提供 sink（`tools/logdw` 监听 `/dev/socket/logdw`），否则 daemon 日志消失。

Jolla C2 则不同：Sailfish OS 本身就是 libhybris 架构，天然带 Android vendor HAL；主线移植中 oFono `sprd` 插件通过 AT tty 控制 modem，底层 HAL 仍来自 Android。

### 4.5 纯 Linux 加载固件 blob 路线（补充调研，推荐优先验证）

用户澄清的目标定义是：**不跑 Android 系统，但允许用 Linux 加载厂商固件 blob**。这个定义下的难度远低于"完全不用厂商二进制"。

**决定性发现（MU300 FINDINGS §5）**：

- "290 秒断电"的根因是 PM 协处理器（CM4）自己的看门狗；内核 `sprd_pmic_wdt` 通过 SIPC sbuf 发送 `watchdog rstoff` 解除它，**而那条 sbuf 通道只有在 CP 被重新加载后才就绪**。也就是说，**看门狗不是独立难题，而是 CP 未加载的连锁反应——CP 一旦加载成功，`sprd-pmic-wdt: sbuf ready for pmic wdt init!`，断电问题自动消失**。
- `modem_control` 的核心动作只是"受信任的发起者"：读 properties → 读 by-name 分区 → 通过 Trusty 的 `kernelbootcp` TA 调内核 `sprd_modem_loader` 的 ioctl（`kbc_verify_all_avb2()`、`SEC_KBC_START_CP()`）。
- **内核 `sprd_modem_loader` 的 `current->comm == "modem_control"` 检查可以用 `prctl(PR_SET_NAME, "modem_control")` 在 Linux 原生程序里绕过**——这是纯 Linux 路线的关键突破口。

**最小工作清单**：

| 侧 | 要做什么 | 来源 |
|---|---|---|
| 内核 | `sprd_modem_loader` + `trusty` + `sipc/sbuf` + `sprd_pmic_wdt` + SIPC/SIPA/seth | MU300 `upstream/modules/sprd_modem/` 现成 |
| 用户态 | Linux 程序：`prctl` 改名 → 读 `l_modem`/`pm_sys` blob → 调 `/dev/modem` ioctl | 自己写（C，几百行） |
| 用户态 | AT 通道 `/dev/stty_nr1` + oFono `sprd` 插件 | 现成 |
| 可省略 | bionic linker、`/dev/__properties__`、liblog、uid 1000、by-name 所有权 | **全部不需要** |

**修正后的资源估算**（假设 AI 有真机在环；无真机则时间 ×2–3）：

| 阶段 | token | AI 连续工作时间 |
|---|---:|---:|
| 内核栈移植到 7.1-rc1 | 30万–80万 | 5–10 天 |
| 原生 loader 程序（含 `prctl` 绕过、读分区、ioctl） | 10万–30万 | 2–5 天 |
| Trusty/AVB 联调 + 真机迭代 | 30万–100万 | 2–5 周 |
| AT/SIPA/数据集成 | 30万–100万 | 2–6 周 |
| **合计** | **约 100万–310万** | **约 5–12 周** |

**推荐的验证顺序（最省 token）**：

1. **短生命周期试验**：开机时跑一次原版 `modem_control`（最小 chroot），加载完 CP 就退出，确认 CP 能保持、看门狗不触发。这是整个路线的地基验证，几乎零风险。
2. 在 T618 vendor 内核源码（VXTux 的 donor `cdpkp/android_kernel_tree_samsung_t618` 等 5.4 树）里确认 `comm` 检查在 UMS512 上是否同样存在。
3. 写原生 loader 替代它，彻底去掉 chroot。
4. oFono 接管 AT 通道。

**风险**：MU300 的机制来自 UMS9620（T760），你的 UMS512（SharkL5）在 `modem_cp_info.xml` 结构、Trusty TA 命令号、ioctl 编号上都可能不同，需照 T618 vendor 源码重新核对。

### 4.6 内存占用账

用户关切"不想让调制解调器吃掉 4 GB 内存"。实测账目如下：

**你设备的硬件保留内存（原厂 DTB）**：

| 保留区 | 大小 | 用途 |
|---|---:|---|
| `cp-mem@89600000` | 73 MiB | CP 固件运行内存 |
| `sipc-mem@87800000` | 8 MiB | AP↔CP 共享内存 |
| `iq-mem@90000000` | 64 MiB | modem IQ 数据 |
| `tos-mem@94040000` | 96 MiB | Trusty TEE |
| `sensorhub-mem` / `audiodsp-mem` / `audio-mem` | 25 MiB | 其他协处理器 |
| 其他（sml/ramoops/ddrbist 等） | <1 MiB | — |
| **合计** | **约 267 MiB** | 其中 modem 直接相关 ≈ 145 MiB |

对比 MU300（2 GiB 机型）：总共预留 **603 MiB**（modem 固件 464 MiB + Trusty 24 MiB + SIPC 8 MiB + kernel/页表约 67 MiB）。你的 4 GB 平板预留约 267 MiB，占比仅 6.5%，健康得多。

**纯 Linux 省不掉的部分**：`reserved-memory` 由内核 `memblock_reserve()` 在启动时划走，只要用 modem，`cp-mem` + `sipc-mem` + `iq-mem` 这约 145 MiB 必然被占——固件总得有地方放。Trusty 的 96 MiB 同理。加载方式（Android chroot 还是原生 loader）对此**没有影响**。

**纯 Linux 能省的部分**（真正的红利）：

| 项目 | 估算 RAM |
|---|---:|
| `/dev/__properties__` property area（MU300 FINDINGS §29：复制会占 85 MiB tmpfs） | 85 MiB |
| bionic linker + `/system/lib64` + `/vendor/lib64` 副本 | 30–60 MiB |
| 三个 vendor daemon 进程 + log 缓冲 | 20–40 MiB |
| **合计** | **约 135–185 MiB** |

外加 rootfs 里那套 Android 文件系统的**磁盘副本**（几百 MiB，不算 RAM）。

> 注：MU300 另有 `of-reserved-mem-skip.patch` 可跳过 `logobuffer`(9 MiB)/`sysdump-uboot`(16 MiB)，使 MemTotal 增加 26 MiB。**本项目决定不裁剪保留区**，此处仅记录数据供参考。

---

## 5. 分阶段实施计划

| 阶段 | 目标 | 关键动作 | 验收标准 |
|---|---|---|---|
| **0. 备份** | 保住不可再生数据 | 完整备份 `persist`、`prodnv`、`modem`、`pm_sys` 分区及 boot 链 | 备份可读回校验；确认能 BROM 回退 |
| **1. 内核栈** | 驱动与设备树就位 | 补 DTS 节点；启用 SIPC/SIPA/seth 配置；移植 MU300 out-of-tree 模块 | `/dev/modem`、`/dev/stty_nr1` 出现，dmesg 无 probe 失败 |
| **2. CP 启动** | modem 固件跑起来 | chroot + `modem_control`；验证 AT 基本命令 | `AT+CGMI`/`AT+CGSN` 有响应，SIM 识别 |
| **3. 数据** | 4G 上网 | SIPA delegate 时机脚本；oFono GPRS context；网卡路由 | `AT+CGATT? == 1`，`seth` 网卡拿到地址，能 ping 通公网 |
| **4. SMS** | 收发短信 | oFono `MessageManager` | `AT+CMGL`/`AT+CMGS` 可用 |
| **5. 通话** | VoLTE 语音 | ims_bridge + oFono voicecall 适配 | 能呼出/接听（stretch goal） |

---

## 6. 风险与未决问题

1. **平台差异**：T618（SharkL5 / UMS512）≠ T606（UMS9230）≠ T760（UMS9620）。AT 私有命令、镜像布局、SIPC 通道编号都需实机确认，不能直接照抄。
2. **验证强度**：VXTux 的 SIPC/Modem 驱动多数只验证到编译，未在真机 `insmod`；MU300 验证到真机但平台不同。你的实机调试工作量主要在内核模块 API 兼容与 DTS 细节。
3. **CP 看门狗**：缺少 `modem_control` 或 PM 协处理器未起来时，设备可能约 290 秒后断电（MU300 实测）。
4. **SIPA 时序**：delegate 过早/过晚加载都会失败，且模块不可卸载重试，每次试错可能需要重启。
5. **固件缺失风险**：`persist`/`prodnv` 含 IMEI 与射频校准，丢失后无法通过通用固件包恢复。
6. **ModemManager 不可用**：Jolla C2 明确说明不支持，建议直接走 oFono。
7. **许可证**：厂商 BSP 的 GPL 部分可移植；`modem_control` 等二进制属于厂商资产，只能从用户自己的设备提取并在本地使用，不可随项目分发。

---

## 7. 参考资源清单

### 你的项目
- `xiaofami/ezpad-m10-linux`（主线 7.1-rc1-sprd、`dts/`、`kernel-patches/`、`reference/stock-dts/`）
- `xiaofami/ezpad-m10-root`（解锁/root/固件提取）

### 社区实现（按参考价值排序）
1. **`dikeckaan/mu300-linux`**
   - `docs/FINDINGS.md` §5（290 秒断电与 `comm` 检查）、§13f（SIPA channel-120 握手）、§29（property area 与内存）——**纯 Linux 路线的关键依据**
   - `wiki/Hardware-Notes.md` §"The modem needs Android's helpers"（chroot 里到底跑了什么）
   - `upstream/modules/sprd_modem/`（完整 modem 内核模块栈）
   - `upstream/README.md`（主线 6.18/7.3 bring-up 与时序说明）
   - `rootfs/overlay/opt/mu300/bin/{android-vendor-start,android-run,mu300-modem-coldboot,sipa-dele-start}`（启动与时序脚本）
   - `kernel/linux.config`（modem 相关 CONFIG）
   - `android-vendor/subset-files.txt`（需提取的 Android 文件）
2. **`archanaberry/advan-vxtux-6.18.52`**（同款 UMS512/T618）
   - `6.18.52-VXTux-UMS512/drivers/soc/sprd/sipc/seth.c`
   - `6.18.52-VXTux-UMS512/net/ims_bridge/`
   - `donors/ghidra_out/`、`docs/DRIVERS_VENDOR_CROSSCHECK.md`、`docs/MASTER.md`
   - donor：`cdpkp/android_kernel_tree_samsung_t618`（同 SoC）、`iscle/android_kernel_unisoc_ums512` 等 5.4 fork
3. **`affenull2345/ofono` 的 `unisoc` 分支**
   - `ofono/plugins/sprd.c`（AT 通道与能力注册）
4. **Jolla C2**
   - Nura Wiki：`wiki.nura.eco/wiki/Jolla_C2_(jolla-c2)`
   - Sailfish OS 论坛主线内核帖：`forum.sailfishos.org/t/mainline-linux-kernel-for-the-jolla-c2/21382`
   - FOSDEM 2026 幻灯片：`archive.fosdem.org/2026/events/attachments/9KYVGM-jolla-c2/slides/267073/c2_egt5x46.pdf`（modem remoteproc/SIPC 架构图）
   - 内核 fork：`codeberg.org/ums9230-mainline/linux`；开源 CP firmware 原型：`codeberg.org/affenull2345/opencp`
   - `linux-postmarketos-unisoc-ums9230`（Nura pmaports）；官方规格：`commerce.jolla.com/pages/c2-specifications`
5. **主线 SIPC 驱动参考**
   - `kanadenadi/mainline-unisoc`：`drivers/rpmsg/sprd_sipc_{core,sbuf,sipx,sblock}.c`、`include/linux/rpmsg/sprd_sipc.h`
6. **你已致谢的基线**
   - `beebono/linux-mainline-sprd`、`thwonp/base618`、`thwonp/linux-mainline-sprd`
7. **VDSP 硬解源码**（第 10 节）
   - `realme-kernel-opensource/realme_C51_C53_Note50_C60_C51_N53-AndroidU-kernel-source`：`kernel_modules/kernel5.4/npu/vdsp/`（完整 GPL 源码，含 `products/sharkl5pro/`、`memory/`、`iommu/`）
   - `archanaberry/advan-vxtux-6.18.52`：`drivers/vxtux/npu/vdsp/`（同平台 6.18 部分移植，`CONFIG_SPRD_VDSP`）
8. **用户态选型**（第 8 节）
   - Debian 包：`packages.debian.org/trixie/phosh`、`task-phosh-desktop`、`phosh-full`
   - postmarketOS / Nura Wiki：`wiki.nura.eco/wiki/Unisoc_Tiger_T610/T618_(UMS512)`、`wiki.nura.eco/wiki/Porting_to_a_new_device`
   - Mobian 设备支持：`wiki.debian.org/Mobian/Devices`（PineTab2 一级支持）
9. **GPU / Wayland**（第 9 节）
   - PineTab2 规格：`pine64.org/documentation/PineTab2`（Mali-G52 MP2 + Panfrost）
   - Mesa Panfrost 文档：`docs.mesa3d.org/drivers/panfrost.html`
   - Panfrost 性能：Phoronix《Panfrost Gallium3D Driver Now Competing With Mali's Binary Driver In Some Workloads》、Alyssa Rosenzweig《A Panfrostian October》

---

## 8. 用户态选型：适合平板的发行版

当前 rootfs 是 Debian 13 + XFCE，桌面交互在 10.1 寸触摸板上别扭。目标是**触摸优先的 UI**，且尽量复用已调通的主线内核。

### 8.1 五款方案对比

| 方案 | 底层 | 触摸 UI | 与主线兼容 | 迁移成本 | 推荐度 |
|---|---|---|---|---|---|
| **Debian 13 + Phosh** | 现有 Debian | Phosh | ✅ 内核/DTB/固件全不动 | 一条 apt 命令 | ⭐⭐⭐⭐⭐ |
| **postmarketOS + Phosh / Plasma Mobile** | Alpine 基础，25.06 起改 systemd | Phosh 0.51 / Plasma Mobile 6.5.3 / GNOME 49 | ✅ 官方有 UMS512 SoC 页；EZpad 无现成设备包 | 中等 | ⭐⭐⭐⭐ |
| **Mobian** | Debian 13 Trixie | Phosh / Plasma Mobile 6.3 | ✅ 主线内核，但仅 8 个设备完全支持 | 高（需自行 port） | ⭐⭐⭐ |
| **Ubuntu Touch** | Ubuntu + Halium | Lomiri | ❌ 绑 Android vendor kernel | 极高且路线冲突 | ⭐ |
| **Droidian / FuriOS** | Debian + Halium | Lomiri / Phosh | ❌ 同上 | 高 | ⭐ |

### 8.2 首选：现有 Debian 装 Phosh

Debian 13 (`trixie`) 官方仓库直接有 `phosh`、`phosh-core`、`phosh-full`、`task-phosh-desktop`：

```sh
sudo apt update
apt-cache policy phosh phoc task-phosh-desktop
sudo apt install task-phosh-desktop     # 或 phosh-full
```

优势：零迁移风险（内核 7.1-rc1、DTB、固件 initrd、Wi-Fi assert 修复、Silead 触摸、Panfrost、音频路由全保留），XFCE 可随时切回。Phosh 是 Wayland shell（compositor 为 `phoc`，基于 wlroots），Panfrost 提供 GBM/KMS、Silead 走 libinput——这两项已实机验证。

⚠️ Phosh 默认按手机竖屏设计，1200×1920 可能需调 `phoc` output scale；它会尝试连 oFono，modem 未通时状态栏显示"无 SIM"但不影响使用。

### 8.3 次选：postmarketOS

- 官方 Wiki 有 **Unisoc Tiger T610/T618 (UMS512)** SoC 页，CPU/GPU/存储的 mainline 支持已标记 Works；
- 2025 年切到 **systemd**（与现有 rootfs 一致），2026 年推通用主线内核；
- 25.12 版本含 Plasma Mobile 6.5.3、Phosh 0.51、GNOME 49；
- EZpad M10 无现成设备包，需用 `pmbootstrap init` 生成（参考 `wiki.nura.eco/wiki/Porting_to_a_new_device`），再接自己的内核。

Plasma Mobile 对平板适配比 Phosh 稍好（KDE 平板模式），但 Qt/KDE 栈更重。若打定主意要 Plasma Mobile，postmarketOS 比 Debian 顺（Debian 官方源不一定有完整 KWin Mobile + plasma-mobile 栈）。

### 8.4 不推荐 Halium 系

Ubuntu Touch / Droidian / FuriOS 的 Lomiri 界面适合平板，但基于 **Halium**（用户态跑在 Android vendor kernel + Bionic HAL 上）。本项目已走"自定义主线内核 + 从零 bring-up"路线，切过去等于推倒重来，modem 方案（Trusty/SIPC）也要重新适配。

---

## 9. GPU / Wayland 与多媒体能力评估

### 9.1 Wayland 支持：没问题，且有同款 GPU 先例

| 证据 | 内容 |
|---|---|
| **同款 GPU 平板先例** | **PineTab2**（RK3566 + **Mali-G52 MP2 @800MHz**），官方规格明确"由 Linux/Mesa 的 Panfrost 支持，OpenGL/ OpenGL ES 3.1"。**Mobian 将其列为一级支持设备，直接提供 Phosh 与 Plasma Mobile 镜像** |
| **Panfrost 本身** | Mali-G52 通过 Khronos **OpenGL ES 3.1 一致性认证**（约 99.5% 测试通过）；Collabora 2019 年即实现 Panfrost 跑 Wayland compositor 与零拷贝加速客户端 |
| **你设备** | README 当前状态："GPU：Panfrost 可用"、"显示/GPU ✅" |

⚠️ 仓库 README 中"Panfrost 可用"验证的是 **Xorg/GLX** 路径（触摸也是"Xorg/libinput 正常"）。Wayland 走 **EGL + GBM**，虽然 Mali-G52 的 Panfrost 两条路都支持，建议先验证：

```sh
ls /dev/dri/                          # 应有 card0、renderD128
sudo apt install -y mesa-utils kmscube
glxinfo -B
kmscube                               # 走 EGL + GBM + DRM/KMS；能显示旋转立方体即通过
```

### 9.2 Panfrost vs 安卓厂商驱动

- Phoronix 实测：启用 tiler fast path 后 glmark2 从 ~20 FPS 冲到 vsync 封顶 60 FPS；Alyssa Rosenzweig 指出在 GLES 2.0 常规场景"性能收敛，有时超过 blob"。
- 功能完整：AFBC 压缩、FBO、depth attachment 均已实现，Weston（Wayland compositor）可跑。
- Debian 13 的 Mesa 足够新（25.x）。**整体预期为厂商驱动的 80%–100%**，部分场景持平或反超。无针对 T618 的权威跑分，但此代际 Panfrost 口碑稳定。
- ⚠️ Wayland（KWin）下模拟器可能有额外输入延迟；追求低延迟可留 X11 跑 RetroArch。

### 9.3 视频硬解：主线是断的

**Mali-G52 只是 GPU，视频编解码靠独立 VPU/VDSP。** GitHub 代码搜索证实：展锐 `sprd_vdsp` 驱动**只存在于 Android vendor 内核源码**（realme C51/C53 等 5.4 树，`kernel_modules/kernel5.4/npu/vdsp/`），主线 Linux 无对应驱动。你设备原厂 DTB 虽有 `vdsp` 保留内存，但主线无驱动去驱动它。

| 场景 | 现状 |
|---|---|
| 1080p H.264（mpv/VLC 软解） | ✅ 流畅，8 核 CPU 足够 |
| 1080p H.265 / VP9 | ✅ 勉强流畅，CPU 占用较高 |
| 4K H.264/H.265 / AV1 | ❌ 软解吃力、发热 |
| 浏览器（Chromium/Firefox）硬解 | ❌ Linux ARM 上基本不可用 |

建议本地文件用 `mpv --hwdec=no` 明确走软解，别在 VA-API 上瞎试；网络视频压到 1080p。

### 9.4 模拟器分级

| 模拟器 | 体验 | 备注 |
|---|---|---|
| RetroArch（FC/SFC/PS1/GBA） | 🟢 流畅 | GLES 3.1 绰绰有余 |
| PPSSPP（PSP） | 🟢 大多流畅 | GLES backend，部分游戏降分辨率 |
| Dolphin（NGC/Wii） | 🟡 看游戏 | 用 OpenGL backend，别用 Vulkan |
| Citra（3DS）/ Yuzu（Switch） | 🔴 不建议 | 依赖 Vulkan，PanVK 在 Bifrost 上成熟度不够 |

---

## 10. VDSP 硬解驱动深度调研

### 10.1 源码地图（实际拉取）

| 来源 | 内容 | 价值 |
|---|---|---|
| **realme AndroidU 5.4 树** `kernel_modules/kernel5.4/npu/vdsp/` | 完整驱动：`xvp/`（XRP 核心 + `xrp_firmware.c` + `xrp_library_loader.c`）、`memory/`（`heap_anonymous`/`carveout`/`dmabuf`/`unified` + `sprd_vdsp_mem_core_uapi.h`）、`iommu/`（vau/iova/record）、`communication/ipi/`、`dvfs/`、`debug/`、`products/sharkl5pro/` | 🟢 **直接有 sharkl5pro（你的平台）分支**，memory/iommu 用户态 buffer 子系统完整 |
| **VXTux 6.18 同平台移植** `drivers/vxtux/npu/vdsp/` | `CONFIG_SPRD_VDSP` + `Cadence/` + `common/` + `ion.h`，固件 `vdsp_firmware.bin` 从 `/vendor/firmware` 加载 | 🟢 已完成 5.4→6.18 的 API 适配骨架 |

### 10.2 三个好消息与两个坏消息

**好消息**：
1. **不用逆向**：realme 那份是 GPL 完整源码（Cadence XRP 部分为 MIT/GPL 双许可），`request_firmware()` 加载 `vdsp_firmware.bin`，标准接口。
2. **平台直接对上**：Kbuild 有 `BSP_BOARD_PRODUCT_USING_VDSP=sharkl5pro`（即 UMS512/T618）分支，`communication/ipi/` 正对应 sharkl5pro。
3. **Trusty 不参与编译**：Kbuild 中 `trusty/*.c` 那行被注释掉（`# KO_MODULE_SRC += ...`），firmware 加载不需要 TEE 鉴权。

**坏消息**：
1. **VXTux 移植是残缺版**：其 Kconfig 原文承认 "varian donor ini memuat inti XRP **tanpa subsistem memory/iommu userspace-buffer** yang dimiliki varian vendor 5.4"——只移植了 XRP 核心，缺 realme 那份最关键的 `memory/` + `iommu/` 用户态 buffer 管理，而这正是视频解码喂数据所需。
2. **不是 V4L2 驱动**：`xvp_main.c` 用私有 ioctl（`xrp_ioctl_submit_sync`）。要让 ffmpeg/mpv 用上，需写 V4L2 M2M wrapper，或移植 Android 用户态库（`sprd_vdsp_mem_core_uapi.h` 即用户态 API 定义）。

### 10.3 API 适配量

`xvp_main.c` 用的大多是稳定 API（`clk`、`firmware`、`of_*`、`platform_device`、`pm_runtime`、`idr`、`hashtable`、`timer`、`slab`）。需改的主要是：

- `<asm/uaccess.h>` → `<linux/uaccess.h>`（5.4 已弃用，7.1 必挂）
- `<linux/soc/sprd/sprd_systimer.h>` — 主线未必有此头
- `<linux/dma-direct.h>` / IOMMU / DMA API 版本差异
- `of_device.h` 相关改动

属于"逐条修编译错误"级别，不是重写。

### 10.4 推荐路径与估算

**以 VXTux 6.18 骨架 + realme 5.4 完整 memory/iommu 拼起来**：

1. 拿 VXTux 已适配的 `Cadence/` + `common/` + Kconfig/Makefile 当底座
2. 把 realme 的 `memory/*.c`（含 `heap_dmabuf.c`、`mem_core_uapi.h`）与 `iommu/*.c` 补进去
3. 按 7.1 内核修编译错误（uaccess、systimer、DMA）
4. 固件从设备的 `/vendor/firmware/vdsp_firmware.bin` 提取（同 modem 固件流程）
5. 写 V4L2 M2M 适配层，让 ffmpeg 的 `h264_v4l2m2m` 可调用

| 项目 | 早先粗估 | 修正后 |
|---|---:|---:|
| token | 50万–150万 | **40万–120万**（VXTux 骨架省一部分） |
| 时间 | 3–8 周 | **3–6 周**（有真机在环） |

---

## 11. 一句话总结

**路线已经清楚：先把原厂 DTB 的 `sipc-lte`/`stty_lte`/`seth`/`cp-mem` 节点搬进主线设备树并启用 MU300 的 SIPC/SIPA 模块栈；再把 CP 拉起来——可以先走已验证的"最小 Android chroot"路线，也可以尝试 4.5 节的"纯 Linux 原生 loader"（`prctl` 改名 + `/dev/modem` ioctl），后者能省掉 135–185 MiB Android 运行时开销；最后用 oFono `unisoc` 分支接管 AT 通道。数据/SMS 可行性高，通话可参照 Jolla C2 + 同平台 VXTux 的 `ims_bridge` 继续攻坚。用户态先用 Debian + Phosh 把触摸体验搞定（第 8 节），GPU/Wayland 已确认可用（第 9 节）；VDSP 硬解源码公开、可移植不需逆向，但纯属锦上添花，排最后（第 10 节）。**

> ⚠️ 任何写分区操作前请完整备份；本报告基于公开源码与原厂 DTB 静态分析，具体命令需在真机上逐项验证。
