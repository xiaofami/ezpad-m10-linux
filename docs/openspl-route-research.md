# Open SPL 路线复核（离线研究与实测，2026-12-20）

## 最新实测结果（2026-12-20，已回滚）

- 在用户明确确认后，把正确签名的候选 `spl_a_open_signed_rsa2048_0.img` 写入
  `/dev/block/mmcblk0boot0`，设备内读回 SHA-256
  `e93e33e01cbc848cb7adc898e549a084dba850bc3e943ba45ed144b773528269` 一致；
  `boot1`、`uboot_a`、`uboot_b`、`misc` 保持原厂哈希。
- 正常关机，**不插 SD 卡**冷启动：仍然黑屏无反应，adb 一直未上线；这次也没有保留下
  `uboot_log`，因此无法从日志区分是 BootROM 拒绝还是源码 SPL 在 EZpad 上卡在
  DDR/PMIC/secure-world 初始化。
- 随后进入 BROM 执行 `brom-restore-boot0.sh`，输出
  `BOOT0 RESTORED: MATCHES STOCK BACKUP`；重新上电后原厂 Android 正常启动
  （`sys.boot_completed=1`，`slot=_a`），读回 `boot0/boot1/uboot_a/uboot_b/misc` 全部为原厂哈希。
- 结论：即使按原厂 `rsa2048_0` 格式重新签名，from-source open SPL 在 EZpad 的“不插卡
  直接回原厂 Android”路径也没有启动成功。之前“未签名导致失败”的解释不再充分；open SPL
  路线当前不建议继续盲试，设备保持原厂状态。

## 结论摘要（以下为 2026-12-20 写入前的离线研究记录）

1. 2026-12-19 深夜写进 `boot0` 的 `artifacts/spl_a_open.img` 是 **Armbian fork 的
   `open` 变体，只有 DHTB 头，没有任何 SIMGHDR 安全头/RSA 证书**；而 EZpad 原厂
   `boot0` 是完整的 `rsa2048_0` 签名镜像（已离线验签通过）。因此那次黑屏不能作为
   “open SPL 在本机不可用”的结论：如果 BootROM 启用了 SPL 签名校验，会直接拒绝
   未签名镜像，根本不会执行 open SPL。
2. 即使 BootROM 不校验，那次测试还同时插着一张 SD 卡，卡上 p1 仍是旧的 RG Rotate
   风格 U-Boot（`artifacts/uboot_dhtb.img`，不是 EZpad 适配版），并且没有测过“不插卡
   开机”。所以那次变量不唯一，黑屏也可能来自 SD 上的旧 U-Boot / 未适配的 Linux 显示，
   而不是 open SPL 本身。
3. 已离线生成并按原厂格式正确签名的 open SPL 候选：
   `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img`
   （SHA-256 `e93e33e01cbc848cb7adc898e549a084dba850bc3e943ba45ed144b773528269`）。
   它复用我们已审查过编译兼容改动的 Armbian `open` payload（58420 字节，
   `CONFIG_SECBOOT` + `CONFIG_SPL_SKIP_IMG_VERIFY` + `CONFIG_SD_BOOT`），外层用
   `rsa2048_0` RSA-PSS 签名，证书字段和 EZpad 原厂 SPL 逐项对齐，验签通过。
   **该候选随后在 2026-12-20 实测中仍黑屏并已回滚，见文首“最新实测结果”。**
4. 如果以后验证，第一步必须只测**不插 SD 卡的冷启动**：这时 open SPL 从 eMMC 加载原厂
   SML/TrustOS/TEE 配置和原厂 `uboot_a`，不经过我们自编译的 U-Boot，预期直接正常进入原厂
   Android。只有这一步通过，才能说明签名 open SPL 的 BootROM 校验、EZpad DDR/PMIC 初始化、
   secure-world 交接都没有问题。
5. 即使 open SPL 可用，也**不会自动解决**之前“自编译 U-Boot 链式加载原厂 U-Boot 后
   Android 黑屏”的问题：插卡从 SD 启动时 U-Boot 仍是我们自编译的版本，按住音量上链式加载
   原厂 U-Boot 仍走同一段 chainload 逻辑；而不插卡路径完全绕过自编译 U-Boot，不受影响。

## 1. 原厂 EZpad boot0 的签名结构（离线核实）

对 `backup/mmcblk0boot0.img`（设备当前 `a92a5c3d...`）和 BROM 只读预检
`artifacts/dual-boot-prep/preflight-splloader.bin` 核对，两者前 62436 字节一致：

- DHTB header 512 字节：magic `DHTB`，version 1，`0x08..0x28` 全零（原厂未填 DHTB hash），
  `0x30 = 0xef30`（payload 61232 字节），`0x3c = 0xef28`（payload size - 8），`0x40 = 0`。
