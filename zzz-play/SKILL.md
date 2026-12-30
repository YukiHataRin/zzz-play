---
name: zzz-play
description: 用 Computer Use（computer-control-mcp + Windows-MCP + 比例座標腳本 zzz_ui.ps1 + 即時戰鬥引擎 zzz-combat）代玩《絕區零》（Windows 16:9 視窗模式）：登入與繩網會員、每日 400 活躍度（錄影帶店、報刊亭刮刮卡／澄輝坪問卦／吼吼餅鋪、咖啡店、隨便觀選用）、清電量刷本（惡名狩獵、實戰模擬室、定期清剿、專業挑戰室）、雙層即時戰鬥、批次拼圖標記 S 級驅動光碟，以及零號空洞／迷失之地與式輿防衛戰。只要使用者要在絕區零裡做每日、刷本、戰鬥、標記驅動光碟或打週常，先讀這份與同目錄下的 user-preferences.md。
---

# 《絕區零》Computer Use 代玩技能

## 0. 執行前必讀：使用者偏好檔

- 開始前**先讀取同目錄下的 `user-preferences.md`**（若不存在，參考 `user-preferences.example.md` 或先詢問使用者確認）。
- 所有個人化規則（每日項目開關、抽籤三選一、咖啡偏好、刷本優先佇列、電量動用規則、戰鬥模式與預設檔、驅動光碟 1–6 號位 S 級篩選規則、週常任務與結束後是否關遊戲）一律以 `user-preferences.md` 為準。
- **規則與技能分離**：調整個人刷本目標或驅動光碟標準時，只需編輯 `user-preferences.md`，**不要改動本 `SKILL.md`**。

---

## 1. 硬規則（不可違反）

- **絕不用「菲林」補充體力／電量**；除非 `user-preferences.md` 或當次對話明確指定，否則**不動用「後備電量」與「以太電池」**。
- **驅動光碟只「標記棄置」，絕不分解、絕不強化**。只檢查 **S 級（金色）**，A／B 級一律不動。
- **不讀寫遊戲記憶體、不注入 DLL、不繞過反作弊**；所有操作皆為標準視窗截圖與硬體掃描碼鍵鼠輸入（`SendInput` + `KEYEVENTF_SCANCODE`）。
- **絕不代點 Windows UAC／安全性／防火牆視窗**：若跳出，立即停下並通知使用者手動處理。
- **驅動光碟背包滿時立即停止**：點擊「出戰」沒反應或出現背包已達上限提示時，立即停下並通知使用者自行清理，絕不代為分解。

---

## 2. 環境、Computer Use 工具分工與首次部署校準

### 2.1 Windows 視窗與權限檢查

- **作業系統與顯示模式**：Windows 10 / 11，《絕區零》設為 **16:9 視窗模式**（例如 `1920×1080` 或 `1280×720`；避免獨占全螢幕以免截到黑畫面）。
- **系統管理員權限（UIPI）**：遊戲常以系統管理員權限執行，Agent／MCP 終端機也必須以系統管理員身分啟動，否則點擊與硬體掃描碼會被 Windows UIPI 攔截。檢查方式：
  ```powershell
  ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  ```
  回傳 `False` 時請停下提醒使用者改以系統管理員身分重開 MCP／終端機。
- **防重複啟動**：啟動遊戲前先確認行程是否存在，避免多開：
  ```powershell
  Get-Process -Name ZenlessZoneZero -ErrorAction SilentlyContinue
  ```
- **Python 環境**：一律使用 `uv`（`uv sync`、`uv run zzz-combat ...`、`uv run pytest`），不使用 pip、conda 或 pyenv。

### 2.2 MCP 工具分工（與 `star-rail-play` 一致）

| 用途 | 優先工具 | 呼叫方式／說明 |
| :--- | :--- | :--- |
| 截圖觀察畫面 | `computer-control-mcp` | `take_screenshot(use_wgc=True)`（避免 DX 視窗黑畫面） |
| 聚焦遊戲視窗 | `computer-control-mcp` | `activate_window(title_pattern="絕區零|ZenlessZoneZero")`（簡中用戶端可比對 `绝区零`） |
| 比例座標點擊、硬體掃描碼、拼圖標光碟、備援戰鬥 | `windows-mcp` `PowerShell` | 呼叫 `.\zzz_ui.ps1 <指令>` |
| 視覺即時戰鬥引擎、離線分析截圖 | `windows-mcp` `PowerShell` | 呼叫 `uv run zzz-combat <子指令>` |

