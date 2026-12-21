# 免责声明 / Disclaimer

## 中文

本项目仅供学习、研究与技术参考，按“原样”（AS IS）提供。

1. **变砖与数据风险**：修改 `misc`、写入 `boot_b`、制作 SD 卡或尝试 U-Boot/open SPL
   路线都可能导致设备无法启动。操作前请完整备份所有分区与 boot0/boot1，并确认你能够
   通过 BROM 恢复。设备上的 `persist`/`prodnv` 等分区含本机校准数据，**不要**把别人的
   固件或整机备份刷到自己的设备。
2. **只保证本机验证**：本仓库的补丁和设备树针对 Jumper EZpad M10（Unisoc T618 / UMS512，
   `ums512_1h10`，Android 11 build 29540，4GB/128GB）实测。其他批次、其他固件版本或
   同 SoC 的其他设备（如 RG Rotate、其他 T618 平板）可能需要修改 DTS/驱动，不保证可用。
3. **内核与用户态现状**：主线 Linux 下仍有未完成或不可用的硬件（摄像头、指纹、ToF、
   4G/VoLTE、FM、GNSS、自动旋转等，详见 README）；部分功能依赖特定原厂固件版本
   （如 SC2355 `MARLIN3_20A_W21.15.3`）。不要用于生产或关键场景。
4. **默认密码/远程访问**：文档中的 Debian rootfs 示例可能使用测试用默认账户/密码
   （如 `ezpad`/`ezpad`）并开启 SSH/自动登录。公开网络或长期使用前请修改密码、移除
   测试用 SSH 公钥并限制访问。
5. **第三方项目**：仓库引用的上游补丁、工具和文档版权归各自作者所有；使用前请阅读其
   许可证（见 `ACKNOWLEDGEMENTS.md`）。厂商固件、按键解锁密钥等不在本仓库分发。
6. **无担保与责任限制**：作者不对任何直接或间接损失（数据丢失、硬件损坏、保修失效、
   安全问题等）承担责任。是否使用及如何使用由你自行判断和承担。
7. **合法性**：请确保你在所在司法管辖区有权解锁、修改和刷写你的设备，并遵守相关法律。

## English

This project is provided "AS IS" for educational and technical reference only.

1. **Brick and data risk**: Changing `misc`, flashing `boot_b`, creating SD cards or trying
   U-Boot/open-SPL experiments can make the device unbootable. Back up all partitions and
   boot0/boot1 first and make sure you can recover via BROM. Partitions such as `persist`
   and `prodnv` contain device-specific calibration data; never flash another device's
   firmware or full dump onto yours.
2. **One device tested**: The patches and DTS target the Jumper EZpad M10 (Unisoc T618 /
   UMS512, `ums512_1h10`, Android 11 build 29540, 4GB/128GB). Other batches, firmware
   versions or similarly named T618 devices may need different DTS/driver changes and are
   not guaranteed to work.
3. **Work in progress**: Several subsystems are incomplete or unavailable under mainline
   Linux (cameras, fingerprint, ToF, 4G/VoLTE, FM, GNSS, auto-rotation, etc.; see README).
   Some fixes depend on a specific vendor firmware version (e.g. SC2355
   `MARLIN3_20A_W21.15.3`). Do not use this in production or critical environments.
4. **Default credentials / remote access**: Example rootfs setups in the documentation may
   use test credentials (e.g. `ezpad`/`ezpad`) and enable SSH/autologin. Change passwords,
   remove test SSH keys and restrict access before using on untrusted networks.
5. **Third-party projects**: Upstream patches, tools and documentation remain the property
   of their respective authors; review their licenses (`ACKNOWLEDGEMENTS.md`). Vendor
   firmware and leaked unlock keys are not distributed here.
6. **No warranty / limitation of liability**: The authors accept no responsibility for
   direct or indirect damage (data loss, hardware damage, voided warranty, security
   issues, etc.). Use at your own risk.
7. **Legality**: Make sure you are allowed to unlock/modify/flash your device in your
   jurisdiction and comply with applicable laws.
