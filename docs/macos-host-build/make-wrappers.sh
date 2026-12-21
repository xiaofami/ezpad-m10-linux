#!/bin/bash
# 用 Android NDK 的 LLVM 工具链构造 aarch64-linux-gnu-* wrapper。
# 内核、U-Boot、SPL 都是 freestanding，不需要 glibc。
set -e
ND=$HOME/ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin
OUT=${TOOLCHAIN:-$HOME/toolchain}/bin
SYS=$HOME/ndk/toolchains/llvm/prebuilt/darwin-x86_64/sysroot
mkdir -p "$OUT"

make_wrapper() {
  name=$1; target=$2; extra=$3
  cat > "$OUT/$name" <<EOF
#!/bin/bash
exec "$ND/$target" --target=aarch64-linux-gnu $extra "\$@"
EOF
  chmod +x "$OUT/$name"
}

make_wrapper aarch64-linux-gnu-gcc clang '-ffreestanding -fno-stack-protector -fno-builtin'
make_wrapper aarch64-linux-gnu-ld ld.lld ''
make_wrapper aarch64-linux-gnu-objcopy llvm-objcopy ''
make_wrapper aarch64-linux-gnu-objdump llvm-objdump ''
make_wrapper aarch64-linux-gnu-nm llvm-nm ''
make_wrapper aarch64-linux-gnu-strip llvm-strip ''
make_wrapper aarch64-linux-gnu-ar llvm-ar ''

# 部分 Makefile 直接调用 clang 并带 CROSS_COMPILE 前缀
ln -sf "$ND/clang" "$OUT/clang"
ln -sf "$ND/ld.lld" "$OUT/ld.lld"

echo "wrappers in $OUT:"
ls "$OUT"
echo '=== test ==='
printf 'int f(void){return 1;}\n' > /tmp/tw.c
"$OUT/aarch64-linux-gnu-gcc" -c /tmp/tw.c -o /tmp/tw.o && file /tmp/tw.o