- payload 从 `0x200` 到 `0xf130`，SHA-256
  `421033f6bc5bb71cb4582b4799c9d1662088d74b2f0f03a5b78df1f1b340f9b1`。
- 安全头在 `0xf130`（0x60 字节）：前 8 字节为全零（这个 BSP 版本没有 `SIMGHDR` ASCII
  magic），随后 version=0、0，`size=0xef30`、`data_off=0x200`、`cert_size=0x254`、
  `cert_off=0xf190`，其余全零。
- 证书在 `0xf190`（0x254 字节）：`ctype=1`、`keybits=0x800`、`exponent=0x10001`、
  modulus 与公开的 `rsa2048_0.pem` 完全一致；`hash_data = SHA256(payload)`；
  `hash_key = d3d6c6fea9467bee66a8cb3f9eb095ff5c8f197dfd895290f8aef097e24d681c`
  （即 `rsa2048_1` 公钥结构哈希，也是原厂 U-Boot 证书里 SPL 固定的下一级 key hash）；
  `algorithm=1`、`version=0`；签名为 RSA-PSS-SHA256(salt=32)，PyCryptodome 验签通过。
- 有效内容总长 `0xf3e4`（62436 字节），其余到 4 MiB 为全零。

对照原厂 `backup/uboot_a.img`：payload 0xcefe0，证书同样在 payload 之后 +0x60 处，
签名用 `rsa2048_1`，`hash_key = 7728e30f...`（vbmeta 公钥哈希）。整条链为：

```
BootROM（rsa2048_0） -> SPL（校验下一级 hash_key = rsa2048_1 公钥哈希）
  -> uboot_a/b（rsa2048_1，hash_key = vbmeta 公钥哈希） -> vbmeta/boot AVB
```

## 2. 上次 open SPL 尝试的实际内容

`artifacts/spl_a_open.img`（SHA-256
`0d80391f2acf9761e579473804c3c29c87f79915a927ec862bc50fa9c1e29a48`）实际是
`build/ums512_spl_armbian/out/open/spl_a_open.img` 的拷贝：

- DHTB header：`0x08..0x28` 填了 payload SHA-256，`0x30=0xe434`（payload 58420 字节），
  `0x3c=0`、`0x40=0`；
- payload 之后没有任何安全头/证书，`0xe634` 之后全零；即 **unsigned**。
- 该产物来自 `crackerjacques/ums512_spl` 分支 `armbian` 的 `open` 变体；其 README 明确说
  `open` 是未签名镜像，“如果设备是 secure-boot fused，BootROM 会拒绝 unsigned SPL，需要
  upstream 的 `signed-open`”。

关键点：`open` 源码本身（`CONFIG_SECBOOT` + `CONFIG_SPL_SKIP_IMG_VERIFY` +
`CONFIG_SPL_FW_SEG7` + `CONFIG_SPL_FW_PARITY`）并不等于原厂签名格式；没有外层
`rsa2048_0` 证书时，是否可启动取决于本机 BootROM 的 fuse 状态。RG Rotate 上的
`patch_stock_spl.py` 经验（旧签名+不同代码仍能启动）只证明 RG Rotate 那台不强制 SPL RSA
校验，不能外推到 EZpad。

另外，上次测试时插的 SD 卡，其 p1（GPT 分区名 `uboot`，LBA 2048）里是
`artifacts/uboot_dhtb.img`（18:15 的旧版，payload 0x94e00，`plorpos`/RG 风格构建），
不是后来做的 EZpad 适配版 `artifacts/uboot_dhtb_ezpad.img`。旧镜像即使被 open SPL 加载，
其板级初始化/显示适配也不是针对 EZpad 验证过的，屏幕全黑不能区分“SPL 没跑起来”和
“U-Boot/Linux 跑起来但没显示”。

## 3. Armbian 树的本地改动审查

`build/ums512_spl_armbian` 的 23 个未提交修改已逐项核对，全部是 macOS/clang 构建兼容
改动，没有改变启动逻辑：

- `chipram/Makefile`：用 `padbin` 代替 `llvm-objcopy --pad-to`（后者在主机上行为不同）。
- `arch/arm/cpu/armv7|armv8/config.mk`：删掉 clang 不支持的 `-ffixed-r8`。
- `sprd_dmc` / `ddr_init` 下大量 `dmc_mrw` 重命名为 `dmc_mrw_misc` / `dmc_mrw_dram`、
  宏去掉空格换行等：避免同一符号在 clang/lld 下多定义；只是重命名，没有改参数/算法。
- 其余为 CRLF/行尾空白、注释里的乱码字节清理。

