# EZpad M10 SD 卡 Debian 13 (trixie) 启动镜像

> **状态声明（2026-12-19）**：这不是“全部驱动已适配完成”的成品。显示/触摸/按键/背光/
> 充电等只是按本机 dtbo 配好了参数，**均未真机验证**；Silead 触摸及多个外设尚未适配；
> rootfs 用户态借用了 Armbian 给 RK3566 板的 Debian 13 XFCE 镜像（见 §风险 6）。
> 完整驱动矩阵、rootfs 来源与 open SPL 风险见 [`../docs/PROJECT_STATUS.md`](../docs/PROJECT_STATUS.md)。

## 当前启动路线状态（2026-12-20）：设备已回原厂，写入路线暂停待定

- 2026-12-20 状态：签名 `uboot_a` 三轮实测均能链式加载原厂 U-Boot，但之后 Android 黑屏、
  无 adb，已全部 BROM 写回原厂；旧 open SPL（`spl_a_open.img`）是未签名镜像、写入 boot0 也
  黑屏并已恢复。随后生成并实测按原厂 `rsa2048_0` 格式签名的 open SPL 候选
  `../artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img`：写入 boot0 后不插 SD 卡冷启动
  仍黑屏无反应，已通过 BROM `brom-restore-boot0.sh` 写回原厂并校验成功，重新上电后 Android
  正常启动，所有分区均为原厂哈希。详见
  [`../docs/openspl-route-research.md`](../docs/openspl-route-research.md)。
  签名 `uboot_a` 的黑屏分析见
  [`../docs/uboot-chainload-black-screen-analysis.md`](../docs/uboot-chainload-black-screen-analysis.md)。
  B 槽 `boot_b + misc` 路线与 `fastboot boot` 路线也都未采用。
- 目标行为：插 SD 卡不按键 → 自编译 U-Boot 从 SD p2 extlinux 启动 Debian；按住音量键或
  无卡/无 extlinux → 链式加载原厂 `uboot_b` → Android。注意 chainload 后 Android 黑屏问题
  尚未解决，且插卡测试时不能只靠屏幕判断 Linux 是否启动。
- 详细步骤、哈希、回退脚本与待确认事项见
  [`../docs/uboot-signed-stock-spl.md`](../docs/uboot-signed-stock-spl.md) 与
  [`../docs/dual-boot-write-and-rollback-plan.md`](../docs/dual-boot-write-and-rollback-plan.md)。
- `sd-card/ezpad-m10-debian13-sd.img` 内 p1 仍是旧 U-Boot；做 open SPL 插卡测试前需先更新
  SD p1 为 EZpad 适配版。


## 文件

| 文件 | 说明 |
| --- | --- |
| `ezpad-m10-debian13-sd.img` | 8.3 GiB SD 卡整盘镜像（GPT：p1 uboot + p2 bootfs(FAT32) + p3 rootfs(ext4)） |
| `make-sd-image.py` | 从 `../artifacts/` 与 `../rootfs-mod.img` 重新生成镜像的脚本 |
| `flash-spl-open.sh` | 在已 root 的 Android 上备份并刷入 open SPL（默认只做检查/需手动确认） |
| `../artifacts/spl_a_open.img` | 2026-12-19 的未签名旧 open SPL（仅 DHTB，payload 58420 字节；不要直接刷入） |
| `../artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img` | 2026-12-20 带 `rsa2048_0` PSS 签名的 open SPL 候选（不插卡冷启动测试仍黑屏，已回滚） |
| `../artifacts/uboot_dhtb.img` | DHTB 包装的 U-Boot（596 KiB） |

## 镜像布局（GPT 分区）

| 分区 | 名称 | 起始 LBA | 大小 | 内容 |
| --- | --- | --- | --- | --- |
| p1 | `uboot` | 2048 (1 MiB) | 16 MiB | `uboot_dhtb.img`（raw DHTB） |
| p2 | `bootfs` | 34816 (17 MiB) | 256 MiB | FAT32：`Image.uimg`、`initrd-fw.cpio.gz`、`ums512-ezpad-m10.dtb`、`extlinux/extlinux.conf` |
| p3 | `rootfs` | 559104 | 8 GiB | ext4：Debian 13.7 trixie + XFCE + 本机内核模块/固件（UUID `55031bd1-733e-4e53-8fc8-a4c232d4ddcc`，PARTUUID `6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a`） |

## 写到 SD 卡

```sh
# macOS: 找到卡设备（例如 /dev/disk4），务必确认是 SD 卡而不是系统盘！
diskutil list
sudo dd if=ezpad-m10-debian13-sd.img of=/dev/rdisk4 bs=8m conv=fsync
# Linux:
# sudo dd if=ezpad-m10-debian13-sd.img of=/dev/sdX bs=8M status=progress conv=fsync
```

## 历史方案：把 open SPL 刷进 eMMC boot0（已实测失败，作废）

> 2026-12-19 实测写入 `spl_a_open.img` 到 boot0 后冷启动黑屏无响应，已通过 BROM 写回原厂
> boot0 恢复。当前方案是保持原厂 SPL 不动、写签名后的 `uboot_a`（见文首与
> `../docs/uboot-signed-stock-spl.md`）；以下保留为历史记录。

