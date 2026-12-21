# 2026-12-20 显示错位 / 闪烁 / 触控校准 取证与参考资料

详细结论见 `docs/display-touch-flicker-fixes-2026-12-20.md`。

- `scripts/`: 串口命令助手（`ezpad_cmd.py`，同步副本在 `tools/ezpad_cmd.py`）、
  帧缓冲/窗口测试、DPU/DSI/clk 寄存器读写脚本、boot_b 写入辅助脚本。
- `logs/`: 显示/触控诊断快照、Xorg 日志、四边滑动 evtest 原始日志
  （`touch_edge_swipes_evtest.log`，180 KB，用于推算触控原始量程 1152×1728）。
- `screenshots/`: 正常渲染的 X 桌面截图（1200×1920 缩放版），用于对照物理屏错位。
- `references/`: rg-rotate、base618、encipherdev GTA8（同 UMS512 1200×1920）等
  参考文档。
- `vendor-kernel-ums512/`: 展锐原厂内核 5.4 的 DPU/DSI/panel 参考源码，用于核对
  `VIDEO_SIG_DELAY`、DPI/DSI timing、halt/CFG2 等寄存器公式。
