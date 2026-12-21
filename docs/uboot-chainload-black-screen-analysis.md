# 自编译 U-Boot 链式加载原厂 U-Boot 黑屏分析（离线归档）

日期：2026-12-20

## 当前设备状态

- eMMC 为原厂状态，最近一次回滚输出 `UBOOT_A RESTORED: MATCHES STOCK BACKUP`。
- `mmcblk0boot0` / `mmcblk0boot1` = `a92a5c3d...`；`uboot_a` / `uboot_b` = `8cb9ae49...`；
  `misc` = `53921b77...`。`uboot_a` 与 boot0 之外没有任何分区被本次实验改写。

## 已实测的三轮 U-Boot 实验

### 轮次 1：首版签名镜像（SHA-256 `64756703...`，RG Rotate DTB）

- 原厂 SPL 接受 RSA 签名并运行了自编译 U-Boot，`U-Boot MAIN_LOOP REACHED`、
  `[uboot] ezpad extlinux scan` 均出现在 `uboot_log`（`artifacts/dual-boot-prep/uboot_log_postwrite.bin` 的早期保存）。
- 无 SD 卡、未按键时调用链式加载 `uboot_b`，在 `cleanup_before_linux()` 处崩溃：

```
Synchronous Abort handler, esr 0x02000000
ELR: 0
LR: 0
x19 = 0xcf3e0（load_size）
x15 = 0x9f001294（__asm_flush_dcache_all 内向 __asm_dcache_all 的返回地址）
x16 = 0x9f0018ac（dcache_disable 内返回地址）
x8  = SCTLR 值（M/C 位已清）
```

- 离线反汇编定位：macOS 的 clang-17 对 `dcache_disable()` 做了 shrink-wrapping，把函数序言
  `stp x29,x30,[sp,...]` 下沉到清除 SCTLR.M/C 之后。清缓存位后写栈为 uncached 写 DRAM，
  而同地址仍有旧脏 cache line；随后 `flush_dcache_all()` 把旧脏行回写覆盖栈帧，导致返回地址
  x30 变成 0，`ret` 跳到地址 0 触发 unknown-reason 异常。对照原厂 U-Boot 与本树旧编译产物，
  它们的 `dcache_disable` 序言都在函数开头。
- 修复：`arch/arm/cpu/armv8/cache_v8.c` 的 `dcache_disable()` 改为先 `flush_dcache_all()`，
  再清 SCTLR.M/C，最后 `invalidate_tlb_all()`；反汇编确认序言位于 flush 之前，清缓存位后
  没有栈写。同时在链式加载前按参考项目 `start_linux_armv8()` 的做法 flush DRAM 范围。

### 轮次 2：缓存修复版（SHA-256 `0ff42df3...`，RG Rotate DTB）

- 启动后仍黑屏，但 `uboot_log` 证明链式加载**已成功**：
  - 原厂 U-Boot 被加载到 0x9f000000；`sprd_get_vboot_key()` 在 `0x9efffe00` 读到我们 staged 的
    DHTB 头，证书 key hash `7728e30f...` 正确；
  - AVB 依次验证 `vbmeta_a`、`boot_a`、`dtbo_a`、`socko_a`、`odmko_a`、其他 `vbmeta_*`、
    `l_modem_a`、`l_ldsp_a`、`l_gdsp_a`、`pm_sys_a`、`l_agdsp_a`、`l_cdsp_a` 全部通过
    （`avb slot verify OK!`），`set_root_of_trust succeeded.`，`uboot postload`；
  - 原厂 U-Boot 的 EZpad 面板初始化日志（`ek79208_cv101wum_40wp_wuxga_boe101`、1200x1920）、
    backlight 初始化均与正常启动相同；
  - 最后一行与正常启动相同：`enter mode normal, consume time: 19833ms, boot_reason: Pbint triggered`
    后 `init log partition header success on 1 times bootup`。
- 对比正常原厂启动日志（`artifacts/dual-boot-prep/uboot_log_stock_normal.bin`，adb 只读导出）：
  - 正常启动：`reset_mode (2)-(normal)`，`enter mode normal, consume time: 4688ms, boot_reason: 7s reset`；
  - 链式启动：`reset_mode (0)-(undefind mode)`，多出 15 秒 USB calibration timeout，
    `consume time: 19833ms`，`boot_reason: Pbint triggered`；
  - 这两次启动的复位原因不同（正常日志可能是冷启动，链式这次经 `adb reboot`），但最终都进入
    `enter boot mode 2` / `normal`。
