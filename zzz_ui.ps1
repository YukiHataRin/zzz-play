<#
.SYNOPSIS
    絕區零（Zenless Zone Zero）Windows 16:9 視窗解析度無關 UI 操作輔助腳本。
    依即時客戶區矩形（Per-Monitor V2 DPI 感知）換算實體螢幕座標，並採用 DirectInput 硬體掃描碼輸入。

.DESCRIPTION
    安全原則：
    - 僅提供驅動光碟「標記棄置」操作，絕不包含任何批次銷毀光碟或消耗付費資源之點擊動作。
    - 絕不使用任何行程記憶體讀寫或注入 API。
    - 所有座標皆取自 docs/reference-research.md（VERBATIM = OneDragon YAML 實測；ESTIMATED = 需實機 overlay 校準）。

.EXAMPLE
    .\zzz_ui.ps1 list
    .\zzz_ui.ps1 list daily
    .\zzz_ui.ps1 info
    .\zzz_ui.ps1 overlay disc
    .\zzz_ui.ps1 scan-discs 6 disc_collage.png
    .\zzz_ui.ps1 mark-discs 6 "1,3,5"
    .\zzz_ui.ps1 combat-burst 20 universal
#>
param(
    [Parameter(Position = 0)]
    [string]$Action = "list",

    [Parameter(Position = 1)]
    [string]$Arg1 = "",

    [Parameter(Position = 2)]
    [string]$Arg2 = "",

    [Parameter(Position = 3)]
    [string]$Arg3 = "",

    [Parameter(Position = 4)]
    [string]$Arg4 = ""
)

$ErrorActionPreference = "Stop"

