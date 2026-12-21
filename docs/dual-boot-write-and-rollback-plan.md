# EZpad M10 双启动写入方案与回退手册

更新时间：2026-12-20

> **2026-12-20 状态更新（优先阅读）**：两条写入路线都已在真机试过并全部回滚到原厂 eMMC。
> 1) 写签名 `uboot_a` 的三轮测试（RG DTB、EZpad 原厂 DTB）都能链式加载原厂 U-Boot 并走完
> AVB/面板初始化，但之后 Android 黑屏、无 adb；2026-12-20 08:12 已通过 BROM 写回原厂
> `uboot_a` 并读回 `UBOOT_A RESTORED: MATCHES STOCK BACKUP`，设备已关机（恢复后尚未上电确认）。
> 详见 [`uboot-chainload-black-screen-analysis.md`](uboot-chainload-black-screen-analysis.md)。
> 2) 旧 open SPL 写入 boot0 用的 `artifacts/spl_a_open.img` 实际是未签名镜像，且当时插着旧
> SD U-Boot，测试变量不唯一；2026-12-20 已离线生成按原厂 `rsa2048_0` 格式签名的 open SPL
> 候选 `artifacts/dual-boot-prep/spl_a_open_signed_rsa2048_0.img`。随后用户确认写入 boot0，
> **不插 SD 卡冷启动仍黑屏无反应**；已通过 BROM `brom-restore-boot0.sh` 写回原厂 boot0
> （`BOOT0 RESTORED: MATCHES STOCK BACKUP`），重新上电后 Android 正常启动，所有分区已回到
> 原厂哈希。详见 [`openspl-route-research.md`](openspl-route-research.md)。下面“新方案”是历史计划记录。

## 当前状态（重要）

- **eMMC 目前全部为原厂状态**：Android 11 可正常启动，`ro.boot.slot_suffix=_a`。
  2026-12-19 深夜 adb 只读核对哈希（2026-12-20 08:12 回滚后 `uboot_a` 已再次核对一致）：
  - `mmcblk0boot0` / `mmcblk0boot1` = `a92a5c3d078c390eb721d8e538cf9e59ca6189cc5afb70e21a601db8c8443bad`
  - `uboot_a` / `uboot_b` = `8cb9ae490c90d7b3057a6090fea4851ab80066c6d8e68389e841947fc6ddf8f1`
  - `misc` = `53921b77dcd7c2431ed334895ed8664c6e4d54b6660757a47d9f3f737ffe9477`
- **旧方案（写 open SPL 到 boot0）曾写入未签名镜像并已回退**：
  - 用户确认后写入 `artifacts/spl_a_open.img`（SHA-256
    `0d80391f2acf9761e579473804c3c29c87f79915a927ec862bc50fa9c1e29a48`，无 sechdr/cert）到 boot0；
    读回一致，但插卡冷启动黑屏无响应、长按电源无效。
  - 用户断开电池彻底断电后进入 BROM，执行 `artifacts/dual-boot-prep/brom-restore-boot0.sh`
    写回原厂 boot0，读回输出 `BOOT0 RESTORED: MATCHES STOCK BACKUP`，Android 恢复。
  - 2026-12-20 复核认为这次测试不能证明 open SPL 不可用，随后生成并实测正确签名候选
    `spl_a_open_signed_rsa2048_0.img`：不插 SD 卡冷启动仍黑屏无反应，已再次通过 BROM 写回
    原厂 boot0 并校验成功，Android 恢复；详见
    [`openspl-route-research.md`](openspl-route-research.md)。
- **已实测的签名 `uboot_a` 方案（已全部回滚）**：保持原厂 boot0/boot1 完全不动，把按 EZpad
  适配并重新签名的自编译 U-Boot 写入 `uboot_a`；由原厂 SPL 校验后加载。实测链式加载原厂
  `uboot_b` 成功，但 Android 内核阶段黑屏、无 adb，最终已写回原厂。
  - 原理、签名格式与历史产物见 [`uboot-signed-stock-spl.md`](uboot-signed-stock-spl.md)。

