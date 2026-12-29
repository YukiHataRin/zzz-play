# Zenless Zone Zero Computer Use Skill (`zzz-play`)

一個專為 **AI Coding Agent + Windows Computer Use（如 Antigravity + `computer-control-mcp` + `Windows-MCP`）** 打造的《絕區零》日常代玩技能、跨解析度比例座標腳本與雙層即時戰鬥套件。

架構設計承襲自 [`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play)，並針對《絕區零》的即時動作戰鬥特性加入純視覺自動戰鬥引擎。

## 與 `star-rail-play` 的差異與設計重點

| 面向 | `star-rail-play`（崩壞：星穹鐵道） | `zzz-play`（絕區零） |
| :--- | :--- | :--- |
| 戰鬥型態 | 回合制（開啟「自動戰鬥＋兩倍速」即可） | 即時動作（需要閃避紅光、招架黃光、連攜技 QTE、切人合軸） |
| 戰鬥控制層 | 無額外套件（交由遊戲內自動戰鬥） | **雙層即時戰鬥**：優先使用 `uv run zzz-combat`（純 NumPy + Pillow 視覺偵測 HSV 十字閃光／連攜條），備援使用 `.\zzz_ui.ps1 combat-burst`（零依賴硬體掃描碼連段） |
| 比例座標與群組 | 單層 `$Actions`（`hsr_ui.ps1`） | 9 個 `$ActionGroups`、98 個命名座標（`zzz_ui.ps1`），附 `overlay <group>` 部署校準工具 |
| 裝備掃描 | 5★ 遺器拼圖標記垃圾（`scan-relics` / `mark-relics`） | S 級驅動光碟拼圖標記棄置（`scan-discs` / `mark-discs`），覆蓋 1–6 號位主副詞條互斥規則 |
| 安全底線 | 不花星瓊、不分解遺器、純鍵鼠截圖 | 不花菲林、不分解驅動光碟、不讀寫記憶體、不代點 UAC |

## 特色

- **規則與技能分離**：個人每日開關、抽籤選擇、咖啡偏好、刷本優先佇列、戰鬥預設檔與 S 級驅動光碟 1–6 號位篩選規則全部放在 `zzz-play/user-preferences.md`，修改偏好**不需改動 `SKILL.md`**。
- **跨解析度比例座標腳本（`zzz_ui.ps1`）**：UTF-8 with BOM 相容 PowerShell 5.1，內建 Per-Monitor V2 DPI 感知與 DirectInput 硬體掃描碼（`SendInput` + `KEYEVENTF_SCANCODE`），自動依 16:9 客戶區比例換算點擊位置。
- **雙層即時戰鬥（`zzz-combat` + `combat-burst`）**：
  - `zzz-combat` 免裝 PyTorch／OpenCV／ONNX，僅依賴 `numpy`、`pillow`、`pyyaml`（Windows 另可選用 `mss`），支援黃光招架、紅光閃避、連攜條（含黑條防終結技誤判）與戰鬥結束偵測。
  - `combat-burst` 提供零 Python 依賴的 PowerShell 即時按鍵備援。
- **部署校準工具（`overlay`）**：不點擊遊戲，直接繪製帶標籤十字準星校準圖（含 `$DiscCropRect` 虛線框），特別方便驗證 `ESTIMATED` 估算座標。
- **批次拼圖標記 S 級驅動光碟**：`scan-discs` 一次裁切 `#1`～`#N` 右側詳情卡拼成總覽圖，`mark-discs` 反向批次標記「棄置」，**絕不執行分解**。

## 檔案結構

```text
.
├── zzz_ui.ps1                              # 跨解析度 16:9 比例座標、校準、拼圖標光碟與 combat-burst 備援腳本
├── pyproject.toml                          # Python 專案設定（uv 管理，entry point: zzz-combat）
├── uv.lock                                 # uv 依賴鎖定檔
├── src/
│   └── zzz_combat/
│       ├── __init__.py
│       ├── cli.py                          # zzz-combat CLI（run / list-presets / dry-run / analyze-image）
│       ├── controller.py                   # Input/Capture Protocol、MockBackend 與 WindowsBackend
│       ├── engine.py                       # 優先級狀態機戰鬥引擎（急停／結算／閃光／連攜／輪轉）
│       ├── models.py                       # ROI、Frame、CombatSignal、CombatPreset、CombatResult
│       ├── presets.py                      # 4 組內建預設檔與自訂 YAML/JSON 載入
│       └── vision.py                       # 純 NumPy + Pillow 黃／紅光、連攜條與結算偵測
├── tests/
│   ├── test_ps1_static.py                  # zzz_ui.ps1 靜態檢查（BOM、座標、掃描碼、安全與用語）
│   ├── test_combat_vision.py               # 視覺偵測單元測試
│   ├── test_combat_engine.py               # 狀態機優先級／去彈跳／急停測試
│   └── test_combat_cli.py                  # CLI 與 JSON 輸出測試
├── docs/
│   └── reference-research.md               # 開源絕區零自動化專案研究與座標來源核對報告
├── zzz-play/
│   ├── SKILL.md                            # 通用操作技能（自動讀取 user-preferences.md）
│   ├── user-preferences.example.md         # 個人偏好設定範本（公開）
│   └── user-preferences.md                 # 你的個人偏好（已加入 .gitignore，不進版本庫）
├── .gitignore
└── README.md
```

## Windows 部署與首次校準指南

### 1. 環境準備

1. Windows 10 / 11，《絕區零》設為 **16:9 視窗模式**（推薦 `1920×1080` 或 `1280×720`）。
2. 安裝 MCP 工具：
   - `computer-control-mcp`（用於 `take_screenshot(use_wgc=True)` 與 `activate_window`）
   - [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP)（用於執行 `PowerShell` 呼叫 `zzz_ui.ps1` 與 `uv run zzz-combat`）
3. 以**系統管理員身分**啟動 Agent／終端機（因應遊戲 UIPI 權限保護）。
4. 安裝 [`uv`](https://docs.astral.sh/uv/) 並同步 Python 依賴（本專案一律使用 `uv`，不使用 pip／conda／pyenv）：
   ```powershell
   uv sync
   uv run pytest -v
   ```
5. 建立個人偏好檔：
   ```powershell
   Copy-Item .\zzz-play\user-preferences.example.md .\zzz-play\user-preferences.md
   ```
   開啟 `zzz-play/user-preferences.md` 填寫每日項目、抽籤選擇、咖啡偏好、刷本優先佇列、戰鬥預設檔與 S 級驅動光碟篩選條件。

### 2. 首次部署校準（必做）

啟動並進入《絕區零》視窗後，依序執行：

```powershell
# 1) 檢查 HWND、客戶區座標、解析度與 16:9 比例
.\zzz_ui.ps1 info

# 2) 在對應遊戲畫面產出十字準星校準圖（只截圖畫框，不點擊遊戲）
.\zzz_ui.ps1 overlay common
.\zzz_ui.ps1 overlay compendium
.\zzz_ui.ps1 overlay daily
.\zzz_ui.ps1 overlay disc

# 3) 離線驗證視覺戰鬥偵測與模擬迴圈
.\zzz_ui.ps1 capture capture.png
uv run zzz-combat analyze-image capture.png --json
uv run zzz-combat dry-run --preset universal --seconds 2 --json
```

開啟產生的 `calibration_*.png`，特別核對以下標記為 `ESTIMATED` 的估算座標（詳見 [`docs/reference-research.md`](docs/reference-research.md)）：
- `common`：`monthly-card`（繩網會員每日領取彈窗）
- `disc`：`disc-card-first`、`disc-next`、`disc-prev`、`disc-discard`、`disc-close` 與 `$DiscCropRect` 虛線框（驅動光碟右側詳情卡片）

如有偏移，直接微調 `zzz_ui.ps1` 中對應的標準化 `(rx, ry)` 或 `$DiscCropRect` 後再執行一次 `overlay` 確認。

### 3. 開始使用

在 Agent 對話中指示「照 `zzz-play` 幫我跑今天的絕區零每日與清電量」即可。

## `zzz_ui.ps1` 指令速查表

### 複合流程指令

| 指令 | 說明 |
| :--- | :--- |
| `.\zzz_ui.ps1 info` | 顯示 `HWND`、`ClientOrigin`、`ClientSize`、`AspectRatio` 與 16:9 檢查（不點擊） |
| `.\zzz_ui.ps1 list [group]` | 列出所有群組、指定群組的命名點擊、按鍵與複合指令（`help`／`-h`／`--help` 同義） |
| `.\zzz_ui.ps1 capture [out]` | 擷取遊戲客戶區截圖至 PNG（預設 `capture.png`） |
| `.\zzz_ui.ps1 overlay [group\|all] [out]` | 產出十字準星校準圖（預設 `calibration_<group>.png`；`disc`／`all` 會繪製 `$DiscCropRect` 虛線框） |
| `.\zzz_ui.ps1 scan-discs <N> [out]` | 連續裁切 N 張 S 級驅動光碟右側卡片並拼成 2 欄編號總覽圖（預設 `disc_collage.png`） |
| `.\zzz_ui.ps1 mark-discs <N> "<ids\|none>"` | 由 `#N` 往回至 `#1` 僅點擊 `disc-discard` 標記棄置，絕不分解 |
| `.\zzz_ui.ps1 claim-errands [N]` | 點擊 `comp-claim-400` 與 `comp-reward-confirm` N 次（預設 `1`） |
| `.\zzz_ui.ps1 walk-engage [ms]` | 按住 `W`（預設 `1800` ms）後左鍵攻擊開怪 |
| `.\zzz_ui.ps1 combat-burst [seconds] [preset]` | 零依賴 PowerShell 戰鬥備援（預設 `20` 秒，preset：`universal` / `attack` / `anomaly` / `stun`，結束輸出單行 JSON） |
| `.\zzz_ui.ps1 close-game` | 僅於明確呼叫時關閉 `ZenlessZoneZero` 行程 |

### 命名座標群組（`$ActionGroups`，共 9 群組 98 鍵）

- `common` (15)：登入、更新確認、重試、`monthly-card` (`ESTIMATED`)、選單、快捷手冊、預備編隊、通用下一步／出戰／完成／確認
- `compendium` (17)：快捷手冊分頁與 400 活躍度、傳送確認、郵件、麗都城募、麗都週記
- `daily` (28)：咖啡店、報刊亭刮刮卡、澄輝坪問卦、錄影帶店、隨便觀
- `combat_sim` (6)：實戰模擬室
- `routine_cleanup` (3)：定期清剿
- `expert_challenge` (2)：專業挑戰室
- `notorious_hunt` (7)：惡名狩獵
- `disc` (5，全數 `ESTIMATED`)：驅動光碟檢視／翻頁／標記棄置／關閉（絕無分解動作）
- `hollow` (15)：零號空洞／迷失之地與戰鬥結算／撤退／連攜左右

完整鍵名請執行 `.\zzz_ui.ps1 list` 查看。

### 直接按鍵與通用輸入

- **直接硬體掃描碼按鍵**：`f1`、`f2`、`f3`、`f4`、`m`、`b`、`c`、`j`、`r`、`esc`、`space`、`e`、`q`、`f`、`shift`、`tab`、`1`、`2`、`3`
- **通用輸入**：`key <name> [holdMs]`、`hold-w [ms]`、`rclick`、`mclick`、`scroll <delta>`、`click <rx> <ry>`、`drag <rx1> <ry1> <rx2> <ry2>`

## `uv run zzz-combat` 指令速查表

| 指令 | 說明 |
| :--- | :--- |
| `uv run zzz-combat run [--preset <name\|path>] [--max-seconds <float>] [--tick-hz <float>] [--failsafe-px <int>] [--dry-run] [--json]` | 執行視覺即時戰鬥引擎（預設：`--preset universal`、`--max-seconds 60.0`、`--tick-hz 20.0`、`--failsafe-px 10`） |
| `uv run zzz-combat list-presets [--json]` | 列出所有內建預設檔與完整參數 |
| `uv run zzz-combat dry-run [--preset <name\|path>] [--seconds <float>] [--tick-hz <float>] [--json]` | 於 `MockBackend` 模擬執行，不需遊戲視窗（預設：`--preset universal`、`--seconds 3.0`、`--tick-hz 20.0`） |
| `uv run zzz-combat analyze-image <path> [--json]` | 離線讀取 PNG／JPG 截圖，回傳閃光、連攜條與結算偵測指標 |

- **內建預設檔（4 組，另支援自訂 `.yml`/`.yaml`/`.json` 路徑）**：`universal`、`attack-onfield`、`anomaly-onfield`、`stun-onfield`
- **`run` / `dry-run` `--json` 欄位**：`status`（`"victory"` | `"defeat"` | `"timeout"` | `"aborted"`）、`elapsed_sec`、`ticks`、`dodges`、`parries`、`chains`、`ultimates`、`ex_specials`、`attacks`、`switches`、`preset`、`notes`
- **急停機制**：將滑鼠移至螢幕左上角 `(<= failsafe-px, <= failsafe-px)` 即可立即中止戰鬥迴圈。

## 安全原則

- 純標準視窗截圖與硬體掃描碼鍵鼠輸入，**不讀寫遊戲記憶體、不注入 DLL、不繞過反作弊**。
- **絕不使用「菲林」補充體力／電量**；除非明確授權，不動用「後備電量」與「以太電池」。
- **驅動光碟只「標記棄置」，絕不分解、絕不強化**；背包滿時立即停止並通知使用者。
- **絕不代點 Windows UAC／安全性／防火牆視窗**。

## 開發測試

```bash
uv run pytest -v
```

涵蓋 `tests/test_ps1_static.py`、`tests/test_combat_vision.py`、`tests/test_combat_engine.py` 與 `tests/test_combat_cli.py`。

## 開源參考與致謝

- [`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play)：技能／偏好分離架構與比例座標、拼圖標記工作流設計基準。
- [`OneDragon-Anything/ZenlessZoneZero-OneDragon`](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)：1920×1080 畫面座標 YAML、ZZZ 2.x 流程、連攜條（含黑條防誤判）與隊伍原型輪轉參考。
- [`sMythicalBird/ZenlessZoneZero-Auto`](https://github.com/sMythicalBird/ZenlessZoneZero-Auto)：HSV 黃／紅光色彩範圍與形態學十字閉運算啟發式偵測參考。
- [`Fly-onlyone/ZZZ_Bot_Python`](https://github.com/Fly-onlyone/ZZZ_Bot_Python)：僅作 HoYoLab 網頁端簽到與兌換碼參考（非遊戲客戶端視覺自動化）。

詳細對照與驗證紀錄請見 [`docs/reference-research.md`](docs/reference-research.md)。
