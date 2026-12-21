# 原厂启动链静态核对（2026-12-20）

范围：仅使用 `backup/` 分区镜像、`research/` 反汇编材料、matching BSP 源码和已有 `uboot_log`。
不写入设备。目的：把“已经证实”“源码/格式推断”“离线无法证明”分开，给后续路线做可靠地基。

## 1. 启动链总图

```
BootROM（SoC 内部掩膜 ROM，未备份）
  -> eMMC boot0: DHTB 包装的 SPL (payload 0xef30, 证书公钥 rsa2048_0)
  -> SPL 初始化 DDR/PMIC/时钟，解析 misc A/B，加载并校验：
       teecfg  -> 0x94040000 (payload 0xa50)
       trustos -> 0x94060000 (payload 0x1793c0)
       sml     -> 0x94000000 (payload 0xf230)
       uboot_a -> 0x9f000000 (payload 0xcefe0，DHTB 头在 0x9efffe00)
  -> 正常路径把控制权交给 SML/ATF @0x94000000，参数 x0=0x94060000, x1=0x94040000
  -> SML/TrustOS 启动安全世界，进入非安全世界 U-Boot @0x9f000000
  -> 原厂 U-Boot 再次解析 misc 选槽；用 AVB 校验 vbmeta_a/b -> boot_a/b、dtbo_a/b、
     socko/odmko/l_modem/... 等链分区；设置 root of trust、bootargs
  -> 加载内核到 0x80080000、ramdisk 到 0xa0000000、DTB 到 0x9df00000
  -> 跳 Android 内核（或 B 槽方案中的主线内核）
```

## 2. 各阶段证据与细节

### 2.1 BootROM -> SPL（有边界）

- `backup/mmcblk0boot0.img` 和 `backup/mmcblk0boot1.img` 完全相同（SHA-256
  `a92a5c3d...`），都是 DHTB 版本 1，`mImgSize=0xef30`（61232 字节），`0x3c=0xef28`。
- SPL payload 后 `0xf130` 是 0x60 字节 signed-image 头，`0xf190` 是 `sprd_keycert`
  （0x254 字节）：
  - `certtype=1`（KEY）、`keybit_len=0x800`、`e=0x00010001`；
  - 公钥 modulus 与公开的 `rsa2048_0.pem` 一致；
  - `hash_data = SHA256(payload)`；
  - `hash_key = d3d6c6fe...` = `SHA256(rsa2048_1 公钥结构)`；
  - `type=1`、`version=0`，签名是 RSA-2048 PSS-SHA256(salt=32)，离线验签通过。
- **不能从分区离线证明的部分**：BootROM 具体校验哪些字段、eFuse 是否强制校验 SPL 的
  RSA 签名。RG Rotate 参考项目有“过期签名配改过的代码仍能启动”的记录，说明至少该机型
  BootROM 不强制 RSA；EZpad 的 fuse 状态未读。2026-12-19 未签名 `spl_a_open.img` 写 boot0
  后黑屏，但因没有串口/`uboot_log`，无法区分是 BootROM 拒绝还是 SPL 自身卡住。

### 2.2 SPL 内部流程（反汇编 + 源码对应）

原厂 `research/mmcblk0boot0_spl.bin`（61232 字节，无符号，VMA 从 0x5700 起）：

| 地址 | 行为 |
| --- | --- |
| 0x5700 → 0x5738 | 入口 `reset`：EL/CPTR/CNTFRQ 初始化、清 BSS |
| 0x5794 / 0x5fd4 | `Chip_Init`：DDR/PLL/PMIC/时钟基础初始化 |
| 0x57a0 → 0xfdf0 | 进入 SPL 主流程（对应源码 `nand_boot`） |
| 0xfeb8 → 0xfc74 | `load_partition_with_header("uboot_<slot>", 1 MiB, 0x9f000000, 0x9efffe00)` |
| 0xff64 → 0xffd0 → 0x10fa0 | 对 U-Boot 镜像证书做校验（`secboot_verify`） |
| 0xff80–0xffcc | 选择 SML 入口；正常路径 `x20=0x94000000`，x0=0x94060000，x1=0x94040000 后 `blr x20` |

重要行为：

- 原厂 SPL **不读取 SD 卡 U-Boot**；它只有 eMMC 路径（源码反汇编里也不存在 SD 控制器
  `0x71100000` 访问；只有 eMMC `0x71400000`）。SD 卡启动只存在于 `ums512_spl` 改造源码。
- A/B 槽选择：读取 `misc+0x800` 的 `bootloader_control`，magic `BCAB`、version 1、
  nb_slots 2、前 28 字节 CRC32。当前原厂 `misc`：A=`0xff 0x00`（priority15/tries7/
  successful1），B=`0x0f 0x00`（priority15/tries0/successful0，跳过）；选 A。