> 急停機制（Failsafe）：`zzz-combat run` 與 `zzz_ui.ps1 combat-burst` 執行期間，將滑鼠移至螢幕左上角 `(x <= 10, y <= 10)` 即可立即中止。

### 2.3 首次部署校準流程（Windows 實機必做）

首次將本專案部署到 Windows 電腦，或遊戲大版本更新調整 UI 後，依序執行：

1. **檢查視窗偵測與 16:9 比例**：
   ```powershell
   .\zzz_ui.ps1 info
   ```
   確認輸出包含正確的 `HWND`、`ClientOrigin`、`ClientSize`、`AspectRatio` 與 `Check` 為 16:9 合格。
2. **產出十字準星校準圖（不點擊遊戲）**：
   切換到對應遊戲介面後，執行 `overlay` 檢查所有標註點位，再用 `read_file` 檢視產生的 PNG：
   ```powershell
   .\zzz_ui.ps1 overlay common
   .\zzz_ui.ps1 overlay compendium
   .\zzz_ui.ps1 overlay daily
   .\zzz_ui.ps1 overlay disc
   ```
   可傳入 `all` 或指定自訂檔名：`.\zzz_ui.ps1 overlay all calibration_all.png`（`disc` 與 `all` 會一併繪製 `$DiscCropRect` 虛線裁切框）。
   > **特別注意（`ESTIMATED` 座標需實機校準）**：以下項目在開源基準 `OneDragon-Anything/ZenlessZoneZero-OneDragon` 中無精確 YAML 框，屬於估算座標，**首次部署務必對照 `overlay` 圖確認並微調 `zzz_ui.ps1`**：
   > - `common` 群組：`monthly-card`（繩網會員每日領取彈窗點擊位置）
   > - `disc` 群組（全數 5 鍵 + 裁切框）：`disc-card-first`、`disc-next`、`disc-prev`、`disc-discard`、`disc-close`，以及 `$DiscCropRect = @(0.7188, 0.1111, 0.2500, 0.7407)`（驅動光碟右側詳情卡片區）
3. **離線測試視覺戰鬥偵測（不操控遊戲）**：
   ```powershell
   uv run zzz-combat analyze-image capture.png --json
   uv run zzz-combat dry-run --preset universal --seconds 2 --json
   ```
   `analyze-image` 會回傳 `primary_signal`、`confidence` 以及 `flash`／`chain_attack`／`battle_end` 的詳細偵測指標，便於調整實機亮度或解析度判斷。

---

## 3. 標準每日與清電量流程

> 提醒：本流程以 **「先查偏好 → 確認視窗 → 依序執行 → 關鍵步驟截圖驗證」** 為原則；遇到與預期不符的彈窗時，先截圖判讀再決定下一步。

### 步驟 1：登入與繩網會員（月卡）

1. 先用 `Get-Process -Name ZenlessZoneZero -ErrorAction SilentlyContinue` 檢查是否已在執行；若已在執行，直接用 `activate_window` 聚焦，切勿重複啟動。
2. 截圖確認畫面狀態：
   - 若出現更新確認彈窗：執行 `.\zzz_ui.ps1 confirm-update`。
   - 若出現網路重試：執行 `.\zzz_ui.ps1 retry`。
   - 若停在登入介面：國際服／亞服／台港澳服先點 `.\zzz_ui.ps1 intl-login`（若需切換區域再依截圖調整），進入畫面點擊 `.\zzz_ui.ps1 enter-game`。
   - 若彈出「繩網會員」（月卡）每日領取彈窗：執行 `.\zzz_ui.ps1 monthly-card`（`ESTIMATED` 座標，未命中時可改截圖後用 `click <rx> <ry>` 補點並更新腳本）。
3. 確認右上角出現快捷手冊等大世界 HUD 圖示後再進入下一步。

### 步驟 2：每日 400 活躍度快捷流程

依 `user-preferences.md` 中各項開關執行（大多可透過地圖傳送 `m` 或 `f2` 快捷手冊到達）：

