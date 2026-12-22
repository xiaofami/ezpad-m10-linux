# 调研报告审阅意见

审阅对象：`EZpad-M10-T618-主线Linux-4G调制解调器适配调研报告.md`（2026-12-22，792 行）
审阅依据：本仓库 `reference/stock-dts/dtb_real.dtb.dts`、`dts/ums512-ezpad-m10.dts`、`README.md`、`docs/PROJECT_STATUS.md`、`configs/ezpad-m10-kernel.config`，以及内核树 `<kernel-tree>`（`beebono/linux-mainline-sprd`，提交 `464b3e7bf`）。

## 总结论

报告可用，方向正确：先数据/SMS、再通话；纯 Linux 加载固件可行；Phosh 选型、Wayland 待验证、VDSP 排在后面，这些都合理。原厂 DTB 的节点、通道号、保留内存数值逐项核对无误。

但报告有一处关键判断过时，会直接影响实施路线：**我们手上的基线内核并不是"没有 Unisoc modem 驱动"。** 它已经带了主线版（ums9230/Jolla C2 形态）的 modem 栈，且相关 CONFIG 在我们现有配置里已经全部打开。报告第 4.1 节推荐的"从 MU300 搬 out-of-tree 模块栈"是次优路线，应改为基于基线已有的 remoteproc/SIPC/rpmsg 栈补 T618 适配。

## 需要修正或升级的要点

### 1. 基线已有主线 modem 栈，无需从 MU300 搬 out-of-tree 模块

内核树（`<kernel-tree>`）中已存在：

- `drivers/remoteproc/sprd_modem.c`：`sprd,ums9230-modem` 的 remoteproc，直接加载 `sprd/l_modem.bin`，并按镜像头把 `sprd/l_deltanv.bin`、`l_fixnv.bin`、`l_runtimenv.bin`、`l_gdsp.bin`、`l_ldsp.bin` 填进 `cp-mem`。**只缺 `ums512` 的 compatible 与寄存器数据**。
- `drivers/remoteproc/sprd_pmsys.c`：已带 `sprd,ums512-pmsys`；`arch/arm64/boot/dts/sprd/ums512.dtsi` 里也有现成的 `pmsys@800000` 节点（当前 `status = "disabled"`，带 `pm_bootcode.bin` / `pm_sys.bin`）。
- `drivers/rpmsg/sprd_sipc_{core,sbuf,sipx,sblock,dfs}.c` 与 `drivers/net/wwan/rpmsg_wwan_net.c`（`sprd,seth`）、`drivers/tty/rpmsg_tty.c`。
- `arch/arm64/boot/dts/sprd/ums9230.dtsi` 第 1546 行起有一份完整的 modem `sipc` 子节点范例：channel 4 `lte_misc`、channel 6 `lte_at`（拆成 `atcmd@0..5` 六个 AT 口）、channel 7 起 14 个 `sprd,seth`、channel 2/3 `imsbr_data/imsbr_ctrl`。
- 现有 `configs/ezpad-m10-kernel.config` 已启用：`CONFIG_SPRD_MODEM_REMOTEPROC=y`、`CONFIG_SPRD_PMSYS_REMOTEPROC=y`、`CONFIG_RPMSG_SPRD_SIPC=y`、`CONFIG_RPMSG_WWAN_NET=y`、`CONFIG_RPMSG_WWAN_CTRL=y`、`CONFIG_RPMSG_TTY=y`，以及 `CONFIG_IIO_SPRD_SHUB*`。

所以主线路线实际是：给 `sprd_modem.c` 加 `ums512` 匹配数据（原厂 DTB syscons 里 corereset 寄存器同样在 AON_APB `0x174`），把原厂 DTB 的 SIPIPE/SIPX/SETH 参数改写成主线 `sipc` 子节点，补 `spipe-at`/AT 口映射，再配用户态。报告 3.1.2 提到的"需确认 UMS512 的 remoteproc 驱动是否已在 7.1 主线"——答案是：remoteproc 框架与 ums9230 版已在，pmsys 版明确带 ums512。

### 2. 保留内存不用再"补"，但板级 DTS 与 ums512.dtsi 有重叠区要先对齐

- `dts/ums512-ezpad-m10.dts` 第 46–149 行已经包含原厂主 DTB/dtbo 的全部 carveout：`sipc-mem@87800000`、`sensorhub-mem@88000000`、`cp-mem@89600000`、`iq-mem@90000000`、`tos-mem@94040000` 等，以及 128 MiB CMA。报告 4.1 节说"补入 sipc-mem/cp-mem"对当前树已无必要。
- 但是 `ums512.dtsi` 自带的 pmsys 拆分区（`smem@88000000` 256 KiB + `pmsys@88040000` 2.75 MiB）和板级 DTS 的整块 `sensorhub-mem@88000000` 16 MiB 重叠。原厂 EZpad M10 是 16 MiB sensorhub（RG Rotate 的 3 MiB 注释不适用）。启用 pmsys 前应把两处 carveout 统一，不要带着重叠区去加载 `pm_sys.bin`。

