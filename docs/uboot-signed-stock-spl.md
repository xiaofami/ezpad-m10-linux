# 不动 boot0：用原厂 SPL 与 SIMGHDR 签名启动自编译 U-Boot

日期：2026-12-19

## 结论

原厂 T618 SPL 对 `uboot_a/uboot_b` 做 RSA-2048 PSS 签名校验，它信任的公钥是
SPL 自身证书 `hash_key` 中固定的 **rsa2048_1**（公钥结构 SHA-256
`d3d6c6fea9467bee66a8cb3f9eb095ff5c8f197dfd895290f8aef097e24d681c`）。
该密钥的私钥已由上游参考仓库公开：

- `build/ums512_spl/tools/sign-config/rsa2048_1.pem`
- `/tmp/UnisocBypass/keys/rsa2048_1.pem`
- `/tmp/beebono_spl/tools/sign-config/rsa2048_1.pem`

三处文件 SHA-256 均为
`bb5aa8deb67dec417c212b441a75057b716c5ef209f81ce5992dcaf9253dc463`。

因此可以**保持原厂 `boot0`（SPL）完全不动**，把自编译 U-Boot 按原厂 DHTB +
SIMGHDR 格式重新签名后写入 `uboot_a`，由原厂 SPL 正常校验并加载。这避免了上一次
写 open SPL 导致黑屏所涉及的 boot0 风险；出问题只需 BROM 写回原厂 `uboot_a`。

**当前只完成离线验证与产物准备，尚未向 eMMC 写入签名 U-Boot，也尚未在真机启动它。**

## 原厂签名链核对

`backup/mmcblk0boot0.img`（SPL）与 `backup/uboot_a.img` 的证书结构如下：

| 镜像 | 签名公钥 | 证书 `hash_key` |
| --- | --- | --- |
| `mmcblk0boot0.img` (SPL) | `rsa2048_0` | `d3d6c6fe...`（= rsa2048_1 公钥结构 SHA-256） |
| `uboot_a.img` / `uboot_b.img` | `rsa2048_1` | `7728e30f...`（= `rsa4096_vbmeta_pub.bin` SHA-256） |

用 PyCryptodome 对 `backup/uboot_a.img` 和 `backup/mmcblk0boot0.img` 离线验签均通过：

- 消息：`hash_data(32) || hash_key(32) || algorithm(u32 LE) || version(u32 LE)` = 72 字节
- 算法：RSA-PSS，SHA-256，MGF1-SHA256，salt 长度 32
- 证书字段：`certtype=1`，`keybit_len=0x800`，指数原始字节 `00 01 00 01`，
  `algorithm=1`，`version=0`
- `hash_data`：payload（DHTB 头后 `mImgSize` 字节）的 SHA-256

`crackerjacques/ums512_spl` 的 `chipram` 源码（`sprd_verify.c`）与上述格式一致：
`secboot_verify` -> `sprd_verify_img` -> `sprd_verify_cert`，验证 SML/TrustOS/
TEECFG/Uboot 时使用 `salt_len=32` 的 PSS。

## 已生成的产物

### 1. 已修改并重新编译的 U-Boot

`build/u-boot-ums512/board/spreadtrum/ums512_1h10/extlinux_diag.c` 中
`STOCK_UBOOT_PARTITION` 从 `"uboot_a"` 改为 `"uboot_b"`：因为本方案把自编译
U-Boot 写到 `uboot_a`，按住音量键或没有 SD 卡时用于回 Android 的原厂 U-Boot
必须从尚未改动的 `uboot_b` 链式加载。

- 编译输出：`build/out-uboot/u-boot-dtb.bin`（576840 字节）
- U-Boot 配置仍为 `ums512_rg_rotate_defconfig` + DTB `ums512_rg_rotate.dtb`；
  `STOCK_UBOOT_PARTITION` 改动已反映在二进制字符串中。
- 板级改动补丁：`artifacts/dual-boot-prep/uboot-ezpad-board.patch`
  （SHA-256 `78e76184cb7efc18a1690bde8be5707e83e7c06c27dcc40488644bec94aef62b`）

### 2. 未签名 DHTB 镜像（SD p1 用）

`artifacts/uboot_dhtb_ezpad.img`（与 `artifacts/dual-boot-prep/uboot_dhtb_ezpad.img` 相同）：

- 大小：577536 字节（DHTB 0x200 + payload 0x8ce00）
- SHA-256：`8ee4a188beb6baa0b4972284ced761d951e8a9fa0865941e6629a956d7b43524`
- `artifacts/sd-p1-uboot-ezpad.img`：16 MiB p1 镜像
  （SHA-256 `4dd2f3057d178f3b3eac78d92668ee6cece0d2b321264c3837ca05739dc332f8`）
- 注意：物理 SD 卡 p1 与 `sd-card/ezpad-m10-debian13-sd.img` 内仍是旧版 U-Boot；
  本方案由原厂 SPL 直接加载 eMMC `uboot_a`，不依赖 SD p1 的 U-Boot。

### 3. 已签名的 `uboot_a` 镜像（待用户确认后写 eMMC）

`artifacts/dual-boot-prep/uboot_a_signed_ezpad.img`：

