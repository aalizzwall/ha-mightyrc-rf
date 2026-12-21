# MightyRC RF Outlets for Home Assistant

透過 **Home Assistant 內建藍牙（或 ESPHome Bluetooth Proxy）** 直接連線 **MightyRC**，完全脫離已下架的原廠 App，本地控制多顆 **433.92 MHz 無線遙控插座（如華志 PRO-WATT BH9907U / BH-017）**。

## 功能特色
* **官方保活心跳機制**：連上 MightyRC 後自動寫入 `0000ffcb = 0x01`（官方 `connection keeper`）並每 30 秒定時維持連線＋斷線自動重連，避免 MightyRC 進入休眠。
* **一對多獨立控制**：一顆 MightyRC 可分配不同 20-bit 位址（如 `0x123450`、`0x123460`、`0x123470`…）獨立控制多顆 `BH9907U` 插座。
* **完整 UI 介面管理**：直接在 HA「設定 $\rightarrow$ 裝置與服務 $\rightarrow$ MightyRC $\rightarrow$ 設定」中**新增插座、刪除插座、一鍵發送對碼訊號**，完全免寫 YAML。
* **標準 `switch` 實體與 HA Services**：
  * 支援 `mightyrc_rf.send_rf`（指定位址發送開／關）
  * 支援 `mightyrc_rf.pair_outlet`（連發對碼訊號）
  * 單向 RF 採 `assumed_state = True`，隨時可重複發送開或關指令，不誤切換。

---

## 安裝方式

> [!IMPORTANT]
> **關於 GitHub Private Repo 與 HACS 的限制**：
> 依 [HACS Custom Repositories 規範](https://www.hacs.xyz/docs/faq/custom_repositories/)，HACS 僅能直接拉取 **Public** GitHub 儲存庫。
> * 若要透過 HACS 安裝：請將此 Repo 設為 **Public**，再到 HACS $\rightarrow$ 右上角選單 $\rightarrow$ **Custom repositories** 加入你的 GitHub Repo URL，類型選擇 **Integration**。
> * 若要維持 **Private** 儲存庫：請直接將 `custom_components/mightyrc_rf` 資料夾複製到你的 Home Assistant `/config/custom_components/` 目錄下，並重啟 Home Assistant 即可。

*(提醒：推送到你的 GitHub 後，記得把 `custom_components/mightyrc_rf/manifest.json` 裡的 `YOUR_GITHUB_USERNAME` 換成你自己的 GitHub 帳號。)*

---

## 使用與對碼步驟

1. 確認 Home Assistant 已啟用 **Bluetooth** 整合（或已部署 ESPHome Bluetooth Proxy）。
2. 喚醒 MightyRC，到 HA 的 **設定 $\rightarrow$ 裝置與服務 $\rightarrow$ 新增整合** 搜尋 **MightyRC RF Outlets**（或等待自動發現）。
3. 進入整合卡片點選 **設定（Configure）** $\rightarrow$ **新增插座**（或 **對碼學習現有插座**）：
   * 若 `BH9907U` 記憶槽已滿，先清除舊記憶：**拔離電源 $\rightarrow$ 按住側邊按鈕不放插回電源 $\rightarrow$ 紅燈快閃熄滅**。
   * 送出對碼後，MightyRC 會每隔 1.5 秒連發 15 次 ON 訊號；此時**長按 `BH9907U` 側邊按鈕約 5 秒至紅燈閃爍後放開**，看到紅燈立刻停下即完成配對！