1. **錄影帶店（Random Play）**（六分街櫃台／澄輝坪／布亞斯特城區營業點）：
   - 傳送並按 `f` 互動進入營業介面。
   - 若跳出昨日帳本結算，點 `.\zzz_ui.ps1 rp-yesterday` 關閉。
   - 指派宣傳員：`.\zzz_ui.ps1 rp-promoter-entry` → `rp-select-promoter` → `rp-promoter-1`（或 `rp-promoter-2`）→ `rp-confirm`。
   - 上架錄影帶：`.\zzz_ui.ps1 rp-tape-entry` → `rp-recommend` → `rp-equip` → `rp-confirm`。
   - 開始營業：`.\zzz_ui.ps1 rp-open-store` → `rp-open-confirm` → `rp-after-confirm`。
2. **每日抽籤三選一**（三者共享每日 1 次獎勵，依 `user-preferences.md` 擇一執行）：
   - **報刊亭刮刮卡**：傳送六分街報刊亭 → `hold-w 1000` → 按 `f` 互動 → 若嗷嗚在睡點 `.\zzz_ui.ps1 news-wake` → `.\zzz_ui.ps1 news-scratch-card` → 若出現同日已完成提示點 `news-same-type-ok`；否則用 `drag` 沿三條刮層從左向右刮開（參考 `docs/reference-research.md`：`y=0.4991 / 0.5296 / 0.5657`，`x=0.40 -> 0.59`）→ 領取確認。
   - **澄輝坪問卦（卦象集錄）**：傳送澄輝坪阿朔 → 按 `f` 互動 → `.\zzz_ui.ps1 trigrams-draw` → 若出現滑動提示則執行對角線慢速 `drag`（例如 `0.78 0.72 0.35 0.32`）→ 領取確認。
   - **吼吼餅鋪**：傳送布亞斯特城區吼吼餅鋪 → 按 `f` 互動領取每日零食盲盒 → 返回大世界。
3. **咖啡店**（每日 04:00 重置，依 `user-preferences.md` 偏好品項選擇）：
   - 傳送至咖啡店／汀曼咖啡／片刻閒 → 按 `f` 互動進入點單介面。
   - 確認選中偏好咖啡後執行：`.\zzz_ui.ps1 coffee-order` → `coffee-skip` → `coffee-confirm`。
   - 若出現已飲用上限提示，點 `.\zzz_ui.ps1 coffee-limit-ok`。
4. **隨便觀（選用，ZZZ 2.x 澄輝坪經營）**：
   - 若 `user-preferences.md` 啟用隨便觀：傳送至隨便觀入口，依截圖使用 `suibian-manage`、`suibian-travel`、`suibian-team`、`suibian-auto-bangboo`、`suibian-craft-confirm`、`suibian-stall-confirm`、`suibian-tea-order`、`suibian-tea-submit` 處理遊歷、飲茶仙定期採辦、製造坊與售賣鋪。

### 步驟 3：查電量與刷本佇列

1. 按 `.\zzz_ui.ps1 f2` 開啟「快捷手冊」，切至「訓練」分頁（截圖確認目前 **自然電量** 與多倍活動次數）。
   - **嚴禁動用菲林補電量**；除非 `user-preferences.md` 明確授權，否則不動用「後備電量」與「以太電池」。
2. 依 `user-preferences.md` 的優先佇列依序消耗：
   - **惡名狩獵（每週 3 次免費獎勵，不耗電量）**：
     - 進入後檢查難度（必要時點 `hunt-difficulty`）與剩餘免費獎勵次數。
     - 僅當免費次數耗盡且使用者明確要求續刷時，才可切換 `hunt-deep-on` → `hunt-deep-confirm`（每場耗 **60 電量**）。
     - 進場選鳴徽（`hunt-resonium-select`）後啟動戰鬥（見步驟 4），結算點 `hunt-exit`；結束後別忘了點 `hunt-reward-entry` → `hunt-reward-claim-all`。
   - **實戰模擬室（每張卡 20 電量，最多 5 張 = 100 電量）**：
     - 依目標材料選取卡片後：`.\zzz_ui.ps1 sim-next` → （選用 `sim-preset-team`／`sim-preset-deploy`）→ `sim-deploy`（若跳出等級提示則 `sim-confirm-low-lv`）。
     - 戰鬥結束後若彈出獎勵確認，點 `sim-reward-confirm`。
   - **定期清剿（每場固定 60 電量，產出驅動光碟）**：
     - 依目標套裝點選 `patrol-stage-list` 內對應副本 → `patrol-next` → `patrol-deploy`。
     - 若點擊出戰無反應或顯示驅動光碟背包已滿，**立即停止並通知使用者**。
   - **專業挑戰室（每場固定 40 電量）**：
     - 選好 Boss 關卡後：`.\zzz_ui.ps1 expert-next` → `expert-deploy`。
     - 若有燃竭模式，依偏好確認是否關閉後再出戰。
