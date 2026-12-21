# 原厂 Unisoc U-Boot 启动行为分析与主线 Linux 启动方案

日期：2026-12-19（离线分析完成；设备写入与真机启动见文末“执行状态”）

## 0. 结论

1. **原厂 fastboot 不支持 `fastboot boot` 命令**。原厂 U-Boot 二进制里的协议命令表只有
   `getvar:`、`download:`、`flash:`、`erase:`、`powerdown`、`continue`、`reboot-bootloader`、
   `reboot-fastboot`、`reboot-recovery` 等，没有 `boot`。之前设备返回 `Sending ... OKAY /
   Booting OKAY` 后约 18 秒回到 Android，并不是镜像校验或 DTB 的问题，而是命令根本没有执行启动。
   因此“零写入 `fastboot boot`”路线作废。
2. **可以不动 boot0/SPL、不动 boot_a，只写 boot_b + misc，让原厂 cboot 引导主线内核**：
   - 用 **boot header v0**（不是 v2）打包，尾部放 **Unisoc 旧式 `SPRD` dt_table** 包裹我们的
     `ums512-ezpad-m10.dtb`。v0 路径不会执行 `merge_dtbo()`、也不会执行 `merge_bootargs()`，
     DTB 原样交给内核；v2 路径会叠加原厂 dtbo overlay（按原厂 phandle 写，不能用在主线 DTB 上）。
   - 内核改成 **`CONFIG_CMDLINE_FORCE=y`**，把 `root=PARTUUID=... rootwait rw` 等编进内核，
     因为原厂 cboot 不把 boot 镜像头里的 cmdline 传给内核（实测 `/proc/cmdline` 里没有 boot 头中的
     `buildvariant=user`）。
   - 用原厂密钥 `rsa4096_boot.pem` 签 AVB footer（公钥 SHA-1 `ea410c1b46cdb2e40e526880ff383f083bd615d5`
     与 `vbmeta_a/b` 中 boot 链分区描述符一致），salt、属性名和值、rollback index 都按原厂 boot_a。
   - misc 的 A/B 元数据把 B 槽设为可启动且优先级更高，同时把 A、B 都标成 `successful_boot=1`，
     这样 `ab_select_slot()` 不递减 tries、`rb_slot` 为 -1，不会进入会写 `splloader`（boot0）的
     `ab_slot_rollback_spl()` 路径。

## 1. `fastboot boot` 不可用的证据

原厂 U-Boot 二进制 `backup/uboot_a.img`（DHTB 包）内的 fastboot 命令字符串连续排在文件偏移
`0x906be..0x90740`：

```
getvar: / download: / is-userspace / flash: / erase: / powerdown / continue /
reboot-bootloader / reboot-fastboot / reboot-recovery / setdump / getdump / flashing / oem
...
unknown command
```

对应的内部函数名（`strings`）有 `fb_cmd_getvar`、`fb_cmd_flash`、`fb_cmd_oem`、
`fb_cmd_reboot_recovery`、`fb_cmd_reboot_userspace_fastboot`，**没有任何处理 `boot` 的函数或字符串**。
本项目 `build/u-boot-ums512` 源码里的 `drivers/usb/gadget/f_fastboot.c` 只是 USB 端点收发
（`fb_usb_read`/`fb_usb_write`）和 CDC 描述符，协议命令分发在原厂固化的代码里，不在源码树中。
`common/cmd_fastboot.c` 的 `do_fastboot()` 只做 `g_dnl_register("usb_dnl_fastboot")` 并等待中断。

因此 fastboot 客户端执行 `fastboot boot img` 时，先 `download:` 把文件收进
`fastbootbuffer@82000000`，再发送字面命令 `boot`；原厂固件不认识该命令，客户端仍收到
`Booting OKAY`，设备随后按普通重启回到 Android。

补充：早先的两次“金丝雀”实验不能作为否定证据——Android 每次启动都会重写 ramoops，
`/sys/fs/pstore/console-ramoops-0` 在重启回 Android 后已经是 Android 4.14 的新日志，主线内核
即使跑过也被覆盖；写 `/dev/kmsg` 的静态 `/init` 在 devtmpfs 未挂载时也可能打开失败。真正定论
来自上面的命令表。

## 2. 原厂 U-Boot 启动链（`build/u-boot-ums512` 源码）

### 2.1 启动入口与 A/B 选择

