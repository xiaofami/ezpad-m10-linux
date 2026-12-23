# Android 硬件资产清单（切回 Linux 前的只读采集，2026-12-23）

> 在原厂 Android 11（build 29540，槽位 `_a`）上只读采集：`dumpsys`（sensorservice、
> media.camera、location、audio）、`lshal`/`service list`、设备节点、init `.rc`、
> `/proc/config.gz`，以及 FM 应用的启动观察。原始输出只存本机私有目录；
> 本文件为脱敏摘要（无序列号/IP/坐标/MAC）。

## 1. FM 收音机

- 芯片在 WCN（SC2355/UWE5622）内；HAL 为 `vendor.sprd.hardware.broadcastradio@2.0-service`
  （以 `audioserver` 用户运行），设备节点 `/dev/fm`（misc 10:15，`media:media`）。
- 系统有 FM 应用 `com.android.fmradio` 2.0（`FmMainActivity`）。
  插耳机后复测：应用自动打开设备并调谐到 99.7 MHz（`Tuning to station: 99700 result: 0`，
  `onProgramInfoChanged` 有信号质量字段），即耳机线兼作收音天线时 FM 正常起播；
  无耳机时应用停在未播放状态。HAL 与节点本身齐全。
- Linux 现状：主线 `sprdwcn` 把 FM 裁成 stub。移植路径 = 按 vendor 的 WCN FM 命令
  （SDIO 私有命令）在 `sprdwcn` 上补 FM 子驱动 + `/dev/fm` 字符设备语义，
  或先在用户态复刻 broadcastradio HAL 的 ioctl 序列。优先级低（无现成应用）。

## 2. 前后摄像头与闪光灯

| | 后置 | 前置 |
| --- | --- | --- |
| 分辨率 | 4160×3120（13MP） | 2592×1944（5MP） |
| 传感器尺寸 | 4.614×3.444 mm | 2.903×2.177 mm |
| 焦距 | 3.425 mm | 2.246 mm |
| 安装方向 | 90° | 270° |
| 排列 | RGGB | RGGB |
| 闪光灯 | 有（`Has a flash unit: true`） | 无 |

- I2C：主摄 `sensor-main@0x20`（CSI0，reset GPIO44，power-down GPIO46），
  副摄 `sensor-sub@0x5a`（CSI1，reset GPIO45，power-down GPIO47），compatible 均为
  `sprd,sensor-main/sub`（型号由 vendor HAL 探测，不在 DT 里写死）。
- 闪光灯 IC 为 `elink,cp2155`：`flash-torch-en-gpios` GPIO137、`flash-en-gpios` GPIO139，
  另有 `flash-ic=0x86b`（I2C 地址类标识）。这是个纯 GPIO/I2C 小器件，可先独立移植。
- vendor 内核模块在 `camera.rc` 中加载：`sprd_sensor.ko`、`sprd_flash_drv.ko`、
  `sprd_camera.ko`、`sprd_cpp.ko`、`mmdvfs.ko`、`sprd_fd.ko`，设备节点
  `/dev/sprd_sensor`、`/dev/sprd_camera` 相关、`/dev/sprd_cpp`/`sprd_fd`/`sprd_vsp`/`sprd_jpg`/`sprd_image`/`sprd_flash`。
- Linux 现状：主线无展锐 DCAM/CAMSYS/ISP 驱动（大工程）。可分步：先 cp2155 闪光灯
  小驱动（I2C+GPIO，无芯片手册时按 vendor 5.4 源码写），摄像头本体需移植整套
  `sprd_camera` 栈（VXTux donor 的 5.4 源码为素材），预计以周计。

## 3. GNSS（北斗）

- HAL：`vendor.sprd.hardware.gnss@2.1-service`（用户 `system`，组 `gps radio inet`），
  接口版本 1.0/1.1/2.0/2.1 并存；框架支持的星座枚举含 **BDS(5)**，即支持北斗。
- 数据路径不在 UART 上：节点 `/dev/data0_gnss` 对应 SIPC `spipe@6`
  （dst=6 即 pmsys，channel 7，ringnr 1，rx 0x20000 / tx 0x18000），
  AP 经 pmsys（Cortex-M4）与 GNSS 模组通信，本机 `pm_sys` 固件内含 GNSS 代码。