3. 進場後若距離怪物較遠，先執行 `.\zzz_ui.ps1 walk-engage`（預設按住 `W` `1800ms` 後左鍵開怪），確認進入戰鬥畫面後再啟動即時戰鬥。

### 步驟 4：雙層即時戰鬥策略

- **戰前必做 — 針對使用者隊伍排軸與切人連招**：
  - 開打前先確認 `user-preferences.md` 是否已記錄使用者主力刷本隊伍與角色命座的專屬手法。
  - 若尚未記錄（或使用者換了新隊伍），**先上網查詢該角色／隊伍的最佳輸出軸，或直接詢問使用者操作手法**（例如：開場是否需要長按普攻／變身、每幾段普攻接重擊、多久切人打合軸／連攜優先切左或切右），再選擇或微調對應 preset。
  - **切忌讓單一角色站場一路普攻到底**：雙 C／異常／速切隊務必設定合理的 `switch_interval_sec`（例如 3.5–5 秒）與 `ex_special_interval_sec`，積極切人觸發支援技、連攜與合軸爆發。
- **進戰鬥零空窗（禁止進場後先截圖挨打）**：
  - 按下「出戰」（或「再來一次」）後，**不要**等進場再截一張圖交給大模型思考（會白白讓角色在場上掛機挨打 10–15 秒）。
  - 務必把「點擊出戰／再來一次 → `Start-Sleep -Seconds 5`（等待載入）→ `.\zzz_ui.ps1 hold-w 1200` → `uv run zzz-combat run ...`」**合併在同一次 PowerShell 呼叫內**（記得將 PowerShell `timeout` 設為 `90` 以上），一進場立刻接管戰鬥！

進場確認開始戰鬥後，採雙層設計：

- **第一層（優先）：純視覺即時戰鬥引擎 `uv run zzz-combat`**
  - 依 `user-preferences.md` 選擇預設檔：`universal`、`attack-onfield`、`anomaly-onfield`、`stun-onfield`、`remielle-m6`，或傳入自訂 `.yml`/`.yaml`/`.json` 路徑。
  ```powershell
  uv run zzz-combat run --preset universal --max-seconds 90 --tick-hz 20 --failsafe-px 10 --json
  ```
  - 回傳 JSON 格式：
    `status`（`"victory"` | `"defeat"` | `"timeout"` | `"aborted"`）、`elapsed_sec`、`ticks`、`dodges`、`parries`、`chains`、`ultimates`、`ex_specials`、`attacks`、`switches`、`preset`、`notes`。
  - 判斷方式：
    - `victory`：已偵測到結算畫面，截圖確認後繼續處理結算與獎勵。
    - `defeat`：截圖確認原因，執行 `battle-result-retreat` 或 `lost-void-retreat`，並停止重試或回報使用者。
    - `timeout`：截圖確認是否仍在戰鬥中；若快打完可再跑一輪，若異常卡住則改用 `battle-exit` → `battle-exit-confirm` 或回報使用者。
    - `aborted`：觸發左上角滑鼠急停或手動中斷，立即停止後續自動操作並通知使用者。
- **第二層（備援）：零依賴 PowerShell 連段 `.\zzz_ui.ps1 combat-burst`**
  - 當 `uv`／Python 環境暫不可用，或視覺引擎誤判需要純按鍵壓制時改用：
  ```powershell
  .\zzz_ui.ps1 combat-burst 20 universal
  ```
  - `combat-burst` 的 preset 名稱為：`universal`、`attack`、`anomaly`、`stun`（**注意：與 `zzz-combat` 的 `-onfield` 名稱不同**）。
  - 執行結束會輸出單行 JSON：`status,preset,elapsed_sec,attacks,ex_specials,ultimates,assists,dodges,switches`。結束後**務必截圖確認**是否已進入結算畫面（`battle-result-done` 或 `battle-result-retry`）。