- `common/cmd_cboot.c: do_cboot()`：先 `do_selcet_ab()` → 根据按键/充电/看门狗等决定 boot mode →
  `normal_mode()` → `vlx_nand_boot("boot", ...)`。
- `common/android_ab.c: ab_select_slot()`：从 `misc` 的 `offsetof(struct bootloader_message_ab,
  slot_suffix)` = **0x800** 读 32 字节 `struct bootloader_control`：
  - `slot_suffix[4]`，`magic`（`BCAB` = 0x42414342），`version`（1），`nb_slot`（2），
  - `slot_info[4]` 每个 2 字节：字节 0 低 4 位 priority / 接着 3 位 tries_remaining / 最高位
    successful_boot；字节 1 最低位 verity_corrupted，
  - 28 字节处 little-endian CRC32，为前 28 字节的 `crc32(0, ...)`（即 zlib CRC32）。
  - 选择规则：priority 高者优先；同 priority 时 `successful_boot=1` 优先；再比 tries_remaining。
    选中且 `successful_boot=0` 时会把 tries 减 1 写回 misc。
  - **危险分支**：循环中 tries 为 0 或（未成功且 tries==1）的槽会被记为 `rb_slot` 并跳过；
    若最后选出的槽 `slot>=0` 且 `rb_slot` 的 priority 更高、boot role 为 `LOAD`，会交换 priority、
    写 misc，然后调用 `ab_slot_rollback_spl(false)`——它读取 `splloader` 前 4 字节取反后若为
    `DHTB` 就**写回 `splloader`（boot0）**并重启。修改 misc 时必须避免构造出这种优先级倒挂。
  - 选出槽后把环境变量 `slot` 设为 `_a`/`_b`。
- `do_selcet_ab()` 在 `common/cmd_cboot.c`，成功后 `setenv("slot", "_a"/"_b")`。

本机 `backup/misc.img` 0x800 处实测解码：

| 字段 | 值 |
| --- | --- |
| slot_suffix | `_a` |
| magic / version / nb_slot | `BCAB` / 1 / 2 |
| slot 0 (A) | priority 15, tries 7, successful 1, verity 0（字节 `0xff 0x00`） |
| slot 1 (B) | priority 15, tries 0, successful 0（字节 `0x0f 0x00`，不可启动） |
| CRC32 | `0x848db196`，与 `zlib.crc32(misc[0x800:0x81c])` 一致 |

### 2.2 加载 boot 镜像

`common/loader/loader_nvm.c`：

- `vlx_nand_boot()`：先做 secboot/AVB 校验，`load_require_image()` 加载 modem 镜像，然后
  `load_kernel_ramdisk()` → `_boot_load_kernel_ramdisk_image()`；最后 `vlx_entry(DT_ADR)` 跳转内核。
- 分区名 `get_slot_ab("boot")` → `boot_a` 或 `boot_b`（环境变量 `slot` 由 A/B 选择写入）。
- 地址（`include/configs/ums512_1h10.h` / `ums512_rg_rotate.h`）：
  - `KERNEL_ADR = 0x80080000`，`RAMDISK_ADR = 0xa0000000`，`DT_ADR = 0x9df00000`；
  - `load_kernel_image()` 不按 header 里的 kernel_addr 装载，固定拷到 `KERNEL_ADR`；
    内核段若以 gzip 魔数 `1f 8b` 开头会先 gunzip，否则按 raw 拷贝。
- `_get_kernel_ramdisk_dt_offset()` 按 header 的 `header_version` 分派：
  - v0/v1：`boot_img_offset_v01`（**不调用 `check_img_os_version`**，`img_os_version` 保持 0）；
    `kernel_offset=2048`，`ramdisk_offset=kernel_offset+PAD(kernel)`，
    `dt_offset=ramdisk_offset+PAD(ramdisk)`。
  - v2：`boot_img_offset_v2` → `check_img_os_version(os_version)`，
    期望 dtb 段是 Unisoc 新式 `DT_TABLE_MAGIC = 0xd7b7ab1e` 的 DT table（stock boot_a 的
    dtb 段前 32 字节：`d7b7ab1e 0002556c 00000020 00000020 00000001 00000020 00000800 00000000`，
    后接 32 字节 entry，FDT 在 +0x40；格式定义在 `loader_nvm.c` 94–112 行）。