### 3. 固件镜像格式与 ums9230 不同，`sprd_modem_load()` 不能原样解析 T618 的 `l_modem`

实际查看 `backup/l_modem_a.img`（25 MiB）：

- 文件头是 `SCI1`，不是 ums9230 那种"0 偏移就是 `sprd_modem_image_header`"的布局；
- 偏移 `0x710350` 处有内嵌的 `MECPV1.0` 表，记录 `sipc-mem`（0x87800000 / 0x800000）和 `cp-modem`（0x89600000 / 0x4900000），后面跟着 `modem`、`cpcmdline`、`deltanv`、`fixnv`、`runnv`、`gdsp`、`ldsp`、`cdsp` 等区域名。

因此落 T618 时要补一个 SCI1/MECPV1.0 解析（或改用原厂 loader）。这是报告没有覆盖的真实工作量，但不改变"纯 Linux 可加载"的结论。

### 4. `/dev/stty_nr1` 是 MU300 的叫法，别写死

报告 4.2 说"只需把 modem 配置里的 AT 设备指向 `/dev/stty_nr1`"。这是 MU300 out-of-tree 栈的设备名。走主线 rpmsg/SIPC 后，AT 口来自 `spipe-at` 的 rpmsg tty（ums9230 上是 channel 6 下的 `atcmd@0..5`），设备名要实际注册后确认。报告 4.1 用了"预计"，4.2 写成了确定，建议降级为待验证。

### 5. "纯 Linux 原生 loader"一节的 `prctl` 绕过与主线栈无关

`current->comm == "modem_control"` 检查只存在于 MU300 的 `sprd_modem_loader` 驱动。我们基线树里没有这个驱动、也没有 `/dev/modem` 与 Trusty 加载路径。走主线 `sprd_modem` remoteproc 时，加载由内核 `request_firmware()` 完成，不需要 Trusty、不需要 `prctl`、不需要 chroot。报告把 MU300 原生 loader 和主线 remoteproc 两条路写在同一起，实际是二选一：优先主线 remoteproc。

### 6. 内存账基本准确，但口径要说明

原厂主 DTB 核对：sipc 8 MiB + sensorhub 16 MiB + audio 3 MiB + audiodsp 6 MiB + cp 73 MiB + iq 64 MiB + tos 95.75 MiB + 零碎 <1 MiB ≈ 266 MiB，与报告一致（"约 267 MiB"、"modem 相关约 145 MiB"都成立）。报告没算的是板级 DTS 另外从 dtbo 保留了 vdsp 55 MiB、framebuffer/writeback 等，以及 128 MiB CMA（可回收）；提到"占比仅 6.5%"时最好注明这是主 DTB 静态保留区口径。

### 7. 用户态与社区先例：判断保留，强度下调一档

- Jolla C2（UMS9230/T606）数据/SMS/通话可用、MU300（UMS9620/T760）数据/SMS 可用，这些来自报告引用的社区材料，本次没有联网复核。
- VXTux 是同 SoC（UMS512）但仅编译验证，不能当作 T618 可用的证据；报告自己也写了这一点，建议在摘要表里别把它和已跑通的两项并列成"已达成"。
- Debian 13 装 Phosh 的选型合理；但报告说"一条 apt 命令"偏乐观，实际还要处理 `greetd`/`seatd`、Phosh 的触摸手势与缩放、以及从 Xorg 切到 Wayland 后 Panfrost 走 EGL+GBM 的验证（`kmscube`）。报告第 9 节已正确指出 Wayland 尚未真机验证。

## 建议的实施顺序（按本次核对修正）

1. 备份 `persist`/`prodnv`/`l_modem`/`pm_sys`/`l_ldsp`/`l_gdsp` 等分区（报告阶段 0 正确）。
2. 在 `sprd_modem.c` 加 `ums512` 匹配与 SCI1/MECPV1.0 解析；板级 DTS 补 `modem` 与 `sipc` 子节点（通道参数取自原厂 DTB 第 3541–3732 行），先确保 `sprd,seth`、AT 通道、`sipc` 探测成功。
3. 对齐 pmsys carveout 后再启用 `pmsys@800000`；若原厂 SPL 锁住 CM4 软复位，则按 `ums512.dtsi` 注释处理，不强求。
4. AT 口接地后，用 oFono `unisoc` 分支（或先手工 AT 验证 `AT+CGMI`/`AT+CGSN`/`AT+CPIN?`/`AT+CGATT?`）验证 CP 已运行。
5. 再谈 SIPA/IPA 数据面与通话；VXTux 的同平台驱动和 MU300 的 `sipa_dele` 时序作为参考，不作为直接可用的代码。