- 大小：1048576 字节（1 MiB，与 `uboot_a` 分区等大）
- SHA-256：`64756703dfd813141eb23e7fc079eb1ef400b2f6a282818d8c9f055e9a6dda7f`
- payload：0x8ce00 字节，`mImgSize=0x8ce00`，`cert_offset=0x8d060`
- DHTB `mPayloadHash` 为非零 payload SHA-256（原厂镜像该字段为全零；两者都可，
  SPL 实际使用证书里的 `hash_data`）
- 证书 `hash_key` 保持原厂 `7728e30f...`，因此自编译 U-Boot 的 AVB/链式加载
  仍信任原厂 `vbmeta` 公钥。
- 分区大小检查：`mImgSize + 1024 = 0x8d200 <= 1 MiB`（SPL 的
  `load_partition_with_header` 需要该条件）。

签名工具：`artifacts/dual-boot-prep/sign-dhtb.py`

```sh
python3 artifacts/dual-boot-prep/sign-dhtb.py verify backup/uboot_a.img
python3 artifacts/dual-boot-prep/sign-dhtb.py sign <unsigned_dhtb> <out_1MiB>
python3 artifacts/dual-boot-prep/sign-dhtb.py verify artifacts/dual-boot-prep/uboot_a_signed_ezpad.img
```

离线校验内容：DHTB 头魔数、sechdr 字段、证书 offset/大小、payload SHA-256、
`hash_key`、公钥结构哈希与 SPL 固定值匹配、RSA-PSS(salt=32) 用公钥验签。
`backup/uboot_a.img` 与生成的签名镜像均校验通过。

## 目标启动行为

原厂 `boot0` 保持不变，只替换 `uboot_a`：

```
BootROM -> eMMC boot0 (原厂 SPL，已校验 rsa2048_0)
  -> 读取 misc (slot _a)
  -> 校验并加载 uboot_a (自编译 U-Boot + rsa2048_1 PSS 签名)
       -> 插 SD 卡且未按音量键：扫描 SD p2 /extlinux/extlinux.conf -> Debian 主线内核
       -> 按住音量上或下，或无卡/无 extlinux：从 eMMC uboot_b 链式加载原厂 U-Boot
            -> 原厂 U-Boot 按 misc slot _a 启动 boot_a Android
```

需要的 eMMC 改动只有 `uboot_a`（1 MiB 分区）；`boot0/boot1`、`uboot_b`、`misc`、
`boot_a/b`、`sml/trustos/teecfg` 等全部保持原厂。

## 写入与回退工具（已准备，未执行写入）

在 `artifacts/dual-boot-prep/`：

- `brom-preflight-read.sh`：只读，单次 BROM/FDL2 会话读 `splloader`、`uboot_a`、
  `uboot_b`、`misc` 并与 `backup/` 比对。
- `brom-flash-uboot-a-signed.sh`：写 `uboot_a_signed_ezpad.img` 到 `uboot_a`，同一
  会话读回校验；脚本要求环境变量 `CONFIRM_WRITE_UBOOT_A=YES`，避免误触发。
- `brom-read-uboot-a.sh`：只读，读取 `uboot_a` 并与原厂备份比对。
- `brom-restore-uboot-a.sh`：BROM/FDL2 写回 `backup/uboot_a.img` 到 `uboot_a`，
  读回校验并与原厂备份比对。
- 旧脚本 `brom-read-verify.sh`、`brom-restore-boot0.sh` 继续用于 boot0。

BROM 进法与之前相同：完全关机（黑屏卡住时断开电池彻底断电）→ 按住音量下 →
插 USB；同一次 BROM 会话只跑一条 `spd_dump_macos` 命令。

## 真机测试顺序（待用户确认后）

1. 只读预检：`brom-preflight-read.sh` 确认 `splloader/uboot_a/uboot_b/misc`
   全部匹配备份。
2. 用户明确确认后，执行 `CONFIRM_WRITE_UBOOT_A=YES ./brom-flash-uboot-a-signed.sh`，
   确认读回 SHA-256 等于 `64756703...`。
3. 插入已写入 Debian 的 SD 卡，开机不按键：
   - 若进入 Debian：说明原厂 SPL 接受签名 U-Boot，且 U-Boot SD/extlinux 路径正常；
   - 若黑屏无反应：断电/BROM 读 `uboot_log`，看是否有
     `=== U-BOOT MAIN_LOOP REACHED` / `[uboot] ezpad extlinux scan`，再决定是否回退。
4. 验证 Android 路径：按住音量上（或音量下）开机，或拔掉 SD 卡开机，应链式加载
   `uboot_b` 并回 Android。
5. 任一失败：进入 BROM，运行 `brom-restore-uboot-a.sh` 写回原厂 `uboot_a`；
   `boot0` 始终未动。

## 已知限制/风险

- 原厂 SPL 实际是否会接受该签名镜像尚未在真机验证；格式与签名算法按原厂镜像
  与源码逐字节核对。
- U-Boot 仍使用 RG Rotate 的 defconfig/DTS（共享 `ums512_1h10` 板级代码），
  没有 EZpad 独立 DTS；显示/logo/充电逻辑已绕过，但 SD/PMIC 等板级差异需实测。
- U-Boot 无 UART，屏幕也不显示 U-Boot 输出；诊断依赖 `uboot_log`（`sprd_log_flush`）。
- 如果写入后开机挂死，需先彻底断电再进 BROM；BROM 恢复已在此前 boot0 回退中实测可用，
  但 `write_part uboot_a` 仍属新的 eMMC 写入操作。