- `load_fixup_dt_img()`：
  - 若 header 是 v2 且 `dtb_addr && dtb_size` 非零：直接读新式 DT table，按根节点
    `sprd,sc-id` 匹配；该函数把 dtbo 的 `sprd,sc-id` 与 **U-Boot 自己的 `gd->fdt_blob`**（也是
    `ums512 1h10 1000`）完整比较，所以原厂 dtbo 必定被选中并 overlay 到内核 DTB 上。
  - 否则读旧式 `struct dt_table`（`common/loader/dev_tree.h`）：
    - 12 字节表头：`magic=0x44525053`（"SPRD"）、`version=1`、`num_entries`；
    - 每个 20 字节 entry：`platform_id`、`variant_id`、`soc_rev`、`offset`、`size`；
    - `dev_tree_get_entry_ptr()` 需匹配本板常量 `DT_PLATFROM_ID=512`、`DT_HARDWARE_ID=1`、
      `DT_SOC_VER=0x20000`（`include/configs/ums512_1h10.h` 355–357 行）；
    - `fdt_offset = dt_offset + entry.offset`。
  - 之后若 `img_os_version >= VERSION_R` 还会按新式 DT table 再解析；v0 时 `img_os_version=0`，
    直接读裸 FDT。
- `merge_dtbo()` / `merge_bootargs()`：在 `_boot_load_kernel_ramdisk_image()` 的
  `#ifdef CONFIG_OF_LIBFDT_OVERLAY` 块内，对 header v1、v2、v3、v4 都调用；**对 v0 没有分支，
  所以 v0 既不会叠加 `dtbo_*`，也不会做 `bootargs_ext` 合并**。
  - 这对主线 DTB 很关键：`dtbo_01` 的 fragments 用 `target = <&chosen>`、`<&reserved_memory>`、
    `<&sdio0>` 等原厂 phandle 引用，叠加到主线 DTB 上会指向不同节点或失败。
  - 原厂 dtbo_a/b 表有 3 个 entry，`sprd,sc-id` 分别为 `ums512 1h10 go`、
    `ums512 1h10 1000`、`ums512 2h10 1000`。改主线 DTB 的 sc-id 不能阻止 overlay，
    因为比较对象是 U-Boot 自带 DTB，不是内核 DTB。
- 原厂 U-Boot 二进制中确实保留了旧式 DT table 路径的报错字符串：
  `Cannot validate Device Tree Table(magic%x,version%d) on %s`、`Getting device tree address failed`、
  `read dt image table header fail`、`load dt error` 等（文件偏移 0x8ec0a..0x8ee73），
  与源码路径一一对应。
- cmdline：原厂 boot_a 头里 cmdline 是 `console=ttyS1,115200n8 buildvariant=user`，
  但正常 Android 的 `/proc/cmdline` 开头是 U-Boot 自己拼的 `earlycon=... loglevel=1 init=/init
  root=/dev/ram0 ...`，没有 `buildvariant=user`，说明它不使用 boot 头 cmdline。`fdt_fixup_all()`
  还会往 `/chosen/bootargs` 追加一串 `androidboot.*` 参数。所以主线内核必须用
  `CONFIG_CMDLINE_FORCE=y` 忽略 bootloader 参数。
- `fdt_fixup_all()`（`common/loader/loader_common.c`）在两种 header 下都会运行。它会调用
  一系列 `fdt_fixup_*` 往 `/chosen/bootargs` 追加内容、给 `/reserved-memory` 增加
  `uboot_log-mem` 等；这些对带 `/chosen` 和 `/reserved-memory` 的主线 DTB 不致命（找不到节点时
  函数返回错误但不终止启动；`fdt_fixup_memory_region` 在本 DTB 没有 `sprd,memory-region-auto`
  节点时直接跳过），而且 bootargs 会被 `CMDLINE_FORCE` 忽略。

## 3. 本方案 boot 镜像格式

生成脚本：`sd-card/make-stock-uboot-bootimg.py`（产物默认
`artifacts/stockuboot/boot-v0-avb.img`）。

- header：mkbootimg **v0**，page size 2048，`kernel_addr=0x8000`、`ramdisk_addr=0x5400000`、
  `tags_addr=0x100`、os_version 11.0.0 / patch 2021-08（与原厂 boot_a 头字段一致）。