- 另有控制节点 `/dev/gnss_common_ctl`、`/dev/gnss_dbg`、`/dev/gnss_pmnotify_ctl`、`/dev/slog_gnss`。
- 本轮无定位结果（室内、provider 请求关闭时 `last location=null`），
  只确认 HAL/provider/星座齐全；未做任何定位写操作。
- Linux 现状：依赖 pmsys SIPC 先通（当前 DFS ch22 已 opened、但 `shub_main` 通道缺失），
  之后需在主线 SIPC 上建模 `data0_gnss` sbuf 通道并写用户态 NMEA/位置服务对接，
  与传感器共用同一条 pmsys 通路。

## 4. 传感器（只有加速度计家族）

- `dumpsys sensorservice` 共 28 个传感器，**全部由一个加速度计派生**：
  Accelerometer 本体（100 Hz 上限，FIFO 100/200）+ Step Detector/Counter、
  Device Orientation、Stationary/Motion Detect、Significant Motion、Tilt、
  Wake/Glance/Pick Gesture、Tap/Flip/Face-up-down 等展锐虚拟传感器。
- **没有**陀螺仪、磁力计、光线、接近感应、气压传感器——Android 里也没有，
  别指望移植后补出自动亮度/指南针。
- 物理路径：`sprd-sensorhub`（pmsys CM4，`sprd,sharkl5Pro-sensorhub`），
  Linux 侧对应主线 `IIO_SPRD_SHUB_ACCEL`（IIO name `sprd-sensor`），
  走 CM4 的 sbuf 通道——这正是之前日志里 `shub_main not found / -ENOMEM` 的缺口，
  修复方向是核对 CM4 侧通道名（`shub_main`/`shub_nowakeup`）与主线 `sprd_shub` 的期望。
- 霍尔开关：`elink,hallsensor`（EIC5，input `intdev` event3），Linux DTS 已有 `hall-switch`。
- 震动马达：`sprd,sc27xx-vibrator`（input event0），主线 SC27xx 已有驱动可对接。

## 5. 指纹 / 人脸

- 无指纹 HAL（`lshal` 无 fingerprint 条目）。存在 `face` 服务与
  `vendor.sprd.hardware.face@1.0` 扩展，是基于摄像头的软件人脸解锁，无专用传感器，
  Linux 侧无需移植。

## 6. 与音频/modem 直接相关的附带发现

- Android 内核配置含 `CONFIG_SPRD_SIPC_MEM_CACHE_EN=y`：vendor 的 SIPC 共享内存
  是**缓存映射**（靠驱动 flush 维护一致性）。这与 MU300“主线必须非缓存”的教训
  方向相反，值得在 E5 里专门对比主线 `sprd_sipc_*` 的映射属性后再定性。
- 音频空闲 mixer 已在 `docs/e0-android-gold-2026-12-23.md` 第 6 节记录；
  另注意 Android 的 `Inter PA Config` 空闲值为 **303**，
  而 Linux 侧 alsactl 状态为 **2**——回到 Linux 后值得用 `amixer` 把该值临时设为 303
  对比听感（该控制会调用 `spk_pa_config` 重配 PA 参数），作为音频排查的一个单变量实验。
- Android 播放参数 `audio_pcm.xml` 的 `mm_normal`：48000 Hz/2ch/period 960×4；
  `VBC_IIS_TX0_WD_SEL=WD_24BIT` 与 Linux S24_LE 一致。

## 7. 结论：切回 Linux 后的优先级

1. **音频**：先做 `debug_pointer_log` 指针序列实验（第 6 节原始方案），
   再试 `Inter PA Config=303` 单变量对比；确定后把最终 mixer 状态 `alsactl store` 持久化。
2. **modem**：按 E0 金标准修 cpcmdline（去 `androidboot.mode=charger`、尾拼 `lcd_id`、
   `dev_info` 输出），做 E1/E2 单路线隔离（诊断报告第 5 节）。
3. **传感器**：修 CM4 `shub_main` 通道对接，让 `IIO_SPRD_SHUB_ACCEL` 出加速度计
   （自动旋转的前置，工作量以小时计）。
4. **闪光灯**：cp2155 小驱动先行（GPIO+I2C）。
5. **GNSS**：pmsys 通道通后建模 `data0_gnss`，再谈北斗定位。
6. **FM / 摄像头**：大工程，排在后面；本清单即其金标准存档。
