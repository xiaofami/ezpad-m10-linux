# 在原厂 SPL 中植入 SD 卡加载 U-Boot 的可行性方案（2026-12-20，离线）

目的：保留 EZpad M10 原厂 SPL 的全部 DDR/PMIC/安全世界初始化与 Android 启动链，
只在 SPL 的“加载 eMMC `uboot_<slot>`”处增加一个可选分支：SD 卡上有合法签名的
U-Boot 时改从 SD 卡加载，否则原样回退 eMMC。设备当前全部原厂，本方案尚未实施任何写入。

## 结论

- 原理上可行，而且比“从源码重编一份 SPL”更保守：DDR、PMIC、安全 DDR 防火墙、
  A/B 槽选择、原厂 Android 校验链都继续用原厂二进制，不替换。
- 真正的工作量在三件事，按难度排序：
  1. 给原厂 SPL 腾出放 SD 初始化/读卡代码的空间（当前可用余量极小，见 §4）；
  2. 写一个不依赖外部运行时的小型 AArch64 stub，正确接到原厂 SPL 的调用约定上；
  3. 用 UART/串口可观测后再真机验证，不能靠黑屏盲试。
- 在完成前两项离线验证、且 UART 能看日志之前，不应把它写入 `boot0`。

## 1. 原厂 SPL 逆向得到的结构

对象：`research/mmcblk0boot0_spl.bin`，即 `backup/mmcblk0boot0.img` 从偏移 0x200 起
的 61232 字节 payload（SHA-256 `421033f6...`）。没有符号表，地址从 VMA 0x5700 起。

已定位的关键流程：

| 地址 | 作用 |
| --- | --- |
| `0x5700` | `_start`，跳到 `0x5738` |
| `0x5738` | EL/CPTR/CNTFRQ 初始化，清 BSS，调用 `Chip_Init`（`0x5fd4`） |
| `0xfdf0` | 等同于源码的 `nand_boot`：sysdump/安全世界加载、选槽、U-Boot 加载与校验 |
| `0xfd34` / `0x122c4` | sysdump 判定 / 防火墙 USB 时钟设置 |
| `0xfc74` | 对应 `load_partition_with_header(name, max_size, dst, hdr)` |
| `0xfe34`–`0xfe98` | 从 eMMC 依次加载 `trustos_<slot>`、`teecfg_<slot>`、`sml_<slot>` |
| `0xfeb8` | `bl 0xfc74` 加载 `uboot_<slot>` 到 `0x9f000000`，头读到 `0x9efffe00` |
| `0xffd0 -> 0x10fa0` | 对安全世界/U-Boot 做证书验签（对应 `secboot_verify`） |
| `0xff64` | 对 `0x9efffe00` 的头做最终校验，之后跳 `0x9f000000` |

`0xfc74` 的控制流与源码一致：先读 512 字节 DHTB 头到 `pHeader`，读取
`mImgSize`，检查 `mImgSize + 0x400 <= max_size`，再从分区偏移 0x200 读
`mImgSize + 0x400` 字节到目标地址。因此只要 SD 卡上的 U-Boot 准备好
“DHTB 头 + payload + sechdr + RSA-2048 PSS 证书”这一整块布局，就能复用原厂 SPL
自己的 `secboot_verify`，**不需要跳过校验**。

原厂 SPL 里没有 SD 卡初始化代码：反汇编中找不到 SD 控制器 `0x71100000` 的访问；
只有 eMMC 控制器 `0x71400000`。与原厂 DTS 对照，EZpad 的 eMMC 是
`sdio@71400000`，SD 卡是 `sdio@71100000`（`vmmc = vddsdcore`、`vqmmc = vddsdio`、
4-bit），是**两个独立控制器**。这比开源 SPL 里“SD 与 eMMC 共用控制器”的假设更好：
SD 初始化失败时基本不影响原厂 eMMC 回退路径。

## 2. 建议的注入点与 stub 行为

在 `0xfeb8` 的 `bl 0xfc74` 处打补丁，改成 `bl sd_stub`（或先把该指令替换为跳板）。
此时寄存器已经按原函数约定准备好：`x0 = "uboot_<slot>"`、`w1 = 0x100000`、
`x2 = 0x9f000000`、`x3 = 0x9efffe00`。