- 布局：`[2048 字节 header][PAD2048(Image)][PAD2048(initrd-fw.cpio.gz)][legacy dt_table]`，
  其中 `legacy dt_table = 12 字节头 + 20 字节 entry + FDT`；dt_table 起始位置恰好等于
  `boot_img_offset_v01` 算出的 `dt_offset`（因为 second_size=0）。
- 入口字段：`platform_id=512`、`variant_id=1`、`soc_rev=0x20000`、`offset=32`、`size=len(fdt)`。
- AVB footer：`avbtool add_hash_footer --partition_size 67108864 --partition_name boot
  --algorithm SHA256_RSA4096 --rollback_index 0 --rollback_index_location 0`，盐
  `6e7a76be...`、属性 `com.android.build.boot.fingerprint:Jumper/EZpad_M10_EEA/EZpad_M10:11/RP1A.201005.001/29540:user/release-keys`
  和 `com.android.build.boot.os_version:11` 与 `backup/boot_a.img` 完全一致。
- 内核配置（`<kernel-out>/.config`）：
  ```
  CONFIG_CMDLINE="console=tty0 console=ttyS1,115200n8 loglevel=7 root=PARTUUID=6e7a4d2c-1b3f-4a5e-9c8d-0f1e2d3c4b5a rootwait rw"
  CONFIG_CMDLINE_FORCE=y
  # CONFIG_CMDLINE_FROM_BOOTLOADER is not set
  ```
  其中 PARTUUID 对应 SD 卡 p3 rootfs（GPT GUID 原始字节 `2c4d7a6e3f1b5e4a9c8d0f1e2d3c4b5a`）。
  内核配置已有 `CONFIG_EXT4_FS=y`、`CONFIG_EFI_PARTITION=y`、`CONFIG_MMC_SDHCI_SPRD=y`、
  `CONFIG_SERIAL_SPRD=y`、`CONFIG_BLK_DEV_INITRD=y`、`CONFIG_RD_GZIP=y`、`CONFIG_DEVTMPFS_MOUNT=y`。
- `initrd-fw.cpio.gz` 只含 `/lib/firmware/...` 固件，没有 `/init`；没有 `/init` 的 initramfs 下
  内核会挂载 `root=PARTUUID=...` 并执行 `/sbin/init`（Debian systemd）。

## 4. 槽位选择与 `misc-select-b.img`

脚本 `sd-card/make-misc-select-b.py` 基于 `backup/misc.img` 只改 0x800 起的 32 字节：

| 字段 | 新值 |
| --- | --- |
| slot_suffix | `_b` |
| slot 0 (A) | priority 14, tries 7, successful 1（`0xfe 0x00`） |
| slot 1 (B) | priority 15, tries 7, successful 1（`0xff 0x00`） |
| CRC32 | 按前 28 字节重新计算 |

选择过程：A、B 均可启动；B priority 15 > A 14 → 选 B；B `successful_boot=1` 所以不递减 tries；
循环中没有任何槽 tries=0 或 tries==1，`rb_slot=-1`，不会触发 `ab_slot_rollback_spl()`。
之后 cboot 用 `slot=_b` 读取 `boot_b`、`dtbo_b`（v0 路径不应用 dtbo）、`vbmeta_b`；`boot_a` 与
原厂 Android 保持原样。

恢复 Android：在 fastboot 下执行
`fastboot flash misc backup/misc.img`（需要时再 `fastboot flash boot_b backup/boot_b.img`）。
进入 fastboot 的硬件组合键依据 `board/spreadtrum/ums512_1h10/sprd_kp.c`：`check_key_boot()`
要求按下的键等于 `sw_key`（默认 `KEY_VOLUMEDOWN` = GPIO124；`CONFIG_GET_HW_VERSION` 的 v1.0
硬件为 `KEY_VOLUMEUP`，走 EIC）。**实机尚未用按键进入过 fastboot**（此前都用
`adb reboot bootloader`）。恢复时要分别尝试：先按住音量减 + 电源上电；不行再换音量加 + 电源上电
（`board_key_scan()` 在同时按下时会把结果覆盖为 `KEY_VOLUMEDOWN`，无法同时覆盖两种 `sw_key`）。
`fastboot flash` 命令在二进制中有 `flash:`/`erase:` 处理，是原厂支持的命令。

## 5. 写入顺序（B 槽）

先写未使用的 B 槽，重启回 Android 验证写入，再切 misc；不要先改 misc 再验证 boot_b。

