# 基于 base618/ums512_spl/u-boot-ums512 的双系统可行性评估（保留 Android）

日期：2026-12-19

> 2026-12-20 复核提示：本文是早期可行性评估。原 `artifacts/spl_a_open.img` 为未签名旧产物，
> 2026-12-19 写 boot0 黑屏后已恢复，不能据此判定 open SPL 不可用；最新离线签名候选、原厂
> boot0 签名结构、变量核对与仍存在的依赖见
> [`openspl-route-research.md`](openspl-route-research.md)。另外，自编译 U-Boot 链式加载原厂
> U-Boot 后 Android 黑屏的问题仍未解决，详见
> [`uboot-chainload-black-screen-analysis.md`](uboot-chainload-black-screen-analysis.md)。

## 结论

- `thwonp/base618` 的路线适合 EZpad M10 的“Android + Debian 共存、开机选择”目标：
  **eMMC 只写 boot0（`splloader`，4 MiB）的 open SPL，Android 所有分区不动**；U-Boot、内核、
  initrd、Debian rootfs 全放 SD 卡。
- 双启动机制已经在该系源码中实现：
  - SD 卡插入且不按键 → open SPL 从 SD p1 加载自编译 U-Boot → extlinux → Debian；
  - 开机按住音量上 → U-Boot 链式加载 eMMC `uboot_a` 的原厂 U-Boot → Android；
  - 无 SD 卡 → open SPL 走原厂 `uboot_a/b` → Android。
- 机制可行性高（同 SoC/同 `ums512_1h10` 平台的 RG Rotate 已实机验证），但 EZpad M10 需要
  板级适配：SPL 的 DDR/PMIC 初始化要在本机验证；U-Boot 的按键/面板/充电/logo 逻辑当前是
  RG Rotate 专用的，必须改为 EZpad M10 的硬件（或先禁用非必要显示/充电逻辑）。
- 写入前提：先用 BROM 下载模式验证可恢复（`1782:4d00`，本地 `flash_brom.sh` 提供流程与
  `spd_dump.exe`/FDL）。只写 boot0，boot1 保持原厂作为 BootROM 回退。

## base618 启动链

```
BootROM
  -> eMMC boot0 splloader（open SPL，唯一改写的 eMMC）
       +-- 有 SD 卡：加载 SD p1 的 U-Boot（DHTB）
       |     -> 不按键：extlinux.conf -> Image.uimg + initrd-fw + EZpad DTB -> Debian (SD p3)
       |     -> 按住音量上：chainload eMMC uboot_a（原厂） -> Android（A/B 原样）
       +-- 无 SD 卡：加载 eMMC 原厂 uboot_a/b -> Android
```

- Android 所需固件（agdsp、pm_sys、pm_bootcode、wcnmodem）仍在 eMMC 分区里；Linux 用的
  `initrd-fw.cpio.gz` 和 rootfs 固件已从本机提取，双系统互不破坏。
- base618 的 `flash-spl-android.sh` / `flash-spl.sh` 只写 `splloader`（boot0），先备份；
  boot1（`splloader_bak`）保留原厂。boot0 校验失败时 BootROM 会退回 boot1。
- base618 的 `thwonp/ums512_spl` `plorpos-cm4` 相对 `crackerjacques/ums512_spl` `armbian`
  只多跳过 `cm4_sec()`（让 Linux 可以启动 CM4/深睡）；基础 SD+Android 双启动用我们现有的
  `spl_a_open.img`（armbian 分支）即可，之后可升级到 plorpos-cm4 版本。

## 本机已具备的组件

- `artifacts/spl_a_open.img`：按 `ums512_spl` `armbian` 分支编译的 open SPL（4 MiB，DHTB）。
- `artifacts/uboot_dhtb.img`：按 `thwonp/u-boot-ums512` `plorpos` 提交 `b0e6147` 编译；
  strings 已确认包含 `extlinux diagnostic scan`、`volup held, chainloading` 等逻辑。
- `build/base618`：完整源码与脚本参考（flash-spl、make-card、extract-firmware、initrd）。
- 已写好的 SD 卡镜像 **`sd-card/ezpad-m10-debian13-sd.img`**（p1 U-Boot、p2 bootfs/extlinux、
  p3 本机 Debian rootfs）；GUID 与 extlinux 的 `root=PARTUUID=` 在 `sd-card/make-sd-image.py`。
- 本机主线内核 `artifacts/boot/Image`（7.1.0-rc1-sprd-ums512+）和 EZpad DTB
  `artifacts/boot/ums512-ezpad-m10.dtb`；rootfs 内含本机模块与固件。
- 备份：`backup/mmcblk0boot0.img`（原厂 boot0/Spl）、`backup/mmcblk0boot1.img`（原厂 boot1）。

## EZpad M10 必须适配的点

1. **打开 SPL 的硬件兼容性（最大未知）**：
   - open SPL 负责 DDR 初始化、PMIC/DVFS、A/B 选择、SML/TrustOS/U-Boot 加载。它来自
     RG Rotate（`ums512_1h10`，同 T618/UMS512），但 EZpad M10 的 DDR 颗粒/容量/训练参数和
     板级 PMIC 配置可能与 RG Rotate 不同。
   - 需要核对 `build/ums512_spl_armbian` 的 DDR 配置与 EZpad 原厂 SPL/DTB；在具备 BROM 恢复
     手段的前提下，只写 boot0 进行验证。若 DDR 初始化不兼容，需要移植原厂 SPL 的 DDR 参数
     （工作量中等）。