# 16:9 標準化座標（rx, ry 介於 0.0 .. 1.0），基準解析度 1920x1080（來源：docs/reference-research.md）
$Actions = [ordered]@{
    # --- common: 登入、大世界、選單與通用操作 ---
    "enter-game"           = @(0.5000, 0.5000) # CALIBRATED 1920x1080 實機驗證點擊畫面中央進入遊戲
    "intl-login"           = @(0.4943, 0.8278) # VERBATIM enter_game.yml 國際服-點擊登入
    "confirm-update"       = @(0.5052, 0.6065) # VERBATIM enter_game.yml 遊戲資料更新-確定
    "retry"                = @(0.5000, 0.5824) # VERBATIM enter_game.yml 重試
    "monthly-card"         = @(0.5000, 0.7130) # ESTIMATED 繩網會員月卡每日彈窗（需實機 overlay 校準）
    "menu-btn"             = @(0.0677, 0.0657) # VERBATIM normal_world_basic.yml 按鈕-選單
    "menu-back"            = @(0.0604, 0.0477) # VERBATIM menu.yml 按鈕-返回
    "menu-close"           = @(0.7151, 0.2074) # VERBATIM menu_more.yml 按鈕-關閉
    "compendium-btn"       = @(0.8122, 0.0657) # VERBATIM normal_world_basic.yml 快捷手冊
    "preset-team-btn"      = @(0.7109, 0.0676) # VERBATIM normal_world_basic.yml 預備編隊
    "common-next"          = @(0.8854, 0.9519) # VERBATIM common_deploy.yml 按鈕-下一步
    "common-deploy"        = @(0.8828, 0.9380) # VERBATIM common_deploy.yml 按鈕-出戰
    "common-done"          = @(0.8844, 0.9519) # VERBATIM common_screen.yml 完成
    "common-confirm-small" = @(0.5865, 0.5824) # VERBATIM common_deploy.yml 確認（隊員人數少／等級低）
    "dismiss"              = @(0.5000, 0.5000) # VERBATIM common_screen.yml 關閉／點擊空白處

    # --- compendium: 快捷手冊、郵件、麗都城募與麗都週記 ---
    "comp-tab-bar"           = @(0.6104, 0.1667) # VERBATIM compendium.yml TAB 列表
    "comp-claim-400"         = @(0.2768, 0.2639) # VERBATIM compendium.yml 今日最大活躍度領獎
    "comp-reward-confirm"    = @(0.5125, 0.6750) # VERBATIM compendium.yml 活躍度獎勵-確認
    "comp-close"             = @(0.9167, 0.2481) # VERBATIM compendium.yml 按鈕-退出／關閉
    "comp-teleport-confirm"  = @(0.5885, 0.5796) # VERBATIM compendium.yml 傳送確認
    "email-claim-all"        = @(0.1115, 0.9519) # VERBATIM email.yml 全部領取
    "email-confirm"          = @(0.5120, 0.6787) # VERBATIM email.yml 確認
    "city-fund-levels"       = @(0.6719, 0.0500) # VERBATIM city_fund.yml 等級回饋分頁
    "city-fund-tasks"        = @(0.7875, 0.0472) # VERBATIM city_fund.yml 成長任務分頁
    "city-fund-claim-levels" = @(0.7125, 0.9528) # VERBATIM city_fund.yml 等級-全部領取
    "city-fund-claim-tasks"  = @(0.8958, 0.9435) # VERBATIM city_fund.yml 任務-全部領取
    "city-fund-confirm"      = @(0.5073, 0.6759) # VERBATIM city_fund.yml 按鈕-確認
    "ridu-weekly-tab"        = @(0.2630, 0.8056) # VERBATIM ridu_weekly.yml 麗都週紀入口
    "ridu-row-1"             = @(0.3047, 0.4074) # VERBATIM ridu_weekly.yml 積分行-1
    "ridu-row-2"             = @(0.3047, 0.6157) # VERBATIM ridu_weekly.yml 積分行-2
    "ridu-row-3"             = @(0.3060, 0.8310) # VERBATIM ridu_weekly.yml 積分行-3
    "ridu-claim-reward"      = @(0.8115, 0.2907) # VERBATIM ridu_weekly.yml 領取獎勵

    # --- daily: 咖啡店、報刊亭、問卦、錄影帶店與隨便觀 ---
    "coffee-order"          = @(0.9417, 0.8796) # VERBATIM coffee_shop.yml 點單
    "coffee-skip"           = @(0.9203, 0.1222) # VERBATIM coffee_shop.yml 點單後跳過
    "coffee-confirm"        = @(0.5404, 0.6454) # VERBATIM coffee_shop.yml 電量確認
    "coffee-limit-ok"       = @(0.5120, 0.6000) # VERBATIM coffee_shop.yml 不可貪杯確認
    "news-scratch-card"     = @(0.0693, 0.9287) # VERBATIM news_stand.yml 刮刮卡
    "news-wake"             = @(0.7953, 0.6167) # VERBATIM news_stand.yml 叫醒他／叫醒嗷嗚
    "news-same-type-ok"     = @(0.5115, 0.5815) # VERBATIM news_stand.yml 按鈕-同類型確認
    "trigrams-draw"         = @(0.7729, 0.4343) # VERBATIM trigrams_collection.yml 區域-取得卦象
    "rp-yesterday"          = @(0.3143, 0.2301) # VERBATIM random_play.yml 昨日帳本
    "rp-promoter-entry"     = @(0.4688, 0.7000) # VERBATIM random_play.yml 宣傳員入口
    "rp-tape-entry"         = @(0.6188, 0.7009) # VERBATIM random_play.yml 錄影帶入口
    "rp-recommend"          = @(0.7385, 0.9509) # VERBATIM random_play.yml 推薦上架
    "rp-equip"              = @(0.8969, 0.9519) # VERBATIM random_play.yml 上架／下架／換下
    "rp-select-promoter"    = @(0.1365, 0.9519) # VERBATIM random_play.yml 選擇宣傳員
    "rp-promoter-1"         = @(0.3260, 0.2620) # VERBATIM random_play.yml 宣傳員-1
    "rp-promoter-2"         = @(0.4344, 0.2611) # VERBATIM random_play.yml 宣傳員-2
    "rp-confirm"            = @(0.8870, 0.9528) # VERBATIM random_play.yml 確認
    "rp-open-store"         = @(0.8667, 0.9019) # VERBATIM random_play.yml 開始營業／正在營業
    "rp-open-confirm"       = @(0.5896, 0.5815) # VERBATIM random_play.yml 開始營業-確認
    "rp-after-confirm"      = @(0.4818, 0.5815) # VERBATIM random_play.yml 營業後確認
    "suibian-manage"        = @(0.6875, 0.5574) # VERBATIM suibian_temple_entry.yml 按鈕-經營
    "suibian-travel"        = @(0.8307, 0.5574) # VERBATIM suibian_temple_entry.yml 按鈕-遊歷
    "suibian-team"          = @(0.8516, 0.0486) # VERBATIM suibian_temple_adventure.yml 按鈕-遊歷小隊
    "suibian-auto-bangboo"  = @(0.7068, 0.8694) # VERBATIM suibian_temple_adventure.yml 自動選擇邦布
    "suibian-craft-confirm" = @(0.5875, 0.7088) # VERBATIM suibian_temple_craft.yml 製造後確認
    "suibian-stall-confirm" = @(0.7956, 0.8454) # VERBATIM suibian_temple_sales_stall.yml 確認派駐
    "suibian-tea-order"     = @(0.8828, 0.1273) # VERBATIM suibian_temple_yumchaxian.yml 定期採辦
    "suibian-tea-submit"    = @(0.8187, 0.8954) # VERBATIM suibian_temple_yumchaxian.yml 定期採辦-提交

    # --- combat_sim: 實戰模擬室 ---
    "sim-next"           = @(0.8958, 0.9514) # VERBATIM combat_simulation.yml 下一步
    "sim-deploy"         = @(0.9036, 0.9509) # VERBATIM combat_simulation.yml 出戰
    "sim-preset-team"    = @(0.2424, 0.9532) # VERBATIM combat_simulation.yml 預備編隊
    "sim-preset-deploy"  = @(0.9010, 0.9509) # VERBATIM combat_simulation.yml 預備出戰
    "sim-confirm-low-lv" = @(0.5875, 0.5806) # VERBATIM combat_simulation.yml 確定並出戰
    "sim-reward-confirm" = @(0.5885, 0.6745) # VERBATIM combat_simulation.yml 戰鬥結果-獲得-確認

    # --- routine_cleanup: 定期清剿（區域巡防） ---
    "patrol-stage-list" = @(0.4708, 0.6926) # VERBATIM area_patrol.yml 副本名稱列表
    "patrol-next"       = @(0.8854, 0.9519) # VERBATIM common_deploy.yml 按鈕-下一步
    "patrol-deploy"     = @(0.8828, 0.9380) # VERBATIM common_deploy.yml 按鈕-出戰

    # --- expert_challenge: 專業挑戰室 ---
    "expert-next"   = @(0.8854, 0.9519) # VERBATIM common_deploy.yml 按鈕-下一步
    "expert-deploy" = @(0.8828, 0.9380) # VERBATIM common_deploy.yml 按鈕-出戰

    # --- notorious_hunt: 惡名狩獵 ---
    "hunt-difficulty"      = @(0.8797, 0.0444) # VERBATIM notorious_hunt.yml 難度選擇入口
    "hunt-deep-on"         = @(0.8885, 0.6454) # VERBATIM notorious_hunt.yml 深度追獵-ON
    "hunt-deep-confirm"    = @(0.5875, 0.5806) # VERBATIM notorious_hunt.yml 深度追獵-確認
    "hunt-resonium-select" = @(0.4974, 0.7370) # VERBATIM notorious_hunt.yml 選擇（鳴徽）
    "hunt-reward-entry"    = @(0.0651, 0.9296) # VERBATIM notorious_hunt.yml 獎勵入口
    "hunt-reward-claim-all"= @(0.6734, 0.3361) # VERBATIM notorious_hunt.yml 全部領取
    "hunt-exit"            = @(0.8823, 0.9519) # VERBATIM notorious_hunt.yml 挑戰結果-退出

    # --- disc: 驅動光碟檢視與標記棄置（絕不含批次銷毀操作） ---
    "disc-card-first" = @(0.1200, 0.2400) # ESTIMATED 倉庫驅動光碟網格第 1 顆（需實機 overlay 校準）
    "disc-next"       = @(0.6800, 0.5000) # ESTIMATED 詳情預覽下一顆（需實機 overlay 校準）
    "disc-prev"       = @(0.0500, 0.5000) # ESTIMATED 詳情預覽上一顆（需實機 overlay 校準）
    "disc-discard"    = @(0.9323, 0.1574) # ESTIMATED 右上鎖定／棄置按鈕區中心（僅標記棄置，需實機 overlay 校準）
    "disc-close"      = @(0.0604, 0.0477) # ESTIMATED 返回鍵位置（需實機 overlay 校準）

    # --- hollow: 零號空洞／迷失之地與戰鬥結算 ---
    "lost-void-bounty"           = @(0.6581, 0.0389) # VERBATIM lost_void_entry.yml 按鈕-懸賞委託
    "lost-void-bounty-claim-all" = @(0.7542, 0.3111) # VERBATIM lost_void_entry.yml 懸賞委託-全部領取
    "lost-void-periodic"         = @(0.7865, 0.0454) # VERBATIM lost_void_entry.yml 按鈕-週期
    "lost-void-regular"          = @(0.8740, 0.0500) # VERBATIM lost_void_entry.yml 按鈕-常規
    "lost-void-next"             = @(0.8945, 0.9505) # VERBATIM lost_void_entry.yml 按鈕-下一步
    "lost-void-result-confirm"   = @(0.5922, 0.8574) # VERBATIM lost_void_battle_result.yml 按鈕-確定
    "lost-void-result-done"      = @(0.8844, 0.9509) # VERBATIM lost_void_battle_result.yml 按鈕-完成
    "lost-void-retreat"          = @(0.3698, 0.8125) # VERBATIM lost_void_battle_fail.yml 按鈕-撤退
    "battle-result-done"         = @(0.8849, 0.9537) # VERBATIM battle.yml 戰鬥結果-完成
    "battle-result-retry"        = @(0.7135, 0.9528) # VERBATIM battle.yml 戰鬥結果-再來一次
    "battle-result-retreat"      = @(0.3312, 0.8148) # VERBATIM battle.yml 戰鬥結果-撤退
    "battle-exit"                = @(0.8979, 0.9528) # VERBATIM battle_menu.yml 按鈕-退出戰鬥
    "battle-exit-confirm"        = @(0.5891, 0.5806) # VERBATIM battle_menu.yml 按鈕-退出戰鬥-確認
    "battle-chain-left"          = @(0.2802, 0.8213) # VERBATIM battle.yml 連攜技-1（左）
    "battle-chain-right"         = @(0.7193, 0.8213) # VERBATIM battle.yml 連攜技-2（右）
}