```sh
export PATH=$HOME/tools/platform-tools:$PATH
# 生成（内核重编完成后）
python3 sd-card/make-stock-uboot-bootimg.py
python3 sd-card/make-misc-select-b.py
# 1) 写 boot_b，先不动 misc
adb reboot bootloader
fastboot flash boot_b artifacts/stockuboot/boot-v0-avb.img
fastboot reboot
# 回 Android 后读 boot_b 校验头与尾部 AVB footer
# 2) 切槽
adb reboot bootloader
fastboot flash misc artifacts/stockuboot/misc-select-b.img
fastboot reboot
```

注意：写 `boot_b`/`misc` 是本次第一次写 eMMC 分区；boot0/boot1、boot_a、vbmeta*、dtbo* 都不动。
所有原始内容在 `backup/`，且 `manifest.csv` 记录 SHA-256。

## 6. 执行状态

### 2026-12-20 离线复核（尚未写入 boot_b/misc）

- **AVB 公钥链已再次核对**：`backup/vbmeta_a.img` 与 `vbmeta_b.img` 相同，
  `avbtool info_image` 显示 `boot`/`dtbo` 链分区公钥 SHA-1 为
  `ea410c1b46cdb2e40e526880ff383f083bd615d5`，与 `rsa4096_boot.pem` 一致；
  `backup/boot_a.img` 的 footer 公钥 SHA-1 也是该值，salt
  `6e7a76be...`、props `com.android.build.boot.fingerprint` /
  `com.android.build.boot.os_version:11`、rollback index 0 已核对。
- `sd-card/make-stock-uboot-bootimg.py` 用现有输入试跑（输出 `/tmp/boot-v0-test.img`）通过：
  size 67108864，原始内容 33334958，legacy SPRD DT table
  (`magic=0x44525053`, `platform_id=512`, `hardware_id=1`, `soc_rev=0x20000`) 位置正确；
  `avbtool info_image` 显示签名公钥 SHA-1 `ea410c1b...`、正确 props 与 hash 描述符。
- `sd-card/make-misc-select-b.py` 已生成
  `artifacts/stockuboot/misc-select-b.img`（1048576 字节，SHA-256
  `cad477bf...`）：与 `backup/misc.img` 仅 0x801–0x81f 共 7 字节不同，CRC 为
  `0xf06d5163`；A=priority 14/tries 7/succ 1，B=priority 15/tries 7/succ 1，
  不会递减 tries，不会触发 `ab_slot_rollback_spl()`。
- **2026-12-20 14:41 已完成内核与最终 boot_b 离线镜像**：从 `cs.dmg` 挂载 `<case-sensitive-volume>`，
  按 `CONFIG_CMDLINE_FORCE=y` 重编 `Image`（SHA-256
  `da4f1b3f2f4a10d4c540b7c1cc19b94da086dd391280b1b195af32e11d587a80`，已嵌入完整
  `console=tty0 console=ttyS1,115200n8 loglevel=7 root=PARTUUID=... rootwait rw`），
  生成 `artifacts/stockuboot/boot-v0-avb.img`（64 MiB，SHA-256
  `3d62602bd30db7402fd6293109730bd68886c42dce2cfb7f024c17a3e1d03447`）并用
  `avbtool verify_image --key rsa4096_boot.pem` 验证 footer/vbmeta 签名与 boot hash
  通过；header v0、legacy SPRD dt_table、kernel/ramdisk/DTB 逐字节匹配均已核对。
- 部署/回退脚本已准备（**尚未执行任何设备写入**）：
  - `artifacts/dual-boot-prep/slot-b-write-boot-b.sh`（阶段 1，只写未激活 `boot_b`，需
    `CONFIRM_WRITE_BOOT_B=YES`）
  - `artifacts/dual-boot-prep/slot-b-switch-misc.sh`（阶段 2，确认 `boot_b` 为目标后才写
    `misc-select-b.img`，需 `CONFIRM_SELECT_SLOT_B=YES`）
  - `artifacts/dual-boot-prep/brom-restore-slot-b-stock.sh`（失败时单次 BROM 会话保存
    `uboot_log`，写回原厂 `misc` + `boot_b`，读回校验并输出
    `SLOT_B_RESTORED: STOCK MISC AND BOOT_B MATCH BACKUP`）
- 详细执行与回退步骤见 [`slot-b-plan-and-rollback.md`](slot-b-plan-and-rollback.md)；
  当前设备仍全原厂，以上均未执行。