已构建出的 `out/open/nand_spl/u-boot-spl.bin`（58420 字节，SHA-256
`f2bfba8a4b159592eaeabdcf063cfde912b189302c89a6715715e96916f90794`）的
`out/open/include/config.h` 确认包含：`CONFIG_SECBOOT`、`CONFIG_SPL_SKIP_IMG_VERIFY`、
`CONFIG_SD_BOOT`、`CONFIG_SPL_FW_SEG7`、`CONFIG_SPL_FW_PARITY`、`CONFIG_SPL_BOOT_VIBRATE`；
`CONFIG_SD_BOOT_SKIP_KEYS` 未启用。`secboot_verify()` 在 `CONFIG_SPL_SKIP_IMG_VERIFY`
下直接返回成功。

上游 `build/ums512_spl`（thwonp rotate，`ed5b882`，README 称是从源码构建的
`signed-open` 已在 RG Rotate 真机验证）没有我们这套 clang 兼容改动，直接用当前工具链
构建会在 `-ffixed-r8` 处失败；其 `signed-open` 还需要 x86 Linux 的 `imgheaderinsert_secure`
/`sprd_sign`。因此离线候选采用已审过、可构建的 Armbian `open` payload，再用 Python
按 EZpad 原厂格式签名。

## 4. 离线签名工具与候选

新增 `artifacts/dual-boot-prep/sign-spl.py`：

- `verify <img>`：解析并校验上述 EZpad SPL 的 DHTB/安全头/RSA-PSS 证书；
  对 `backup/mmcblk0boot0.img` 验证通过。
- `sign <payload> <out>`：按原厂 EZpad SPL 的字段布局生成 4 MiB 镜像：
  DHTB 头（保留原厂把 hash 字段留零的做法、`0x3c=size-8`、`0x40=0`）、96 字节安全头
  （前 8 字节零 magic，版本 0）、0x254 字节证书（rsa2048_0、PSS-SHA256 salt=32、
  `hash_key=d3d6c6fe...`），末尾补零到 4 MiB。

用 `build/ums512_spl_armbian/out/open/nand_spl/u-boot-spl.bin` 生成的候选：

- 文件：`artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img`
- 大小：4 MiB（4194304 字节）
- SHA-256：`e93e33e01cbc848cb7adc898e549a084dba850bc3e943ba45ed144b773528269`
- payload：0xe434（58420）字节，安全头 `@0xe634`，证书 `@0xe694`，有效区 `0xe8e8`
- 验签输出：`PSS-SHA256 salt=32 verified`，`hash_key = d3d6c6fe...`，modulus=rsa2048_0
- 2026-12-20 已写入 boot0 做不插 SD 卡冷启动测试，仍黑屏；随后已通过 BROM 回滚原厂，见文首。

## 5. 与 EZpad 板级相关的离线核对

- **A/B 槽选择**：`backup/misc.img` 的 `0x800` 处 BCB 解析为 suffix `_a`、magic
  `0x42414342`、version 1、nb_slots=2；slot0 `byte0=0xff`（priority 15、tries 7、
  successful 1，未损坏），slot1 `byte0=0x0f`（priority 15、tries 0）。SPL 的
  `spl_select_slot()` 会选 slot0，即 `_a`，和 Android `ro.boot.slot_suffix=_a` 一致。
  当前 A/B 的 `sml/trustos/teecfg/uboot` 四个安全镜像两槽内容各自相同（SHA-256 一致），
  `boot_a` 与 `boot_b` 不同，最终由原厂 U-Boot 再按 misc 选 `boot_a`。
- **SD 卡分区查找**：当前 SPL 源码优先看 SD GPT 分区名（`uboot` / `uboot_a` / `uboot_b`），
  若卡上没有 `sml` 分区则走 hybrid：安全世界从 eMMC 槽读取，U-Boot 从 SD p1 读取。
  我们现有 SD 镜像的 p1 GPT 名就是 `uboot`（LBA 2048，16 MiB），匹配源码路径；README
  里“raw sector 200”是旧版 legacy fallback，不是必须的放置方式。
  物理 SD 卡和 `sd-card/ezpad-m10-debian13-sd.img` 的 p1 目前仍是旧版
  `artifacts/uboot_dhtb.img`，若以后做插卡测试，必须先把 p1 换为 EZpad 适配 U-Boot。
- **DDR/PMIC 兼容性**：from-source SPL 用的是 vendored chipram 通用 `ums512_1h10` /
  sharkl5pro 初始化，DDR 频率 1024 MHz、LPDDR3 自动探测、SC2730 PMIC；源码与 EZpad 原厂
  SPL 属于同一板型系列，但没有 EZpad 真机运行记录。这是 open SPL 路线剩下的主要硬件
  不确定性，只有“不插卡冷启动进 Android”能一次性验证它。
