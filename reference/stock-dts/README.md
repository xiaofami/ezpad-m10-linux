# Stock decompiled device trees (reference only)

本目录中的文件由本机 Jumper EZpad M10 原厂 Android 11 固件的 DTB/DTBO 反编译得到：

- `dtb_real.dtb.dts`：原厂主设备树（UMS512 + SC2730 PMIC 等平台节点，
  `sprd-sensorhub`、`sipc-lte`、`cp-mem`、`sprd-marlin3` 等）；
- `dtbo_01.dtb.dts`：本机实际生效的板级 overlay（面板、触摸、按键、充电、WCN GPIO、
  音频路由、相机 sensor-main/sub、cp2155 闪光灯等）。

它们仅用于**互操作性与移植研究**，帮助对照寄存器/GPIO/节点定义；版权归原厂/芯片厂商
所有，不属于本项目 MIT 许可范围，也不保证完整或适用于其他批次设备。主线使用的干净
设备树见仓库的 [`dts/ums512-ezpad-m10.dts`](../../dts/ums512-ezpad-m10.dts) 与
`kernel-patches/board/0001-*.patch`。

提取/反编译脚本见 [`research/extract_dt.py`](../../research/extract_dt.py) 和
[`research/dump_dts.py`](../../research/dump_dts.py)。
