# Zenless Zone Zero Computer Use Skill (`zzz-play`)

An AI Coding Agent skill, resolution-independent Windows UI helper (`zzz_ui.ps1`), and dual-layer real-time visual combat engine (`zzz-combat`) for **Zenless Zone Zero** on Windows (16:9 windowed mode), designed for **Antigravity + `computer-control-mcp` + `Windows-MCP`**.

Built on the architecture of [`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play), extended with a lightweight, pure-NumPy visual combat reflex engine tailored for real-time action combat.

## Key Features

- **Skill & User Preferences Separation**: Personal daily errand toggles, lottery/coffee preferences, farming priority queue, team-specific combat rotations/presets, and S-Rank Drive Disc (slots 1–6) discard criteria live in `zzz-play/user-preferences.md` (gitignored). Users can customize rules without editing `SKILL.md`.
- **Resolution-Independent UI Helper (`zzz_ui.ps1`)**: Per-Monitor V2 DPI-aware PowerShell helper with 98 normalized 16:9 coordinates across 9 action groups and DirectInput hardware scan-code input (`SendInput` + `KEYEVENTF_SCANCODE`). Includes `overlay <group>` calibration tools that draw labeled crosshairs without clicking the game.
- **Dual-Layer Real-Time Combat (`zzz-combat` + `combat-burst`)**:
  - **Primary (`uv run zzz-combat`)**: Zero PyTorch/OpenCV/ONNX dependencies — uses only `numpy`, `pillow`, and `pyyaml` (optional `mss` on Windows). Detects yellow parry flashes, red dodge flashes (with high-res downsampling for fast reaction), chain attack bars (with black-bar guard against false triggers), and live battle-end screens (both light and dark-pill result screens).
  - **Built-in Presets**: `universal`, `attack-onfield`, `anomaly-onfield`, `stun-onfield`, `remielle-m6` (opening double hold-attack + periodic hold-attack weave), plus custom YAML/JSON presets.
  - **Fallback (`.\zzz_ui.ps1 combat-burst`)**: Zero-Python-dependency PowerShell combo loop.
- **Batch Drive Disc Collage & Discard Marking**: `scan-discs` crops and stitches `#1`–`#N` S-Rank Drive Disc detail cards into a single numbered collage (`disc_collage.png`) for one-shot AI inspection; `mark-discs` walks backward to mark discard only — **never dismantles or enhances**.
- **Safety First**: Standard window capture and hardware scan-code input only. No memory reading/writing, no DLL injection, no anti-cheat bypass, no Polychrome spending, no Drive Disc dismantling, and never clicks Windows UAC/Security/Firewall prompts.

## Project Structure

```text
.
├── zzz_ui.ps1                          # Resolution-independent 16:9 UI helper, calibration, disc collage & combat-burst
├── pyproject.toml                      # Python project config managed by uv (entry point: zzz-combat)
├── uv.lock                             # uv lockfile
├── src/zzz_combat/
│   ├── cli.py                          # CLI: run / list-presets / dry-run / analyze-image
│   ├── controller.py                   # Input/Capture protocols, MockBackend & WindowsBackend
│   ├── engine.py                       # Priority state-machine combat loop (failsafe / end / flash / chain / rotation)
│   ├── models.py                       # ROI, Frame, CombatSignal, CombatPreset, CombatResult
│   ├── presets.py                      # Built-in presets & custom YAML/JSON loader
│   └── vision.py                       # Pure NumPy + Pillow flash, chain-attack & victory/defeat detection
├── tests/                              # Unit & static tests (uv run pytest -v)
├── docs/reference-research.md          # Open-source research & coordinate verification notes
├── zzz-play/
│   ├── SKILL.md                        # Agent skill instructions
│   ├── user-preferences.example.md     # Public template for personal rules
│   └── user-preferences.md             # Your personal config (gitignored)
└── README.md
```

## Quick Start (Windows)

### 1. Prerequisites
- Windows 10 / 11 with **Zenless Zone Zero** set to **16:9 windowed mode** (e.g., `1920×1080` or `2560×1440`).
- MCP servers installed:
  - `computer-control-mcp` (for fast `take_screenshot(use_wgc=True)` and `activate_window`)
  - [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) (for `PowerShell` execution of `zzz_ui.ps1` and `uv run zzz-combat`)
- Launch your Agent / terminal **as Administrator** (required by Windows UIPI since the game runs elevated).
- Install [`uv`](https://docs.astral.sh/uv/) and sync dependencies:
  ```powershell
  uv sync
  uv run pytest -v
  ```

### 2. Configure Personal Preferences
```powershell
Copy-Item .\zzz-play\user-preferences.example.md .\zzz-play\user-preferences.md
```
Edit `zzz-play/user-preferences.md` to set your daily errands, farming queue, team-specific combat rotation/preset, and S-Rank Drive Disc rules.

### 3. First-Time Calibration
With Zenless Zone Zero open:
```powershell
.\zzz_ui.ps1 info
.\zzz_ui.ps1 overlay common
.\zzz_ui.ps1 overlay disc
```
Inspect the generated `calibration_*.png` images to verify `ESTIMATED` coordinates (`monthly-card` and `disc` group).

## CLI Quick Reference

### `zzz_ui.ps1`
| Command | Description |
| :--- | :--- |
| `.\zzz_ui.ps1 info` | Print `HWND`, `ClientOrigin`, `ClientSize`, and 16:9 aspect check (read-only) |
| `.\zzz_ui.ps1 list [group]` | List all 9 action groups / 98 named clicks, keys, and composite commands |
| `.\zzz_ui.ps1 overlay [group\|all] [out]` | Draw labeled calibration crosshairs without clicking |
| `.\zzz_ui.ps1 scan-discs <N> [out]` | Capture N S-Rank Drive Disc cards into a numbered 2-column collage PNG |
| `.\zzz_ui.ps1 mark-discs <N> "<ids\|none>"` | Walk backward `#N -> #1` and mark discard only (never dismantles) |
| `.\zzz_ui.ps1 walk-engage [ms]` | Hold `W` then left-click to engage |
| `.\zzz_ui.ps1 combat-burst [sec] [preset]` | Zero-dependency PowerShell combat fallback |
| `.\zzz_ui.ps1 close-game` | Close `ZenlessZoneZero` process |

### `uv run zzz-combat`
| Command | Description |
| :--- | :--- |
| `uv run zzz-combat run --preset <name\|path> --max-seconds 60 --tick-hz 20 --json` | Run live visual combat engine (move cursor to top-left `<= 10px` for instant failsafe abort) |
| `uv run zzz-combat list-presets --json` | List all built-in presets (`universal`, `attack-onfield`, `anomaly-onfield`, `stun-onfield`, `remielle-m6`) |
| `uv run zzz-combat dry-run --preset universal --seconds 3 --json` | Run simulated loop on `MockBackend` (no game window required) |
| `uv run zzz-combat analyze-image <path> --json` | Offline analysis of a screenshot for flash, chain-attack, and battle-end signals |

## Open-Source References & Acknowledgments

This project draws inspiration and coordinate/detection references from the following open-source projects:

- **[`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play)**: Skill/user-preferences separation, Per-Monitor V2 DPI normalized coordinate helper, DirectInput scan-code input, and batch collage marking workflow.
- **[`OneDragon-Anything/ZenlessZoneZero-OneDragon`](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)**: 1920×1080 UI coordinate YAML references, ZZZ 2.x daily workflows, chain-attack red/black bar detection, and team archetype rotation strategies.
- **[`sMythicalBird/ZenlessZoneZero-Auto`](https://github.com/sMythicalBird/ZenlessZoneZero-Auto)**: HSV yellow/red flash color ranges and cross-streak morphological closing heuristics for parry/dodge detection.
- **[`Fly-onlyone/ZZZ_Bot_Python`](https://github.com/Fly-onlyone/ZZZ_Bot_Python)**: Referenced only for HoYoLab web check-in / redeem workflows (not used for game client vision automation).
- **[`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP)** & **`computer-control-mcp`**: Underlying Windows MCP servers for PowerShell execution and WGC game window capture.