2. **U-Boot 板级适配（当前是 RG Rotate 专用）**：
   - `board/spreadtrum/ums512_1h10/extlinux_diag.c` 的 `volup_pressed()` 读 `ap_gpio 30`；
     EZpad 的按键在 mainline/stock DTS 中是：音量上 `ap_gpio 125`、音量下 `ap_gpio 124`、
     电源 `ap_gpio 1`。如果直接烧 RG Rotate 的 U-Boot，音量上不会触发 chainload，且
     GPIO30 在本板可能是别的用途，必须改。
   - `HALL_GPIO 54`、`AW32257` 充电/温度（i2c 0x6a）、720x720 面板/logo 都是 RG Rotate 的；
     EZpad 的充电 IC 是 BQ2560x@i2c4 0x6b，屏幕是 1200x1920 `ek79208` 面板，没有旋转霍尔。
     首次适配应禁用或替换这些逻辑（不显示 logo/不做充电界面），确保 U-Boot 能直接 extlinux
     启动 Linux；面板显示/开机菜单以后再补。
   - chainload 原厂 U-Boot 的 `uboot_a` 地址/文本基址与 stock uboot 一致（base618 已验证 RG
     Rotate Android 12；本机为 Android 11，需实测）。Android 11 的 `uboot_a` DHTB 大小
     `0xcefe0`，1 MiB 分区够用。
   - U-Boot 的 defconfig/DTS 需要新增 EZpad M10 变体，不再用 `ums512_rg_rotate`。
3. **extlinux 与 rootfs 路径**：
   - 现有 U-Boot extlinux 扫描 `mmc 1:1`、`mmc 1:2` 下的 `/extlinux/extlinux.conf` 或
     `/boot/extlinux/extlinux.conf`；确认 SD p2 中路径和 `append root=PARTUUID=<p3>` 与现有
     SD 镜像一致（`sd-card/make-sd-image.py` 可核对/重建）。
   - 现有 SD 卡上的内核没有强制内置 cmdline；U-Boot extlinux 会传 `append root=...`，所以
     之前因超时中断的 `CONFIG_CMDLINE_FORCE=y` 重编对 base618 路线不是必需。
4. **开机选择**：
   - 可先实现“**卡+按键选择**”：有卡默认 Debian；有卡开机按住音量上加电 → chainload 原厂
     U-Boot → Android；无卡 → Android。无需屏幕菜单即可满足“开机选择”。
   - 若要**屏幕菜单**（音量键上下选择 Debian/Android）：需要先把 U-Boot 的显示驱动/DTS
     适配到 EZpad 的 `ek79208` 面板并实现 input/menu；这是额外工作，可后做。
5. **Android OTA**：Android 系统升级可能重写 `splloader`（boot0）恢复原厂 SPL，使 SD 启动失效
   （不是变砖，重新刷 open SPL 即可）；双系统期间应关闭自动更新或升级后重刷。Android A/B
   分区本身不需要动，原厂 `uboot_a` 也保留。

## 建议的推进顺序

1. 先验证 BROM 恢复：关机 → 按住音量下插 USB → Mac 出现 `1782:4d00`；用 `spd_dump`/
   FDL 做一次只读查询（或至少确认备份/恢复流程可用）。本机目前只有 Windows 版
   `spd_dump.exe`，macOS 版需从 TomKing062/spreadtrum_flash 编译（libusb）。
2. 做 EZpad 的 U-Boot 适配（按键 GPIO125/124/1，禁用 RG Rotate 的 hall/充电/logo 逻辑，
   extlinux 启动，保留 chainload 原厂 U-Boot），编译并重包 DHTB；先只改 SD 卡 p1 测试
   （boot0 仍原厂，open SPL 还没写，不能测 SD U-Boot；可在 BROM 验证时用 RAM 注入测试，
   或直接写 open SPL 后测）。
3. 核对/确认 open SPL 的 DDR/PMIC 兼容性；备份 boot0/1 后再写 boot0（只写 4 MiB
   `splloader`，boot1 不动），逐级验证：
   - 无卡 → Android 启动；
   - 插卡不按键 → Debian 启动；
   - 插卡按住音量上 → Android 启动。
4. 后续再移植 base618 对内核/驱动的通用修复（时钟 probe、CM4、Wi-Fi/BT、深睡等）和
   U-Boot 屏显/菜单。

## 参考

- `thwonp/base618`: `docs/install.md`、`docs/boot-chain.md`、`docs/firmware.md`、`docs/quirks.md`
- `crackerjacques/ums512_spl` (`armbian`), `thwonp/ums512_spl` (`plorpos-cm4`)
- `thwonp/u-boot-ums512` (`plorpos`) `board/spreadtrum/ums512_1h10/extlinux_diag.c`
- `beebono/rg-rotate-linux`, Armbian `anbernic-rg-rotate` (`sprd-ums512`)