- 结论：失败点不在签名、SPL 校验、链式跳转 trampoline、原厂 U-Boot 的 AVB/root_of_trust 或面板初始化；
  黑屏发生在原厂 U-Boot 把控制权交给 Android 内核之后，或者内核/显示/USB 的融合状态阶段。

### 轮次 3：原厂 EZpad DTB 候选（SHA-256 `2ff01bf9...`，用 `backup/uboot_a.img` 内嵌的
原厂 U-Boot DTB 替换 RG Rotate DTB）

- 目的：排除 RG Rotate DTB 导致时钟/调压/GPIO/面板驱动初始化差异这一假设。
- 结果：仍黑屏，但 `uboot_log` 同样显示自编译 U-Boot 走完 `staging stock U-Boot`；这次日志尾部
  没有覆盖出完整的原厂 U-Boot 日志（只保留了部分旧日志尾部），说明该假设没有被证实，也没有排除
  其他“先跑自编译 U-Boot 留下硬件状态”的可能。
- 已验证离线校验通过，之后已回滚，未保留写入状态。

## 目前能确定的结论

1. 原厂 SPL 的 RSA-2048 PSS 校验能被公开的 `rsa2048_1` 私钥正确通过；这条“不动 boot0 写
   `uboot_a`”的签名路线本身已经实测可行。
2. 轮次 1 的崩溃是 macOS clang 编译 `dcache_disable` shrink-wrap 导致的栈帧 cache 一致性问题，
   已修复并通过反汇编确认。
3. 链式加载原厂 `uboot_b` 的 trampoline、DHTB header + cert staging、原厂 U-Boot 接管与 AVB
   验证在轮次 2 已实际成功。
4. 当前仍未解决的是：链式启动到原厂 U-Boot 后 Android 内核不启动/黑屏。现有日志无法区分：
   - Android 内核已启动但因显示/USB/外设硬件状态异常看起来“黑屏无反应”；
   - Android 内核未启动，原因在先跑的自编译 U-Boot 留下的硬件/时钟/PMIC/内存状态；
   - 原厂 U-Boot 在本次运行状态下的内核交接（modem/CP、GIC、CPU 寄存器或异常路径）失败。

## 为什么不应该继续直接写 eMMC 盲试

- 每次写 `uboot_a` 都有黑屏 + 需要断电池进 BROM 恢复的成本；轮次 2/3 的日志没有给出新的明确
  失败点，继续改 U-Boot 只会增加无根据变量。
- 参考项目 `base618` 在 RG Rotate 上**不是**通过“自编译 U-Boot 链式加载原厂 U-Boot”进入 Android：
  它把 open SPL 写入 boot0，无 SD 卡时由 SPL 直接加载原厂 U-Boot（原厂 U-Boot 不经任何自编译代码
  预热）；自编译 U-Boot 只在有 SD 卡时运行。我们最初写 open SPL 黑屏那次插着 SD 卡，可能进入的是
  SD 上的自编译 U-Boot（然后 Linux 显示未适配而黑屏），并没有验证“不插卡 open SPL 直接进 Android”
  这条路径。
- 若走 open SPL 路线，仍需先离线核对 EZpad 原厂 SML/TrustOS（Android 11）与 RG Rotate 的差异、
  SPL 的 secure-world handoff 参数，以及准备好 BROM 恢复；不能在没核对前再写 boot0。
- 另一条不改 bootloader 的路线是 B 槽启动 Linux（只写未使用的 `boot_b` + `misc`，原厂 SPL/U-Boot
  完全不动），但内核需重编内置 `root=PARTUUID=...` 的 `CONFIG_CMDLINE_FORCE`，且不能提供按键菜单。

## 下一步建议（全部先离线完成）

1. 先补全只读证据：从当前原厂状态取一次**正常原厂 `adb reboot` 后**的 `uboot_log`，与
   `uboot_log_stock_normal.bin` 比对，确认 `reset_mode=0` / 15 秒 USB timeout 是否是 `adb reboot`
   正常现象；这不写任何分区。
