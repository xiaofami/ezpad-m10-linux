# E0 金标准采集摘要（2026-12-23，Android A 槽，只读）

> 来源：`EZpad-M10-modem-SIPC诊断与实验报告-2026-12-23.md` 第 11 章的 E0 清单，
> 在原厂 Android 11（build 29540，槽位 `_a`，Magisk root）上只读采集。
> 原始 dump（含设备序列号、IP、digest 等）只存本机私有目录，未进入公开仓库；
> 本文件只保留可公开的数值与结构结论。采集全程只读：未停启服务、未写寄存器、
> 未向 AT 设备发命令、未写分区。

## 1. 成功状态的定义（已核验）

- SIM 已加载，识别运营商为中国联通；语音/数据注册状态 `IN_SERVICE`，无线技术 LTE。
- 网络侧 `seth_lte0` 为 UP 且已分配地址（地址本身属于私有信息，不写入公开文档），其余
  `seth_lte1..13` DOWN；`modem_control`、`cp_diskserver`、`refnotify`、`urild` 等进程在运行；
  `/proc/cptl/status` 为 `started`。

## 2. cpcmdline 金标准（本次最重要的收获）

Android 正常开机时，`/proc/cptl/cpcmdline` 可直接读到完整内容（对比 Linux 侧从
`bootargs` 截取的结果）：

```
ltemode=lcsfb rfboard.id=0 rfhw.id=32816 crystal=6 32k.less=1 marlin.clktype=1 androidboot.pmic.chipid=2730 modemboot.method=emmcboot androidboot.verifiedbootstate=orange androidboot.flash.locked=0 ... bootcause="Reboot into normal" lcd_id=IDffff
```

（中间的 `androidboot.serialno=` 与 `androidboot.vbmeta.*` token 存在，已脱敏；
bootargs 原文里该段位于 `modem=shutdown` 之后。）

与 Linux 侧 0020 当前实现的差异：

| 项 | Android 金标准 | Linux 0020 现状 | 影响判断 |
| --- | --- | --- | --- |
| 起始位置 | `modem=shutdown` token 之后，从 `ltemode=` 开始 | 跳过 `modem=<mode>` token 后取其余，方向一致 | 一致 |
| `androidboot.mode=` | 无此 token | 充电启动时实测区域里出现 `androidboot.mode=charger`（位于 `ltemode` 之前） | **不一致，疑似主因之一**：CP 可能因 charger 参数不走 LTE 初始化 |
| 末尾追加 | 尾部拼 `lcd_id=IDffff`（取自 bootargs 前段的 `lcd_id=`） | 未追加 | 需补齐，待验证是否被 CP 使用 |
| 途经 token | 含 `androidboot.serialno`、`androidboot.vbmeta.*`、`bootcause="Reboot into normal"` | 随 bootargs 原样带入 | 一致（污染与否取决于开机方式） |
| 解析失败时 | modem_control 有明确报错字符串 | 找不到 `modem=` 时静默留空（仅 `dev_dbg`） | 需提升为 `dev_info` |

结论（H2）：**先在正常开机（非充电触发）下复测 Linux 侧 cpcmdline 是否等于上述金标准；
若仍带 `androidboot.mode=charger`，修 0020：剔除该 token、按金标准拼 `lcd_id`。**

## 3. `/proc/cptl/ldinfo` 金标准（地址/大小与 Linux 完全一致）

Android 的 vendor loader 暴露的 load-info（每项 0x28 字节，含地址与大小字段）与
Linux 侧 MECP 表逐项相同：

| 区域 | 地址 | 大小 |
| --- | --- | --- |
| modem | 0x8b000000 | 0x1380000 |
| cpcmdline | 0x8af20000 | 0x800 |
| deltanv | 0x8af30000 | 0x20000 |
| fixnv | 0x8cea0000 | 0x100000 |
| runnv | 0x8cfa0000 | 0x120000 |
| gdsp | 0x89620000 | 0x440000 |
| ldsp | 0x89aa8000 | 0xb00000 |
| cdsp | 0x8dc00000 | 0x100000 |

