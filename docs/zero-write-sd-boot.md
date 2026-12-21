# 不写 eMMC 从 SD 启动的可行路线调研（2026-12-19）

## 结论

- **存在零 eMMC 写入启动主线 Linux 的办法**：从 USB BROM 下载模式（关机按住音量下插 USB）
  用 CVE-2022-38694 的 `spd_dump exec_addr` 把引导代码临时送进 RAM 执行；由 RAM 里的
  open SPL 或 FDL1-boot 加载自编译 U-Boot，再从 SD 卡 extlinux 启动主线内核。
  **不需要写 boot0、boot_a/b、misc 或任何 eMMC 分区**。
- 代价：**每次开机都要接 USB、从主机注入一次**（BROM 每次复位仍会从 eMMC boot0 启动）。
- **没有“插上 SD 卡就自动从 SD 启动主线内核”且不写 eMMC 的方案**：永久自动启动必须改
  boot0 里的 SPL（即之前规划的 open SPL，写 4MB boot0，有 BROM 恢复前提）。网上社区
  （beebono/base618）的“SD 卡启动不碰 eMMC”也都是一次性刷 open SPL 进 splloader 后的效果。
- 还有一个现成的零写入机制 **`adb reboot sprdisk`**：原厂 U-Boot 会从 SD 卡 FAT 分区读取
  `ramdisk.img` 替换 boot_a 的 ramdisk（需 `.sprdtest` 标记）。但它仍使用 eMMC 上的 Android
  4.14 内核，不满足“主线内核”要求，也不适合验证主线驱动（stock 内核无 kexec）。

## 为什么不能纯插卡自动

1. UMS512 BootROM 反汇编（TheGammaSqueeze/UnisocBypass `analysis/bootrom/`）的 `main`
   (0x107ef8) 路径：
   - 按恢复键（下载键）→ `enter_usb_recovery()`（USB 下载模式，跳到 SRAM 0x5500）；
   - `fn_107240()` 检测 eMMC/槽位成功 → `fdl1_load_and_exec()` 从 eMMC 加载 SPL；
   - `fn_1045cc()` 检测 UART 0x7e 帧 → `fn_104794()` UART 下载；
   - 最后 USB recovery 兜底循环。
   - **没有 SD 卡作为 BootROM 启动源的路径**。网上泛称“展锐支持 SD 启动、开关可能在 efuse”
     的文章没有给出 UMS512 的可用开关，BootROM dump 中也看不到。
2. 原厂 SPL 只从 eMMC 加载下一级；原厂 U-Boot 的 `fastboot` 没有 `boot` 命令
   （见 `stock-uboot-boot.md`），`fastboot boot` 是假象。
3. 原厂 U-Boot 的 `sprdisk` / `CONFIG_SDRAMDISK` 只在 `_boot_load_kernel_ramdisk_image()`
   里替换 ramdisk，kernel 仍从 eMMC `boot_a` 读（Android 4.14）。
4. Android 内核 `CONFIG_KEXEC` 未开，不能从 stock 内核链到主线内核。

## 方案 A（推荐先验证）：BROM 下载模式 + RAM 注入

### 依据

- **CVE-2022-38694 / `spd_dump exec_addr`**：UMS512 BootROM 的恢复协议允许任意地址写 +
  执行（NCC Group 报告、TheGammaSqueeze/UnisocBypass BootROM 反汇编）。`spd_dump` 用
  `exec_addr 0x3ee8` 送入 `custom_exec_no_verify_3ee8.bin` 绕过 BROM 校验，然后把 FDL 文件放到
  内存地址（UMS512: FDL1 `0x5500`、FDL2 `0x9efffe00`）并 `exec` 跳转。
- **FDL1 和 SPL 共用加载地址**：社区项目 `LeoChen-CoreMind/spd_flasher`（RP2350）明确写到
  “FDL1 and SPL Loader share the same load address (`0x28007000`), so a patched SPL Loader
  can be sent in place of FDL1, booting arbitrary u-boot”。UMS512 上两者都从 0x5500 起
  （SPL DHTB 负载在 0x5700 运行），同理可以把我们的 `spl_a_open.img`（open SPL）作为首个
  载荷送进 SRAM 执行，而不是送原厂 FDL1。
- **FDL1-boot 现成方法**：TomKing062/CVE-2022-38694_unlock_bootloader wiki 的
  `patch_do_cboot-FDL1`：把 FDL1 中下载模式 `0x102` 改为启动模式 `0x104`
  （`fdl1-boot.bin`），然后把 SML/trustos/tee 和自定义 uboot 按地址送进内存后启动。
  UMS512 是 `fdl1-boot` 支持列表中的 SoC（部分设备标注 extra `fdl1-boot`）。
- **原厂 U-Boot 源码证实 `sprdisk` 只换 ramdisk**，不能链到主线内核。

### 本机已有资产

- BROM 进入方式：完全关机 → 按住**音量下** → 插 USB → 保持约 15 秒（`flash_brom.sh` 注释；
  成功时后置闪光灯常亮），USB 设备号 `1782:4d00`。