- 若戰鬥中意外停在連攜技選擇畫面，可用 `.\zzz_ui.ps1 battle-chain-left`（`q`）或 `battle-chain-right`（`e`）補按。

### 步驟 5：批次拼圖掃描與標記 S 級驅動光碟

> 硬規則：只檢查 **S 級（金色）**，A／B 級不動；**只「標記棄置」，絕不分解、絕不強化**。

1. 按 `.\zzz_ui.ps1 b` 進入倉庫並切換到驅動光碟分頁（依「獲得順序」排序，確認最新光碟位於左上角）。
2. 點開第一張待檢查的 S 級驅動光碟：`.\zzz_ui.ps1 disc-card-first`（`ESTIMATED` 座標，首次部署請先用 `overlay disc` 確認）。
3. 執行批次拼圖掃描（假設共 `N` 張新 S 級光碟）：
   ```powershell
   .\zzz_ui.ps1 scan-discs 6 disc_collage.png
   ```
   此指令會依 `$DiscCropRect` 連續裁切 `#1`～`#N` 右側詳情卡片並拼成 2 欄編號總覽圖 `disc_collage.png`。
4. **只用 `read_file` 讀取 1 張 `disc_collage.png`**，嚴格對照 `user-preferences.md` 中的 **1–6 號位 S 級篩選規則**（並留意「主詞條與副詞條絕不會完全相同」的互斥規則），一次列出所有應標記棄置的編號清單。
5. 反向批次標記棄置（從 `#N` 往回走到 `#1`）：
   ```powershell
   .\zzz_ui.ps1 mark-discs 6 "2,4,5"
   ```
   若全部都值得保留，傳入 `"none"`：`.\zzz_ui.ps1 mark-discs 6 "none"`。
6. 執行 `.\zzz_ui.ps1 disc-close` 關閉詳情並截圖確認棄置圖示已正確亮起。
7. **絕不進入拆解確認流程**；若發現背包已滿，立即停下通知使用者手動處理。

### 步驟 6：領滿 400 活躍度、郵件、麗都城募、麗都週記與收尾

1. **快捷手冊 400 活躍度**：
   - `.\zzz_ui.ps1 f2` → 切至「日常」分頁 → `.\zzz_ui.ps1 claim-errands 1`（點擊 `comp-claim-400` 與 `comp-reward-confirm`）→ 截圖確認 400 活躍度里程碑已完成 → `.\zzz_ui.ps1 comp-close`。
2. **麗都週記（每週重置）**：
   - 於快捷手冊「日常」點擊 `.\zzz_ui.ps1 ridu-weekly-tab` → 依截圖檢查並點擊已完成積分行 `ridu-row-1`、`ridu-row-2`、`ridu-row-3` → `ridu-claim-reward`。
3. **郵件**：
   - `.\zzz_ui.ps1 esc` → 點擊底部「郵件」圖示 → `.\zzz_ui.ps1 email-claim-all` → `email-confirm` → `menu-back`。
4. **麗都城募（通行證）**：
   - `.\zzz_ui.ps1 f4`（或從 `Esc` 選單進入）→ `.\zzz_ui.ps1 city-fund-tasks` → `city-fund-claim-tasks` → `city-fund-levels` → `city-fund-claim-levels` → `city-fund-confirm`（若版本在領完後隱藏按鈕，截圖確認無可領取項目即結束）。
5. **收尾關閉遊戲**：
   - 若 `user-preferences.md` 設定結束後自動關閉遊戲，才明確呼叫：
     ```powershell
     .\zzz_ui.ps1 close-game
     ```
   - 並確認 `Get-Process -Name ZenlessZoneZero -ErrorAction SilentlyContinue` 已無殘留行程。

---

## 4. 週常與高難副本操作重點

### 4.1 零號空洞／迷失之地（Lost Void）

- **入口與懸賞委託**：
  - 透過 `f2` 快捷手冊「作戰」傳送進入迷失之地入口。
  - 可用 `.\zzz_ui.ps1 lost-void-periodic` 或 `lost-void-regular` 切換「週期」／「常規」分頁。
  - 領取懸賞委託：`.\zzz_ui.ps1 lost-void-bounty` → `lost-void-bounty-claim-all`。
  - 開始出戰：`.\zzz_ui.ps1 lost-void-next` → `common-deploy`（視編隊提示補按 `common-confirm-small`）。