`pm_sys`：0x88040000 / 0x200000（与 `tipc_kbc.py` 默认条目一致；
dtsi 的 2.75 MiB 口径需统一，见报告 H6）。**H4/H6 的地址口径无差异，
sipx 块数与共享头仍需 Linux 侧运行时证据（Android 无 `/dev/mem`，见下）。**

## 4. 未取得项（如实标注，不猜测）

- **`/dev/mem` 不存在**（自编 memdump 与系统 `devmem` 均报 `No such file or directory`），
  因此 `cpcmdline.bin` 整段内存 dump 与 `sipc-header-64k.bin` **未取得**；
  上面的 cpcmdline 全文是经 `/proc/cptl/cpcmdline` 读到的等价内容。
  AON/PMU 寄存器同样因无 `/dev/mem` 未能直读，金标准寄存器值待其它只读通道补齐，
  不影响 H2 的判定。
- 本机 vendor 没有 `/vendor/etc/modem_cp_info.xml` 等 XML（与 Samsung 机型不同的布局），
  loader 的配置在二进制内；固件分区 A/B 两槽哈希逐对相同，已只存私有清单。
- dmesg 环形缓冲在采集时已是长时间运行后的状态，modem 启动早期日志不在缓冲内；
  `/proc/cptl/status=started` 与进程状态可确认启动成功。

## 5. mailbox 中断金标准

Android `/proc/interrupts`：mailbox 为 GICv3 114=`sprd-mailbox_source`、115=`sprd-mailbox_target`
（115 计数高，116 为 sensorbox）。这与 Linux DTS 的 mailbox 114/115/116 三路一致（175 Hz 级别的中断量级）。
core 2 无回包在 Linux 侧仍需用 H3 的动态调试计数区分“门铃发错”与“CP 未执行”，
E0 不能单独回答。

## 6. 音频附带金标准（Android 空闲 mixer）

- 声卡同为 `sprdphone-sc2730`；Android 空闲（codec 未上电）读数：`DAC Gain=0`、
  `SPKL Gain=0`、`HPL/HPR Gain=15`，与 Linux 驱动上电时重写的
  `DAC=3、HPL/HPR=4`（RG Rotate 遗留种子值）不同口径——**Linux 侧增益种子值最终应以
  Android 播放态为准再定**，但这不解释间断“嘟嘟嘟”。
- `audio_pcm.xml` 的 `mm_normal`：48000 Hz、2ch、period 960×4；
  `VBC_IIS_TX0_WD_SEL=WD_24BIT` 与 Linux 的 S24_LE 一致。
- Linux 侧已确证：直接绕开 PipeWire/VLC 用 `aplay -D hw:0,0` 播 6 秒连续正弦波仍是
  间断“嘟嘟嘟”，数字输出端抓取无削波/无丢帧、ALSA 实际 48000 Hz，
  问题在 ALSA→DMA→VBC/codec 链路。下一步在 Linux 上打开驱动自带开关
  （`/proc/asound/card0/sprd-dmaengine` 写 `debug_pointer_log 1`）录 `sprd_pcm_pointer`
  的返回序列，看指针是否在 buffer 回绕（15600 frames/48000 ≈ 3.08 Hz）处跳变。

## 7. 对下一步实验的约束（承接诊断报告 §5/§11.6）

1. modem 先做 E1/E2 双路线隔离（Trusty-only 的 `unlock→verify` 与 remoteproc-only），
   每轮干净启动、只变一个变量；Linux 侧 cpcmdline 按第 2 节金标准逐字对齐后再测。
2. 每次实验记录：镜像哈希、路线、TA 返回、SIPC OPEN 有无、AT 设备有无、
   cpcmdline 全文、mailbox IRQ 计数、AON/PMU 回读（Linux 侧可经 syscon 读）。
3. 音频先做 pointer 日志实验（第 6 节），确认后再改驱动并回归正弦波/VLC 播放。

## 8. Wi-Fi 开/关两次采集的对比（2026-12-23 同日复测）

