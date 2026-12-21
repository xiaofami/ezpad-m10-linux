# Tools

主机与设备端辅助脚本（均为本项目原创脚本，见顶层 `LICENSE`）：

| 文件 | 运行位置 | 用途 |
|---|---|---|
| `ezpad_cmd.py` | 主机（macOS/Linux） | 通过 USB gadget 串口 `/dev/cu.usbmodem14301`（可用 `EZSER` 覆盖）发命令并等待唯一 marker；带逐字节节流，避免 ttyGS0 丢字 |
| `ezpad_push.py` | 主机 | 将文件 gzip + 1 MiB 分块 base64 通过串口推到设备，每块起止握手 + sha256 校验 + 重试；`--resume` 跳过设备上已校验分块；`--no-gzip` 用于小脚本 |
| `ezpad-ssh.sh` | 主机 | Wi-Fi SSH 辅助：`EZPAD_HOST=<tablet-ip> tools/ezpad-ssh.sh [ssh args...]`（设备端需先装入主机公钥） |
| `ezpad-flash-bootb.sh` | **设备端**（用 `install -m 755` 装到 `/usr/local/sbin/ezpad-flash-bootb`） | 校验 64 MiB `boot_b` 镜像、备份当前 `boot_b` 到 `/root/boot_b-backup-<sha>.img`、`dd` 写入 `/dev/disk/by-partlabel/boot_b`、`sync` 后读回 SHA-256 校验 |
| `ezpad-bt-ready.sh` + `.service` | **设备端**（`/usr/local/sbin/ezpad-bt-ready`、`/etc/systemd/system/ezpad-bt-ready.service`） | 开机解除蓝牙 rfkill 软阻塞，循环 `bluetoothctl power on` 直到 `Powered: yes`，再 `pairable on`、`discoverable on` |
| `charger-mode/` | **设备端**（见其 `install.sh`） | 离线充电模式（临时 systemd + Python 版）：generator 检测设备树 `chosen/bootargs` 的 `androidboot.mode=charger`，切到 `charger.target`；`ezpad-charger-ui.py` 直接写 `/dev/fb0` 显示电池/电量，15 s 熄屏、短按亮屏/熄屏、长按 2 s 进入桌面、拔线 3 s 后关机 |

设备端脚本的典型安装（确保已通过 Wi-Fi SSH 或串口登录 root）：

```sh
scp tools/ezpad-flash-bootb.sh root@<tablet-ip>:/usr/local/sbin/ezpad-flash-bootb
ssh root@<tablet-ip> 'chmod +x /usr/local/sbin/ezpad-flash-bootb'
```

`charger-mode` 目前是复用 Debian rootfs 的临时实现；下一阶段计划替换为 initrd 静态 C
`/init`（见 `docs/charger-mode-2026-12-22.md`）。