## 当前产物与哈希

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `artifacts/dual-boot-prep/uboot_a_signed_ezpad.img`（轮次 2 已测试并回滚，RG DTB） | 1 MiB | `0ff42df3f663b2921b79e3bcfb5a6c50368e802ec8a4eb0f414c6e83da5495e7` |
| `artifacts/dual-boot-prep/uboot_a_signed_ezpad_ezdtb.img`（轮次 3 已测试并回滚，EZpad 原厂 DTB） | 1 MiB | `2ff01bf9ba71f588dc389f4eda580cfcba25391005efefc4b270819ffbd89edb` |
| `artifacts/uboot_dhtb_ezpad.img`（未签名 DHTB，SD p1 用） | 577536 B | `3a8693631ed2c898af314b2741ea6d37600dcde78faca685e71a5b5c55667ff6` |
| `artifacts/dual-boot-prep/sd-p1-uboot-ezpad.img`（16 MiB SD p1 镜像） | 16 MiB | `86692784aa0bf2fdd90df8dc4f40376bfdbf50ad7f5cc3f79e0bd6d7ab4ca316` |
| `artifacts/dual-boot-prep/uboot-ezpad-board.patch` | — | `78e76184cb7efc18a1690bde8be5707e83e7c06c27dcc40488644bec94aef62b` |

- 签名镜像已通过 `python3 artifacts/dual-boot-prep/sign-dhtb.py verify`。
- 物理 SD 卡 p1 与 `sd-card/ezpad-m10-debian13-sd.img` 内目前仍是旧 U-Boot；新方案不依赖
  SD p1 的 U-Boot（由原厂 SPL 直接加载 eMMC `uboot_a`），SD 卡只需保留现有 p2 extlinux 与
  p3 Debian rootfs。

## 新方案会写什么、不写什么

| 位置 | 现在 | 计划 | 说明 |
| --- | --- | --- | --- |
| eMMC `uboot_a`（1 MiB） | 原厂 (`8cb9ae49...`) | `uboot_a_signed_ezpad.img` (`64756703...`) | **唯一 eMMC 写入** |
| eMMC `mmcblk0boot0` / `boot1` (SPL) | 原厂 (`a92a5c3d...`) | **不动** | 保留原厂 SPL 与 BootROM 回退槽 |
| eMMC `uboot_b` | 原厂 (`8cb9ae49...`) | **不动** | 链式加载 Android 的原厂 U-Boot |
| eMMC `misc` | 原厂，slot `_a` 可启动 | **不动** | 不切槽 |
| eMMC `boot_a/b`、`vbmeta`、`super`、userdata 等 | 原厂/现有 Android | **不动** | Android 保留 |
| SD 卡 p2/p3 | 现有 bootfs + Debian rootfs | **不动** | extlinux 已指向 `/Image.uimg` 等 |

写入后的目标启动逻辑（已编入新 U-Boot）：

- 插 SD 卡、开机不按音量键 → 原厂 SPL 校验 `uboot_a` 后运行自编译 U-Boot → 扫描 SD p2
  `/extlinux/extlinux.conf` → 主线内核 + EZpad DTB + Debian rootfs。
- 开机按住音量上或音量下 → U-Boot 链式加载 eMMC `uboot_b` 原厂 U-Boot → Android。
- 不插 SD 卡，或卡上没有 extlinux → 同样链式加载 `uboot_b` → Android。

## 写入前必须满足的前置条件

1. **用户明确手动确认**本次写入 `uboot_a`。
2. 已完成离线校验（本次已做）：
   - `sign-dhtb.py verify backup/uboot_a.img` 与签名镜像均通过；
   - U-Boot 中链式加载分区为 `uboot_b`，原厂 `uboot_b` 未改。
3. **BROM 只读预检通过**：
   - 平板完全关机，按住音量下，插 USB 到 Mac（`1782:4d00`）；
   - 运行 `artifacts/dual-boot-prep/brom-preflight-read.sh`；
   - 期望 `splloader`、`uboot_a`、`uboot_b`、`misc` 四项均显示 `MATCHES STOCK BACKUP`。
   - 如果进不去 BROM 或任一项不一致：**不写入**，先查清。
4. 设备电量充足、USB 连接稳定。

## 写入步骤（确认后执行）

> BROM 规则：一次 BROM 会话只运行一条 `spd_dump_macos` 命令；脚本 `poweroff` 后设备会
> 离开下载模式，需要重新执行“关机 → 按住音量下 → 插 USB”。

### 1. 只读预检

```sh
cd <workspace>/artifacts/dual-boot-prep
./brom-preflight-read.sh
# 期望四行均为 MATCHES STOCK BACKUP
```

### 2. 写 `uboot_a` 并读回校验

设备重新进入 BROM 后：

```sh
cd <workspace>/artifacts/dual-boot-prep
CONFIRM_WRITE_UBOOT_A=YES ./brom-flash-uboot-a-signed.sh
```

脚本会先用 `sign-dhtb.py verify` 校验镜像，再在一个 FDL2 会话里执行
`write_part uboot_a artifacts/dual-boot-prep/uboot_a_signed_ezpad.img`、
`read_part uboot_a 0 0x100000 uboot_a-written-check.bin`、`poweroff`，并比对读回 SHA-256。
期望输出：

