# Win-O-Mart 5S 試玩回應分析

來源為使用者提供的 `D:/ChromeDownloads/download2.txt`，實際格式是 HAR 1.2。只離線讀取記錄，沒有重送請求、使用其中的連線憑證或抓取記錄內的網址。

## 已觀察到的資料

- 原始檔 90,012,146 bytes，315 筆網路項目；SHA-256：`69fbbc6d3b79bc1a15664aeaf89fea9890a21cd2eb78043d871010a9b04eaa69`。
- 原始第 264 筆（從 0 起算）是 `POST /engine1/game/play`，HTTP 200，回應內容完整，`roundType: demo`。
- 購買請求為 `g: winomart`、`ga: spin`、`betMode: 5`、`ba: 44200`；回應 `correspondingBa: 100`，因此這次原作費用為 442 倍基礎投注。這只是原作樣本，本專案仍採使用者指定的 650 倍 5S 費用。
- 同一份回應的 `allBonusRounds` 已包含全部 5 個階段、34 次免費旋轉。最後 `ended: true`，階段獎金總和 89070 與頂層 `win: 89070` 相同；後續記錄可見 `setrestorestate` 中的 `stage`／`spin` 播放進度與 `gamefinished`。

| 樣本階段 | feature | 免費旋轉數 | nextFeature |
| --- | --- | ---: | --- |
| 1 | expandingWilds | 6 | symbolMultiplier |
| 2 | symbolMultiplier | 6 | highPayer |
| 3 | highPayer | 6 | wheel |
| 4 | wheel | 10 | all |
| 5 | all | 6 | 無 |

原作為五軸、五階段。本專案的六軸、六樓、Mystery、隨機開局增益與購買價維持既有概念，不直接移植原作數值。

## 關鍵例子：第 1 階段第 6 轉

以下座標沿用原作，從 1 起算：

```json
{
  "originalSymbols 第3軸": ["L4", "L2", "L1", "WI"],
  "overlayGrid": [{"x": 3, "y": 3}],
  "collectedUnitsBefore": 4,
  "collectedUnitsAfter": 5,
  "symbols 第3軸": ["WI", "WI", "WI", "WI"]
}
```

同轉還有第 5 軸展開。`transform` 與 `expandedWilds` 各列出這兩軸共 8 個變更座標；`winnings` 為空。

**這筆資料直接證明**原始盤面的 Wild 軸可以承載附著金幣，附著物使用獨立的 `overlayGrid`，不佔用普通符號陣列；收集狀態與最終展開盤面分別提供。

**這筆 HAR 本身不能證明**客戶端動畫的時間先後，JSON 欄位順序不等於事件播放順序。本專案的「先收集並移除金幣，再展開 Wild」來自使用者明確指定，並於提供此例後再次確認。

## 特殊符號同軸限制

樣本中，展開類階段的原始 Wild 軸沒有與 `RT`／`SC` 或 `WH` 同軸。這只能描述本次樣本，不能從未出現推導出原作在所有情況的規則。

本專案採使用者最終確認的規則：

1. 金幣是附著物，可在原盤面與 Wild 同軸，先收集並移除。
2. Scatter 與 Wheel Upgrade 是獨立盤面特殊符號，始終禁止與會展開的 Wild 同軸。
3. Mystery 若會揭示成 Wild，也遵守這項同軸限制。
4. 最後才展開 Wild 並結算線獎；收集過的金幣不在最終盤面留下，也不複製。

## 本專案的多事件回應

原作回應使用各轉的欄位組合，並沒有本專案這種統一的 `events` 陣列。因此下列事件名稱是本專案的設計，不宣稱是原作 API。

每轉回應保留原盤面、Mystery 揭示盤面與最終盤面，並提供有序事件：

`reels_stop → mystery（若有）→ coins（若有，含座標及收集前後值）→ wheel_upgrade（若有）→ wild_expand（若有，含展開盤面）→ lines → multipliers／scatter／wheel／elevator 等適用事件`

主遊戲的功能與固定倍數事件可發生在轉軸停止前；沒有中獎的普通旋轉也包含 `reels_stop` 與零派彩 `lines`。介面逐事件播放，不在收集前提前顯示展開盤面。

## 可核對的檔案與限制

- `printstudios-5s-response.json`：解碼後的購買回應，排除識別性欄位。
- `printstudios-5s-selected.har`：原始第 258／264／313 筆的衍生 HAR，移除所有標頭、cookies、請求的 session ID，並省略不需要的登入回應。
- `printstudios-har-evidence.json`：對衍生 HAR 的第 1 筆（映射原始第 264 筆）所做的離線檢查。Evidence ID：`ev_027ef6f1036c749920eae3a9ef221bb646e5b5a3e91e917d8a0dc1e128ed1e79`。

原始 90 MB HAR 超出離線檢查工具的 32 MiB 上限，故先以標準 JSON 解析器製作上述有明確來源映射的衍生檔，再檢查選定記錄。這是歷史記錄的觀察，不是重新連線驗證，也不代表此樣本涵蓋所有隨機情境。