旧 open SPL 方案需要 eMMC 上的 SPL 变成开放版（跳过下一级镜像校验并支持从 SD 启动）。
**boot1 保持原厂不动**，作为回退；boot0/boot1 原厂备份已在
`../backup/mmcblk0boot0.img`、`../backup/mmcblk0boot1.img`。

两种方式：

### A. 在已 root 的 Android 上直接 dd（`flash-spl-open.sh`）

```sh
./flash-spl-open.sh --write /path/to/spl_a_open.img
```

脚本会：检查设备在线/root → 打印当前 boot0/boot1 的 SHA-256 与备份比对 →
解除 boot0 force_ro → 写入 → 读回比对。默认不带 `--write` 只检查不写。

### B. BROM / spd_dump（变砖恢复或 Windows 流程）

同原项目 `ezpad-m10-root` 的 `tools/工具包/spd_刷入用`：下载模式进 BROM，
`spd_dump ... w splloader spl_a_open.img`（或对应分区名）。原厂 `mmcblk0boot0.img`
可以刷回。FDL 地址用本项目实测的 `0x5500` / `0x9EFFFE00`。

## 启动与登录

- 插入写好镜像的 microSD 卡 → 完全关机（不是重启）→ 开机。
- SPL 在 SD 上找到名为 `uboot` 的 GPT 分区 → 加载 DHTB U-Boot →
  extlinux → `Image.uimg` + DTB + firmware-only initrd → `root=PARTUUID=` → Debian。
- 拔卡（或 SD 上没有可用的 `uboot` 分区）会回落到 eMMC 原厂 U-Boot → 原厂 Android。
- 启动菜单（extlinux）：默认 `ezpad`，10 秒超时。

默认账户（已预设）：

| 用户 | 密码 | 说明 |
| --- | --- | --- |
| `ezpad` | `ezpad` | UID 1000，sudo 免密，XFCE 自动登录 |
| `root` | `ezpad` | 串口/本地控制台登录（建议登录后修改） |

通过串口/终端看启动日志：`console=ttyS1,115200n8`；图形控制台 `tty0`。
桌面环境：XFCE（lightdm 的 `display-manager.service` 已启用，自动登录 `ezpad`）。

## 当前已知的 bring-up 风险（诚实记录）

1. **未在真机实际验证冷启动**：构建环境无法插卡/操作实体按键，镜像按已知信息构建并做了
   静态校验（GPT CRC、ext4 e2fsck、DHTB 哈希、kernel/DTS 编译通过）。
2. **触摸**：内核已启用主线 `CONFIG_TOUCHSCREEN_EDT_FT5X06=y`（compatible
   `edt,edt-ft5506` @ i2c3 0x38，中断 GPIO 144，复位 GPIO 145）。原机有 FocalTech 和
   Silead 两个触摸输入设备，**Silead 未启用**（主线 silead 驱动与厂商驱动不是同一套）。
3. **面板**：参数来自本机 `dtbo_01`（4 lane、RGB888、153.6 MHz、1200×1920、DCS
   `78=11`、`14=29`）。供电 GPIO 映射按 dtbo 的 avdd=28、dvdd=87、rst=50、stby=51
   填到主线 `panel-generic-dsi` 的 vdd/iovcc/enable-gpios；vghl=130 未控制。
   如果点不亮，优先怀疑供电使能/时序和 DCS 解释。
4. **reserved-memory** 已按本机 stock DTB + dtbo overlay 重写（audio/sipc/sensorhub/
   audiodsp/cp/iq/sml/tos/logobuffer/faceid/vdsp/framebuffer/writeback/ramoops/debug）。
5. **U-Boot** 目前基于 `ums512_rg_rotate_defconfig`（DHTB 包装、SD 4-bit 等由 plorpos
   分支提供），尚未针对 EZpad 做独立 U-Boot 设备树（按键/logo/面板 GPIO 仍是 RG Rotate 的）。
   它能从 SD 加载 U-Boot 并走 extlinux，SD 启动链可用；但 U-Boot 阶段的屏幕 logo/按键
   行为可能不对，Linux 接管显示后会按我们的 DTB 重新初始化面板。
6. **rootfs 用户态**来自 Armbian community 的 Debian trixie XFCE 镜像（原板是 RK3566
   Eltay rm66）：已改 hostname=ezpad-m10、建 ezpad 用户、设密码、lightdm 自动登录、
   移除 armbian-firstrun / armbian-resize-filesystem 首次启动服务、去掉首次登录标志文件。
   原 RK3566 内核/模块仍在 `/boot` 与 `/usr/lib/modules`（不参与启动，只占空间）。
7. **音频/Wi-Fi/蓝牙**：firmware 已放入 initrd 和 rootfs（agdsp、pm_sys、wcnmodem、
   pm_bootcode），但音频路由、Wi-Fi 射频校准、蓝牙等未逐项验证。

## 构建产物位置

- `../build/linux-mainline-sprd`（`<kernel-tree>` 软链接）内核源码，已应用设备补丁
- `../build/../../cs/M10/out-kernel` 内核构建输出（`Image`、`ums512-ezpad-m10.dtb`、modules）
- `../kernel-patches/` 干净的设备补丁（即 `board/0001-*.patch`）
- `../docs/macos-host-build/` macOS 上编译内核的指南与临时 host 兼容补丁（与设备无关）
- `../artifacts/` 中间产物（uImage、initrd、U-Boot DHTB、SPL、模块 staging、certs 等）
- `../backup/` 平板全部关键分区原厂备份
