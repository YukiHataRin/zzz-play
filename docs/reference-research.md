# 絕區零（Zenless Zone Zero）開源自動化專案研究報告

> 本文件整理自多個開源絕區零自動化專案之原始碼與設定檔，供本專案（Windows 16:9 視窗擷取、輸入控制、日常／刷本流程設計、戰鬥自動化與驅動光碟整理）作為實作與座標校準基準。
>
> - **主要資料來源**：[`OneDragon-Anything/ZenlessZoneZero-OneDragon`](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)（branch `main`，commit `0c8be82a9022c0b8c2bf0ff0f0433d6d52279cb9`，`pushed_at: 2026-12-27T10:20:28Z`，9,003 stars）
> - **次要參考來源 1**：[`sMythicalBird/ZenlessZoneZero-Auto`](https://github.com/sMythicalBird/ZenlessZoneZero-Auto)（branch `master`，commit `a21f40c536172a9daad415cd55da9510bd41eaac`，`pushed_at: 2025-01-17T08:27:14Z`，1,375 stars）
> - **次要參考來源 2**：[`Fly-onlyone/ZZZ_Bot_Python`](https://github.com/Fly-onlyone/ZZZ_Bot_Python)（branch `dev`，commit `4bd1ee852005499af6b93a0502da250734d4f9e8`，`pushed_at: 2026-08-15T23:55:37Z` — **備註**：該專案為 HoYoLab 網頁端自動化工具（Tauri + Playwright + SQLite），非遊戲客戶端視覺自動化；僅列作網頁簽到／兌換碼工作流參考，不參與遊戲內座標與戰鬥邏輯。）

---

## 1. 行程、視窗資訊與按鍵掃描碼（Scan Codes）

### 1.1 Windows 行程與視窗比對規則

| 欄位 | 值 | 來源驗證 |
| :--- | :--- | :--- |
| Windows 執行檔名稱 | `ZenlessZoneZero.exe` | OneDragon `config/project.yml` → `game_executable_name: "ZenlessZoneZero.exe"` |
| PowerShell 偵測指令 | `Get-Process -Name ZenlessZoneZero` | 對應去除 `.exe` 副檔名之行程名稱 |
| 視窗標題樣式 | 國服／B服：`绝区零`；國際服／繁中：`ZenlessZoneZero`（部分情況或自訂視窗標題亦可能為 `絕區零`） | OneDragon `src/zzz_od/context/zzz_context.py` → `_get_win_title()`（`CN`/`CNB` 回傳 `'绝区零'`，其餘回傳 `'ZenlessZoneZero'`，並支援 `use_custom_win_title` 覆寫） |
| 視窗句柄取得方式 | `GetWindowsWithTitle` 精確比對 `win.title == self.win_title`，並透過 `user32.GetClientRect(hwnd, ...)` 取得客戶區矩形 | OneDragon `src/one_dragon/base/controller/pc_game_window.py` |
| 16:9 標準基準解析度 | `1920 × 1080` | OneDragon `config/project.yml` → `screen_standard_width: 1920`, `screen_standard_height: 1080` |
| 次要專案基準解析度 | `1280 × 720`（需注意！不可直接與 1920×1080 像素座標混用） | sMythicalBird `event_handling/fight/light_detector.py`、`combo_detect.py` |
| 視窗與鏡頭經驗值 | `turn_dx: -5.5`（遊戲內鏡頭 X 軸靈敏度預設值 `3` 時，每度等效滑鼠移動像素）；`gamepad_turn_speed: 1000` | OneDragon `src/zzz_od/config/game_config.py` |
| 背景模式虛擬手把 | 支援 Xbox / DS4 虛擬手把（透過 `vgamepad` 與 `ViGEmBus` 驅動），預設單鍵按下時間 `0.02s` | OneDragon `src/zzz_od/config/game_config.py`、`src/one_dragon/base/controller/pc_button/pc_button_utils.py` |

> **實作提醒**：OneDragon 前台鍵鼠輸入使用 `pynput`，而 sMythicalBird 使用 `pydirectinput`。對於 DirectInput / Raw Input 遊戲視窗，建議本專案統一使用 DirectInput 硬體掃描碼（`SendInput` 搭配 `KEYEVENTF_SCANCODE`）以提高穩定度；同時注意 Windows 系統或遊戲內同時按下多個按鍵時可能發生衝突（OneDragon 在 `auto_battle_context.py` 的 `switch_next` 前會先呼叫 `_release_keys()` 釋放移動／普攻／特技／閃避鍵）。

### 1.2 ZZZ 預設鍵位與 DirectInput / Win32 硬體掃描碼表

下表整合 OneDragon `src/zzz_od/config/game_config.py`（`_KEY_DEFAULTS['key']`）之遊戲內實測預設鍵位，以及 PC 端常用系統快捷鍵的 DirectInput（PS/2 Set 1 Make Code）與 Win32 Virtual-Key（VK）對照：

| 按鍵 | ZZZ 預設功能 | DirectInput Scan Code (Hex) | Win32 VK Code (Hex) | OneDragon 來源／備註 |
| :--- | :--- | :---: | :---: | :--- |
| `F1` | 開啟「活動」介面 | `0x3B` | `0x70` | 遊戲預設系統快捷鍵（OneDragon 改走選單 OCR） |
| `F2` | 開啟「快捷手冊」（Compendium） | `0x3C` | `0x71` | 遊戲預設系統快捷鍵（OneDragon `open_compendium.py` 採 `Esc` → 點擊「快捷手冊」） |
| `F3` | 開啟「調頻」（Signal Search） | `0x3D` | `0x72` | 遊戲預設系統快捷鍵 |
| `F4` | 開啟「麗都城募」（City Fund／通行證） | `0x3E` | `0x73` | 遊戲預設系統快捷鍵（OneDragon `city_fund_app.py` 採選單 OCR） |
| `M` | 開啟「地圖／傳送」 | `0x32` | `0x4D` | 遊戲預設系統快捷鍵 |
| `B` | 開啟「倉庫」（背包／驅動光碟） | `0x30` | `0x42` | 遊戲預設系統快捷鍵 |
| `C` | 戰鬥外：開啟「代理人」介面；戰鬥中：**切換角色－上一個** | `0x2E` | `0x43` | OneDragon `switch_prev: 'c'` |
| `J` | 開啟「繩網／日程委託」（Quests / Inter-Knot） | `0x24` | `0x4A` | 遊戲預設系統快捷鍵 |
| `R` | 戰鬥中：**切換後援**（特殊玩法）／探索情境互動 | `0x13` | `0x52` | OneDragon `switch_backup: 'r'` |
| `Esc` | 開啟「主選單」／返回／關閉彈窗 | `0x01` | `0x1B` | 遊戲預設 |
| `Space` | **切換角色－下一個**／黃光**招架支援**／快速支援（往後） | `0x39` | `0x20` | OneDragon `switch_next: 'space'` |
| `E` | **強化特殊技／特殊技**；連攜技選**右** | `0x12` | `0x45` | OneDragon `special_attack: 'e'`, `chain_right: 'e'` |
| `Q` | **終結技**（大招）；連攜技選**左** | `0x10` | `0x51` | OneDragon `ultimate: 'q'`, `chain_left: 'q'` |
| `F` | **互動**（NPC／物件／寶箱） | `0x21` | `0x46` | OneDragon `interact: 'f'` |
| `Shift` (Left) | **閃避／衝刺**（紅光閃避） | `0x2A` | `0xA0`（`VK_LSHIFT`） | OneDragon `dodge: 'shift'`（遊戲同時支援滑鼠右鍵） |
| `Tab` | 長按開啟快捷輪盤 | `0x0F` | `0x09` | 遊戲預設 |
| `W` | 向前移動 | `0x11` | `0x57` | OneDragon `move_w: 'w'` |
| `A` | 向左移動 | `0x1E` | `0x41` | OneDragon `move_a: 'a'` |
| `S` | 向後移動 | `0x1F` | `0x53` | OneDragon `move_s: 's'` |
| `D` | 向右移動 | `0x20` | `0x44` | OneDragon `move_d: 'd'` |
| `1` | （備註）預設非戰鬥換人鍵；部分小遊戲／選單快捷 | `0x02` | `0x31` | ZZZ 預設戰鬥不以 1/2/3 切人，改用 `Space`/`C` |
| `2` | （備註）預設非戰鬥換人鍵；部分小遊戲／選單快捷 | `0x03` | `0x32` | 同上 |
| `3` | （備註）預設非戰鬥換人鍵；部分小遊戲／選單快捷 | `0x04` | `0x33` | 同上 |
| 滑鼠左鍵 | **普通攻擊** | `mouse_left` | `0x01`（`VK_LBUTTON`） | OneDragon `normal_attack: 'mouse_left'` |
| 滑鼠右鍵 | 閃避（替代鍵） | `mouse_right` | `0x02`（`VK_RBUTTON`） | 遊戲預設次要閃避鍵 |
| 滑鼠中鍵 | **鎖定敵人**／**取消連攜技** | `mouse_middle` | `0x04`（`VK_MBUTTON`） | OneDragon `lock: 'mouse_middle'`, `chain_cancel: 'mouse_middle'` |

> OneDragon 手柄預設參考（Xbox）：`interact=A`、`normal_attack=X`、`dodge=A`、`switch_next=RB`、`switch_prev=LB`、`switch_backup=B`、`special_attack=Y`、`ultimate=RT`、`chain_left=LB`、`chain_right=RB`、`lock=R_THUMB`、`chain_cancel=A`、`compendium=LT+A`、`menu=START`、`map=DPAD_RIGHT`。

---

## 2. 經核實之 16:9 標準化座標總表（1920×1080）

### 2.1 OneDragon `assets/game_data/screen_info/` 實際檔案清單

已透過 `gh api repos/OneDragon-Anything/ZenlessZoneZero-OneDragon/contents/assets/game_data/screen_info` 實際列出共 **82** 個 YAML 檔案（無任何猜測檔名）：

- 登入／主介面：`enter_game.yml`、`loading.yml`、`normal_world.yml`、`normal_world_basic.yml`、`normal_world_investigation.yml`、`menu.yml`、`menu_more.yml`、`common_screen.yml`、`map.yml`、`3d_map.yml`、`inter_knot.yml`、`email.yml`、`city_fund.yml`、`ridu_weekly.yml`、`restore_charge.yml`、`coupon.yml`
- 快捷手冊：`compendium.yml`、`compendium_errands.yml`、`compendium_combat.yml`、`compendium_training.yml`、`compendium_tactics.yml`、`compendium_primer.yml`
- 日常店鋪／抽籤／經營：`coffee_shop.yml`、`news_stand.yml`、`random_play.yml`、`trigrams_collection.yml`、`hou_hou_bakery.yml`、`noodle_shop.yml`、`arcade.yml`、`fishing.yml`、`commission_assistant.yml`、`intel_board.yml`、`life_on_line.yml`、`item_processing.yml`、`item_processing_confirm.yml`、`item_processing_obtained.yml`
- 隨便觀（2.x）：`suibian_temple_entry.yml`、`suibian_temple_adventure.yml`、`suibian_temple_craft.yml`、`suibian_temple_sales_stall.yml`、`suibian_temple_pawnshop.yml`、`suibian_temple_yumchaxian.yml`、`suibian_temple_boobox.yml`
- 體力本／周本／防衛戰：`combat_simulation.yml`、`area_patrol.yml`、`expert_challenge.yml`、`notorious_hunt.yml`、`common_deploy.yml`、`team_select.yml`、`matrix_action_team_select.yml`、`shiyu_defense.yml`、`shiyu_defense_select_3.yml`
- 戰鬥與結算：`battle.yml`、`battle_menu.yml`、`battle_result_fail.yml`
- 倉庫與驅動光碟：`storage_drive_disc.yml`、`drive_disc_dismantle.yml`、`storage_material.yml`、`storage_wengine.yml`
- 零號空洞／迷失之地：`hollow_zero_entry.yml`、`hollow_zero_battle.yml`、`hollow_zero_event.yml`、`hollow_zero_merchant.yml`、`lost_void_entry.yml`、`lost_void_entry_matrix_action.yml`、`lost_void_entry_periodic.yml`、`lost_void_entry_purge.yml`、`lost_void_entry_standard.yml`、`lost_void_entry_task_force.yml`、`lost_void_bangboo_store.yml`、`lost_void_battle_fail.yml`、`lost_void_battle_result.yml`、`lost_void_choose_common.yml`、`lost_void_gear.yml`、`lost_void_lottery.yml`、`lost_void_normal_world.yml`、`lost_void_route_change.yml`、`lostvoid_indexpanel.yml`、`lostvoid_investigativeStrategy.yml`
- 系統整合檔：`_od_merged.yml`、`hdd.yml`

### 2.2 座標換算公式

所有 OneDragon `pc_rect: [x1, y1, x2, y2]` 均基於 `1920 × 1080`，中心點標準化座標計算方式為：

```text
rx = round(((x1 + x2) / 2) / 1920, 4)
ry = round(((y1 + y2) / 2) / 1080, 4)
rw = round((x2 - x1) / 1920, 4)
rh = round((y2 - y1) / 1080, 4)
```

> **欄位說明**：`來源狀態` 標示 `VERBATIM` 表示完全來自 OneDragon YAML 實測像素框；`ESTIMATED` 表示 OneDragon 無對應精確框，**首次於 Windows 實機部署時必須使用 `overlay` 工具重新校準**。

### 2.3 登入、大世界、選單與通用畫面

| YAML 檔案 | `area_name` | 原始 `pc_rect` (1920×1080) | 中心標準化 `(rx, ry)` | OCR 文字 / 模板 | 來源狀態 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `enter_game.yml` | `点击进入游戏` | `[782, 846, 1136, 1032]` | `(0.4995, 0.8694)` | text `'点击进入游戏'` | VERBATIM |
| `enter_game.yml` | `国际服-点击登录` | `[810, 846, 1088, 942]` | `(0.4943, 0.8278)` | text `'点击登录'` | VERBATIM |
| `enter_game.yml` | `国际服-换服` | `[782, 966, 1136, 1032]` | `(0.4995, 0.9250)` | — | VERBATIM |
| `enter_game.yml` | `国际服-换服-亚洲` | `[616, 616, 1302, 714]` | `(0.4995, 0.6157)` | text `'Asia'` | VERBATIM |
| `enter_game.yml` | `国际服-换服-港澳台` | `[616, 714, 1302, 766]` | `(0.4995, 0.6852)` | text `'TW,HK,MO'` | VERBATIM |
| `enter_game.yml` | `游戏数据更新-确定` | `[820, 610, 1120, 700]` | `(0.5052, 0.6065)` | text `'确定'` | VERBATIM |
| `enter_game.yml` | `重试` | `[822, 598, 1098, 660]` | `(0.5000, 0.5824)` | text `'重试'` | VERBATIM |
| `enter_game.yml` | `账号确认-进入游戏` | `[907, 608, 1014, 643]` | `(0.5003, 0.5792)` | text `'进入游戏'` | VERBATIM |
| `normal_world_basic.yml` | `按钮-菜单` | `[96, 34, 164, 108]` | `(0.0677, 0.0657)` | goto `['菜单']` | VERBATIM |
| `normal_world_basic.yml` | `快捷手册` | `[1440, 29, 1679, 113]` | `(0.8122, 0.0657)` | tpl `'compendium'` | VERBATIM |
| `normal_world_basic.yml` | `功能导览` | `[1776, 28, 1869, 117]` | `(0.9492, 0.0671)` | tpl `'function_menu'` | VERBATIM |
| `normal_world_basic.yml` | `预备编队` | `[1225, 44, 1505, 102]` | `(0.7109, 0.0676)` | tpl `'preset_config'` | VERBATIM |
| `normal_world_basic.yml` | `按钮-信息` | `[1728, 918, 1826, 1016]` | `(0.9255, 0.8954)` | tpl `'message'` | VERBATIM |
| `menu.yml` | `按钮-返回` | `[82, 13, 150, 90]` | `(0.0604, 0.0477)` | tpl `'back'` | VERBATIM |
| `menu.yml` | `底部列表` | `[200, 924, 1728, 1058]` | `(0.5021, 0.9176)` | 含倉庫／郵件／更多／繩網／麗都城募 | VERBATIM |
| `menu.yml` | `更多功能区域` | `[474, 280, 1440, 904]` | `(0.4984, 0.5481)` | — | VERBATIM |
| `menu_more.yml` | `按钮-关闭` | `[1302, 166, 1444, 282]` | `(0.7151, 0.2074)` | tpl `'btn_close'` | VERBATIM |
| `menu_more.yml` | `按钮-兑换码` | `[478, 282, 1442, 908]` | `(0.5000, 0.5509)` | text `'兑换码'`（區域搜尋） | VERBATIM |
| `common_screen.yml` | `返回` | `[82, 13, 150, 90]` | `(0.0604, 0.0477)` | tpl `'back'` | VERBATIM |
| `common_screen.yml` | `关闭` | `[120, 80, 1800, 1000]` | `(0.5000, 0.5000)` | tpl `'btn_close'` | VERBATIM |
| `common_screen.yml` | `完成` | `[1564, 1004, 1832, 1052]` | `(0.8844, 0.9519)` | text `'完成'` | VERBATIM |
| `common_deploy.yml` | `按钮-下一步` | `[1586, 1002, 1814, 1054]` | `(0.8854, 0.9519)` | text `'下一步'` | VERBATIM |
| `common_deploy.yml` | `按钮-出战` | `[1570, 982, 1820, 1044]` | `(0.8828, 0.9380)` | text `'出战'` | VERBATIM |
| `common_deploy.yml` | `按钮-队员数量少-确认` | `[1030, 602, 1222, 656]` | `(0.5865, 0.5824)` | text `'确认'` | VERBATIM |
| `common_deploy.yml` | `按钮-等级低-确定并出战` | `[1030, 602, 1222, 656]` | `(0.5865, 0.5824)` | text `'确定并出战'` | VERBATIM |
| `common_deploy.yml` | `标题-驱动盘数量已达到可拥有上限` | `[720, 500, 1210, 555]` | `(0.5026, 0.4884)` | text `'驱动盘数量已达到可拥有上限'` | VERBATIM |
| `inter_knot.yml` | `按钮-GO` | `[212, 898, 316, 1002]` | `(0.1375, 0.8796)` | tpl `'btn_go'` | VERBATIM |
| `inter_knot.yml` | `按钮-追踪` / `停止追踪` | `[410, 900, 546, 988]` | `(0.2490, 0.8741)` | text `'追踪'` / `'停止追踪'` | VERBATIM |
| *(無對應 YAML)* | 繩網會員（月卡）每日領取彈窗點擊 | `[800, 720, 1120, 820]` | `(0.5000, 0.7130)` | 點擊中央下方領取／關閉月卡彈窗 | **ESTIMATED** |

> **上游 YAML 異常註記**：`enter_game.yml` 中 `B服-密码输入区域` 原始值為 `[1891, 495, 1040, 527]`（`x1 > x2`，疑為 `891` 筆誤）；`B服-账号删除区域` 與 `ridu_weekly.yml` 之 `领取奖励` 為零面積點位座標（`x1 == x2 && y1 == y2`）。

### 2.4 快捷手冊、郵件、麗都城募、麗都週記與體力恢復

| YAML 檔案 | `area_name` | 原始 `pc_rect` | 中心標準化 `(rx, ry)` | OCR 文字 / 模板 | 來源狀態 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `compendium.yml` | `TAB列表` | `[708, 140, 1636, 220]` | `(0.6104, 0.1667)` | 目標／日常／訓練／作戰／戰術（5 個分頁共用此區域 OCR） | VERBATIM |
| `compendium.yml` | `分类列表` | `[164, 287, 429, 870]` | `(0.1544, 0.5356)` | 左側分類欄 | VERBATIM |
| `compendium.yml` | `副本列表` | `[498, 308, 848, 884]` | `(0.3505, 0.5519)` | 中欄副本列表 | VERBATIM |
| `compendium.yml` | `前往列表` | `[1312, 334, 1646, 890]` | `(0.7703, 0.5667)` | 右側「前往」按鈕欄 | VERBATIM |
| `compendium.yml` | `传送确认` | `[1030, 602, 1230, 650]` | `(0.5885, 0.5796)` | text `'确认'` | VERBATIM |
| `compendium.yml` | `今日最大活跃度` | `[417, 250, 646, 320]` | `(0.2768, 0.2639)` | text `'今日最大活跃度'`（點擊領獎） | VERBATIM |
| `compendium.yml` | `活跃度奖励-4` | `[1532, 250, 1602, 350]` | `(0.8161, 0.2778)` | tpl `'completed'`（400 活躍度完成標記） | VERBATIM |
| `compendium.yml` | `活跃度奖励-确认` | `[882, 704, 1086, 754]` | `(0.5125, 0.6750)` | text `'确认'` | VERBATIM |
| `compendium.yml` | `活跃度奖励-奖励预览` | `[429, 195, 655, 303]` | `(0.2823, 0.2306)` | text `'奖励预览'` | VERBATIM |
| `compendium.yml` | `按钮-退出` / `按钮-关闭` | `[1721, 229, 1799, 307]` | `(0.9167, 0.2481)` | 關閉快捷手冊（與 `compendium_*.yml` 相同） | VERBATIM |
| `compendium.yml` | `资源栏` / `以太电池` | `[1220, 35, 1770, 110]` | `(0.7786, 0.0671)` | tpl `'battery'`（OCR 讀電量／儲蓄電量／乙太電池） | VERBATIM |
| `compendium.yml` | `多倍活动存在特征区` | `[1000, 346, 1400, 386]` | `(0.6250, 0.3389)` | 多倍活動偵測 | VERBATIM |
| `compendium.yml` | `多倍活动剩余次数区` | `[1270, 346, 1380, 386]` | `(0.6901, 0.3389)` | 多倍活動剩餘次數 | VERBATIM |
| `email.yml` | `标题-邮件` | `[160, 18, 262, 84]` | `(0.1099, 0.0472)` | text `'邮件'` | VERBATIM |
| `email.yml` | `全部领取` | `[122, 982, 306, 1074]` | `(0.1115, 0.9519)` | text `'全部领取'` | VERBATIM |
| `email.yml` | `确认` | `[882, 708, 1084, 758]` | `(0.5120, 0.6787)` | text `'确认'` | VERBATIM |
| `city_fund.yml` | `等级回馈` | `[1218, 20, 1362, 88]` | `(0.6719, 0.0500)` | text `'等级回馈'` | VERBATIM |
| `city_fund.yml` | `成长任务` | `[1436, 26, 1588, 76]` | `(0.7875, 0.0472)` | text `'成长任务'` | VERBATIM |
| `city_fund.yml` | `等级-全部领取` | `[1240, 982, 1496, 1076]` | `(0.7125, 0.9528)` | text `'全部领取'` | VERBATIM |
| `city_fund.yml` | `任务-全部领取` | `[1592, 982, 1848, 1056]` | `(0.8958, 0.9435)` | text `'全部领取'` | VERBATIM |
| `city_fund.yml` | `开启丽都城募` | `[1402, 936, 1848, 1056]` | `(0.8464, 0.9222)` | text `'开启丽都城募'` | VERBATIM |
| `city_fund.yml` | `按钮-确认` | `[874, 600, 1074, 860]` | `(0.5073, 0.6759)` | text `'确认'` | VERBATIM |
| `ridu_weekly.yml` | `丽都周纪` | `[414, 840, 596, 900]` | `(0.2630, 0.8056)` | text `'丽都周纪'` | VERBATIM |
| `ridu_weekly.yml` | `积分行-1` | `[120, 410, 1050, 470]` | `(0.3047, 0.4074)` | OCR 白字 `'100'` | VERBATIM |
| `ridu_weekly.yml` | `积分行-2` | `[120, 640, 1050, 690]` | `(0.3047, 0.6157)` | OCR 白字 `'100'` | VERBATIM |
| `ridu_weekly.yml` | `积分行-3` | `[120, 870, 1055, 925]` | `(0.3060, 0.8310)` | OCR 白字 `'100'` | VERBATIM |
| `ridu_weekly.yml` | `领取奖励` | `[1558, 314, 1558, 314]` | `(0.8115, 0.2907)` | 零面積點擊點位 | VERBATIM |
| `ridu_weekly.yml` | `确认代办` | `[818, 798, 1096, 848]` | `(0.4984, 0.7620)` | text `'确认'` | VERBATIM |
| `ridu_weekly.yml` | `领取` / `未完成` | `[452, 804, 626, 848]` | `(0.2807, 0.7648)` | text `'领取'` / `'未完成'` | VERBATIM |
| `restore_charge.yml` | `兑换数量-数字输入框` | `[976, 610, 1022, 638]` | `(0.5203, 0.5778)` | 補體數量輸入 | VERBATIM |
| `restore_charge.yml` | `兑换数量-加` | `[1250, 656, 1298, 705]` | `(0.6635, 0.6301)` | 數量加號 | VERBATIM |
| `restore_charge.yml` | `确认` | `[720, 650, 1200, 800]` | `(0.5000, 0.6713)` | text `'确认'` | VERBATIM |

### 2.5 日常店鋪、報刊亭、問卦與隨便觀（ZZZ 2.x）

| YAML 檔案 | `area_name` | 原始 `pc_rect` | 中心標準化 `(rx, ry)` | OCR 文字 / 模板 | 來源狀態 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `coffee_shop.yml` | `点单` | `[1702, 880, 1914, 1020]` | `(0.9417, 0.8796)` | text `'点单'` | VERBATIM |
| `coffee_shop.yml` | `咖啡列表` | `[132, 682, 1122, 1054]` | `(0.3266, 0.8037)` | 下排橫向咖啡選項 | VERBATIM |
| `coffee_shop.yml` | `点单后跳过` | `[1684, 64, 1850, 200]` | `(0.9203, 0.1222)` | text `'跳过'` | VERBATIM |
| `coffee_shop.yml` | `电量确认` | `[875, 640, 1200, 754]` | `(0.5404, 0.6454)` | text `'确认'` | VERBATIM |
| `coffee_shop.yml` | `不可贪杯确认` | `[882, 606, 1084, 690]` | `(0.5120, 0.6000)` | text `'确认'` | VERBATIM |
| `coffee_shop.yml` | `对话框前往` | `[728, 600, 928, 692]` | `(0.4313, 0.5981)` | text `'前往'` | VERBATIM |
| `coffee_shop.yml` | `对话框确认` | `[1040, 600, 1228, 688]` | `(0.5906, 0.5963)` | text `'确认'` | VERBATIM |
| `news_stand.yml` | `刮刮卡` | `[94, 956, 172, 1050]` | `(0.0693, 0.9287)` | text `'刮刮卡'` | VERBATIM |
| `news_stand.yml` | `每日可刮取一次` | `[704, 656, 1132, 692]` | `(0.4781, 0.6241)` | text `'每日可刮取一次'` | VERBATIM |
| `news_stand.yml` | `刮层-1` | `[780, 522, 1134, 556]` | `(0.4984, 0.4991)` | 拖曳刮開（左→右） | VERBATIM |
| `news_stand.yml` | `刮层-2` | `[782, 556, 1138, 588]` | `(0.5000, 0.5296)` | 拖曳刮開（左→右） | VERBATIM |
| `news_stand.yml` | `刮层-3` | `[788, 590, 1134, 632]` | `(0.5005, 0.5657)` | 拖曳刮開（左→右） | VERBATIM |
| `news_stand.yml` | `叫醒他` / `叫醒嗷呜` | `[1434, 638, 1620, 694]` | `(0.7953, 0.6167)` | 選項文字 | VERBATIM |
| `news_stand.yml` | `按钮-同类型确认` | `[882, 602, 1082, 654]` | `(0.5115, 0.5815)` | 同日已完成問卦／餅鋪提示 | VERBATIM |
| `trigrams_collection.yml` | `区域-获取卦象` | `[1318, 298, 1650, 640]` | `(0.7729, 0.4343)` | 澄輝坪阿朔問卦點擊區 | VERBATIM |
| `random_play.yml` | `昨日账本` | `[528, 224, 679, 273]` | `(0.3143, 0.2301)` | text `'昨日账本'` | VERBATIM |
| `random_play.yml` | `宣传员入口` | `[800, 620, 1000, 892]` | `(0.4688, 0.7000)` | — | VERBATIM |
| `random_play.yml` | `录像带入口` | `[1106, 618, 1270, 896]` | `(0.6188, 0.7009)` | — | VERBATIM |
| `random_play.yml` | `推荐上架` | `[1320, 1002, 1516, 1052]` | `(0.7385, 0.9509)` | text `'推荐上架'` | VERBATIM |
| `random_play.yml` | `上架` / `下架` / `换下` | `[1628, 1004, 1816, 1052]` | `(0.8969, 0.9519)` | 同位置狀態按鈕 | VERBATIM |
| `random_play.yml` | `选择宣传员` | `[104, 1006, 420, 1050]` | `(0.1365, 0.9519)` | text `'选择宣传员'` | VERBATIM |
| `random_play.yml` | `宣传员-1` | `[532, 144, 720, 422]` | `(0.3260, 0.2620)` | — | VERBATIM |
| `random_play.yml` | `宣传员-2` | `[744, 144, 924, 420]` | `(0.4344, 0.2611)` | — | VERBATIM |
| `random_play.yml` | `确认` | `[1590, 1004, 1816, 1054]` | `(0.8870, 0.9528)` | text `'确认'` | VERBATIM |
| `random_play.yml` | `开始营业` / `正在营业` | `[1536, 950, 1792, 998]` | `(0.8667, 0.9019)` | text `'开始营业'` | VERBATIM |
| `random_play.yml` | `开始营业-确认` | `[1032, 600, 1232, 656]` | `(0.5896, 0.5815)` | text `'确认'` | VERBATIM |
| `random_play.yml` | `营业后确认` | `[800, 600, 1050, 656]` | `(0.4818, 0.5815)` | text `'确认'` | VERBATIM |
| `suibian_temple_entry.yml` | `按钮-经营` | `[1246, 578, 1394, 626]` | `(0.6875, 0.5574)` | text `'经营'` | VERBATIM |
| `suibian_temple_entry.yml` | `按钮-游历` | `[1524, 578, 1666, 626]` | `(0.8307, 0.5574)` | text `'游历'` | VERBATIM |
| `suibian_temple_entry.yml` | `按钮-邻里街坊` | `[1332, 922, 1588, 970]` | `(0.7604, 0.8759)` | text `'邻里街坊'` | VERBATIM |
| `suibian_temple_entry.yml` | `按钮-派驻邦布` | `[110, 740, 230, 790]` | `(0.0885, 0.7083)` | text `'派驻邦布'` | VERBATIM |
| `suibian_temple_adventure.yml` | `按钮-游历小队` | `[1540, 30, 1730, 75]` | `(0.8516, 0.0486)` | text `'游历小队'` | VERBATIM |
| `suibian_temple_adventure.yml` | `按钮-自动选择邦布` | `[1324, 902, 1390, 976]` | `(0.7068, 0.8694)` | — | VERBATIM |
| `suibian_temple_adventure.yml` | `按钮-选择时间` | `[1594, 414, 1722, 460]` | `(0.8635, 0.4046)` | — | VERBATIM |
| `suibian_temple_craft.yml` | `按钮-制造后确认` | `[1026, 741, 1230, 790]` | `(0.5875, 0.7088)` | text `'确认'` | VERBATIM |
| `suibian_temple_sales_stall.yml` | `按钮-确认派驻` | `[1400, 882, 1655, 944]` | `(0.7956, 0.8454)` | text `'确认派驻'` | VERBATIM |
| `suibian_temple_yumchaxian.yml` | `按钮-定期采办` | `[1560, 110, 1830, 165]` | `(0.8828, 0.1273)` | text `'定期采办'` | VERBATIM |
| `suibian_temple_yumchaxian.yml` | `按钮-定期采办-提交` | `[1446, 944, 1698, 990]` | `(0.8187, 0.8954)` | — | VERBATIM |
| `suibian_temple_boobox.yml` | `按钮-聘用` | `[1553, 972, 1655, 1032]` | `(0.8354, 0.9278)` | text `'聘用'` | VERBATIM |
| `suibian_temple_pawnshop.yml` | `按钮-确认` | `[995, 712, 1254, 801]` | `(0.5857, 0.7005)` | text `'确认'` | VERBATIM |

### 2.6 體力副本、惡名狩獵、零號空洞／迷失之地

| YAML 檔案 | `area_name` | 原始 `pc_rect` | 中心標準化 `(rx, ry)` | OCR 文字 / 模板 | 來源狀態 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `combat_simulation.yml` | `副本类型列表` | `[406, 592, 1528, 828]` | `(0.5036, 0.6574)` | 基礎材料／晉升／音擎／技能 | VERBATIM |
| `combat_simulation.yml` | `副本名称列表` | `[128, 724, 1796, 882]` | `(0.5010, 0.7435)` | 橫向滾動副本卡 | VERBATIM |
| `combat_simulation.yml` | `挑战等级` | `[1454, 26, 1586, 80]` | `(0.7917, 0.0491)` | text `'挑战等级'`（入口完成標記） | VERBATIM |
| `combat_simulation.yml` | `剩余电量` / `需要电量` | `[1440, 1000, 1496, 1055]` / `[1508, 1000, 1552, 1055]` | `(0.7646, 0.9514)` / `(0.7969, 0.9514)` | OCR 數字 | VERBATIM |
| `combat_simulation.yml` | `下一步` | `[1590, 1000, 1850, 1055]` | `(0.8958, 0.9514)` | text `'下一步'` | VERBATIM |
| `combat_simulation.yml` | `出战` | `[1638, 1002, 1832, 1052]` | `(0.9036, 0.9509)` | text `'出战'` | VERBATIM |
| `combat_simulation.yml` | `预备编队` / `预备出战` | `[368, 1002, 563, 1057]` / `[1634, 1000, 1826, 1054]` | `(0.2424, 0.9532)` / `(0.9010, 0.9509)` | text `'预备编队'` / `'预备出战'` | VERBATIM |
| `combat_simulation.yml` | `确定并出战` | `[1026, 602, 1230, 652]` | `(0.5875, 0.5806)` | text `'确定并出战'` | VERBATIM |
| `combat_simulation.yml` | `战斗结果-获得-确认` | `[1091, 701, 1169, 756]` | `(0.5885, 0.6745)` | text `'确认'` | VERBATIM |
| `area_patrol.yml` | `副本名称列表` | `[148, 714, 1660, 782]` | `(0.4708, 0.6926)` | 定期清剿（區域巡防） | VERBATIM |
| `area_patrol.yml` | `电量` | `[1525, 1000, 1650, 1055]` | `(0.8268, 0.9514)` | OCR 電量 | VERBATIM |
| `expert_challenge.yml` | `剩余电量` / `需要电量` | `[1475, 1000, 1528, 1055]` / `[1535, 1000, 1580, 1055]` | `(0.7820, 0.9514)` / `(0.8112, 0.9514)` | OCR 電量 | VERBATIM |
| `notorious_hunt.yml` | `副本名称列表` | `[240, 216, 1752, 466]` | `(0.5188, 0.3157)` | 週本 Boss 列表 | VERBATIM |
| `notorious_hunt.yml` | `难度选择入口` | `[1566, 24, 1812, 72]` | `(0.8797, 0.0444)` | 右上難度下拉 | VERBATIM |
| `notorious_hunt.yml` | `剩余奖励次数` | `[1380, 1004, 1506, 1050]` | `(0.7516, 0.9509)` | text `'剩余奖励次数'`（每週 3 次免費） | VERBATIM |
| `notorious_hunt.yml` | `按钮-深度追猎-ON` | `[1658, 672, 1754, 722]` | `(0.8885, 0.6454)` | text `'ON'`（耗 60 電量續刷） | VERBATIM |
| `notorious_hunt.yml` | `按钮-深度追猎-确认` | `[1030, 602, 1226, 652]` | `(0.5875, 0.5806)` | text `'确认'` | VERBATIM |
| `notorious_hunt.yml` | `选择`（鳴徽） | `[860, 772, 1050, 820]` | `(0.4974, 0.7370)` | text `'选择'` | VERBATIM |
| `notorious_hunt.yml` | `奖励入口` / `全部领取` | `[68, 948, 182, 1060]` / `[1192, 344, 1394, 382]` | `(0.0651, 0.9296)` / `(0.6734, 0.3361)` | — | VERBATIM |
| `notorious_hunt.yml` | `挑战结果-退出` | `[1562, 1006, 1826, 1050]` | `(0.8823, 0.9519)` | text `'退出'` | VERBATIM |
| `hollow_zero_entry.yml` | `副本列表` | `[1128, 184, 1604, 904]` | `(0.7115, 0.5037)` | — | VERBATIM |
| `hollow_zero_entry.yml` | `下一步` / `出战` | `[1584, 1002, 1824, 1054]` / `[1628, 1002, 1826, 1050]` | `(0.8875, 0.9519)` / `(0.8995, 0.9500)` | text `'下一步'` / `'出战'` | VERBATIM |
| `hollow_zero_entry.yml` | `悬赏委托` / `全部领取` | `[1548, 0, 1832, 138]` / `[1586, 1002, 1830, 1052]` | `(0.8802, 0.0639)` / `(0.8896, 0.9509)` | — | VERBATIM |
| `lost_void_entry.yml` | `按钮-悬赏委托` | `[1181, 19, 1346, 65]` | `(0.6581, 0.0389)` | text `'悬赏委托'` | VERBATIM |
| `lost_void_entry.yml` | `按钮-悬赏委托-全部领取` | `[1342, 316, 1554, 356]` | `(0.7542, 0.3111)` | text `'全部领取'` | VERBATIM |
| `lost_void_entry.yml` | `按钮-周期` / `按钮-常规` | `[1453, 26, 1567, 72]` / `[1616, 19, 1740, 89]` | `(0.7865, 0.0454)` / `(0.8740, 0.0500)` | 迷失之地週期／常規分頁 | VERBATIM |
| `lost_void_entry.yml` | `按钮-下一步` | `[1633, 1001, 1802, 1052]` | `(0.8945, 0.9505)` | text `'下一步'` | VERBATIM |
| `lost_void_battle_result.yml` | `按钮-确定` | `[936, 855, 1338, 997]` | `(0.5922, 0.8574)` | text `'确定'` | VERBATIM |
| `lost_void_battle_result.yml` | `按钮-完成` | `[1566, 1002, 1830, 1052]` | `(0.8844, 0.9509)` | text `'完成'` | VERBATIM |
| `lost_void_battle_fail.yml` | `按钮-撤退` | `[550, 845, 870, 910]` | `(0.3698, 0.8125)` | text `'撤退'` | VERBATIM |

### 2.7 戰鬥畫面、結算與驅動光碟拆解／細節卡片

| YAML 檔案 | `area_name` | 原始 `pc_rect` | 中心標準化 `(rx, ry)` | 尺寸 `(rw, rh)` / 備註 | 來源狀態 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `battle.yml` | `按键-普通攻击` | `[1403, 916, 1505, 1017]` | `(0.7573, 0.8949)` | `(0.0531, 0.0935)` tpl `'btn_normal_attack'`（判斷戰鬥中核心） | VERBATIM |
| `battle.yml` | `按键-特殊攻击` | `[1620, 917, 1720, 1017]` | `(0.8698, 0.8954)` | `(0.0521, 0.0926)` | VERBATIM |
| `battle.yml` | `按键-终结技` | `[1728, 778, 1826, 876]` | `(0.9255, 0.7657)` | `(0.0510, 0.0907)` | VERBATIM |
| `battle.yml` | `按键-切换角色` | `[1731, 920, 1827, 1016]` | `(0.9266, 0.8963)` | `(0.0500, 0.0889)`（快速支援頭像 96×96） | VERBATIM |
| `battle.yml` | `按键-切换后援标记` | `[1658, 891, 1661, 897]` | `(0.8643, 0.8278)` | `(0.0016, 0.0056)` | VERBATIM |
| `battle.yml` | `按键-切换后援灰度区域` | `[1660, 860, 1681, 862]` | `(0.8701, 0.7972)` | `(0.0109, 0.0019)` | VERBATIM |
| `battle.yml` | `连携技-1`（左） | `[479, 828, 597, 946]` | `(0.2802, 0.8213)` | `(0.0615, 0.1093)` | VERBATIM |
| `battle.yml` | `连携技-2`（右） | `[1322, 828, 1440, 946]` | `(0.7193, 0.8213)` | `(0.0615, 0.1093)` | VERBATIM |
| `battle.yml` | `连携条` | `[770, 895, 1152, 896]` | `(0.5005, 0.8292)` | `(0.1990, 0.0009)` 1px 高紅條偵測列 | VERBATIM |
| `battle.yml` | `距离显示区域` | `[432, 132, 1640, 842]` | `(0.5396, 0.4509)` | `(0.6292, 0.6574)` OCR 距離 `m` | VERBATIM |
| `battle.yml` | `战斗结果-完成` | `[1566, 1004, 1832, 1056]` | `(0.8849, 0.9537)` | text `'完成'` | VERBATIM |
| `battle.yml` | `战斗结果-再来一次` | `[1232, 1006, 1508, 1052]` | `(0.7135, 0.9528)` | text `'再来一次'` | VERBATIM |
| `battle.yml` | `战斗结果-已达成` | `[610, 1000, 690, 1055]` | `(0.3385, 0.9514)` | text `'已达成'` | VERBATIM |
| `battle.yml` | `战斗结果-撤退` | `[526, 848, 746, 912]` | `(0.3312, 0.8148)` | text `'撤退'` | VERBATIM |
| `battle.yml` | `战斗结果-倒带` | `[874, 850, 1088, 914]` | `(0.5109, 0.8167)` | text `'倒带'` | VERBATIM |
| `battle.yml` | `首领头像` | `[1711, 52, 1837, 99]` | `(0.9240, 0.0699)` | `(0.0656, 0.0435)` | VERBATIM |
| `battle_menu.yml` | `按钮-退出战斗` | `[1616, 1006, 1832, 1052]` | `(0.8979, 0.9528)` | text `'退出战斗'` | VERBATIM |
| `battle_menu.yml` | `按钮-退出战斗-确认` | `[1038, 600, 1224, 654]` | `(0.5891, 0.5806)` | text `'确认'` | VERBATIM |
| `battle_result_fail.yml` | `按钮-退出` | `[1570, 1004, 1828, 1052]` | `(0.8849, 0.9519)` | text `'退出'` | VERBATIM |
| `storage_drive_disc.yml` | `标题-驱动仓库` | `[70, 116, 164, 164]` | `(0.0609, 0.1296)` | text `'驱动仓库'` | VERBATIM |
| `storage_drive_disc.yml` | `按钮-拆解` | `[250, 900, 438, 960]` | `(0.1792, 0.8611)` | text `'拆解'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-快速选择` | `[134, 968, 407, 1068]` | `(0.1409, 0.9426)` | text `'快速选择'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-全选已弃置` | `[642, 466, 938, 502]` | `(0.4115, 0.4481)` | text `'全选已弃置'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-B` | `[642, 566, 930, 610]` | `(0.4094, 0.5444)` | text `'B'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-A及以下` | `[984, 568, 1270, 610]` | `(0.5870, 0.5454)` | text `'A及以下'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-S及以下` | `[642, 628, 934, 670]` | `(0.4104, 0.6009)` | text `'S及以下'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-快速选择-确认` | `[994, 754, 1234, 802]` | `(0.5802, 0.7204)` | text `'确认'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-拆解` | `[1626, 876, 1808, 926]` | `(0.8943, 0.8343)` | text `'拆解'` | VERBATIM |
| `drive_disc_dismantle.yml` | `按钮-拆解-确认` | `[1030, 622, 1220, 672]` | `(0.5859, 0.5991)` | text `'确认'` | VERBATIM |

#### 驅動光碟右側詳情卡片裁切矩形（用於批次拼圖掃描）

> OneDragon 僅透過「快速選擇 → 全選已棄置／A及以下」批次拆解，並無內建驅動光碟右側詳情卡片 OCR 框。以下提供以 1920×1080 倉庫介面布局估算之左上角 `(rx, ry, rw, rh)` 格式裁切矩形，**首次部署至 Windows 實機務必使用 `overlay` 驗證並微調**：

| 用途 | 估算像素 `[x1, y1, x2, y2]` | 標準化左上角 `(rx, ry, rw, rh)` | 來源狀態 |
| :--- | :--- | :---: | :---: |
| 驅動光碟右側詳情卡片（含套裝名、等級、主詞條、4 副詞條） | `[1380, 120, 1860, 920]` | `(0.7188, 0.1111, 0.2500, 0.7407)` | **ESTIMATED** |
| 詳情卡片右上「鎖定／棄置」圖示按鈕區 | `[1730, 130, 1850, 210]` | `(0.9010, 0.1204, 0.0625, 0.0741)` | **ESTIMATED** |

---

## 3. ZZZ 2.x 日常與刷本完整遊戲流程

交叉核對 OneDragon `src/zzz_od/application/` 與 `assets/game_data/compendium_data.yml`、`coffee_data.yml`：

| 任務項目 | 導航方式（快捷傳送 vs 手動步行） | 具體 UI 路徑與關鍵步驟 | 對應 OneDragon 模組 |
| :--- | :--- | :--- | :--- |
| **登入與繩網會員（月卡）** | 啟動器／直接進入 | 啟動 `ZenlessZoneZero.exe` → 偵測 `点击进入游戏`／`点击登录`（若出現 `游戏数据已更新` 點確定）→ 進遊戲後若有月卡「繩網會員」每日補給彈窗，點擊畫面中央下方領取關閉 → 確認大世界右下／右上 HUD 就緒 | `operation/enter_game/open_and_enter_game.py`、`enter_game.py` |
| **錄影帶店（Random Play）** | **地圖傳送**（3 選 1） | 可傳送：`录像店 → 柜台`（六分街）、`澄辉坪 → 录像店营业点`、`布亚斯特城区 → 录像店营业点` → 轉向／互動（`F`）進入營業畫面 → 若有昨日結算點確認 → 點擊「宣傳員入口」指派宣傳員並確認 → 點擊「錄像帶入口」選「推薦上架」→「上架」→「確認」→「開始營業」→ 確認 | `application/random_play/random_play_app.py`、`random_play_config.py` |
| **刮刮卡（報刊亭）** | **地圖傳送**（每日抽籤三選一） | 傳送 `六分街 → 报刊亭` → 往前走（`W` 約 1s）按 `F` 互動 → 若嗷嗚睡著點 `叫醒他`/`叫醒嗷呜` → 點左下 `刮刮卡` → 若跳「同日已完成提示」點確認結束，否則沿 `刮层-1`/`2`/`3` 橫向拖曳刮開 → 領取確認 | `application/scratch_card/scratch_card_app.py` |
| **澄輝坪問卦（卦象集錄）** | **地圖傳送**（與刮刮卡／吼吼餅鋪共享每日 1 次） | 傳送 `澄辉坪 → 阿朔` → 等 1s 按 `F` 互動 → 偵測 `卦象集录` 點擊 `区域-获取卦象` → 偵測 `滑动屏幕以获取卦象` 執行對角線慢速拖曳（右下↔左上，duration `1s`）→ 點 `确认` 領取 | `application/trigrams_collection/trigrams_collection_app.py` |
| **吼吼餅鋪（ZZZ 2.x 零食盲盒）** | **地圖傳送**（與上兩項共享每日 1 次） | 傳送 `布亚斯特城区 → 吼吼饼铺` → 與吼吼先生互動 → 領取每日「零食盲盒」獎勵 → 返回大世界 | `application/hou_hou_bakery/hou_hou_bakery_app.py` |
| **咖啡店** | **地圖傳送**（3 選 1） | 可傳送：`六分街 → 咖啡店`、`澄辉坪 → 汀曼咖啡`、`布亚斯特城区 → 片刻闲` → 互動進入點單介面 → 選擇排程咖啡（OneDragon 預設 `["浓缩咖啡", "汀曼特调"]`，另有 `沙罗特调` 不占每日上限）→ 點右下 `点单` → 點右上 `跳过` → 點 `电量确认`（若喝過則處理 `不可贪杯确认`）。*註：每日 04:00 重置* | `application/coffee/coffee_app.py`、`coffee_data.yml` |
| **隨便觀（ZZZ 2.x 澄輝坪經營）** | **地圖傳送** | 傳送 `澄辉坪 → 随便观` → 依序點 `前往随便观`／`确认`／`领取收益` 進入 `随便观-入口` → （選用）`开始托管`（自動託管） → `游历`（領取＋若未開飲茶仙則派駐）→ （選用）`饮茶仙` 定期採辦提交 → `游历` 再次派駐 → `制造坊` 製造 → `售卖铺` 派駐售賣 → （選用）好物鋪／邦巢採購 | `application/suibian_temple/suibian_temple_app.py` |
| **快捷手冊 400 活躍度領取** | **`F2` 快捷手冊**（或 `Esc` → 快捷手冊） | 切至 `日常` 分頁 → 點擊 `今日最大活跃度` → 若跳出 `活跃度奖励-确认` 代表領取成功；若僅見 `奖励预览` 代表已領取或未滿 → 辨識 `活跃度奖励-4`（`completed` 模板）確認達標 | `application/engagement_reward/engagement_reward_app.py` |
| **麗都週記（Ridu Weekly）** | **`F2` 快捷手冊** → `日常` | 點擊 `丽都周纪` → 依序掃描 `积分行-1`、`积分行-2`、`积分行-3` 內白字 `'100'` 並點擊領取積分 → 點擊 `领取奖励`（每週重置，無體力消耗） | `application/ridu_weekly/ridu_weekly_app.py` |
| **郵件（Email）** | **`Esc` 選單** → 底部「郵件」 | 進入郵件介面 → 點左下 `全部领取`（灰色亦可觸發或辨識）→ 若有彈窗點 `确认`／`确定` → 返回大世界 | `application/email_app/email_app.py` |
| **麗都城募（City Fund）** | **`F4`**（或 `Esc` 選單 → 底部「麗都城募」） | 若未開啟點 `开启丽都城募`／`确认` → 切 `成长任务` 點 `任务-全部领取` → 切 `等级回馈` 重複點擊 `等级-全部领取` 與 `按钮-确认` 直至按鈕消失（ZZZ 2.6 後已領完該按鈕會隱藏） | `application/city_fund/city_fund_app.py` |
| **實戰模擬室（Combat Simulation）** | **`F2` 快捷手冊** → `训练` → `实战模拟室` → 傳送 | 傳送至實戰模擬室 → 若停在類型選擇畫面，先選 `基础材料`/`代理人晋升`/`音擎改装`/`代理人技能`/`自定义模板` → 橫向滑動並 OCR 選副本（每張卡耗 `20` 電量，最多 5 張 = `100` 電量）→ 若電量不足依設定觸發儲蓄電量／乙太電池恢復 → 點 `下一步` → （選用）`预备编队` → `出战` → 自動戰鬥 → 結算可點 `再来一次` 或 `完成` | `application/charge_plan/charge_plan_app.py`、`operation/compendium/combat_simulation.py` |
| **定期清剿（區域巡防 / Routine Cleanup）** | **`F2` 快捷手冊** → `训练` → `区域巡防` → 傳送 | 依驅動光碟組合選擇關卡傳送（每場固定耗 `60` 電量）→ 確認 `挑战等级` 載入完成 → `下一步` → `出战` → 自動戰鬥 → 結算領取或重打 | `operation/compendium/area_patrol.py` |
| **專業挑戰室（Expert Challenge）** | **`F2` 快捷手冊** → `训练` → `专业挑战室` → 傳送 | 依 Boss 選擇關卡傳送（每場固定耗 `40` 電量）→ 留意先關閉燃竭模式（若有）→ `下一步` → `出战` → 自動戰鬥 → 結算 | `operation/compendium/expert_challenge.py` |
| **惡名狩獵（Notorious Hunt）** | **`F2` 快捷手冊** → `训练` → `恶名狩猎` → 傳送 | 每週 **3 次免費獎勵**（不耗電量），可選難度 → 檢查 `剩余奖励次数`；若免費次數耗盡且體力計畫指定續刷，切換 `深度追猎-ON`（耗 `60` 電量）並確認 → 進場選鳴徽（Buff）後自動戰鬥 → 結算退出，並於 `奖励入口` 點 `全部领取` | `application/notorious_hunt/notorious_hunt_app.py`、`operation/compendium/notorious_hunt.py` |
| **零號空洞／迷失之地（Hollow Zero / Lost Void）** | **`F2` 快捷手冊** → `作战` → `周期征讨`／`零号空洞` → `迷失之地` → 傳送 | 支援 `战线肃清`、`特遣调查`、`矩阵行动` 等模式 → 進入 `迷失之地-入口` 可切換 `周期`／`常规` 並點 `悬赏委托` → `全部领取` → `下一步` 編隊出戰 → 戰鬥／事件／商店／鳴徽由狀態機＋`yolov26n-736-lost-void-det-20260630` 目標偵測驅動 → 結算點 `确定`／`完成` | `application/hollow_zero/lost_void/lost_void_app.py`、`config/model_config.py` |

> **ZZZ 2.x 提醒**：`compendium_data.yml` 中 `区域巡防`（定期清剿）已擴充至 **16 組**副本（含 2.x 新套裝如 `云岿如我／山大王`、`拂晓生花／月光骑士颂`、`沧浪行歌／流光咏叹`、`雪兔梦游仙境／囚徒手记` 等），`实战模拟室` 亦包含新屬性／職業（`命破`、`锋御`、`风属性`、`流明`）。

---

## 4. 開源自動戰鬥與閃避／招架機制分析

### 4.1 黃光招架（`Space`）與紅光閃避（`Shift` / 右鍵）視覺與音效偵測

兩大開源專案代表了兩種截然不同的技術路線，非常適合依本專案硬體條件做取捨：

#### 路線 A：OneDragon — YOLOv8 分類模型 ＋ 音訊 FFT 互相關（高準確率、抗特效干擾）

來源：`src/zzz_od/auto_battle/auto_battle_dodge_context.py`、`src/zzz_od/yolo/flash_classifier.py`、`src/zzz_od/config/model_config.py`

1. **視覺模型**：
   - 使用 ONNX 版 `Yolov8Classifier`（全螢幕 640 輸入，預設 `yolov8n-640-flash-20250921`，備援 `yolov8n-640-flash-20250906`）。
   - 分類輸出：`class_idx == 1` → `闪避识别-红光`（觸發閃 A／閃避）；`class_idx == 2` → `闪避识别-黄光`（觸發支援招架／雙反）。
   - 偵測間隔：`check_dodge_interval` 在「全配队通用」設定為 `0.02s`（50 Hz），並透過非阻塞鎖 `_check_dodge_flash_lock` 防止重入。
   - 無固定長冷卻，而是透過**狀態觸發器** `interval: 0.3s` 與 `自定义-动作不打断`（無敵幀保護窗口）避免連點打斷自身無敵動畫；且遇到「格擋破碎」（黑白畫面無法支援）時優先級 `98` 會清除 `自定义-动作不打断` 與 `自定义-黄光切人`。
2. **輔助音訊偵測（處理畫面被技能特效遮擋或死角偷襲）**：
   - 以遊戲視窗 `hwnd` 按行程錄製雙聲道音訊（取樣率 `32000 Hz`，每塊 `0.01s` = `320` 幀，保留最近 `0.5s` 滑動視窗並轉單聲道）。
   - 經過 **四階 Butterworth 高通濾波器**（截止頻率 `1000 Hz`）並以標準差正規化。
   - 透過 FFT (`rfft` / `irfft`) 同時與 3 個音效模板計算正規化最大互相關係數：`NORMAL_DODGE = 1`、`PURPLE_DODGE = 2`（僅分類不觸發閃避）、`X_DODGE = 3`（X 黃光）。
   - 觸發門檻：`trigger_threshold = 0.1`，檢測間隔 `0.02s`；命中後立即清空音訊緩衝區防止重複觸發。
3. **首領封招／特殊交互（優先級 100）**：
   - 偵測普攻與終結技按鈕中心是否出現「灰白 X」禁用圖示（轉灰階後模板匹配門檻 `0.9`，檢測間隔 `BTN_BAN_CHECK_INTERVAL = 0.02s`）。一旦終結技禁用，立即跳過其他耗時辨識，專注處理極度敏感的格擋與切人窗口。

#### 路線 B：sMythicalBird — HSV 色彩閾值 ＋ 形態學十字閉運算（免模型、零依賴、輕量化）

來源：`event_handling/fight/light_detector.py`（**注意：基準解析度為 `1280 × 720`**）

1. **干擾遮罩預處理（`_preprocess_img`）**：
   - 遮蔽左上角能量顯示：`[120:160, 60:280]`（1280×720）
   - 遮蔽右下角技能顯示：`[520:680, 1160:1210]`（1280×720）
   - 遮蔽 Boss 血條：`light_detector.py` 原本寫為 `x2_1, y2_1, w_2, h_2 = 460, 2, 380, 32` 後又覆寫 `x2_1, y2_1 = x2_1 + w_2, y2_1 + h_2`，實際遮到 `[34:66, 840:1220]`（疑為作者變數誤用筆誤，正確 Boss 血條應為 `[2:34, 460:840]` 左右或依 2.x 實機調整）。
2. **HSV 色彩範圍（OpenCV `H: 0–180, S: 0–255, V: 0–255`，注意原碼採 `cv2.COLOR_RGB2HSV`）**：
   - **黃光（Yellow Flash）**：`H ∈ [15, 35]`, `S ∈ [80, 255]`, `V ∈ [160, 255]`
   - **紅光（Red Flash，跨 0/180 兩段）**：
     - 段 1：`H ∈ [170, 180]`, `S ∈ [70, 200]`, `V ∈ [255, 255]`
     - 段 2：`H ∈ [0, 10]`, `S ∈ [70, 200]`, `V ∈ [255, 255]`
3. **形態學特徵判定（關鍵！過濾一般黃/紅技能粒子）**：
   - 使用水平核 `(60, 1)` 與垂直核 `(1, 60)` 分別做 `MORPH_CLOSE`，再取兩者 `bitwise_and` 交集，找出十字形細長閃光星芒。
   - 矩形條件 `_is_rectangle_fit`：`max(w/h, h/w) > 10` 且 `max(w, h) > 300`（依 1280×720 寬度比例約 `> 0.23`）且 `min(w, h) < 50`。
   - 周長條件 `_is_perimeters_fit`（預設關閉）：總周長 `> 1000`。

> **給本專案的建議**：若無現成 ONNX 閃光模型，初期可先採用路線 B 的 HSV ＋ 長條十字閉運算（將座標與尺寸閾值等比換算至實際解析度，並保留 RGB/BGR 色彩空間一致），再視誤報率決定是否導入 OneDragon 同級輕量分類模型或音訊輔助觸發。

### 4.2 連攜技（Chain Attack）QTE、快速支援與戰鬥結束偵測

#### 連攜技 QTE 偵測
- **OneDragon（精確低延遲，推薦）** — `src/zzz_od/auto_battle/auto_battle_context.py`：
  - 每幀同步檢查 `连携条`（1920×1080 下 `pc_rect: [770, 895, 1152, 896]`，1px 高度）：轉 `RGB2HSV` 要求紅條像素 `(h <= 9 | h >= 178) & (s >= 189) & (v >= 235)`，且下方偏移 `CHAIN_BAR_BLACK_OFFSET = 4` px 的 3 行黑條區域（`y=899..901`）最大明度 `V <= 150`（此條件用以**排除必殺技全紅無黑條的誤判**，實測必殺技同位置 `V >= 236`）。
  - 同列同時滿足「紅條＋下方黑條」的最長連續列數 `>= 200`（`CHAIN_BAR_MIN_LENGTH`，真連攜條實測 `204~352`）即判定 `连携技-准备`。
  - 再對左右兩側頭像區 `连携技-1`（`[479, 828, 597, 946]`）與 `连携技-2`（`[1322, 828, 1440, 946]`）進行代理人頭像模板匹配（門檻 `0.8`）。
  - 取消連攜技：`chain_cancel` 連按滑鼠中鍵（`连携-取消.sample.yml`）。
- **sMythicalBird（幾何啟發式）** — `event_handling/fight/combo_detect.py`：
  - 裁剪區域（1280×720）：`[545:660, 315:965]`，轉 Canny 邊緣後同時做四邊形輪廓判定（`w >= 450, h <= 30`）或霍夫圓偵測（`minRadius=35, maxRadius=45` 且偵測到 2 個圓）。

#### 快速支援（Quick Assist）與切人冷卻偵測
- **快速支援**：在 `按键-切换角色`（`[1731, 920, 1827, 1016]`，96×96 px）中匹配 `avatar_quick_` 角色頭像模板（1080p 下固定居中落位於 `(10, 10)`，大小 `76×76`）。
- **切人冷卻**：取 `按键-切换角色` 中心 `44×44`（`part[26:70, 26:70]`）計算 HSV `V >= 100` 的像素比例；若 `< 0.3` 判定為 `角色切换-冷却中`（灰暗禁用明度約 64；可用／支援黃光時明度約 150+）。

#### 戰鬥進行中與結束／結算偵測
- **是否在戰鬥中**：檢查 `按键-普通攻击`（`[1403, 916, 1505, 1017]`）模板 `btn_normal_attack`（門檻 `0.9`），或偵測到普攻按鈕禁用「灰白 X」（避免封招期間誤判為脫戰）。若普攻按鈕消失，立即清除 `STATUS_NORMAL_ATTACK_READY` 避免戰後仍誤按普攻。
- **戰鬥結束偵測**（每 `check_end_interval = 5s` 檢查）：
  - 普通／體力副本：OCR `battle.yml` 之 `战斗结果-完成`（`(0.8849, 0.9537)`）或 `战斗结果-撤退`（`(0.3312, 0.8148)`）。
  - 實戰模擬室結算額外確認彈窗：`combat_simulation.yml` 之 `战斗结果-获得-确认`（`(0.5885, 0.6745)`）。
  - 迷失之地：`lost_void_battle_result.yml` 之 `按钮-确定`／`按钮-完成` 或 `lost_void_battle_fail.yml` 之 `按钮-撤退`。
  - sMythicalBird 對照：以 OCR 檢查畫面上是否不再有空格鍵提示（效率較低，建議優先採按鈕模板／區域 OCR）。

### 4.3 通用與隊伍原型輪轉模式（Rotation Patterns）

根據 OneDragon `config/auto_battle/` 與 `config/auto_battle_state_handler/`（`全配队通用.sample.yml`、`强攻站场-击破支援速切.sample.yml`、`异常站场-强攻速切.sample.yml`、`击破站场-强攻速切.sample.yml`）：

1. **事件優先級架構**（由高至低，高優先級可打斷低優先級動作）：
   1. **首領特殊封招交互**（`priority: 100`，`interval: 0.01s`）
   2. **格擋破碎重置**（`priority: 98`，清除動作鎖定）
   3. **閃光偵測：黃光招架／紅光閃避／聲音閃避**（`priority: 97~99`，黃光依序優先切給「擊破 → 命破 → 異常 → 防護 → 下一個」，其餘進閃 A）
   4. **連攜技 QTE**（`priority: 98`）：依隊伍原型決定順序（如「強攻站場」：`支援 → 強攻 → 跳過`；「異常站場」：`強攻 → 支援 → 跳過`）
   5. **快速支援**（`priority: 97`）：出現即觸發 `Space`（若在後位 3 號則 `C`）並接續輸入
   6. **受擊保命／緊急切人**（`priority: 96`）：偵測前台扣血時，可切給有終結技的隊友開大無敵保命
   7. **合軸／主迴圈站場輸出**（`priority: 1`）：切人後**務必先釋放所有長按鍵**（普攻／特技／WASD／閃避），避免系統多鍵衝突。
2. **基礎通用動作節奏（`config/auto_battle_operation/`）**：
   - **普攻連段 / 長按普攻**：依角色無敵幀與合軸點分段連點或長按。
   - **強化特殊技（`E`）**：能量足夠即施放，常搭配「合軸」（施放後趁後搖切人，另一角色進場同步輸出）。
   - **終結技（`Q`）**：`通用-终结技.sample.yml` 實測動畫保護約 `4.5s`（`自定义-动作不打断`），並以 `0.1s` 間隔連按確保吃滿預輸入，同時扣減 `自定义-失衡时间` 餘秒估計。
   - **黃光招架（雙反／支援突擊）**：按 `Space`（或特定順序先切至擊破位）後，`通用-支援攻击.sample.yml` 鎖定 `2.0s` 並以 `0.1s` 間隔連按普攻 15 次接出支援突擊。
   - **紅光閃避（閃 A）**：`通用-闪A.sample.yml` 執行 `通用-闪避-左`（`A`＋`Shift`）並以 `0.1s` 間隔連按普攻 10 次接出閃避反擊（保護 `1.0s`）。
   - **敵人鎖定**：滑鼠中鍵（`mouse_middle`），通常搭配 `target_lock_interval`（預設 `1.0s`～`5.0s`）或開局按一次。
3. **常見隊伍原型策略**：
   - **全配隊通用（合軸型）**：不強制固定站場角，所有角色完成自身爆發／上 Buff 動作後透過 `速切模板-全角色` 輪轉合軸。
   - **強攻站場－擊破支援速切**：平時強攻站場，黃光優先切擊破招架＋放 E 後速切回強攻；失衡期間切支援掛 Buff 再回強攻爆發。
   - **擊破站場－強攻速切**：平時擊破站場打失衡（黃光若非失衡期可讓強攻或擊破彈刀），失衡期切強攻吃連攜與終結技。
   - **異常站場－強攻速切**：異常角站場疊積蓄值，失衡後切支援再切強攻收割。

### 4.4 驅動光碟 6 號位詞條結構與鎖定／棄置／拆解流程

#### 6 個分區（Slots 1–6）詞條規則

| 分區 | 主詞條（Main Stat） | 說明 |
| :---: | :--- | :--- |
| **1 號位** | 固定 **生命值（Flat HP）** | 鎖死唯一主詞條 |
| **2 號位** | 固定 **攻擊力（Flat ATK）** | 鎖死唯一主詞條 |
| **3 號位** | 固定 **防禦力（Flat DEF）** | 鎖死唯一主詞條 |
| **4 號位** | 暴擊率% / 暴擊傷害% / 異常精通 / 攻擊力% / 生命值% / 防禦力% | 輸出與核心縮放位 |
| **5 號位** | 屬性傷害加成%（物理/火/冰/電/以太等）/ 穿透率% / 攻擊力% / 生命值% / 防禦力% / 異常掌控 | 屬性與穿透位 |
| **6 號位** | 能量自動回復% / 衝擊力% / 異常掌控 / 攻擊力% / 生命值% / 防禦力% | 功能與資源循環位 |

- **副詞條池（1–6 號位共通）**：小生命（Flat HP）、生命%、小攻擊（Flat ATK）、攻擊%、小防禦（Flat DEF）、防禦%、暴擊率%、暴擊傷害%、穿透值（Flat PEN）、異常精通。
- **同詞條互斥規則**：**主詞條與副詞條絕不會出現完全相同的詞條**（例如 4 號位主詞條為暴擊率% 時，副詞條不可能再出現暴擊率%）。
- **強化規律**：S 級最高 `+15`，每 `+3` 級隨機新增（若不足 4 條）或強化一條既有副詞條。

#### 鎖定／棄置／批次拆解 UI 流程
- **自動批次拆解（OneDragon 實測流程，`drive_disc_dismantle_app.py`）**：
  1. 返回大世界 → 進入 `仓库-驱动仓库`（`B` 或選單「倉庫」→ 驅動光碟分頁）。
  2. 點擊左下 `按钮-拆解`（`(0.1792, 0.8611)`）進入 `仓库-驱动仓库-驱动盘拆解`。
  3. 點擊左下 `按钮-快速选择`（`(0.1409, 0.9426)`）。
  4. 依設定點擊等級篩選（`按钮-B` / `按钮-A及以下` / `按钮-S及以下`）及／或 `按钮-全选已弃置`（`(0.4115, 0.4481)`）。
  5. 點擊 `按钮-快速选择-确认`（`(0.5802, 0.7204)`）。
  6. 點擊右下 `按钮-拆解`（`(0.8943, 0.8343)`）→ `按钮-拆解-确认`（`(0.5859, 0.5991)`）。
  - **高風險警示**：拆解操作**不可逆**，預設僅建議對 `已弃置` 與 `A及以下` 執行；S 級篩選必須先透過右側詳情卡片拼圖掃描／OCR 確認詞條後手動標記「棄置」或「鎖定」。

---

## 5. 引用之開源專案與檢視檔案清單

1. **`OneDragon-Anything/ZenlessZoneZero-OneDragon`**（branch `main`，commit `0c8be82a9022c0b8c2bf0ff0f0433d6d52279cb9`）
   - `config/project.yml`
   - `src/zzz_od/context/zzz_context.py`
   - `src/zzz_od/config/game_config.py`
   - `src/zzz_od/config/model_config.py`
   - `src/zzz_od/controller/zzz_pc_controller.py`
   - `src/one_dragon/base/controller/pc_game_window.py`
   - `src/one_dragon/base/controller/pc_button/keyboard_mouse_controller.py`
   - `src/one_dragon/base/controller/pc_button/pc_button_utils.py`
   - `src/zzz_od/yolo/flash_classifier.py`
   - `src/zzz_od/auto_battle/auto_battle_dodge_context.py`
   - `src/zzz_od/auto_battle/auto_battle_context.py`
   - `config/auto_battle/全配队通用.sample.yml`、`强攻站场-击破支援速切.sample.yml`、`异常站场-强攻速切.sample.yml`、`击破站场-强攻速切.sample.yml`
   - `config/auto_battle_state_handler/双反模板-击破.sample.yml`、`闪A模板-全角色.sample.yml`
   - `config/auto_battle_operation/通用-支援攻击.sample.yml`、`通用-闪A.sample.yml`、`通用-终结技.sample.yml`、`连携-取消.sample.yml`
   - `assets/game_data/compendium_data.yml`、`assets/game_data/coffee_data.yml`
   - `assets/game_data/screen_info/` 下共 40 個主要 YAML 檔案（完整 82 檔清單已列於第 2.1 節）
   - `src/zzz_od/application/` 各模組：`coffee/coffee_app.py`、`coffee/coffee_config.py`、`random_play/random_play_app.py`、`random_play/random_play_config.py`、`scratch_card/scratch_card_app.py`、`trigrams_collection/trigrams_collection_app.py`、`hou_hou_bakery/hou_hou_bakery_app.py`、`suibian_temple/suibian_temple_app.py`、`engagement_reward/engagement_reward_app.py`、`ridu_weekly/ridu_weekly_app.py`、`city_fund/city_fund_app.py`、`email_app/email_app.py`、`charge_plan/charge_plan_app.py`、`charge_plan/charge_plan_config.py`、`notorious_hunt/notorious_hunt_app.py`、`hollow_zero/lost_void/lost_void_app.py`、`drive_disc_dismantle/drive_disc_dismantle_app.py`、`drive_disc_dismantle/drive_disc_dismantle_config.py`
   - `src/zzz_od/operation/enter_game/open_and_enter_game.py`、`enter_game.py`
   - `src/zzz_od/operation/compendium/open_compendium.py`、`combat_simulation.py`、`area_patrol.py`、`expert_challenge.py`、`notorious_hunt.py`
2. **`sMythicalBird/ZenlessZoneZero-Auto`**（branch `master`，commit `a21f40c536172a9daad415cd55da9510bd41eaac`）
   - `README.md`
   - `utils/control.py`
   - `event_handling/fight/light_detector.py`
   - `event_handling/fight/combo_detect.py`
   - `event_handling/fight/fight_only.py`
3. **`Fly-onlyone/ZZZ_Bot_Python`**（branch `dev`，commit `4bd1ee852005499af6b93a0502da250734d4f9e8`）
   - `README.md`、`backend/automation/`（僅確認為 HoYoLab 網頁自動化工具，不納入遊戲客戶端座標與戰鬥流程）
