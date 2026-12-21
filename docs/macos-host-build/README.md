# 在 macOS 上构建内核（仅主机构建用）

> 说明：下文中的 `<workspace>` 是存放本仓库和构建目录的工作区占位符，`$NDK` 指本机
> Android NDK 目录（含 `prebuilt/darwin-x86_64/bin/make`），`$HOME` 为主目录占位符。


这份文档只解决**在 macOS 上跑交叉编译时 host 工具（在内核树里先跑起来的小程序）编不过**的问题。
这些改动与目标内核/设备无关，**不进 `kernel-patches/` 补丁栈**，Linux 构建机完全不需要。
在 macOS 上编译时临时应用，编完可以 `revert-host-compat.sh` 还原，保持源码树干净。

## 1. 交叉工具链

不用 Homebrew。用本机已有的 Android NDK LLVM（clang 17）做 aarch64-linux-gnu 目标：

```sh
# 生成 aarch64-linux-gnu-* wrapper 到 toolchain/bin
sh make-wrappers.sh
export PATH=<workspace>/toolchain/bin:$PATH
```

wrapper 说明（`make-wrappers.sh` 里已处理）：

- `aarch64-linux-gnu-gcc` → `clang --target=aarch64-linux-gnu -ffreestanding ...`
- `aarch64-linux-gnu-ld` → `ld.lld`（**不要**给 ld.lld 传 `--target`，它不认）
- `aarch64-linux-gnu-ar` → `llvm-ar`，且 U-Boot/SPL 传的 `rcs` 要转成 `-rcs`
- `aarch64-linux-gnu-nm/objcopy/objdump/strip` → `llvm-*`
  - `llvm-objcopy` 不支持 `--gap-fill`、`--pad-to` 进制/语法与 GNU 不同；SPL 的 pad 用一个 `padbin` 脚本另做
  - `llvm-objdump` 不认 `--disassemble-all` 等旧参数时注意
- `gcc -print-libgcc-file-name` 返回一个空静态库 `libgcc.a`（NDK 没有 libgcc，U-Boot 链接需要）
- GNU make：**必须用 NDK 自带的 4.3**，macOS 系统 `/usr/bin/make` 是 3.81，内核 Makefile 直接报
  `GNU Make >= 4.0 is required`
  ```sh
  MAKE=$NDK/prebuilt/darwin-x86_64/bin/make
  ```
- `dtc`：macOS 没有，自行从 https://github.com/dgibson/dtc 编译后放到 `toolchain/bin/dtc`
  （构建时 `pkg-config` 不存在会报错，放一个返回失败的 stub 即可）
- `nproc`：macOS 没有，放个 `sysctl -n hw.ncpu` 的 stub 到 `toolchain/bin/nproc`

## 2. host include / 兼容补丁

`hostinclude/` 是给 host 工具（在 macOS 上编译运行）补的头文件，不进入目标内核编译：

- `elf.h`：自包含的 ELF 常量/类型（从 glibc 2.31 elft.h 提取，macOS SDK 没有 `<elf.h>`）
- `byteswap.h`、`endian.h`：macOS 没有 glibc 对应的这两个名字

真正要改内核树里 4 个 host 工具源码的点（在 `0001-host-tools-macos-compat.patch`）：

| 文件 | 原因 | 修法 |
| --- | --- | --- |
| `scripts/mod/modpost.h` | macOS `<unistd.h>` 定义 `uuid_t` 为 `unsigned char[16]`，与内核 `linux/uuid.h` 的 struct `uuid_t` 冲突 | 包含系统头前 `#define uuid_t __darwin_uuid_t_macos_compat`，在 `unistd.h` 后 `#undef` |
| `arch/arm64/tools/gen-kernel-hwcaps.sh` | 用了 GNU sed 的 `\+`，BSD sed 不认，生成出错的 `kernel-hwcap.h` | 改成 `sed -E 's/...+/.../'`（GNU/BSD 都支持） |
| `usr/gen_init_cpio.c` | macOS 没有 `copy_file_range()` 和 `O_LARGEFILE` | `__APPLE__` 下加 read/write 循环兼容实现 |
| `certs/extract-cert.c` | macOS 没有 `<openssl/*.h>` | `__APPLE__` 下直接 `return 0`（本配置 `CONFIG_SYSTEM_TRUSTED_KEYS=""`，结果为空列表） |

用法：

```sh
cd build/linux-mainline-sprd
# 设备补丁还是要打的（Linux/macOS 都要）
git apply ../../kernel-patches/board/*.patch

# macOS 专用：临时应用 host 兼容
../../docs/macos-host-build/apply-host-compat.sh .

sh ../../toolchain/make-wrappers.sh
export PATH=<workspace>/toolchain/bin:$PATH
MAKE=$NDK/prebuilt/darwin-x86_64/bin/make
HI=<workspace>/docs/macos-host-build/hostinclude

$MAKE ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O=<workspace>/build/out-kernel ums512_defconfig

$MAKE ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O=<workspace>/build/out-kernel -j8 \
  HOSTPKG_CONFIG=true \
  HOSTCFLAGS="-I$HI -Wno-unknown-warning-option -Wno-unused-command-line-argument -Wno-macro-redefined -Wno-comment -Wno-unguarded-availability-new" \
  HOSTLDFLAGS="" \
  KCFLAGS="-Wno-error -Wno-return-type -Wno-int-conversion -Wno-implicit-function-declaration -Wno-implicit-int -Wno-incompatible-function-pointer-types -Wno-error=incompatible-pointer-types-discards-qualifiers -Wno-asm-operand-widths" \
  DTC=<workspace>/toolchain/bin/dtc Image dtbs

# 编完后还原，保持树干净
../../docs/macos-host-build/revert-host-compat.sh .
```