`sd_stub` 做三件事：

1. 尝试初始化 SD 卡（移植 `mmc_v40.c` 的 SD 部分：SC2730 `vddsdcore`/`vddsdio` 上电、
   时钟切到 384 MHz 后分到约 400 kHz、SD 引脚切到功能 1、PHY 延迟/DLL、CMD0/8/55/41/
   2/3/7、ACMD6 到 4-bit、CMD16 block length 512）。
2. 从 SD 卡固定原始 LBA（建议约定为镜像 p1 起点 LBA 2048，不做 GPT 解析）读 512 字节
   DHTB 头到 `0x9efffe00`。检查 magic `DHTB`、`mImgSize` 非零且
   `mImgSize + 0x400 <= 0x100000`，再读 `mImgSize + 0x400` 字节到 `0x9f000000`。
   - 该 U-Boot 必须是按原厂 `rsa2048_1` 签名、带 sechdr+证书的镜像（现有
     `artifacts/dual-boot-prep/uboot_a_signed_ezpad.img` 就是这个格式；后续用
     EZpad 适配的新 U-Boot 同样签名即可）。
   - 加载完直接 `ret` 回 `0xfebc`，让原厂 SPL 继续在 `0xff64` 做证书校验并跳转。
3. 没有卡、DHTB 头非法、大小越界或读失败：恢复保存的 `x0..x3`，尾跳原厂
   `0xfc74`，继续原 eMMC `uboot_<slot>` → Android 路径。stub 按 AArch64 ABI
   保存 `x19`–`x28`、`x29/x30`，不破坏 `w19`（sysdump 标志）等调用者状态。

优点：原厂 Android 路径不经过 stub 的任何硬件改动（eMMC 控制器独立）；SD 卡上
U-Boot 仍过原厂 RSA 校验；不需要 `CONFIG_SPL_SKIP_IMG_VERIFY` 或修改 Android 分区。
若最终要“插卡但不按键回 Android”，仍需解决此前自编译 U-Boot 链式加载原厂
U-Boot 后黑屏的问题；可以先约定切回 Android 时拔卡。

## 3. 不能直接照搬开源 SPL 的 SD 代码到二进制里

开源 `ums512_spl` 的 SD 路径编译出来不是一小段：从当前 ELF 看，仅 SD 侧代码大致包括
`SD_Init` 0x550、`SDIO_SendCmd` 0x4c4、`SD_CARD_Read` 0x8c、`SDHOST` 辅助函数
约 0x500+、`_irqCardProc`/`IsCardReady` 等；合计约 3–4 KiB 代码，另有只读数据和对
`memcpy`/延时/时钟辅助函数的引用。原厂二进制地址、编译器版本与开源构建不同，不能把
`.o` 直接拼进去，必须把它写成**固定地址、自包含、无 GOT/绝对重定位**的 stub
（C + 少量汇编，自己解析 MMIO 与调用原厂固定地址辅助函数，或全部直接写寄存器）。
另外 `mmc_v40.c` 里的 SD 初始化参数需要逐项按 EZpad DTS/引脚核对：控制器基址
0x71100000、`vddsdcore`/`vddsdio`、4-bit、SC2730 的 LDO 解锁与上电、SD0 pinmux、
SDIO0 DLL/PHY 延迟；这些与 RG Rotate 同 SoC 同参考设计，但尚未在 EZpad 实机验证。

## 4. 最大的硬约束：代码空间

- 原厂 SPL payload：`0xef30 = 61232` 字节。
- 本源码树给 `sharkl5pro` 的 `CONFIG_BIN_SIZE`：`61968` 字节；差值只有 **736 字节**。
- 即使按 64 KiB 的另一个常见上限估算，余量也只有 65536 − 61232 = **4304 字节**，
  还要容纳钩子、stub、常量/数据，非常紧。
- BootROM/硬件实际允许的最大 payload 尚未确认，不能假设改大 DHTB `mImgSize` 就一定可行；
  `CONFIG_BIN_SIZE` 是源码构建时的检查，`CONFIG_PAD_TO` 是 0x8C00，两者都不是
  BootROM 规格书。