- **BootROM 签名校验**：本机 fuse 状态尚未实证，但候选已按原厂同一把公钥
  `rsa2048_0`、同一证书布局、同一 hash_key 重新签名；无论 BootROM 是否启用校验，都应按
  原厂 SPL 的验证路径被接受（这是基于原厂镜像结构对齐的推断，未上机验证）。

## 6. 仍未解决的依赖

1. **自编译 U-Boot 链式加载原厂 U-Boot 后 Android 黑屏**：此前用原厂 SPL + 签名
   U-Boot（RG DTB 和 EZpad 原厂 DTB 两个版本）都能进入原厂 U-Boot 并走完 AVB/面板初始化，
   但之后黑屏、无 adb。该问题与 open SPL 无关，插卡启动后若要按键返回 Android，仍需修
   chainload 路径（或者拔卡/切换启动路径）。不插卡的 open SPL 路径不经过自编译 U-Boot，
   不受此问题影响。
2. **Linux 侧可观测性**：当前自编译 U-Boot 不驱动 EZpad 面板，主线内核显示驱动也未真机
   验证，串口不可用。即使 open SPL 成功从 SD 卡加载了 U-Boot 和 Debian，屏幕黑屏也不能
   证明启动失败。做插卡验证前应准备只读可观测手段（例如 pstore/ramoops、USB gadget
   控制台、或先完成显示驱动验证），避免再次用“看屏幕”猜结果。
3. **驱动与 4G/VoLTE**：仍按 `docs/PROJECT_STATUS.md` 的驱动矩阵推进，open SPL 只解决
   启动入口，不改变驱动进度。

## 7. 如果以后要验证的控制变量顺序（2026-12-20 已执行一次并失败，需重新分析后再决定）

前提：当前 eMMC 全部原厂、设备在 Android 可用；任何写入前先跑只读 BROM 预检并确认哈希；
只写 `boot0`，`boot1` 始终保留原厂；失败立即 `brom-restore-boot0.sh` 写回并校验。
本节记录的是写入前拟定的步骤，按此完成的一轮实测结果见文首“最新实测结果”：候选镜像写入后
不插卡冷启动仍黑屏，已自动恢复原厂，不再是待执行计划。

1. 离线确认 `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img` 哈希与验签输出。
2. 写 `boot0`（`/dev/block/mmcblk0boot0`）并读回 SHA-256 等于候选；
   `boot0` 写入脚本见 `sd-card/flash-spl-open.sh`（需 `--write` 并手动确认）。
3. **完全关机，确认不插 SD 卡**，冷启动。预期：原厂 Android 正常启动并可 adb 在线。
   - 若成功：证明签名 open SPL 通过 BootROM、完成 EZpad 硬件/secure-world 初始化，且
     eMMC U-Boot 回落路径正常。此后才考虑刷新 SD p1 为 EZpad 适配 U-Boot 做插卡测试。
   - 若失败（黑屏）：不要反复重启；彻底断电进 BROM，先读 `uboot_log`/确认 USB 状态，再执行
     `artifacts/dual-boot-prep/brom-restore-boot0.sh` 写回原厂 `boot0`，读回
     `BOOT0 RESTORED: MATCHES STOCK BACKUP` 后再上电确认 Android。
4. 任何插卡测试前：先把 SD p1 更新为 EZpad 适配版（`uboot_dhtb_ezpad.img` / 新 SD 镜像），
   并准备不依赖屏幕的观测手段；不要在“旧 SD U-Boot + 显示未适配”的状态下判断 open SPL
   成败。

## 8. 相关产物

| 文件 | 说明 / 哈希 |
| --- | --- |
| `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img` | 4 MiB 签名 open SPL 候选，SHA-256 `e93e33e01cbc848cb7adc898e549a084dba850bc3e943ba45ed144b773528269`（2026-12-20 写入 boot0 测试后已回滚） |
| `artifacts/dual-boot-prep/sign-spl.py` | 生成/校验 EZpad SPL 的 DHTB + rsa2048_0 PSS 容器 |
| `build/ums512_spl_armbian/out/open/nand_spl/u-boot-spl.bin` | 未经外层的 open payload，58420 字节，SHA-256 `f2bfba8a4b159592eaeabdcf063cfde912b189302c89a6715715e96916f90794` |
| `artifacts/spl_a_open.img` | 2026-12-19 曾写入 boot0 的未签名旧产物，SHA-256 `0d80391f2acf9761e579473804c3c29c87f79915a927ec862bc50fa9c1e29a48` |
| `artifacts/dual-boot-prep/brom-restore-boot0.sh` | 写回原厂 boot0 并校验的 BROM 回退脚本 |