2. 核对 open SPL 路线：对比 `build/ums512_spl_armbian` 与 `thwonp/ums512_spl`（`plorpos-cm4`）的
   secure handoff 差异、DDR/PMIC 参数，确认 armbian 自编译 SPL 在 EZpad 上为何可能黑屏；在此之前
   不写 boot0。
3. 若继续自定义 U-Boot 路线，需先找到能区分“内核没启动”和“内核启动但显示/USB 不工作”的可观测
   通道（例如 U-Boot 之后的内核 pstore/ramoops、USB gadget console 或屏幕初始化的确定性日志），
   再针对唯一变量做一次实验；否则暂停设备写入。

## 2026-12-20 补充：链式启动异常的第一个静态根因（PMIC 启动标志被先消费）

对照 `build/u-boot-ums512` 源码和两份 `uboot_log`，已定位到一个确定的状态破坏：

- `board/spreadtrum/ums512_1h10/ums512_1h10.c:74` 的 `board_init()` 调用 `misc_init()`；
  `arch/arm/cpu/armv8/sharkl5pro/misc.c:112` 最终调用 `pmic_misc_init()`。
- `drivers/misc/pmic27xx_misc.c` 中：
  - `pmic_misc_init()` → `pbint_7s_rst_cfg()` 把 `ANA_REG_GLB_POR_SRC_FLAG` 读入静态
    `pbint_7s_flag`，随后通过 `ANA_REG_GLB_POR_7S_CTRL` 的 `BIT_PBINT_7S_FLAG_CLR` 清掉
    该启动标志；`is_7s_reset()` 就依赖这个静态/硬件标志。
  - `pmic_misc_init()` → `check_poweroff_mode()` 读取并清零
    `ANA_REG_GLB_POR_OFF_FLAG`。
- 正常原厂冷启动日志（`uboot_log_stock_normal.bin`）里，原厂 U-Boot 自己第一次运行：
  - `last shutdown flag ANA_REG_GLB_POR_OFF_FLAG:0x200`
  - `is_7s_reset 0x1000`、`reset_mode (2)-(normal)`
  - `boot_reason: 7s reset`，全程没有 USB PC-tool 校准等待。
- 链式启动日志（`uboot_log_run2_chainfix.bin`）里，先跑的我们 U-Boot 已经执行过
  `board_init()` / `misc_init()`，把上述 PMIC 标志消费并清掉；随后被加载的原厂 U-Boot
  再读时：
  - `reset_mode (0)-(undefind mode)`；
  - 落入 `get_mode_from_pctool()` → `usb calibrate configuration timeout,...,15000`，
    多等 15 秒；
  - 最后由按键路径返回 `enter mode normal, consume time: 19833ms, boot_reason: Pbint triggered`。
- 结论：自定义 U-Boot **不是只做“加载并跳转”**，它在跳到原厂 U-Boot 前已经拿走了原厂
  U-Boot 的复位原因/关机原因硬件标志，改变了原厂 U-Boot 的启动模式判定路径（正常冷启动应走
  `7s reset → CMD_NORMAL_MODE`，链式路径变成了 `undefined → USB 校准超时 → keypad/Pbint`）。
  这与之前“自编译 U-Boot 留下了硬件状态”的猜想一致，并且是源码级可定位、可在下次 U-Boot
  中修复（在调用 `misc_init` 前保存相关 PMIC 原始寄存器，在跳原厂 U-Boot 前写回，或前移
  链式加载时机）的具体项。
- 证据边界：`run2` 是经 `adb reboot` 触发；`adb reboot` 本身也可能让某些状态不同，且目前
  没有原厂 “adb reboot + 直接加载原厂 U-Boot” 的串口/日志对照。因此这一步已确定是链式路径与
  正常冷启动的**明确差异**，但还不能单独证明它就是 Android 黑屏的唯一原因；是否还有
  `ANALOG/charger/display` 等寄存器被我们的 U-Boot 改动，需 UART 内核/阶段日志或修复
  PMIC 标志后的单变量验证来确认。`UART` 仍是最高优先级的前置条件。
