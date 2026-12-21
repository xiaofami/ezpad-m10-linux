# 2026-12-22：扬声器路由、音量键、充电时自动开机、传感器/摄像头/基带/FM

## 1. 扬声器（已出声）

症状：`aplay -D hw:0,0` 报 `audio open error: Invalid argument`；PipeWire 只有 Dummy Output；
播放成功后也无声。根因是 ALSA mixer 默认状态有多处关闭：

- FE→BE 路由：`S_NORMAL_AP01_P_CODEC SWITCH` 为 off → ASoC 报
  `FE_NORMAL_AP01: ASoC: no backend DAIs enabled ...`，PCM 打开返回 -EINVAL；
  PipeWire 枚举不到 sink（Dummy Output）。
- 输出路径：`HPL EAR Sel` 为 `EAR`（0），而 DTS 路由是 `Ext Spk ← HP Pin`。
  codec 的 `HPL EAR Sel2` demux 未选 `HPL` 时 `HP Pin` 不供电，card 级
  `Ext Spk` 保持 Off，因此 `hook_general_spk`（AP GPIO 29，mode 4 脉冲使能外置
  PA）从未被 `on:1` 调用，GPIO 29 一直输出低。
- `Speaker Function`/`HeadPhone Function`/`HPL/HPR Mixer DACL/DACR Switch` 等默认 off。

已设置并 `alsactl store`（重启后已验证自动恢复）：

- `S_NORMAL_AP01_P_CODEC SWITCH` on；`S_NORMAL_AP01_C_CODEC SWITCH` on
- `Speaker Function` on、`Speaker1 Function` on、`HeadPhone Function` on；
  `Speaker Mute`/`Speaker2 Mute`/`HeadPhone Mute` off
- `HPL EAR Sel` = `HPL`
- `DAC Gain DAC`、`SPKL Gain SPKL`、`HPL Gain HPL`、`HPR Gain HPR` = 100%
- `SPKL Mixer DACLSPKL Switch`、`HPL Mixer DACLHPL Switch`、`HPR Mixer DACRHPR Switch` on

播放时 dmesg 出现 `hook_general_spk id: 0, gpio: 669, mode: 4, on: 1`，用户确认
听到 Front_Center / Front_Left 测试音。重启（自动重启）后状态仍在，UPower/PipeWire
下 `Built-in Audio Stereo` sink 自动出现（音量 0.80）。

## 2. 音量键（待用户按键确认）

- 内核：`/dev/input/event2`（gpio-keys）已注册 `KEY_VOLUMEDOWN`(114)、
  `KEY_VOLUMEUP`(115)、`KEY_POWER`(116)；gpio-124/125 空闲高电平、ACTIVE LOW
  （evtest 可列出，尚未收到实际按键事件）。
- 用户态：XFCE 没有任何音量键快捷键，`xfce4-volumed-pulse` 未安装。已为桌面用户
  `ezpad` 的 `xfce4-keyboard-shortcuts` 增加：
  - `/commands/custom/XF86AudioRaiseVolume` = `/usr/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+`
  - `/commands/custom/XF86AudioLowerVolume` = `/usr/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-`
  - `/commands/custom/XF86AudioMute` = `/usr/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle`
- 实测（2026-12-22）：`evtest /dev/input/event2` 收到 `KEY_VOLUMEUP`（115）与
  `KEY_VOLUMEDOWN`（114）的按下/释放事件（按了 4 次加、3 次减），`wpctl get-volume`
  从 0.85 变为 0.90（净 +1 步 ×5%），按键→XFCE 快捷键→wpctl 整条链路正常。
  音量键问题已解决（此前只是用户态没有快捷键绑定）。

## 3. 关机后（插着充电线）自动开机

- 串口监控实测：`systemctl poweroff` 后约 6.7s 串口/USB 断开，约 29s 后串口
  重新出现并打印 `Booting Linux`，即设备在充电线仍插着时自动重启；重启后 5 GHz
  与音频状态都自动恢复。
- 已尝试关闭 RTC/gpio-keys wakeup 无效；bq256xx/tcpm/fgu wakeup 的禁用测试还不完整。
- 下一步：让用户拔掉 USB 线（只靠电池+Wi-Fi），通过 SSH 执行关机，观察是否仍
  自动开机，以区分充电器/VBUS 触发的 PMIC 硬件行为与 Linux/watchdog 侧问题。
- **已确认（拔掉 USB 线、仅电池供电 + Wi-Fi SSH）**：`systemctl poweroff` 后
  SSH 端口约 5.6s 断开，之后 75s 内一直不可达，没有自动开机。结合插线时约 29s
  后自动重启的结果，触发条件是 **USB/VBUS 充电输入存在**，不是 Linux 关机流程
  或看门狗独立导致。可能是 PMIC 在 VBUS 存在时的充电/开机硬件状态机行为（待确认
  原厂 Android 插线关机是否也会自动开机/进充电界面，或是否只对数据口 USB 主机
  如此）；如果是硬件行为则 Linux 下无法靠普通关机避免，若 Android 能保持关机则
  可对比 PMIC/充电器寄存器与关机流程。日志：
  `poweroff-autoreboot-test.txt`（插线自动重启）、`poweroff-battery-test.txt`
  （拔线保持关机）。
- 记录：`research/2026-12-21-wcn-debug/logs/poweroff-autoreboot-test.txt`、
  `poweroff-ssh-wakeups-off-test.txt`。

## 4. 传感器 / 摄像头 / 基带 / FM 的真实状态

原厂硬件（Android 可用）：

- 自动旋转：存在重力/加速度传感器，经 sensor hub（原厂 main DTB 有
  `sprd-sensorhub { compatible = "sprd,sharkl5Pro-sensorhub"; }` 与
  `sensorhub-mem@88000000` 16MiB 保留内存）。主线内核本身已经带了 sensor hub
  IIO 驱动：`drivers/iio/{accel,gyro,magnetometer,light,proximity}/sprd_shub_*`
  和 `drivers/iio/common/sprd_shub/`，但它们挂在 RPMsg 上，要求 DT 有兼容
  `sprd,shub` 的远程处理器端点并运行 sensor hub 固件（rpmsg 通道 `shub_main`），
  原厂节点 `sprd,sharkl5Pro-sensorhub` 是 vendor 驱动用的，二者尚未对接；
  本机 DTS 目前只有保留内存，既没有 rpmsg/sensorhub 节点也没有加载传感器固件，
  所以 Linux 下自动旋转还不工作。后续要启用需要把 pm_sys/CM4 的 sensor hub
  rpmsg 通道和固件跑起来。
- 摄像头：原厂 dtbo 有 `sensor-main@20`、`sensor-sub@5a`、`cp2155@63` 闪光灯；
  主线没有展锐 DCAM/CAMSYS/ISP 摄像头驱动。
- 调制解调器：原厂 main DTB 有 `sipc-lte`、`spipe_lte`、`cp-mem@89600000`
  等基带共享内存/通道（SIM/VoLTE/4G 由 Android 基带栈使用）；主线没有 Unisoc
  modem/PS/VDSP 驱动与通话/数据栈，不能用。
- FM：WCN（SC2355/UWE5622）的 FM 接收由 `sprdwcn` 的 vendor FM 驱动支持；主线
  `sprdwcn` 裁剪了 FM（和 GNSS，stub），当前不能用，需移植 vendor FM 代码。
- 已可用的传感器/外设：Silead 触摸、霍尔（待磁铁实测）、电池 FGU/电量、
  BQ25601 充电、SC2730 热敏 ADC、振动马达、PMIC LED（红/绿/黄）。