- `ezpad-m10-root/tools/工具包/spd_刷入用/`：
  - `fdl1-dl.bin`、`fdl2-dl.bin`（原厂 FDL，DHTB 头 0x200）；
  - `custom_exec_no_verify_3ee8.bin`（UMS512 CVE-2022-38694 payload）；
  - `spd_dump.exe`（仅 Windows；本机 macOS 无 Wine，需从
    `TomKing062/spreadtrum_flash` 源码编 macOS/libusb 版）。
- 自编译引导链：
  - `artifacts/spl_a_open.img`（open SPL，DHTB 4MB，源码在 `build/ums512_spl_armbian`）；
  - `artifacts/uboot_dhtb.img`（自编译 U-Boot，从 SD p1 读 extlinux）；
  - 已写好的 SD 卡镜像 `sd-card/ezpad-m10-debian13-sd.img`（p1 U-Boot、p2 bootfs/extlinux、
    p3 Debian rootfs）；
  - 主线内核/DTB 在 `artifacts/boot/`。
- 依赖注意：本机没有 Homebrew/libusb 头文件；编 `spd_dump` 需要先取 libusb（源码或二进制）
  和 `spreadtrum_flash` 源码，`make` 时可只编译 libusb IO 版本。

### 试法（均不写 eMMC）

1. 先验证 BROM 握手（不发送载荷）：关机按住音量下插 USB，macOS 应枚举 `1782:4d00`；
   `spd_dump --wait` 能连上并读版本即可（只读）。
2. 试“open SPL 替代 FDL1”：
   ```
   spd_dump --wait 120 exec_addr 0x3ee8 \
     fdl artifacts/spl_a_open.img 0x5500 \
     exec
   ```
   实际 `fdl` 命令对带 DHTB 头的镜像是否自动跳 0x200 需按 `spd_dump` 的 `send_file` 实现核对；
   如果直接送整文件不启动，就按 FDL1 的方式只送 0x200 之后的负载到 0x5500 或在 exec 前把
   入口改到 0x5700。open SPL 运行后应自己做 DDR、TrustOS 加载和 SD 卡 U-Boot 引导。
3. 若 open SPL 在下载模式状态下手动走不通，用 `fdl1-boot`：
   - 从 `fdl1-dl.bin` 打 TomKing062 wiki 的两个补丁（NOP 校验 + `0x102`→`0x104`，以及
     按 Android 11 的 SML/teecfg/trustos 地址补丁）；
   - 通过 `spd_dump` 把本机备份的 `sml_a` / `teecfg_a` / `trustos_a` 与自编译 U-Boot
     送进内存（地址按 wiki：非 ums9620 type1 为 sml 0x94000000、teecfg 0x94020000、
     trustos 0x94040000；`fdl1-boot` 的最后一个载荷是 sml），再启动自编译 U-Boot；
   - 自编译 U-Boot 的 extlinux 会读 SD 卡，启动主线内核和 Debian rootfs；
     此时 cmdline 由 extlinux.conf 传入，**不需要** B 槽方案里的 `CONFIG_CMDLINE_FORCE` 重编。
4. 风险：只影响本次 RAM 运行；失败后重新进 BROM/断电即可，不写 eMMC。主要未知：
   - macOS 编译 `spd_dump` 与 libusb 权限；
   - BROM 下载模式进 open SPL 是否会被其 boot-mode 判断导向下载而非启动（必要时按
     `fdl1-boot` 思路处理）；
   - open SPL 在 BROM recovery 状态下的 USB/时钟残留是否影响后续。

## 方案 B：`adb reboot sprdisk`（零写入但不是主线内核）

- 原厂 U-Boot `sprdisk_mode`：`adb reboot sprdisk` 设置 PMIC 重启原因
  `HWRST_STATUS_SPRDISK`（不写 eMMC），U-Boot 进入 `bootmode=sprdisk`，`vlx_nand_boot` 从
  `boot_a` 读 kernel/DTB 后，调用 `boot_sprdisk(0, ramdisk_addr)`：
  - 先看 `userdata` 的 `/sprdisk/ramdisk.img`（ext4）；
  - 否则挂 SD 卡 FAT，要求根目录有 `.sprdtest`，读取 `ramdisk.img` 替换 initrd；
  - kernel 仍是 eMMC 的 stock Android 4.14（`boot_a`），dtbo 仍用 eMMC。
- 可用于零写入临时跑 Debian 用户态（自定义 initramfs + switch_root 到 SD ext4），
  但由于不是主线内核、且 stock 内核无 kexec，不能作为主线驱动 bring-up/最终方案。
- 触发时会重启一次；先确保 SD 卡上有 `.sprdtest` 与 `ramdisk.img`，否则 `sprdisk mode
  failure` 后仍按原 Android ramdisk 流程走。

## 下一步

优先走方案 A：准备 macOS 版 `spd_dump`（源码 + libusb），然后请用户配合做一次
“关机 → 按住音量下 → 插 USB”验证 Mac 上出现 `1782:4d00`。这一步不写任何分区；
BROM 握手成功后先做只读查询，再试 open SPL/FDL1-boot 注入。若成功，即可在不写 eMMC 的
前提下从已写好的 SD 卡启动主线 Debian。