# 群組對應表（供 list <group> 與 overlay <group> 篩選）
$ActionGroups = [ordered]@{
    "enter-game"                 = "common"
    "intl-login"                 = "common"
    "confirm-update"             = "common"
    "retry"                      = "common"
    "monthly-card"               = "common"
    "menu-btn"                   = "common"
    "menu-back"                  = "common"
    "menu-close"                 = "common"
    "compendium-btn"             = "common"
    "preset-team-btn"            = "common"
    "common-next"                = "common"
    "common-deploy"              = "common"
    "common-done"                = "common"
    "common-confirm-small"       = "common"
    "dismiss"                    = "common"

    "comp-tab-bar"               = "compendium"
    "comp-claim-400"             = "compendium"
    "comp-reward-confirm"        = "compendium"
    "comp-close"                 = "compendium"
    "comp-teleport-confirm"      = "compendium"
    "email-claim-all"            = "compendium"
    "email-confirm"              = "compendium"
    "city-fund-levels"           = "compendium"
    "city-fund-tasks"            = "compendium"
    "city-fund-claim-levels"     = "compendium"
    "city-fund-claim-tasks"      = "compendium"
    "city-fund-confirm"          = "compendium"
    "ridu-weekly-tab"            = "compendium"
    "ridu-row-1"                 = "compendium"
    "ridu-row-2"                 = "compendium"
    "ridu-row-3"                 = "compendium"
    "ridu-claim-reward"          = "compendium"

    "coffee-order"               = "daily"
    "coffee-skip"                = "daily"
    "coffee-confirm"             = "daily"
    "coffee-limit-ok"            = "daily"
    "news-scratch-card"          = "daily"
    "news-wake"                  = "daily"
    "news-same-type-ok"          = "daily"
    "trigrams-draw"              = "daily"
    "rp-yesterday"               = "daily"
    "rp-promoter-entry"          = "daily"
    "rp-tape-entry"              = "daily"
    "rp-recommend"               = "daily"
    "rp-equip"                   = "daily"
    "rp-select-promoter"         = "daily"
    "rp-promoter-1"              = "daily"
    "rp-promoter-2"              = "daily"
    "rp-confirm"                 = "daily"
    "rp-open-store"              = "daily"
    "rp-open-confirm"            = "daily"
    "rp-after-confirm"           = "daily"
    "suibian-manage"             = "daily"
    "suibian-travel"             = "daily"
    "suibian-team"               = "daily"
    "suibian-auto-bangboo"       = "daily"
    "suibian-craft-confirm"      = "daily"
    "suibian-stall-confirm"      = "daily"
    "suibian-tea-order"          = "daily"
    "suibian-tea-submit"         = "daily"

    "sim-next"                   = "combat_sim"
    "sim-deploy"                 = "combat_sim"
    "sim-preset-team"            = "combat_sim"
    "sim-preset-deploy"          = "combat_sim"
    "sim-confirm-low-lv"         = "combat_sim"
    "sim-reward-confirm"         = "combat_sim"

    "patrol-stage-list"          = "routine_cleanup"
    "patrol-next"                = "routine_cleanup"
    "patrol-deploy"              = "routine_cleanup"

    "expert-next"                = "expert_challenge"
    "expert-deploy"              = "expert_challenge"

    "hunt-difficulty"            = "notorious_hunt"
    "hunt-deep-on"               = "notorious_hunt"
    "hunt-deep-confirm"          = "notorious_hunt"
    "hunt-resonium-select"       = "notorious_hunt"
    "hunt-reward-entry"          = "notorious_hunt"
    "hunt-reward-claim-all"      = "notorious_hunt"
    "hunt-exit"                  = "notorious_hunt"

    "disc-card-first"            = "disc"
    "disc-next"                  = "disc"
    "disc-prev"                  = "disc"
    "disc-discard"               = "disc"
    "disc-close"                 = "disc"

    "lost-void-bounty"           = "hollow"
    "lost-void-bounty-claim-all" = "hollow"
    "lost-void-periodic"         = "hollow"
    "lost-void-regular"          = "hollow"
    "lost-void-next"             = "hollow"
    "lost-void-result-confirm"   = "hollow"
    "lost-void-result-done"      = "hollow"
    "lost-void-retreat"          = "hollow"
    "battle-result-done"         = "hollow"
    "battle-result-retry"        = "hollow"
    "battle-result-retreat"      = "hollow"
    "battle-exit"                = "hollow"
    "battle-exit-confirm"        = "hollow"
    "battle-chain-left"          = "hollow"
    "battle-chain-right"         = "hollow"
}

# ESTIMATED 驅動光碟右側詳情卡片裁切矩形（rx, ry, rw, rh），供 scan-discs 與 overlay disc 使用（需實機校準）
$DiscCropRect = @(0.7188, 0.1111, 0.2500, 0.7407)

# DirectInput 硬體掃描碼（PS/2 Set 1 Make Code，來源：docs/reference-research.md §1.2）
$ScanCodes = [ordered]@{
    "f1"    = 0x3B
    "f2"    = 0x3C
    "f3"    = 0x3D
    "f4"    = 0x3E
    "m"     = 0x32
    "b"     = 0x30
    "c"     = 0x2E
    "j"     = 0x24
    "r"     = 0x13
    "esc"   = 0x01
    "space" = 0x39
    "e"     = 0x12
    "q"     = 0x10
    "f"     = 0x21
    "shift" = 0x2A
    "tab"   = 0x0F
    "w"     = 0x11
    "a"     = 0x1E
    "s"     = 0x1F
    "d"     = 0x20
    "1"     = 0x02
    "2"     = 0x03
    "3"     = 0x04
}

# 延伸鍵清單（若未來新增方向鍵等延伸掃描碼可在此列管，搭配 KEYEVENTF_EXTENDEDKEY）
$ExtendedKeys = @()

$GroupOrder = @(
    "common",
    "compendium",
    "daily",
    "combat_sim",
    "routine_cleanup",
    "expert_challenge",
    "notorious_hunt",
    "disc",
    "hollow"
)