```
readback sha256: 64756703dfd813141eb23e7fc079eb1ef400b2f6a282818d8c9f055e9a6dda7f
expected sha256: 64756703dfd813141eb23e7fc079eb1ef400b2f6a282818d8c9f055e9a6dda7f
UBOOT_A WRITE VERIFIED: READBACK MATCHES SIGNED IMAGE
```

### 3. 冷启动验证

1. 插好装有 Debian 的 SD 卡，不按任何键开机：
   - 成功：进入 Debian（屏幕/ADB/网络等；当前 Linux 驱动尚未真机验证完）。
   - 失败（黑屏无反应等）：不要反复重启；彻底断电后进 BROM，先读 `uboot_log` 看是否有
     `=== U-BOOT MAIN_LOOP REACHED` 或 `[uboot] ezpad extlinux scan`。
2. 按住音量上（不行再试音量下）开机，或拔掉 SD 卡开机：应回到 Android。
3. 若任一启动路径失败，立即执行下方回退 2 写回原厂 `uboot_a`。

## 回退方案

### 回退 1：Android 仍能进入（写 `uboot_a` 后拔卡/按键能进 Android）

可以在 Android root shell 中把原厂 `uboot_a` 写回（可选），或者直接重跑 BROM 恢复脚本：

```sh
adb push backup/uboot_a.img /data/local/tmp/uboot_a-stock.img
adb shell "su -c 'dd if=/data/local/tmp/uboot_a-stock.img of=/dev/block/by-name/uboot_a bs=1M conv=fsync && sync'"
# 读回校验应为 8cb9ae490c90d7b3057a6090fea4851ab80066c6d8e68389e841947fc6ddf8f1
```

boot0/SPL 始终未动，不需要恢复 boot0。

### 回退 2：系统起不来，但能进入 BROM（主回退路径）

1. 平板完全断电（黑屏卡住时按之前实测做法断开电池彻底断电）。
2. 按住**音量下**不放，插入 USB 到 Mac，确认设备进入 BROM 下载模式。
3. 运行：

```sh
cd <workspace>/artifacts/dual-boot-prep
./brom-restore-uboot-a.sh
```

脚本在一个 FDL2 会话里执行 `write_part uboot_a backup/uboot_a.img` 并读回比对该备份；
期望输出 `UBOOT_A RESTORED: MATCHES STOCK BACKUP`。随后可正常重启进入 Android。
4. 如 macOS `spd_dump_macos` 无法握手或写入失败，可换 Windows 机器使用原项目
   `spd_dump.exe` 写回 `uboot_a`（`backup/uboot_a.img`）。

### 回退 3：写入中途失败或读回不一致

- 不要重启；重新进 BROM 执行 `brom-restore-uboot-a.sh` 或重新写入签名镜像并读回校验，
  直到读回 SHA-256 匹配预期。
- 若 `uboot_a` 不可写或损坏，直接走回退 2；boot0/boot1 原厂未动，设备仍可由 BROM 恢复。

### 关键安全事实

- boot0/boot1 原厂 SPL 始终保留；BootROM 校验路径与原厂状态一致。
- 原厂 `uboot_b` 始终保留，是链式加载 Android 的副本。
- 全部 79 个分区备份在 `backup/`，`backup/manifest.csv` 记录 SHA-256。
- macOS `spd_dump_macos` 恢复链路已在此前 boot0 回退中实测可用；`write_part uboot_a`
  本身仍需本次确认后实测。

## 历史记录：旧 open SPL 方案（2026-12-20 复核，保留备查）

旧方案计划写 `artifacts/spl_a_open.img` 到 boot0，由 open SPL 支持 SD 卡 U-Boot 与
`extlinux`。已实测写 boot0 后黑屏无响应，BROM 写回原厂 boot0 后恢复；2026-12-20 复核发现
该镜像未签名、原厂 boot0 实为 `rsa2048_0` 签名镜像，且当时插着旧 SD U-Boot，因此已按原厂格式
重新生成签名候选并实测写入 boot0（不插卡冷启动仍黑屏），已再次回滚原厂，详见
[`openspl-route-research.md`](openspl-route-research.md)。
旧产物与脚本仍保留：

- `artifacts/spl_a_open.img`：SHA-256 `0d80391f2acf9761e579473804c3c29c87f79915a927ec862bc50fa9c1e29a48`
- `artifacts/dual-boot-prep/brom-read-verify.sh`（读 boot0 比对）
- `artifacts/dual-boot-prep/brom-restore-boot0.sh`（写回原厂 boot0）
- 旧版 SD p1 镜像/未签名 U-Boot 已被新编译版本替换；物理 SD 卡 p1 仍为旧 U-Boot，
  但当前新方案不再使用 SD p1 的 U-Boot。