因此在能上线前必须先解决空间问题，候选方向：

1. 通过离线分析芯片 boot ROM 行为/原厂文档/受控验证确认 payload 真实上限（优先，不靠猜）。
2. 复用原厂 SPL 已有的 SDHCI/eMMC 控制原语，只写最小 SD 初始化+固定 LBA 读取 stub，
   把增量压到 1–2 KiB；必要时用汇编写关键初始化，不链入通用库。
3. 若上限确实只有 61968，需要做“减重”：把原厂 SPL 未被 Android/安全启动路径使用的
   诊断/BIST/full dump 函数或字符串移出/换成更短实现，腾出空间；这一步必须先做
   控制流核对，防止破坏原厂的安全启动或正常 Android 回退。
4. 备选：改从源码重编一份与原厂流程等价的 SPL（保留同等 init 参数），但之前
   `spl_a_open_signed_rsa2048_0.img` 未跑通，在没有串口日志前不应再拿它试。

## 5. 打包与签名

改完原厂二进制后，必须更新并重新签名外层（`artifacts/dual-boot-prep/sign-spl.py`
已有 EZpad 原厂 SPL 证书布局解析/生成/验签）：

- DHTB `0x30`/`0x3c` 按原厂关系填新 payload 大小（原厂为 `mImgSize`、`size-8`），
  DHTB hash 字段保持原厂零值做法（以原厂镜像为准）。
- 安全头仍放在 payload 后 0x60 字节（8 字节零 magic、size/offset/cert_size/cert_offset），
  证书用公开的 `rsa2048_0` 做 RSA-PSS-SHA256(salt=32)，`hash_key` 固定为
  `d3d6c6fe...`（rsa2048_1 公钥结构哈希），与原厂完全同格式。
- 任何补丁后都要跑离线反汇编核对：钩子指令、相对跳转范围（AArch64 `BL` 仅 ±128 MiB，
  stub 地址在 0x5700–0x15000 范围内不成问题）、栈对齐、寄存器保存、签名校验。
- 写入仍只写 `boot0`（`splloader`），`boot1` 保持原厂；BROM 回退脚本
  `artifacts/dual-boot-prep/brom-restore-boot0.sh` 已在本机实测可写回原厂。

## 6. 前提条件与验证顺序

1. **先接 UART**：测 TX/RX 电平，按 115200 8N1 抓原厂 Android 启动日志，确认能看到
   BootROM/SPL/U-Boot/内核哪一级输出。没有这个观测通道，离线做得再细也只能靠黑屏判断。
2. 离线完成：定位 stub 挂点、控制流图、最小 SD stub、空间方案、重新签名、静态验签；
   在 QEMU 或主机上至少验证 stub 的寄存器/栈/分支逻辑（MMIO 无法全仿真，需真机）。
3. 真机验证仍是一次有风险的 `boot0` 写入，必须先得到用户明确确认；失败就用 BROM
   写回原厂 boot0。第一次测试只插卡测试 SD 路径/拔卡测试原厂 Android 回退，不要同时
   改其他 eMMC 分区。
4. 该方案成功后：无卡/卡上无合法 U-Boot → 原厂 SPL 原路径进 Android；有合法签名
   U-Boot 的 SD 卡 → 原厂 SPL 校验后运行自编译 U-Boot → extlinux → Linux。
   它解决的是“从 SD 卡启动自定义 U-Boot 而不动 Android 启动分区”；不自动解决
   U-Boot 自身驱动、Linux 显示/USB 可观测性，也不自动解决插卡回 Android 的链式黑屏。

## 7. 与其它路线的取舍

- 现成的签名 `uboot_a` 路线已经证明原厂 SPL 能加载并运行自编译 U-Boot，且链式加载
  原厂 U-Boot 的日志能走到 AVB/`enter mode normal`；黑屏发生在更后面。先接 UART 把
  这一步分清楚，通常比先改原厂 SPL 二进制更快得到“Linux 能不能启动”的答案。
