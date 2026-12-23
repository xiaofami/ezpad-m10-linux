# 2026-12-23：扬声器“嘟嘟嘟”根因与修复（DMA 步长被移植丢弃）

## 现象与排查

- 根因链条：Android 同款 VBC/audio 数据通路；Linux 侧 PipeWire/VLC 与直接 ALSA
  `aplay -D hw:0,0` 播 6 秒连续 440/880 Hz 正弦波，用户均听到间断性“嘟嘟嘟”。
- 数字端干净：PipeWire sink monitor 抓取无削波、无丢帧；`pw-top` ERR=0；
  ALSA `hw_params` 48000 Hz、S24_LE；`hw_ptr` 实测约 47920 frames/s 平滑推进。
- 手机录音 FFT 分析（440 Hz 纯音）：包络在 46.15 Hz（=48000/1040，PipeWire period
  速率）与 3.08 Hz（=48000/15600，buffer 速率）处强调制；频谱在载波两侧出现
  ±46/±92 Hz 边带。PCM 指针日志正常（无回绕跳变）。
- 排除项：降低 `SPKL Gain` 15→4、关闭内部 `SPK PA`、`HPL/HPR Gain` 4→2 均只影响
  音量；单变量试 `DAC LRCLK=invert`、`HP mix mode=0`、`Inter PA Config=303`
  与基线听感完全一致（已恢复默认）。

## 根因（对照 Samsung T618 5.4 vendor 源码）

vendor `sprd_dma_fill_desc()` 的源步长取 `slave_cfg->step ? slave_cfg->step :
sprd_dma_get_step(src_addr_width)`；vendor ASoC PCM 驱动把交错帧步长（S16=4 字节、
S24=8 字节）写进 `config.step`。移植到主线时：

1. `struct dma_slave_config` 已无 `step` 字段，ASoC 侧改写进
   `src_port_window_size` / `dst_port_window_size`；
2. 但主线 `drivers/dma/sprd-dma.c` 仍只按 `src_addr_width`（样本宽 2/4）计算步长，
   完全忽略上述字段 → 两路 DMA 各自把左右声道混读，period 边界周期错位；
3. `sprd-dmaengine-pcm.c` 的非交错分支还把步长硬编码成 `2`（对 S24 也是 2），
   且 `sprd_pcm_hardware_v1` 允许 `SNDRV_PCM_INFO_NONINTERLEAVED`，SPA 选中了
   它（vendor HAL 实际只用 interleaved）。

## 修复（补丁 0022）

- `drivers/dma/sprd-dma.c`：`src/dst_port_window_size` 非零时作为 DMA 步长，
  恢复 vendor `step` 语义。
- `sound/soc/sprd/vendor/sprd-dmaengine-pcm.c`：非交错步长由硬编码 2 改为
  `desc->datawidth`；`sprd_pcm_hardware_v1` 去掉 `NONINTERLEAVED`，强制 interleaved。

## 实机验证（#27，2026-12-23）

- 构建 `#27`（Image `20238ec6…`，DTB 不变 `98d5cb2f…`，`boot_b` `b9086f9c…`；
  刷入已备份旧 `784ecf41…`）；重启后一次长按电源恢复（偶发 BROM 模式）。
- 日志：`desc->src_step =8, des_step=0, datawidth=4`、`src_dw=4 dst_dw=4 ... step=8`；
  `hw_params access: MMAP_INTERLEAVED`、S24_LE、48000 Hz。
- 实测 `pw-play` 440 Hz 纯音与视频播放：**扬声器声音正常、无嘟嘟嘟**（用户确认）。

## 耳机（手动路由已验证，自动检测待办）

- 手动：`Speaker Function=off、Speaker1 Function=off、HeadPhone Function=on`
  后声音从耳机输出（用户确认）；恢复 Speaker on / HeadPhone off 后回扬声器。
- 自动插拔检测仍是 stub：vendor `sprd-headset-sc2730.c` 未移植，其依赖 codec
  检测寄存器（ANA_HDT*/ANA_INT*）与 EIC GPIO6 (`aud_int_all`) 中断；
  后续需移植最小插拔检测并接到 DAPM `Ext Spk`/`HeadPhone Jack` 开关。

## 附：cpcmdline 日志（0020 补丁更新）

`#27` 正常启动 dmesg 显示：
`ltemode=lcsfb rfboard.id=0 rfhw.id=32816 crystal=6 32k.less=1 marlin.clktype=1 ... bootcause="7s reset"`，
与 Android E0 金标准参数一致（无 `androidboot.mode=charger`；仅末尾少 `lcd_id=IDffff`、
slot_suffix/_b 与 vbmeta digest 随槽位不同）。说明当前正常启动下 cpcmdline 已不是
modem 无 SIPC OPEN 的主因；路线 B（unlock + remoteproc 重启）仍无 SIPC OPEN，
路线 A 的 verify 因同一轮已运行过 CP 触发 TrustOS panic 冻结（待干净启动重测）。
