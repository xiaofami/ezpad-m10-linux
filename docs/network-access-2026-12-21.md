# 2026-12-22：通过 Wi‑Fi/SSH 的快速信道

设备联网后（`<5g-ssid>`，5 GHz 5240 MHz，SSID `<5g-ssid>`，WPA1/WPA2，
`connection.autoconnect-priority=10`；2.4 GHz `<ssid>` 保留为备用，priority 0），
主机与设备在同一网段 `<lan-subnet>`，设备 DHCP 地址目前是 `<device-ip>/24`。

## SSH 免密

主机 `~/.ssh/id_ed25519.pub` 已安装到设备 `/root/.ssh/authorized_keys`
（`/root/.ssh` 700、`authorized_keys` 600）。设备 OpenSSH 服务为 `ssh`
（systemd active，`PermitRootLogin yes`、`PubkeyAuthentication yes`），22 端口可达。

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    root@<device-ip> 'uname -v; uptime'
```

主机 `~/.ssh/config` 可加别名：

```
Host ezpad-m10
    HostName <device-ip>
    User root
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
```

（IP 由 `<ssid>` 的 DHCP 分配，同一个 `wlan0` MAC 切换 2.4/5G 后仍是同一地址；
若变化，用串口 `ip -4 addr show wlan0` 查。）

## 实测速度（5 GHz）

- 上传 32 MiB：约 9.5 s（≈ 3.4 MB/s）
- 下载 32 MiB：约 7.4 s（≈ 4.3 MB/s）
- 对比串口 ttyGS0 约 80 KB/s：约 40–50 倍；64 MiB `boot_b` 镜像上传只需约 20 秒，
  而 `tools/ezpad_push.py` 串口分块需要约 7 分钟。

## 以后更新 `boot_b` 的快速流程（仍需用户明确确认后才写 eMMC）

```sh
scp artifacts/stockuboot/boot-v0-avb.img root@<device-ip>:/root/boot-v0-avb-new.img
ssh root@<device-ip> 'sha256sum /root/boot-v0-avb-new.img'
# 获得用户确认后：
ssh root@<device-ip> '/usr/local/sbin/ezpad-flash-bootb /root/boot-v0-avb-new.img'
ssh root@<device-ip> 'sync; systemctl reboot'
```

串口 `/dev/cu.usbmodem14301` 仍保留用于：网络断开、内核启动早期、panic/dmesg
和串口推送回退（`tools/ezpad_push.py`、`tools/ezpad_cmd.py`）。

## 无线连接配置

- 两个 NetworkManager profile：`<5g-ssid>`（链接 5 GHz，priority 10）与
  `<ssid>`（2.4 GHz 备用，priority 0）。两者都已 `autoconnect=yes`；
  重启会优先连 `<5g-ssid>`。
- 密码保存在设备 `/etc/NetworkManager/system-connections/*.nmconnection`
  （root 600），不在本仓库/日志中。