if ($Action -eq "list" -or $Action -eq "help" -or $Action -eq "-h" -or $Action -eq "--help") {
    $filterGroup = if ($Action -eq "list" -and $Arg1 -and $Arg1 -ne "all") { $Arg1.ToLowerInvariant() } else { "" }
    if ($filterGroup -and ($GroupOrder -notcontains $filterGroup)) {
        Write-Error ("未知的群組 '{0}'。可用群組：{1}" -f $filterGroup, ($GroupOrder -join ", "))
        exit 1
    }

    Write-Output ("Groups: " + ($GroupOrder -join ", "))
    Write-Output ""
    Write-Output "Named click actions:"
    foreach ($g in $GroupOrder) {
        if ($filterGroup -and $g -ne $filterGroup) { continue }
        Write-Output ("  [{0}]" -f $g)
        foreach ($k in $Actions.Keys) {
            if ($ActionGroups[$k] -eq $g) {
                $v = $Actions[$k]
                Write-Output ("    {0,-28} -> ({1:F4}, {2:F4})" -f $k, $v[0], $v[1])
            }
        }
    }

    Write-Output ""
    Write-Output "Direct key actions (hardware scan codes):"
    Write-Output "  f1 | f2 | f3 | f4 | m | b | c | j | r | esc | space | e | q | f | shift | tab | 1 | 2 | 3"
    Write-Output ""
    Write-Output "Generic input actions:"
    Write-Output "  key <name> [holdMs]             -> Send named scan code (default 60ms)"
    Write-Output "  hold-w [ms]                     -> Hold W to move forward (default 1000ms)"
    Write-Output "  rclick                          -> Right-click at current cursor position"
    Write-Output "  mclick                          -> Middle-click (lock-on / chain cancel)"
    Write-Output "  scroll <delta>                  -> Scroll mouse wheel (positive=up, negative=down)"
    Write-Output "  click <rx> <ry>                 -> Click normalized client coord (0..1, 0..1)"
    Write-Output "  drag <rx1> <ry1> <rx2> <ry2>    -> Drag between two normalized client coords"
    Write-Output ""
    Write-Output "Composite workflow actions:"
    Write-Output "  info                            -> Print HWND, origin, size, and 16:9 check (no click)"
    Write-Output "  list [group]                    -> List named actions (all or by group) and commands"
    Write-Output "  capture [out]                   -> Capture full client area PNG (default capture.png)"
    Write-Output "  overlay [group|all] [out]       -> Draw labeled calibration crosshairs (+ disc crop rect)"
    Write-Output "  scan-discs <N> [out]            -> Capture N disc detail cards into 2-column collage PNG"
    Write-Output "  mark-discs <N> <ids|none>       -> Walk backward #N->#1 marking listed IDs as discard ONLY"
    Write-Output "  claim-errands [N]               -> Click comp-claim-400 N times (default 1) + confirm"
    Write-Output "  walk-engage [ms]                -> Hold W (default 1800ms) then left-click to engage"
    Write-Output "  combat-burst [seconds] [preset] -> Fallback real-time combat loop (universal|attack|anomaly|stun)"
    Write-Output "  close-game                      -> Stop ZenlessZoneZero process explicitly"
    exit 0
}

$typeName = "ZzzUiNative_" + ([Guid]::NewGuid().ToString("N").Substring(0, 8))
$code = @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public class $typeName {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll", SetLastError = true)] public static extern void SwitchToThisWindow(IntPtr hWnd, bool fAltTab);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr hWnd, ref POINT lpPoint);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT lpPoint);
    [DllImport("user32.dll", SetLastError = true)] public static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextLength(IntPtr hWnd);

    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] public struct INPUT { public uint type; public INPUTUNION U; }
    [StructLayout(LayoutKind.Explicit)] public struct INPUTUNION {
        [FieldOffset(0)] public MOUSEINPUT mi;
        [FieldOffset(0)] public KEYBDINPUT ki;
        [FieldOffset(0)] public HARDWAREINPUT hi;
    }
    [StructLayout(LayoutKind.Sequential)] public struct MOUSEINPUT {
        public int dx, dy; public uint mouseData, dwFlags, time; public IntPtr dwExtraInfo;
    }
    [StructLayout(LayoutKind.Sequential)] public struct KEYBDINPUT {
        public ushort wVk, wScan; public uint dwFlags, time; public IntPtr dwExtraInfo;
    }
    [StructLayout(LayoutKind.Sequential)] public struct HARDWAREINPUT {
        public uint uMsg; public ushort wParamL, wParamH;
    }

    public const uint INPUT_MOUSE = 0;
    public const uint INPUT_KEYBOARD = 1;
    public const uint MOUSEEVENTF_LEFTDOWN = 0x0002;
    public const uint MOUSEEVENTF_LEFTUP = 0x0004;
    public const uint MOUSEEVENTF_RIGHTDOWN = 0x0008;
    public const uint MOUSEEVENTF_RIGHTUP = 0x0010;
    public const uint MOUSEEVENTF_MIDDLEDOWN = 0x0020;
    public const uint MOUSEEVENTF_MIDDLEUP = 0x0040;
    public const uint MOUSEEVENTF_WHEEL = 0x0800;
    public const uint KEYEVENTF_EXTENDEDKEY = 0x0001;
    public const uint KEYEVENTF_KEYUP = 0x0002;
    public const uint KEYEVENTF_SCANCODE = 0x0008;

    public static void EnablePerMonitorV2Dpi() {
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); } catch {}
    }

    public static IntPtr FindWindowByTitles(string[] titles) {
        IntPtr found = IntPtr.Zero;
        EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
            if (!IsWindowVisible(hWnd)) return true;
            int len = GetWindowTextLength(hWnd);
            if (len <= 0) return true;
            StringBuilder sb = new StringBuilder(len + 1);
            GetWindowText(hWnd, sb, sb.Capacity);
            string title = sb.ToString();
            for (int i = 0; i < titles.Length; i++) {
                if (title.IndexOf(titles[i], StringComparison.OrdinalIgnoreCase) >= 0) {
                    found = hWnd;
                    return false;
                }
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }

    public static int[] GetClientScreenRect(IntPtr hWnd) {
        RECT r;
        GetClientRect(hWnd, out r);
        POINT tl = new POINT { X = 0, Y = 0 };
        ClientToScreen(hWnd, ref tl);
        return new int[] { tl.X, tl.Y, r.Right - r.Left, r.Bottom - r.Top };
    }

    public static int[] GetCursorScreenPos() {
        POINT p;
        if (!GetCursorPos(out p)) return new int[] { -1, -1 };
        return new int[] { p.X, p.Y };
    }

    public static bool IsFailsafeTriggered(int thresholdPx) {
        int[] p = GetCursorScreenPos();
        if (p[0] < 0 || p[1] < 0) return false;
        return (p[0] <= thresholdPx && p[1] <= thresholdPx);
    }

    public static void SendMouseFlag(uint flag, uint mouseData) {
        INPUT[] inputs = new INPUT[1];
        inputs[0] = new INPUT {
            type = INPUT_MOUSE,
            U = new INPUTUNION { mi = new MOUSEINPUT { dwFlags = flag, mouseData = mouseData } }
        };
        SendInput(1, inputs, Marshal.SizeOf(typeof(INPUT)));
    }

    public static void LeftClickAt(int x, int y, int holdMs) {
        SetCursorPos(x, y);
        System.Threading.Thread.Sleep(40);
        SendMouseFlag(MOUSEEVENTF_LEFTDOWN, 0);
        System.Threading.Thread.Sleep(holdMs);
        SendMouseFlag(MOUSEEVENTF_LEFTUP, 0);
    }

    public static void LeftClickHere(int holdMs) {
        SendMouseFlag(MOUSEEVENTF_LEFTDOWN, 0);
        System.Threading.Thread.Sleep(holdMs);
        SendMouseFlag(MOUSEEVENTF_LEFTUP, 0);
    }

    public static void RightClickHere(int holdMs) {
        SendMouseFlag(MOUSEEVENTF_RIGHTDOWN, 0);
        System.Threading.Thread.Sleep(holdMs);
        SendMouseFlag(MOUSEEVENTF_RIGHTUP, 0);
    }

    public static void MiddleClickHere(int holdMs) {
        SendMouseFlag(MOUSEEVENTF_MIDDLEDOWN, 0);
        System.Threading.Thread.Sleep(holdMs);
        SendMouseFlag(MOUSEEVENTF_MIDDLEUP, 0);
    }

    public static void Wheel(int delta) {
        SendMouseFlag(MOUSEEVENTF_WHEEL, unchecked((uint)delta));
    }

    public static void Drag(int x1, int y1, int x2, int y2, int steps, int durationMs) {
        SetCursorPos(x1, y1);
        System.Threading.Thread.Sleep(45);
        SendMouseFlag(MOUSEEVENTF_LEFTDOWN, 0);
        int sleepEach = Math.Max(5, durationMs / Math.Max(1, steps));
        for (int i = 1; i <= steps; i++) {
            double t = (double)i / (double)steps;
            int nx = (int)Math.Round(x1 + (x2 - x1) * t);
            int ny = (int)Math.Round(y1 + (y2 - y1) * t);
            SetCursorPos(nx, ny);
            System.Threading.Thread.Sleep(sleepEach);
        }
        System.Threading.Thread.Sleep(40);
        SendMouseFlag(MOUSEEVENTF_LEFTUP, 0);
    }

    public static void KeyDownScan(ushort scan, bool extended) {
        uint flags = KEYEVENTF_SCANCODE;
        if (extended) flags |= KEYEVENTF_EXTENDEDKEY;
        INPUT[] inputs = new INPUT[1];
        inputs[0] = new INPUT {
            type = INPUT_KEYBOARD,
            U = new INPUTUNION { ki = new KEYBDINPUT { wScan = scan, dwFlags = flags } }
        };
        SendInput(1, inputs, Marshal.SizeOf(typeof(INPUT)));
    }

    public static void KeyUpScan(ushort scan, bool extended) {
        uint flags = KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP;
        if (extended) flags |= KEYEVENTF_EXTENDEDKEY;
        INPUT[] inputs = new INPUT[1];
        inputs[0] = new INPUT {
            type = INPUT_KEYBOARD,
            U = new INPUTUNION { ki = new KEYBDINPUT { wScan = scan, dwFlags = flags } }
        };
        SendInput(1, inputs, Marshal.SizeOf(typeof(INPUT)));
    }

    public static void PressScan(ushort scan, int holdMs, bool extended) {
        KeyDownScan(scan, extended);
        System.Threading.Thread.Sleep(holdMs);
        KeyUpScan(scan, extended);
    }
}
"@