> `HOSTPKG_CONFIG=true` 让 `certs/extract-cert` 不再附加 `-lcrypto`（macOS 无 OpenSSL
> 库，host 兼容版 `extract-cert.c` 不依赖 OpenSSL）；`KCFLAGS` 里的
> `-Wno-error=incompatible-pointer-types-discards-qualifiers` 用于
> `sound/soc/sprd/vendor/audio_mem.c`。改 `KCFLAGS` 会触发全量重编，建议一次写全。

## 3. 注意

- **不要在 APFS 上跑 `git status` 当真**：内核里 `xt_DSCP.h` / `xt_dscp.h`、
  `xt_HL.c` / `xt_hl.c` 等只差大小写的文件在大小写不敏感文件系统上会碰撞，
  `git status` 会把 netfilter 等文件显示成 modified。那是文件系统问题，不是修改；
  不要把它们打进任何补丁，Linux 上 clone 不会有此现象。
- 这些 host 兼容只影响编译主机，**不能**进 `kernel-patches/`，也不应提交到设备补丁历史里。
- 在 Linux 上编译：只需 `git am kernel-patches/board/*.patch`，用系统
  `aarch64-linux-gnu-gcc`，不需要本目录的任何东西。

## 附：本次实际使用的构建命令（2026-12-19，macOS 13/15 x86_64）

`bin/` 里是可用的 wrapper 和 shim（`padbin`、`sed`、`nproc`），已包含
`aarch64-linux-gnu-{gcc,ld,ar,nm,objcopy,objdump,strip,readelf}`。
还需要：从 GitHub `dgibson/dtc` 编出的 `dtc`、从 GitHub `tytso/e2fsprogs` 编出的
`mke2fs/debugfs/e2fsck/resize2fs/dumpe2fs`（做 SD 卡时用，编译内核不需要）。

```sh
cd build/linux-mainline-sprd
git apply ../../kernel-patches/board/*.patch        # 设备补丁（Linux 也需要）
../../docs/macos-host-build/apply-host-compat.sh .   # 仅 macOS

export PATH=<workspace>/toolchain/bin:$PATH
MAKE=$NDK/prebuilt/darwin-x86_64/bin/make
HI=<workspace>/docs/macos-host-build/hostinclude
WCN=$PWD/drivers/net/wireless/sprdwcn
KCF="-Wno-error -Wno-return-type -Wno-int-conversion -Wno-implicit-function-declaration -Wno-implicit-int -Wno-incompatible-function-pointer-types -Wno-asm-operand-widths -Wno-incompatible-pointer-types-discards-qualifiers -I$WCN/include -I$WCN/boot -I$WCN/platform -I$WCN/platform/rf -I$WCN/platform/gnss -I$WCN/sleep"

$MAKE ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O=$PWD/out ums512_defconfig
$MAKE ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- O=$PWD/out -j8 \
  HOSTCFLAGS="-I$HI -Wno-unknown-warning-option -Wno-unused-command-line-argument -Wno-macro-redefined -Wno-comment -Wno-unguarded-availability-new" \
  HOSTLDFLAGS="" HOSTLDLIBS_extract-cert="" KCFLAGS="$KCF" \
  DTC=<workspace>/toolchain/bin/dtc Image dtbs modules
```

要点：

- `HOSTLDLIBS_extract-cert=` 是必须的（否则 certs 的 extract-cert 仍尝试 `-lcrypto` 链接）。
- `O=` 外部构建时 `drivers/net/wireless/sprdwcn` 的 Makefile 用 `$(srctree)/$(src)/include`，
  src 为绝对路径会重复拼路径；所以 KCFLAGS 里补了那 5 个 include 目录（Linux in-tree
  构建不需要）。
- `build/` 下内核树和 out 目录放在**大小写敏感 APFS 卷** `<case-sensitive-volume>` 上并用软链接接回
  原路径；APFS 大小写不敏感会导致 `xt_DSCP.h`/`xt_dscp.h` 等内核文件互相覆盖，
  并在 git status 里出现一堆假的 modified/deleted。
- 编完后 `../../docs/macos-host-build/revert-host-compat.sh .` 还原，只留设备补丁。
- `sed` wrapper 只处理 `-i`（把 GNU `\+`、`\x00` 等转成 Python 等价替换），其余转给
  `/usr/bin/sed`；`padbin` 替代 GNU objcopy 的 `--pad-to`；`nproc` 提供 `hw.ncpu`。

## 增量编译（2026-12-21 深夜修正）

之前每次 `make Image dtbs` 会重建 3216 个对象（约 13 分钟）：`apply-host-compat.sh`
每次都用当前时间改写 `arch/arm64/tools/gen-kernel-hwcaps.sh` 等宿主文件，kbuild
随即重新生成 `arch/arm64/include/generated/asm/kernel-hwcap.h`，而 3923 个对象的
`.cmd` 依赖中有 3572 个包含该头，于是全内核重编。

`apply-host-compat.sh` 在 `git apply` 后已自动对以下宿主兼容文件
`touch -t 202501010000`，让它们比既有产物旧，kbuild 不再反复重新生成头文件和宿主工具：

- `scripts/mod/modpost.h`
- `arch/arm64/tools/gen-kernel-hwcaps.sh`
- `usr/gen_init_cpio.c`
- `certs/extract-cert.c`

同时那次修复把 `<kernel-out>/arch/arm64/include/generated/asm/kernel-hwcap.h`
的 mtime 设回 `2026-12-21 12:00`（内容未变）。改完后仅改 `cmd.c` 的一轮构建实测：
`10` 个 `CC` 加链接，`1:17.86`（之前 13 分钟）。如果更换 `O=` 目录或升级内核源码，
首次构建仍会全量，属正常。
