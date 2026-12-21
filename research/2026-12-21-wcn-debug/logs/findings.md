# wpa_supplicant scan assert 定位（2026-12-21 晚）

固件 `MARLIN3_20A_W21.15.3`（sc2355_marlin3_lite, 2021-04-14）在收到某些
scan 请求时 assert：`WCN Assert in cmd_tx.c line 3803, 0`，之后若
`reset_dump=dump`（默认）只 dump 不复位、Wi-Fi 死；若写 `reset` 则
`wcn_reset_process` 断电并移除 SDIO 卡。

已验证不触发 assert 的扫描：
- `iw dev wlan0 scan`（全信道 wildcard，返回 28-35 BSS）
- `iw dev wlan0 scan ssid <ssid>`
- `iw dev wlan0 scan freq 2412` / `freq 5180`
- `iw dev wlan0 scan ssid ""`
- `iw dev wlan0 scan ies dd:04:00:50:f2:04`（6 字节 vendor IE）

必触发 assert：
- `wpa_cli -i wlan0 scan`（wpa_supplicant 手动扫描）
- `nmcli device wifi connect <ssid> password ...`（连接开始时 supplicant 触发 scan）

wpa_supplicant MSGDUMP 日志（本次）：周期扫描（不带 extra IEs）不 assert；
带 extra IEs 的手动扫描触发 assert：

    nl80211: Scan SSID
    nl80211: Scan extra IEs - hexdump(len=24):
      7f 0b 00 00 0a 02 00 40 40 00 00 01 20 72 00 dd 07 50 6f 9a 16 03 01 03
    Scan requested (ret=0) - scan timeout 30 seconds
    ...
    kernel: WCN SDIO: : wcn_assert_interface 0
    kernel: WCN SDIO:  error: fw assert:WCN Assert in cmd_tx.c line 3803, 0
    kernel: WCN BASE error: Notify firmware error:WCN Assert in cmd_tx.c line 3803, 0

日志文件：wpa-extra-ies.txt、wpa-debug-scan.txt、wpa-scan-assert.txt、
directed-scan-ok.txt、before-reset-assert.txt。