Add-Type -TypeDefinition $code
$native = [type]$typeName
$native::EnablePerMonitorV2Dpi()

# 關閉遊戲指令僅在使用者明確呼叫時執行，不需等待視窗句柄解析
if ($Action -eq "close-game") {
    $procs = Get-Process -Name "ZenlessZoneZero" -ErrorAction SilentlyContinue
    if (-not $procs) {
        Write-Output "ZenlessZoneZero is not running."
        exit 0
    }
    foreach ($p in $procs) {
        Write-Output ("Stopping ZenlessZoneZero (PID={0})" -f $p.Id)
        Stop-Process -Id $p.Id -ErrorAction SilentlyContinue
    }
    Write-Output "Close command sent to ZenlessZoneZero."
    exit 0
}

# 偵測遊戲視窗（優先 Get-Process，備援 EnumWindows 標題比對）
$hwnd = [IntPtr]::Zero
$proc = Get-Process -Name "ZenlessZoneZero" -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } |
    Select-Object -First 1

if ($proc) {
    $hwnd = $proc.MainWindowHandle
} else {
    $fallbackTitles = @("絕區零", "绝区零", "ZenlessZoneZero")
    $hwnd = $native::FindWindowByTitles($fallbackTitles)
}

if ($hwnd -eq [IntPtr]::Zero) {
    Write-Error "找不到絕區零（ZenlessZoneZero）視窗。請確認遊戲已開啟，且終端機以系統管理員權限執行。"
    exit 1
}

if ($native::IsIconic($hwnd)) {
    $native::ShowWindow($hwnd, 9) | Out-Null
    Start-Sleep -Milliseconds 250
}

$rect = $native::GetClientScreenRect($hwnd)
$left = $rect[0]; $top = $rect[1]; $w = $rect[2]; $h = $rect[3]
if ($w -le 0 -or $h -le 0) {
    Write-Error ("視窗客戶區大小異常：{0}x{1}（HWND={2}）" -f $w, $h, $hwnd)
    exit 1
}

$aspect = [double]$w / [double]$h
$expected16x9 = 16.0 / 9.0
$is16x9 = [Math]::Abs($aspect - $expected16x9) -le 0.02

if ($Action -eq "info") {
    $ratioStatus = if ($is16x9) { "OK (16:9)" } else { "WARNING (非 16:9，標準化座標可能偏移)" }
    Write-Output ("HWND={0} ClientOrigin=({1},{2}) ClientSize={3}x{4} AspectRatio={5:F4} Check={6}" -f $hwnd, $left, $top, $w, $h, $aspect, $ratioStatus)
    exit 0
}

$native::SwitchToThisWindow($hwnd, $true)
Start-Sleep -Milliseconds 180

function Test-NormalizedCoord([double]$val, [string]$label) {
    if ($val -lt 0.0 -or $val -gt 1.0) {
        Write-Error ("座標 {0}={1} 超出合理範圍 [0.0, 1.0]" -f $label, $val)
        exit 1
    }
}

function Invoke-RelClick([double]$rx, [double]$ry) {
    Test-NormalizedCoord $rx "rx"
    Test-NormalizedCoord $ry "ry"
    $px = [int][Math]::Round($left + $w * $rx)
    $py = [int][Math]::Round($top + $h * $ry)
    $native::LeftClickAt($px, $py, 45)
    Write-Output ("Clicked ({0},{1}) [rel=({2:F4},{3:F4}) in {4}x{5}@({6},{7})]" -f $px, $py, $rx, $ry, $w, $h, $left, $top)
}