在 Wi-Fi 开启状态下采过一轮后，用户关闭 Wi-Fi，又用同一清单只读复测一轮，两份原始文件逐项对比：

| 项 | Wi-Fi 开 | Wi-Fi 关 | 结论 |
| --- | --- | --- | --- |
| `/proc/cmdline` | — | — | 逐字节相同 |
| `/proc/cptl/cpcmdline` | 第 2 节金标准 | 同左 | 逐字节相同 |
| `/proc/cptl/ldinfo`、`status`、`/proc/pmic/ldinfo` | 第 3 节 | 同左 | 逐字节相同，`status=started` 不变 |
| modem 相关 property（过滤白名单） | `init.svc.vendor.modem_control=running` 等 | 同左 | 无差异 |
| 驻网状态 | 语音/数据 `IN_SERVICE`、LTE、本网运营商 | 同左，频道/EARFCN 集合相同 | modem 始终在 LTE 上，无重注册 |
| `seth_lte0` | UP，已分配地址 | UP，地址不变 | PDP 承载未重建，数据面无变化 |
| 默认网络 | Wi-Fi（network id 100） | 蜂窝（network id 101） | **只有 Android 路由层变化** |
| `mCellBandwidths` | 20000 | 10000 | 唯一驻网侧变化：蜂窝空闲后次载波释放所致，非注册变化 |
| mailbox 中断（115） | 8085 | 8494（约 2 分钟 +409） | 空闲信令量级连续，无阶跃 |

即：关 Wi-Fi 只改变 Android 默认路由与无线电空闲聚合状态，**cpcmdline、load-info、
驻网与 PDP 承载均不依赖 Wi-Fi，可作为 Linux 侧的固定金标准**；Linux 实验仍按第 7 节执行。

## 9. 播放态音频金标准（插耳机 FM 播放中抓取，2026-12-23）

插耳机后 FM 应用自动起播（99.7 MHz），播放中用 `tinymix` 抓到 codec 实际工作状态，
与 Linux 侧对比如下（Linux 列为此前实测的运行时默认值）：

| 控制项 | Android 播放中 | Linux 运行时 | 说明 |
| --- | --- | --- | --- |
| `DAC LRCLK Select` | **invert** | normal | 路由文件在 speaker/headphone 路径都先设 invert，停播恢复 normal |
| `HP mix mode` | **0** | 1（驱动 init 写死） | 路由启动设 0、拆除设 1；影响 SDM ramp 路径 |
| `Inter PA Config` | **303** | 2（alsactl 保存值） | 303 解码：DTRI_F_sel=7、DEMI=1、classD=1、EMI_rate=1；Linux init 只设 DTRI=2 |
| `DAC Gain` | 3 | 3（驱动种子） | 一致 |
| `HPL/HPR Gain` | 5 | 4（驱动种子） | 接近，Android 随音量步进由 HAL 设定 |
| `HPR Pin Switch` | On | **不存在**（widget 在移植代码中被注释） | 右声道引脚开关，Linux 缺该控制 |
| `Speaker/HeadPhone Function` | 随设备二选一 On | 两个都 On（alsactl 状态） | Linux 现状为双开 |
| `HPL EAR Sel` | HPL | HPL | 一致 |
| VBC IIS TX0/TX1 宽度 | 24bit/16→24bit | S24_LE | 一致 |

FM 的 PCM 在 Android 为 `pcm7p`：RW_INTERLEAVED、S16_LE、32000 Hz、period 1280×2
（`audio_pcm.xml` 的 fm 配置），与媒体 `mm_normal`（48k）是两条独立流。

**Linux 侧待验单变量（按嫌疑排序）**：① `DAC LRCLK Select=invert`；② `HP mix mode=0`；
③ `Inter PA Config=303`；④ 补回 `HPR Pin Switch` widget。三者都可能与当前“嘟嘟嘟”有关
（尤其 LRCLK 极性若与 DSP 出数时序错位一拍，会周期性错位），
需在 Linux 上以正弦波复测逐项筛选，再与 pointer 日志实验互相印证。