- **探索與戰鬥**：
  - 非戰鬥房間以 `hold-w` + `f` 互動為主，每段移動後截圖確認鳴徽／事件／商店選項。
  - 進入戰鬥時同樣優先使用 `uv run zzz-combat run --preset <preset> --max-seconds 120 --json`（備援 `combat-burst`）。
  - 結算處理：勝利點 `lost-void-result-confirm` → `lost-void-result-done`；失敗則點 `lost-void-retreat` 並回報使用者。
  - 遇到複雜迷宮路線或多次原地卡住時，立即停下並通知使用者接手。

### 4.2 式輿防衛戰（Shiyu Defense）

- 式輿防衛戰屬於高難度限時分隊挑戰，**建議採半自動輔助**：由使用者確認上下半場配隊與 Buff 選擇，Agent 僅在進入戰鬥後負責呼叫 `uv run zzz-combat run` 協助輸出與閃避／招架。
- 戰前務必確認 `user-preferences.md` 的戰鬥預設檔（例如強攻隊用 `attack-onfield`、異常隊用 `anomaly-onfield`、擊破隊用 `stun-onfield`）。
- 每層結束後截圖記錄星數／評等與剩餘時間；若出現陣亡或超過 S 級時間門檻，立即回報是否要重新挑戰（`battle-result-retry`）或撤退（`battle-result-retreat`），不要擅自無限重試。

### 4.3 高難危局／Boss 專屬視覺腳本開發 SOP（錄影偵查 → 多代理分析 → 實戰迭代）

當面對危局強襲戰（Deadly Assault）等高難限時 Boss，通用 preset 不足以穩定拿滿操作分與高傷害分時，依下列四步驟開發該「Boss × 配隊」專屬視覺策略腳本：

> **硬性原則（100% 純像素非侵入式）**：全程僅透過標準畫面像素擷取與硬體掃描碼鍵鼠輸入（`SendInput` + `KEYEVENTF_SCANCODE`）運作，**零記憶體讀取、零 DLL 注入、不繞過反作弊**。

1. **Step 1：多代理平行情蒐（Boss 機制 × 隊伍角色與命座）**
   - **Boss 機制拆解**：盤點所有攻擊閃光顏色與對應解（黃光招架／紅光閃避／紫光或特殊階段機制）、護盾／結界階段、轉場無敵窗，以及 **5,000 操作得分（Operation Points）** 的精確觸發條件。
   - **隊伍機制與命座**：確認隊內各代理人的星級／命座關鍵效果、場上／場下（Off-field）觸發條件、能量與專屬資源條邏輯，以及連攜／快速支援優先順序。
2. **Step 2：實機錄影偵查（純像素錄製 MP4）**
   - 使用純像素錄影腳本（如 `mss` + `cv2` 擷取遊戲視窗）以 **10–15 fps** 錄製實戰偵查影片（MP4），同時由基準／護航戰鬥腳本進場作戰；同步另存數張原解析度關鍵影格 PNG 供後續量測像素座標。
3. **Step 3：多代理影片逐幀分析與毫秒級 HUD 感測器校準**
   - 逐幀分析偵查影片與原解析度截圖，標定 Boss 動作前搖、容易造成誤閃／誤招架的假特效（False VFX），以及各項 HUD 感測器 ROI：
     - 當前站場代理人識別、後台角色資源條（Off-field gauges）
     - 強化特殊技 `E`、終結技 `Q`、快速支援（Quick Assist）亮燈狀態
     - Boss 失衡條（Stun）與護盾／結界（Barrier）狀態
   - 依據量測結果校準**純 NumPy 毫秒級 HUD 感測器**（避免高延遲 OCR 或大模型線上推論，維持即時回圈反應速度）。
4. **Step 4：撰寫專屬視覺策略腳本、測試與實戰迭代**
   - 結合感測器與 Step 1 排軸撰寫「Boss + 配隊」專屬有視覺策略腳本（Sighted Specialist Policy），優先保證操作分條件與核心爆發循環。
   - 先跑單元測試確認感測器與策略狀態機正確：
     ```powershell
     uv run pytest
     ```
   - 進行實機 **3 分鐘完整基準測試**（同步錄製驗證 MP4 並記錄動作遙測 JSON），結算後對照總分／傷害分／操作分、遙測統計與錄影畫面反覆微調迭代，直到穩定達成目標分數（例如危局 **40,000+ 分**）。