function Invoke-KeyByName([string]$keyName, [int]$holdMs = 60) {
    $k = $keyName.ToLowerInvariant()
    if (-not $ScanCodes.Contains($k)) {
        Write-Error ("未知的按鍵 '{0}'。可用按鍵：{1}" -f $keyName, ($ScanCodes.Keys -join ", "))
        exit 1
    }
    $scan = [uint16]$ScanCodes[$k]
    $isExt = ($ExtendedKeys -contains $k)
    $native::PressScan($scan, $holdMs, $isExt)
    Write-Output ("Pressed {0} (0x{1:X2}) for {2}ms" -f $k, $scan, $holdMs)
}

function Save-ClientCapture([string]$outPath) {
    Add-Type -AssemblyName System.Drawing
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($left, $top, 0, 0, (New-Object System.Drawing.Size($w, $h)))
    $g.Dispose()
    $bmp.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Output ("Saved capture to {0} ({1}x{2})" -f $outPath, $w, $h)
}

function Release-CombatKeys {
    $native::SendMouseFlag($native::MOUSEEVENTF_LEFTUP, 0)
    foreach ($k in @("w", "a", "s", "d", "e", "q", "space", "shift")) {
        $native::KeyUpScan([uint16]$ScanCodes[$k], ($ExtendedKeys -contains $k))
    }
}

$actionLower = $Action.ToLowerInvariant()