- 本方案的优势是 Android 路径几乎零改动、无需改 `uboot_a`、可保留原厂全部硬件初始化；
  代价是二进制逆向+空间限制+签名重打包，工作量和一次性风险都高于改 U-Boot。
- 因此建议顺序：**UART 可观测性 → 用串口定位现有 U-Boot 链式路径/内核阶段 → 再决定
  是否值得做原厂 SPL 注入 stub**；不要在串口未通前继续往任何启动分区写修补镜像。

## 8. 其他可选路线（按当前证据的优先级）

1. **UART 先接上（所有路线的前提，不改设备）**：原厂 DTS 指定 `serial@70100000`
   (`ttyS1`, 115200)，先量 TX/RX 电平再接 1.8V/3.3V TTL 适配器。目标：先抓到原厂
   Android 启动日志，之后再用自编译 U-Boot 打日志，知道内核到底有没有起来。
2. **最小化自编译 U-Boot + 签名 `uboot_a`（当前最接近实际验证，推荐作为串口可用后的
   第一实验）**：原厂 SPL 已证明能加载并运行我们签名的 U-Boot；之前黑屏是在它链式加载
   原厂 U-Boot 之后。先修改 U-Boot：
   - 开启 UART 调试输出；
   - 不做/最后做面板、背光、USB、充电等可能影响 Android 后续初始化的板级初始化；
   - 不按键/无卡时尽早链式加载原厂 `uboot_b`，把状态尽可能还原为原厂；
   - 正常 extlinux 路径继续用 SD 卡 p2；先证明 Debian 能否起来。
   仍然只写 `uboot_a`（可逆、已有 `brom-restore-uboot-a.sh`），不碰 boot0，成功概率
   取决于串口日志能否定位之前黑屏；这是工作量最小、变量最少的下一步。
3. **B 槽启动 Linux（原厂 SPL 和原厂 U-Boot 完全不动）**：把自定义内核/initrd 打成
   Android boot 镜像写入未使用的 `boot_b`（可能需要同时处理 `dtb_b`/`dtbo_b`/
   `vbmeta_b` 或 `vendor_boot_b`），再用 `misc` 的 A/B 元数据切到 B 槽。优势是原厂
   DDR/PMIC/显示/USB/安全启动初始化全部保留，也不改任何 bootloader 分区。待核实：
   (a) 解锁状态（`verifiedbootstate=orange`）下原厂 U-Boot 是否允许未签名的 `boot_b`
   或需要替换/签名 vbmeta；(b) 原厂 U-Boot 对 Android boot 镜像 + 主线 DTB/cmdline 的
   装载方式；(c) 需要 `CONFIG_CMDLINE_FORCE` 把 `root=PARTUUID=`/console 编进内核；
   (d) 没有按键菜单，且失败回退路径要事先用 BROM 恢复 `misc`/`boot_b`。
4. **继续调试 from-source open SPL**：之前签名 open SPL 不插卡冷启动黑屏，但没有本次
   `uboot_log` 或串口，无法区分 BootROM 拒绝还是 EZpad 板级/安全世界初始化不兼容。
   接上 UART 后以只读方式重试一次即可定性；若连 ROM 日志都没有/直接被拒，则放弃该线；
   若能看到 SPL 日志，则可能通过补齐 EZpad 板级参数修复。它仍是唯一能完全不动 eMMC
   Android 启动分区而实现“SD 卡 U-Boot 自动启动”的路线之一（另一条是 §1 的原厂 SPL
   注入），但变量比路线 2 多。
5. **Android 内 chroot/proot 运行 Debian 用户态（零启动链风险，但不等同完成目标）**：
   不重刷任何分区，直接在 Android 上跑 arm64 Debian rootfs 和 XFCE，能马上有可用 Linux
   用户空间和应用栈。缺点是不能更换主线内核，也不解决 4G/VoLTE 和主线驱动适配，只能
   作为“先有可用环境”的保底方案。
6. **已排除/不可用**：原厂 U-Boot 的 `fastboot boot`（命令表没有 `boot`）、Android
   `kexec`（内核未开启）、不写任何引导分区就靠 SD 卡自动启动（BootROM/原厂 SPL 不读 SD
   卡）；这些不再重复尝试。
