# Research notes and evidence

开发过程中的取证材料、逆向脚本、vendor 显示驱动摘录和原始日志。内容按调试日期组织；
结论摘要见 [FINDINGS.md](FINDINGS.md) 以及 `docs/` 中对应专题文档。

- [FINDINGS.md](FINDINGS.md)：按时间记录的关键发现（显示/触控、Wi-Fi/蓝牙、固件 assert、
  充电模式等），每个发现都指向 `docs/` 里的详细文档。
- [extract_dt.py](extract_dt.py)、[dump_dts.py](dump_dts.py)：从 Android boot/DTB 镜像中
  提取并反编译设备树的脚本（需要 `dtc` 或相应工具）。
- [reference/stock-dts](../reference/stock-dts/)：从本机原厂固件反编译出的 `dtb_real` 和
  当前机型生效的 `dtbo_01` 设备树（仅作互操作/移植参考；见 `ACKNOWLEDGEMENTS.md`）。
- [2026-12-20-display-touch/](2026-12-20-display-touch/)：显示/触控调查的日志、
  诊断脚本、截图和 vendor 内核 DSI/DPU 代码摘录。
- [2026-12-21-wcn-boot/](2026-12-21-wcn-boot/)：启用 WCN 后第一次完整启动的 `dmesg`
  （`logs/dmesg-boot-wcn.txt`）、设备摘要与串口推送脚本副本。
- [2026-12-21-wcn-debug/](2026-12-21-wcn-debug/)：
  - `logs/findings.md`：wpa_supplicant scan / probe/assoc IEs 触发固件 assert 的定位过程；
  - `logs/assoc-ies-hexdump.txt`、`wpa-extra-ies.txt`：IEs 抓包与 wpa_supplicant 调试日志；
  - `logs/wrongpw-after-0018.txt`、`connect-real-0018.txt`、`reconnect-after-0018.txt`：
    0018 修复后错误密码/正确密码/断线重连测试（日志已脱敏，不含 Wi-Fi 密码）；
  - `logs/poweroff-battery-test.txt`、`poweroff-autoreboot-test.txt`：纯电池关机 vs
    插着充电线自动重启的时间线证据。

原始设备分区镜像、原厂固件二进制和整机备份**不在本仓库**中；请从你自己的设备导出
（见 [firmware/README.md](../firmware/README.md) 与 `xiaofami/ezpad-m10-root`）。