switch ($actionLower) {
    "capture" {
        $outPath = if ($Arg1) { $Arg1 } else { Join-Path $PSScriptRoot "capture.png" }
        Save-ClientCapture $outPath
    }
    "overlay" {
        $targetGroup = if ($Arg1) { $Arg1.ToLowerInvariant() } else { "all" }
        if ($targetGroup -ne "all" -and ($GroupOrder -notcontains $targetGroup)) {
            Write-Error ("未知的群組 '{0}'。可用群組：all, {1}" -f $targetGroup, ($GroupOrder -join ", "))
            exit 1
        }
        $defaultName = "calibration_{0}.png" -f $targetGroup
        $outPath = if ($Arg2) { $Arg2 } else { Join-Path $PSScriptRoot $defaultName }

        Add-Type -AssemblyName System.Drawing
        $bmp = New-Object System.Drawing.Bitmap($w, $h)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen($left, $top, 0, 0, (New-Object System.Drawing.Size($w, $h)))
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias

        $palette = @{
            "common"           = [System.Drawing.Color]::FromArgb(255, 255, 215, 0)
            "compendium"       = [System.Drawing.Color]::FromArgb(255, 0, 229, 255)
            "daily"            = [System.Drawing.Color]::FromArgb(255, 76, 255, 130)
            "combat_sim"       = [System.Drawing.Color]::FromArgb(255, 255, 128, 0)
            "routine_cleanup"  = [System.Drawing.Color]::FromArgb(255, 180, 120, 255)
            "expert_challenge" = [System.Drawing.Color]::FromArgb(255, 255, 99, 164)
            "notorious_hunt"   = [System.Drawing.Color]::FromArgb(255, 255, 80, 80)
            "disc"             = [System.Drawing.Color]::FromArgb(255, 0, 255, 200)
            "hollow"           = [System.Drawing.Color]::FromArgb(255, 135, 206, 250)
        }

        $font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
        $bgBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(190, 15, 15, 20))
        $drawn = 0

        foreach ($k in $Actions.Keys) {
            $grp = $ActionGroups[$k]
            if ($targetGroup -ne "all" -and $grp -ne $targetGroup) { continue }
            $pt = $Actions[$k]
            $px = [int][Math]::Round($w * $pt[0])
            $py = [int][Math]::Round($h * $pt[1])
            $col = $palette[$grp]
            $pen = New-Object System.Drawing.Pen($col, 2)
            $fgBrush = New-Object System.Drawing.SolidBrush($col)

            $g.DrawLine($pen, ($px - 14), $py, ($px + 14), $py)
            $g.DrawLine($pen, $px, ($py - 14), $px, ($py + 14))
            $g.DrawEllipse($pen, ($px - 6), ($py - 6), 12, 12)

            $label = "{0} ({1:F3},{2:F3})" -f $k, $pt[0], $pt[1]
            $sz = $g.MeasureString($label, $font)
            $lx = $px + 10
            $ly = $py - 18
            if (($lx + $sz.Width) -gt $w) { $lx = $px - [int]$sz.Width - 10 }
            if ($ly -lt 2) { $ly = $py + 10 }

            $g.FillRectangle($bgBrush, $lx - 2, $ly - 1, $sz.Width + 4, $sz.Height + 2)
            $g.DrawString($label, $font, $fgBrush, $lx, $ly)

            $pen.Dispose()
            $fgBrush.Dispose()
            $drawn++
        }

        # disc 或 all 群組一併繪製驅動光碟右側詳情卡片裁切框
        if ($targetGroup -eq "disc" -or $targetGroup -eq "all") {
            $cx = [int][Math]::Round($w * $DiscCropRect[0])
            $cy = [int][Math]::Round($h * $DiscCropRect[1])
            $cw = [int][Math]::Round($w * $DiscCropRect[2])
            $ch = [int][Math]::Round($h * $DiscCropRect[3])
            $cropPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 255, 64, 129), 3)
            $cropPen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash
            $g.DrawRectangle($cropPen, $cx, $cy, $cw, $ch)
            $cropBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 255, 160, 195))
            $cropLabel = "DiscCropRect ({0:F4},{1:F4},{2:F4},{3:F4}) [ESTIMATED]" -f $DiscCropRect[0], $DiscCropRect[1], $DiscCropRect[2], $DiscCropRect[3]
            $cropSz = $g.MeasureString($cropLabel, $font)
            $g.FillRectangle($bgBrush, $cx + 4, $cy + 4, $cropSz.Width + 8, $cropSz.Height + 4)
            $g.DrawString($cropLabel, $font, $cropBrush, $cx + 8, $cy + 6)
            $cropPen.Dispose()
            $cropBrush.Dispose()
        }

        $font.Dispose()
        $bgBrush.Dispose()
        $g.Dispose()
        $bmp.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
        Write-Output ("Saved calibration overlay ({0}, {1} points) to {2}" -f $targetGroup, $drawn, $outPath)
    }
    "scan-discs" {
        $count = if ($Arg1 -match '^\d+$') { [int]$Arg1 } else { 0 }
        if ($count -lt 1) {
            Write-Error "用法：.\zzz_ui.ps1 scan-discs <數量> [輸出檔名]"
            exit 1
        }
        $outPath = if ($Arg2) { $Arg2 } else { Join-Path $PSScriptRoot "disc_collage.png" }
        Add-Type -AssemblyName System.Drawing

        $cx = [int][Math]::Round($left + $w * $DiscCropRect[0])
        $cy = [int][Math]::Round($top + $h * $DiscCropRect[1])
        $cw = [int][Math]::Round($w * $DiscCropRect[2])
        $ch = [int][Math]::Round($h * $DiscCropRect[3])

        $tileW = 540
        $tileH = [int][Math]::Round($tileW * $ch / $cw)
        $cols = if ($count -eq 1) { 1 } else { 2 }
        $rows = [int][Math]::Ceiling($count / [double]$cols)
        $pad = 8

        $collageW = $cols * $tileW + ($cols + 1) * $pad
        $collageH = $rows * $tileH + ($rows + 1) * $pad
        $collage = New-Object System.Drawing.Bitmap($collageW, $collageH)
        $g = [System.Drawing.Graphics]::FromImage($collage)
        $g.Clear([System.Drawing.Color]::FromArgb(24, 24, 28))
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic

        $font = New-Object System.Drawing.Font("Segoe UI", 20, [System.Drawing.FontStyle]::Bold)
        $bgBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(220, 220, 38, 38))
        $fgBrush = [System.Drawing.Brushes]::White

        $nextPt = $Actions["disc-next"]
        for ($i = 1; $i -le $count; $i++) {
            $raw = New-Object System.Drawing.Bitmap($cw, $ch)
            $rg = [System.Drawing.Graphics]::FromImage($raw)
            $rg.CopyFromScreen($cx, $cy, 0, 0, (New-Object System.Drawing.Size($cw, $ch)))
            $rg.Dispose()

            $col = ($i - 1) % $cols
            $row = [int][Math]::Floor(($i - 1) / $cols)
            $dx = $pad + $col * ($tileW + $pad)
            $dy = $pad + $row * ($tileH + $pad)

            $g.DrawImage($raw, $dx, $dy, $tileW, $tileH)
            $raw.Dispose()

            $g.FillRectangle($bgBrush, $dx + 6, $dy + 6, 72, 36)
            $g.DrawString("#$i", $font, $fgBrush, ($dx + 12), ($dy + 7))

            if ($i -lt $count) {
                Invoke-RelClick $nextPt[0] $nextPt[1] | Out-Null
                Start-Sleep -Milliseconds 220
            }
        }

        $font.Dispose()
        $bgBrush.Dispose()
        $g.Dispose()
        $collage.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $collage.Dispose()
        Write-Output ("Saved {0} Drive Disc cards to {1} ({2}x{3}). Cursor is now at #{0}." -f $count, $outPath, $collageW, $collageH)
    }
    "mark-discs" {
        $count = if ($Arg1 -match '^\d+$') { [int]$Arg1 } else { 0 }
        if ($count -lt 1 -or -not $Arg2) {
            Write-Error "用法：.\zzz_ui.ps1 mark-discs <數量> `"<逗號或空格分隔編號|none>`""
            exit 1
        }
        $discardSet = New-Object 'System.Collections.Generic.HashSet[int]'
        if ($Arg2.ToLowerInvariant() -ne "none") {
            foreach ($tok in ($Arg2 -split '[,\s]+')) {
                $trimmed = $tok.Trim()
                if (-not $trimmed) { continue }
                if ($trimmed -notmatch '^\d+$') {
                    Write-Error ("無效的編號 '{0}'。請傳入逗號或空格分隔的正整數，或 'none'。" -f $trimmed)
                    exit 1
                }
                $idx = [int]$trimmed
                if ($idx -lt 1 -or $idx -gt $count) {
                    Write-Error ("編號 {0} 超出範圍 1..{1}。" -f $idx, $count)
                    exit 1
                }
                [void]$discardSet.Add($idx)
            }
            if ($discardSet.Count -eq 0) {
                Write-Error ("無法從 '{0}' 解析有效編號（範圍 1..{1}）。" -f $Arg2, $count)
                exit 1
            }
        }
        $discardPt = $Actions["disc-discard"]
        $prevPt = $Actions["disc-prev"]
        $marked = @()
        for ($i = $count; $i -ge 1; $i--) {
            if ($discardSet.Contains($i)) {
                Invoke-RelClick $discardPt[0] $discardPt[1] | Out-Null
                $marked += $i
                Start-Sleep -Milliseconds 160
            }
            if ($i -gt 1) {
                Invoke-RelClick $prevPt[0] $prevPt[1] | Out-Null
                Start-Sleep -Milliseconds 200
            }
        }
        $markedStr = if ($marked.Count -gt 0) { ($marked | Sort-Object) -join "," } else { "none" }
        Write-Output ("已標記棄置編號：{0}（由 #{1} 往回走至 #1；未執行任何銷毀動作）" -f $markedStr, $count)
    }
    "claim-errands" {
        $count = if ($Arg1 -match '^\d+$') { [int]$Arg1 } else { 1 }
        if ($count -lt 1) { $count = 1 }
        $claimPt = $Actions["comp-claim-400"]
        $confirmPt = $Actions["comp-reward-confirm"]
        for ($i = 0; $i -lt $count; $i++) {
            Invoke-RelClick $claimPt[0] $claimPt[1]
            Start-Sleep -Milliseconds 350
            Invoke-RelClick $confirmPt[0] $confirmPt[1]
            if ($i -lt ($count - 1)) { Start-Sleep -Milliseconds 300 }
        }
    }
    "walk-engage" {
        $holdMs = if ($Arg1 -match '^\d+$') { [int]$Arg1 } else { 1800 }
        if ($holdMs -lt 50) { $holdMs = 50 }
        $native::PressScan([uint16]$ScanCodes["w"], $holdMs, $false)
        Start-Sleep -Milliseconds 120
        $native::LeftClickHere(60)
        Write-Output ("已按住 W {0}ms 並左鍵攻擊接戰" -f $holdMs)
    }
    "combat-burst" {
        $seconds = 20
        if ($Arg1 -match '^\d+(\.\d+)?$') { $seconds = [double]$Arg1 }
        if ($seconds -lt 1) { $seconds = 1 }
        $preset = if ($Arg2) { $Arg2.ToLowerInvariant() } else { "universal" }
        $validPresets = @("universal", "attack", "anomaly", "stun")
        if ($validPresets -notcontains $preset) {
            Write-Error ("未知的戰鬥預設模式 '{0}'。可用模式：{1}" -f $preset, ($validPresets -join ", "))
            exit 1
        }

        # 依隊伍原型調整節奏（單位：毫秒）
        $exIntervalMs = 2600
        $ultIntervalMs = 6500
        $assistIntervalMs = 1500
        $dodgeIntervalMs = 3100
        $switchIntervalMs = 5200
        switch ($preset) {
            "attack"    { $exIntervalMs = 2300; $assistIntervalMs = 1400; $switchIntervalMs = 4500 }
            "anomaly"   { $exIntervalMs = 2000; $dodgeIntervalMs = 2600; $switchIntervalMs = 4000 }
            "stun"      { $exIntervalMs = 2200; $assistIntervalMs = 1200; $switchIntervalMs = 4800 }
        }

        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $endMs = [long][Math]::Round($seconds * 1000)
        $nextEx = 1200; $nextUlt = 3500; $nextAssist = 900; $nextDodge = 2100; $nextSwitch = $switchIntervalMs
        $attacks = 0; $exCount = 0; $ultCount = 0; $assistCount = 0; $dodgeCount = 0; $switchCount = 0
        $status = "timeout"

        # 嘗試鎖定目標一次
        $native::MiddleClickHere(45)
        Start-Sleep -Milliseconds 80

        try {
            while ($sw.ElapsedMilliseconds -lt $endMs) {
                if ($native::IsFailsafeTriggered(10)) {
                    $status = "aborted"
                    break
                }
                $now = $sw.ElapsedMilliseconds

                if ($now -ge $nextUlt) {
                    $native::PressScan([uint16]$ScanCodes["q"], 70, $false)
                    $ultCount++
                    $nextUlt = $now + $ultIntervalMs
                    Start-Sleep -Milliseconds 120
                } elseif ($now -ge $nextAssist) {
                    $native::PressScan([uint16]$ScanCodes["space"], 55, $false)
                    $assistCount++
                    $nextAssist = $now + $assistIntervalMs
                    Start-Sleep -Milliseconds 80
                } elseif ($now -ge $nextEx) {
                    $native::PressScan([uint16]$ScanCodes["e"], 65, $false)
                    $exCount++
                    $nextEx = $now + $exIntervalMs
                    Start-Sleep -Milliseconds 90
                } elseif ($now -ge $nextDodge) {
                    $native::PressScan([uint16]$ScanCodes["shift"], 55, $false)
                    $dodgeCount++
                    $nextDodge = $now + $dodgeIntervalMs
                    Start-Sleep -Milliseconds 70
                } elseif ($now -ge $nextSwitch) {
                    Release-CombatKeys
                    $native::PressScan([uint16]$ScanCodes["c"], 55, $false)
                    $switchCount++
                    $nextSwitch = $now + $switchIntervalMs
                    Start-Sleep -Milliseconds 80
                } else {
                    $native::LeftClickHere(40)
                    $attacks++
                    Start-Sleep -Milliseconds 110
                }
            }
        } finally {
            Release-CombatKeys
            $sw.Stop()
        }

        $summary = [ordered]@{
            status      = $status
            preset      = $preset
            elapsed_sec = [Math]::Round($sw.Elapsed.TotalSeconds, 2)
            attacks     = $attacks
            ex_specials = $exCount
            ultimates   = $ultCount
            assists     = $assistCount
            dodges      = $dodgeCount
            switches    = $switchCount
        }
        Write-Output ($summary | ConvertTo-Json -Compress)
    }
    "key" {
        if (-not $Arg1) {
            Write-Error "用法：.\zzz_ui.ps1 key <按鍵名稱> [持續毫秒]"
            exit 1
        }
        $holdMs = if ($Arg2 -match '^\d+$') { [int]$Arg2 } else { 60 }
        Invoke-KeyByName $Arg1 $holdMs
    }
    "hold-w" {
        $holdMs = if ($Arg1 -match '^\d+$') { [int]$Arg1 } else { 1000 }
        if ($holdMs -lt 50) { $holdMs = 50 }
        Invoke-KeyByName "w" $holdMs
    }
    "rclick" {
        $native::RightClickHere(45)
        Write-Output "Right-clicked at current cursor position"
    }
    "mclick" {
        $native::MiddleClickHere(45)
        Write-Output "Middle-clicked at current cursor position"
    }
    "scroll" {
        if (-not ($Arg1 -match '^-?\d+$')) {
            Write-Error "用法：.\zzz_ui.ps1 scroll <整數滾動量>"
            exit 1
        }
        $delta = [int]$Arg1
        $native::Wheel($delta)
        Write-Output ("Scrolled mouse wheel delta={0}" -f $delta)
    }
    "click" {
        if (-not $Arg1 -or -not $Arg2) {
            Write-Error "用法：.\zzz_ui.ps1 click <rx> <ry>"
            exit 1
        }
        Invoke-RelClick ([double]$Arg1) ([double]$Arg2)
    }
    "drag" {
        if (-not $Arg1 -or -not $Arg2 -or -not $Arg3 -or -not $Arg4) {
            Write-Error "用法：.\zzz_ui.ps1 drag <rx1> <ry1> <rx2> <ry2>"
            exit 1
        }
        $rx1 = [double]$Arg1; $ry1 = [double]$Arg2
        $rx2 = [double]$Arg3; $ry2 = [double]$Arg4
        Test-NormalizedCoord $rx1 "rx1"
        Test-NormalizedCoord $ry1 "ry1"
        Test-NormalizedCoord $rx2 "rx2"
        Test-NormalizedCoord $ry2 "ry2"
        $x1 = [int][Math]::Round($left + $w * $rx1)
        $y1 = [int][Math]::Round($top + $h * $ry1)
        $x2 = [int][Math]::Round($left + $w * $rx2)
        $y2 = [int][Math]::Round($top + $h * $ry2)
        $native::Drag($x1, $y1, $x2, $y2, 24, 500)
        Write-Output ("Dragged ({0},{1}) -> ({2},{3}) [rel=({4:F4},{5:F4})->({6:F4},{7:F4})]" -f $x1, $y1, $x2, $y2, $rx1, $ry1, $rx2, $ry2)
    }
    "f1"    { Invoke-KeyByName "f1" 60 }
    "f2"    { Invoke-KeyByName "f2" 60 }
    "f3"    { Invoke-KeyByName "f3" 60 }
    "f4"    { Invoke-KeyByName "f4" 60 }
    "m"     { Invoke-KeyByName "m" 60 }
    "b"     { Invoke-KeyByName "b" 60 }
    "c"     { Invoke-KeyByName "c" 60 }
    "j"     { Invoke-KeyByName "j" 60 }
    "r"     { Invoke-KeyByName "r" 60 }
    "esc"   { Invoke-KeyByName "esc" 60 }
    "space" { Invoke-KeyByName "space" 60 }
    "e"     { Invoke-KeyByName "e" 60 }
    "q"     { Invoke-KeyByName "q" 60 }
    "f"     { Invoke-KeyByName "f" 60 }
    "shift" { Invoke-KeyByName "shift" 60 }
    "tab"   { Invoke-KeyByName "tab" 60 }
    "1"     { Invoke-KeyByName "1" 60 }
    "2"     { Invoke-KeyByName "2" 60 }
    "3"     { Invoke-KeyByName "3" 60 }
    default {
        if ($Actions.Contains($Action)) {
            $pt = $Actions[$Action]
            Invoke-RelClick $pt[0] $pt[1]
        } elseif ($Actions.Contains($actionLower)) {
            $pt = $Actions[$actionLower]
            Invoke-RelClick $pt[0] $pt[1]
        } else {
            Write-Error ("未知的操作 '{0}'。請執行 '.\zzz_ui.ps1 list' 查看所有可用指令。" -f $Action)
            exit 1
        }
    }
}