- `load_partition_with_header` 读 0x200 头，检查 `mImgSize + 0x400 <= 1 MiB`，再从分区
  0x200 偏移读 `mImgSize + 0x400` 字节到目标地址；所以证书/安全头跟在 payload 后。
- 安全镜像的证书已逐一离线核对：
  - `sml_a` / `trustos_a` / `teecfg_a` 都是 `certtype=0`（CONTENT），公钥都是
    `rsa2048_1`，签名均为 RSA-PSS-SHA256(salt=32) over `SHA256(hash_data || type || version)`
    （`CNTCERT_HASH_LEN=40`），全部通过；
  - `uboot_a` 是 `certtype=1`（KEY），公钥 `rsa2048_1`，签名 over
    `SHA256(hash_data || hash_key || type || version)`（`KEYCERT_HASH_LEN=72`），
    `hash_key=7728e30f...`（给下一级 vbmeta 公钥的哈希），通过。
  - 因此 `rsa2048_1` 私钥公开后，原厂 SPL 的可改后级包括 SML/TrustOS/TEECFG/U-Boot，
    但每级仍需按原厂证书格式重新签名或保持原样。
- 安全世界交接：正常路径 SPL 不是直接跳 U-Boot，而是调用 SML/ATF（`0x94000000`），
  传入 `x0=0x94060000`（trustos 基址）、`x1=0x94040000`（teecfg 基址）；随后
  SML/TrustOS 完成初始化再把控制权交给 `0x9f000000` 的 U-Boot。只有在
  `sysdump_security` 路径才直接跳 U-Boot。
- 交接前 SPL 还会：设置 secure DDR/外设 firewall（`sprd_firewall_config_pre/attr`，
  用 teecfg 的 tos_size）、关 AHB CE/EFS 时钟、设置 chipram env（BOOTLOADER_MODE_LOAD）
  等。源码中的 `CONFIG_SPL_FW_PARITY` 修复正是为对齐这一步；开源 SPL 在 EZpad 上失败
  仍未有日志可定位。

### 2.3 原厂 U-Boot 阶段

- 入口/存储布局：`uboot_a/b` 均 1 MiB 分区，payload 0xcefe0 + 证书 0x254；
  `uboot_a` 与 `uboot_b` SHA-256 相同（`8cb9ae49...`）。
- U-Boot 从 `0x9efffe00` 读取自己的 DHTB/证书，证书 `hash_key=7728e30f...` 对应下一级
  `vbmeta` 公钥；`vbmeta_a.img` 与 `vbmeta_b.img` 相同，`avbtool info_image` 显示
  `boot`/`dtbo` 链分区公钥 SHA-1 为 `ea410c1b46cdb2e40e526880ff383f083bd615d5`，
  与公开的 `rsa4096_boot.pem` 一致；`boot_a` footer 公钥 SHA-1 相同，salt
  `6e7a76be...`，props `com.android.build.boot.fingerprint` 和
  `com.android.build.boot.os_version:11`，rollback index/location 0。
- 原厂 U-Boot 正常启动日志（`uboot_log_stock_normal.bin`）显示 AVB 依次验证
  `vbmeta_a`、`boot_a`、`dtbo_a`、`socko_a`、`odmko_a`、`vbmeta_system_*`、
  `l_modem/l_ldsp/l_gdsp/pm_sys/l_agdsp/l_cdsp` 等全部通过，然后
  `set_root_of_trust succeeded`、`uboot postload`、`enter mode normal`、
  `init log partition header success`。
- Boot 镜像路径（来自 matching 源码和二进制字符串）：
  - 支持 `boot_img_offset_v01` 与 `v2` 等路径。
  - v0：不调用 `check_img_os_version`，DTB 取旧式 `SPRD` dt_table
    （magic `0x44525053`, version 1，entry 用 `platform_id=512, variant_id=1, soc_rev=0x20000`）；
    `merge_dtbo` / `merge_bootargs` 对 v0 不执行，DTB 原样交给内核。
  - v2：读取 Unisoc 新式 DT table (`0xd7b7ab1e`)，会按 U-Boot 自带 DTB 的 `sprd,sc-id`
    选择并叠加原厂 `dtbo`，且合并 bootargs；原厂 dtbo 的 phandle 指向原厂 DTB，不适合
    直接叠到主线 DTB。
  - 内核固定加载 0x80080000、ramdisk 0xa0000000、DTB 0x9df00000；**cboot 不把
    boot 头里的 cmdline 传给内核**（原厂 Android `/proc/cmdline` 中没有头里的
    `buildvariant=user`），所以主线内核必须把 `root=PARTUUID=...` 等用
    `CONFIG_CMDLINE_FORCE` 编进内核。
- 重启/电源状态：`pmic_misc_init()`（由 `board_init()`→`misc_init()` 调用）会：
  - 读 `ANA_REG_GLB_POR_SRC_FLAG` 到 `pbint_7s_flag`，清 `BIT_PBINT_7S_FLAG_CLR`；
    `check_reboot_mode()` 依赖 `is_7s_reset()` 返回的 `PBINT_7S_SW_FLAG`（0x1000）判断
    正常 7s reset 路径；
  - 读取并清零 `ANA_REG_GLB_POR_OFF_FLAG`（记录关机原因）。
  - 这些是**一次性硬件状态**。先跑任何 U-Boot 都会消费它们；原厂正常冷启动日志有
    `last shutdown flag ...0x200`、`is_7s_reset 0x1000`、`reset_mode (2)-(normal)`、
    `boot_reason: 7s reset`，无 USB 校准等待。
- `fastboot` 命令表里没有 `boot` 命令（只有 `getvar/download/flash/erase/powerdown/
  continue/reboot-*` 等），`fastboot boot` 只收包后正常重启，不能启动 RAM 镜像。

## 3. 已确认的卡点（与仍未证明的边界）

1. **确定：链式启动破坏原厂 U-Boot 的 PMIC 启动标志。** 我们自编译 U-Boot 的
   `board_init()` 先执行 `misc_init()→pmic_misc_init()`，清掉 7s reset / POR 标志；
   随后原厂 U-Boot 看到 `reset_mode (0)-(undefind mode)`，进入 `get_mode_from_pctool()`
   的 USB 校准等待并最终 `boot_reason: Pbint triggered`（`uboot_log_run2_chainfix.bin`）。
   这是链式路径与正常冷启动之间可源码级解释的确定差异；需要保存/恢复这些寄存器或提前
   链式加载才能消除。是否为黑屏的唯一原因还缺证据。
2. **确定：open SPL 失败仍无法归因。** 正确的 `rsa2048_0` 重签候选写 boot0、不插卡冷启动
   仍黑屏，没留下 `uboot_log`；失败可能在 BootROM 校验/熔丝，也可能在源码 SPL 的
   DDR/PMIC/secure-world 初始化，离线二进制不能区分，需 UART 日志。
3. **仍缺运行时观测**：没有串口，不能确认链式加载后 Android 内核是否真的执行、还是仅
   显示/USB 没工作。现有静态证据只能证明原厂 U-Boot 正常走到 `enter mode normal`；
   黑屏根因归到内核阶段之前/之后需要 UART 或内核早期日志。
4. **不代表核心机制不明**：上述未知是运行时/掩膜 ROM 验证，不影响已经由原厂 SPL 和
   原厂 U-Boot 自己完成的启动链；B 槽方案正是完全沿用这条原厂链，不依赖未知的自定义
   SPL/Boot 状态。

## 4. 基于以上事实的可行方法：原厂 B 槽启动 Linux

- 只使用原厂 SPL/原厂 U-Boot；改动的只有未激活的 `boot_b` 和 `misc` 的 A/B 元数据
  （`boot_a`、`vendor_boot_*`、`vbmeta*`、`dtbo*`、所有启动器分区全部不动）。
- 已验证/已准备：
  - `make-misc-select-b.py` / `artifacts/stockuboot/misc-select-b.img`：
    A priority14/tries7/succ1，B priority15/tries7/succ1，CRC `0xf06d5163`，
    与 stock misc 仅 7 字节不同；选择 B 且不触发 `ab_slot_rollback_spl()`。
  - `make-stock-uboot-bootimg.py`：v0 boot header + 旧式 SPRD dt_table（把
    `ums512-ezpad-m10.dtb` 原样给内核）+ 64 MiB AVB footer（rsa4096_boot、stock salt/props）；
    用现有 Image 试跑已通过 `avbtool info_image` 校验，证明打包/签名/元数据正确。
- 2026-12-20 14:41 已完成离线产物：重新挂载 `cs.dmg` 后重编
  `artifacts/boot/Image`（SHA-256 `da4f1b3f2f4a10d4c540b7c1cc19b94da086dd391280b1b195af32e11d587a80`，
  已带强制 cmdline），并用 `make-stock-uboot-bootimg.py` 生成
  `artifacts/stockuboot/boot-v0-avb.img`（SHA-256
  `3d62602bd30db7402fd6293109730bd68886c42dce2cfb7f024c17a3e1d03447`）；
  `avbtool verify_image` 验证 footer/vbmeta 与 boot hash 通过，v0 header、legacy
  SPRD dt_table、kernel/ramdisk/DTB 均逐字节核对通过。
- 写入顺序（需用户明确确认后）：先只写未激活 `boot_b` 并读回校验，此时 Android 仍从
  A 槽运行；再写 `misc-select-b.img` 切槽，让原厂 SPL/U-Boot 用 B 槽加载自定义 boot 镜像。
  回退：用 BROM 或 fastboot 写回 `backup/misc.img` 与 `backup/boot_b.img`。
- 代价：没有按键菜单（后续要菜单仍需在自定义 U-Boot 中修 PMIC 标志/UART 再验证）；
  主线 Linux 的显示/触摸/驱动首次启动仍需 UART 或 USB gadget 观察。
