# Zenless Zone Zero Pure-Vision & Real-to-Sim-to-Real RL Framework (`zzz-play`)

A **Pure-Vision + Modular YAML Combat Simulator + Real-to-Sim-to-Real Reinforcement Learning Framework** for **Zenless Zone Zero** on Windows (16:9 windowed mode), paired with a resolution-independent UI helper (`zzz_ui.ps1`) and zero-ML runtime combat engine (`zzz-combat`).

Built originally on the architecture of [`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play), `zzz-play` now combines **pixel-only perception**, a **pure-NumPy 10 Hz Lv.60 combat simulator (`zzz_sim` v2)** with composable YAML bosses and data-driven agents, and an **88 KB Action-Masked PPO policy** deployed live at **`0.087 ms/step`** with zero PyTorch runtime dependency, zero memory reading, and zero human demonstrations.

---

## Architecture Overview

```text
+-----------------------------------------------------------------------------------+
| OFFLINE TRAINING (Real-to-Sim Calibration & Masked PPO)                           |
|                                                                                   |
|   YAML Modules (configs/sim/{agents,bosses}/*.yaml)                               |
|        |                                                                          |
|        v                                                                          |
|   zzz_sim v2 (10 Hz Pure-NumPy Env, Lv.60 DEF/RES/Crit, 5-Element Anomaly,        |
|               29-Bar DA Scorer, 6 Assist Points, Domain Randomization)            |
|        |                                                                          |
|        v                                                                          |
|   Action-Masked PPO (28 -> 128 -> 128 -> 10 Tanh MLP)                             |
|        |                                                                          |
|        v                                                                          |
|   88 KB Pure-NumPy Checkpoint (models/girtablullu_ppo_best.npz)                   |
+-----------------------------------------------------------------------------------+
                                         |
                                         v  Sim-to-Real Sensor Alignment
+-----------------------------------------------------------------------------------+
| LIVE WINDOWS DEPLOYMENT (Zero PyTorch, Zero Memory Hooks)                         |
|                                                                                   |
|   1440p Windowed Pixels (WGC / mss)                                               |
|        |                                                                          |
|        +---> vision.py (HSV Flash & Chain-Attack QTE Detectors)                   |
|        |          `---> Reflex Shield (Yellow / Yellow-X Parry, Red Dodge)        |
|        |                                                                          |
|        `---> hud_sensors.py (Real-time HUD Pixel Sensors)                         |
|                   `---> SimStateView (28-dim [0,1] obs + 10-action mask)          |
|                              `---> 0.087 ms .npz MLP Policy                       |
|                                         `---> DirectInput Scan-Code Macros       |
+-----------------------------------------------------------------------------------+
```

---

## Benchmarks

### Live Deadly Assault Room 3 Benchmark (Girtablullu, 1440p Real Client)

| Method | Total Score | Breakdown / Notes |
| :--- | ---: | :--- |
| NVIDIA NitroGen 493M (Zero-Shot) | `2,452` | Vision-action foundation model without reflex shield |
| NVIDIA NitroGen 493M + Flash Reflex Shield | `13,145` | Augmented with `zzz-combat` flash parry/dodge reflex |
| Blind Rule Script | `19,092` | Fixed timer rotation without HUD state perception |
| Ours — Sim-to-Real PPO (Unaligned v1) | `21,021` | Trained before sensor/HUD distribution alignment |
| Multi-Agent Hand-Tuned Specialist v5 | `41,372` | Expert-crafted `run_girtablullu_specialist.py` |
| **Ours — Sim-to-Real PPO (Sensor-Aligned v2)** | **`48,659`** | **`43,659` Damage + `5,000` Operation (`88 KB`, `0.087 ms/step`, 0 human demos, `+7,287` over v5)** |

### Dual-Boss Simulator v2 Generalization (50-Seed Unseen Test, `domain_randomization=True`)

| Deadly Assault Boss | PPO_MLP (v2) | V5SpecialistPolicy | Key Mechanics Exercised |
| :--- | ---: | ---: | :--- |
| **`girtablullu`** | **`45,138`** | `39,880` | `spawn_invuln`, `miasma_shield` (+150% DEF / +30% RES), 3-hit `multi_parry_string` (`yellow_x`) |
| **`typhoon_destroyer`** | **`47,614`** | `39,881` | High-DEF (`1100`), Electric weakness (`-20% RES`), periodic parry strings, `impairment_check`, `stack_aura` |

---

## Key Capabilities

- **Universal ZZZ Combat Simulator v2 (`src/zzz_sim/`)**:
  - **Pure NumPy Core**: Zero PyTorch or Gymnasium imports required at runtime or in tests (`zzz_sim.rl.ppo` is optional for training only).
  - **Exact Lv.60 Math (`mechanics.py`)**: Exact `794 / (794 + eff_def)` DEF formula, elemental RES, 5-element Anomaly & Disorder snapshots (`physical`, `ether`, `fire`, `electric`, `ice`), 3s ICD, +20%/proc threshold scaling (capped at 2.2x), Flinch/Frostbite debuffs, and 29-bar non-linear Deadly Assault scoring (`0..60,000`).
  - **Universal Squad Resources**: 6 Assist Points (`+1` Chain / `+3` Ult refill, Yellow -> Red degradation at 0), 2 Dodge Charges (`1.0s` recharge), and Sim-to-Real `SimStateView` parity with `hud_sensors.py`.
- **Fully YAML-Controlled Agents, Bosses & Training (`configs/sim/` + `config_loader.py`)**:
  - Load built-in or custom agents (`DataDrivenAgentSpec`) and modular bosses (`ModularBossSpec`) directly from YAML with zero Python code.
- **Resolution-Independent UI Helper (`zzz_ui.ps1`)**:
  - Per-Monitor V2 DPI-aware PowerShell helper with 98 normalized 16:9 coordinates, DirectInput hardware scan-code input (`SendInput` + `KEYEVENTF_SCANCODE`), `overlay` calibration, and Drive Disc collage inspection (`scan-discs` / `mark-discs`, never dismantles).
- **Zero-ML Live Visual Combat Engine (`zzz-combat`)**:
  - Uses only `numpy`, `pillow`, `pyyaml`, and `mss` (Windows). Detects yellow/red flashes, chain-attack bars, and battle-end screens.
- **Safety First**: Standard window capture and hardware scan-code input only. No memory reading/writing, no DLL injection, no anti-cheat bypass, no Polychrome spending, no Drive Disc dismantling, and never clicks UAC/Security/Firewall prompts.

---

## Project Structure

```text
.
├── configs/
│   └── sim/
│       ├── agents/
│       │   ├── remielle_m6.yaml        # M6 Remielle stats, params & 11 skill profiles
│       │   ├── jane_doe.yaml           # Jane Doe Physical Anomaly stats & 8 skills
│       │   └── verina.yaml             # Verina Electric Support & Wide Vortex skills
│       ├── bosses/
│       │   ├── girtablullu.yaml        # DA Room 3 Girtablullu (Miasma Shield + Yellow-X burst)
│       │   └── typhoon_destroyer.yaml  # DA Typhoon Destroyer (Impairment + Stack Aura)
│       └── train_ppo.yaml              # Unified PPO training & 50-seed evaluation config
├── models/
│   └── girtablullu_ppo_best.npz        # 88 KB pure-NumPy Masked PPO actor weights + obs stats
├── scripts/
│   ├── train_sim_ppo.py                # Train & benchmark Masked PPO (--config / --boss / --boss-yaml)
│   ├── run_girtablullu_ppo.py          # Live 1440p deployment of pure-NumPy .npz PPO policy
│   └── run_girtablullu_specialist.py   # Hand-tuned v5 specialist & shared reflex/macro primitives
├── src/
│   ├── zzz_combat/
│   │   ├── cli.py                      # CLI: run / list-presets / dry-run / analyze-image
│   │   ├── controller.py               # Input/Capture protocols, MockBackend & WindowsBackend
│   │   ├── engine.py                   # Priority state-machine combat loop
│   │   ├── hud_sensors.py              # Pure-pixel HUD sensors aligned with SimStateView
│   │   ├── models.py                   # ROI, Frame, CombatSignal, CombatPreset, CombatResult
│   │   ├── presets.py                  # Built-in presets & custom YAML/JSON loader
│   │   └── vision.py                   # Pure NumPy + Pillow flash, chain-attack & end detection
│   └── zzz_sim/
│       ├── __init__.py                 # Public simulator & YAML loader exports
│       ├── config_loader.py            # DataDrivenAgentSpec & YAML agent/boss/env/train loaders
│       ├── env.py                      # 10 Hz ZZZCombatEnv with Sim-to-Real observation & masking
│       ├── mechanics.py                # Lv.60 DEF/RES/Crit, 5-element Anomaly/Disorder, 29-bar DA scorer
│       ├── policies.py                 # RandomMasked, GreedyBasic, V5Specialist & NumpyMLPPolicy
│       ├── schema.py                   # Action, SimStateView, compute_action_mask, protocols
│       ├── agents/                     # RemielleM6Spec, JaneDoeSpec, VerinaSpec
│       ├── bosses/                     # ModularBossSpec, 6 BossModules, Girtablullu, TyphoonDestroyer
│       └── rl/ppo.py                   # Action-Masked PPO + DecisionStepWrapper + .npz exporter
├── tests/                              # Unit, static & YAML parity tests (100% pure-NumPy)
├── docs/reference-research.md          # Open-source research & coordinate verification notes
├── zzz-play/
│   ├── SKILL.md                        # Agent skill instructions
│   ├── user-preferences.example.md     # Public template for personal rules
│   └── user-preferences.md             # Personal config (gitignored)
├── zzz_ui.ps1                          # Resolution-independent 16:9 UI helper & disc collage tool
├── pyproject.toml                      # uv project configuration
└── README.md
```

---

## YAML Configuration & Extensibility Guide

### 1. Adding a Brand-New Agent (Zero Python Code)

Create a YAML file (e.g. `configs/sim/agents/my_agent.yaml`) with `archetype: custom`, `stats`, and `skills`. `load_agent_from_yaml()` builds a `DataDrivenAgentSpec` directly wired into `ZZZCombatEnv`'s Lv.60 damage and Anomaly pipeline:

```yaml
archetype: custom
agent_id: miyabi
display_name: "Hoshimi Miyabi"

stats:
  atk: 3400.0
  crit_rate: 0.80
  crit_dmg: 1.80
  dmg_bonus: 0.70
  anomaly_mastery: 140.0
  anomaly_proficiency: 260.0
  impact: 110.0
  energy_regen: 1.5
  element: ice

params:
  ex_cost: 40.0
  heavy_energy_cost: 20.0

initial_state:
  energy: 90.0
  max_energy: 120.0

skills:
  basic:
    name: miyabi_basic
    mv: 1.4
    daze_mv: 0.8
    anomaly_buildup: 65.0
    element: ice
    energy_gen: 2.5
    decibel_gen: 30.0
    duration_s: 0.35
    shred_kind: basic
  ex:
    name: miyabi_ex
    mv: 6.5
    daze_mv: 3.0
    anomaly_buildup: 280.0
    element: ice
    energy_cost: 40.0
    decibel_gen: 90.0
    duration_s: 0.60
    shred_kind: ex
```

To tweak an existing character (`remielle_m6`, `jane_doe`, or `verina`) without touching Python, set `archetype` to their name and override only the `stats`, `params`, `initial_state`, or `skills` fields you want to adjust.

### 2. Assembling a New Deadly Assault Boss via YAML

`load_boss_from_yaml()` builds a `ModularBossSpec` from a `config` block and any combination of the **6 composable `BossModule` types**:

| Module `type` | Behavior |
| :--- | :--- |
| `spawn_invuln` | Opening fly-in / spawn invulnerability window with optional DR jitter |
| `miasma_shield` | Timed barrier with `+DEF` / `+RES` aura and action-typed shred (`basic`, `ex`, `heavy`, `parry`, `assist_followup`, `dodge_counter`, `chain`, `ult`) |
| `multi_parry_string` | Multi-hit Yellow / `yellow_x` parry sequence (`mode: on_shield` or `periodic`) |
| `impairment_check` | Timed DPS check granting bonus vulnerability, Daze, and Operation score |
| `invuln_transition` | Scheduled invulnerability phase emitting dodgeable Red hazard flashes |
| `stack_aura` | Escalating stack aura cleared on `anomaly` or `stun_recover` |

Load any boss + squad directly in Python:

```python
from zzz_sim import load_env_from_yaml

env = load_env_from_yaml(
    "configs/sim/bosses/typhoon_destroyer.yaml",
    squad_yamls=[
        "configs/sim/agents/remielle_m6.yaml",
        "configs/sim/agents/jane_doe.yaml",
        "configs/sim/agents/verina.yaml",
    ],
    domain_randomization=True,
)
```

---

## Quick Start & CLI Commands

### 1. Prerequisites & Environment Setup

- Windows 10 / 11 with **Zenless Zone Zero** in **16:9 windowed mode** (e.g., `1920×1080` or `2560×1440`).
- Launch your terminal / agent **as Administrator** for live Windows gameplay (required by UIPI when the game runs elevated).
- Sync runtime & dev dependencies with [`uv`](https://docs.astral.sh/uv/):
  ```powershell
  uv sync
  uv run pytest -q
  ```

### 2. Simulator Training & Evaluation (`scripts/train_sim_ppo.py`)

Note: `--eval-only` runs purely on NumPy; training requires `torch` installed in your environment.

```powershell
# Evaluate the included 88 KB PPO checkpoint against baselines on Girtablullu (zero PyTorch needed)
python scripts/train_sim_ppo.py --config configs/sim/train_ppo.yaml --eval-only

# Train Masked PPO from the unified YAML config (Girtablullu + 3-agent squad YAMLs)
python scripts/train_sim_ppo.py --config configs/sim/train_ppo.yaml

# Train or evaluate on a specific registered boss or custom boss YAML
python scripts/train_sim_ppo.py --boss typhoon_destroyer --out-model models/typhoon_ppo_best.npz
python scripts/train_sim_ppo.py --boss-yaml configs/sim/bosses/typhoon_destroyer.yaml --eval-only --out-model models/girtablullu_ppo_best.npz
```

### 3. Live Sim-to-Real PPO Deployment (`scripts/run_girtablullu_ppo.py`)

Move the mouse cursor to the top-left corner (`<= 10 px`) at any time for instant failsafe abort:

```powershell
python scripts/run_girtablullu_ppo.py --model models/girtablullu_ppo_best.npz --max-seconds 230
```

### 4. `zzz_ui.ps1` (Resolution-Independent 16:9 UI Helper)

```powershell
Copy-Item .\zzz-play\user-preferences.example.md .\zzz-play\user-preferences.md
.\zzz_ui.ps1 info
.\zzz_ui.ps1 overlay common
.\zzz_ui.ps1 overlay disc
```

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

### 5. `uv run zzz-combat` (Lightweight Visual Combat Engine)

| Command | Description |
| :--- | :--- |
| `uv run zzz-combat run --preset <name\|path> --max-seconds 60 --tick-hz 20 --json` | Run live visual combat engine (top-left cursor `<= 10px` failsafe) |
| `uv run zzz-combat list-presets --json` | List built-in presets (`universal`, `attack-onfield`, `anomaly-onfield`, `stun-onfield`, `remielle-m6`) |
| `uv run zzz-combat dry-run --preset universal --seconds 3 --json` | Run simulated loop on `MockBackend` (no game window required) |
| `uv run zzz-combat analyze-image <path> --json` | Offline analysis of a screenshot for flash, chain-attack, and battle-end signals |

---

## Academic & Open-Source References

- **Combat Simulators & ZZZ Mechanics**:
  - [`ZSim-Dev/ZSim`](https://github.com/ZSim-Dev/ZSim) — Zenless Zone Zero Lv.60 damage, Anomaly, Disorder, and team-rotation simulation formulas.
  - [`genshinsim/gcsim`](https://github.com/gcsim/gcsim) — Action-level frame/tick gacha combat simulation architecture.
  - [`OneDragon-Anything/ZenlessZoneZero-OneDragon`](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) — 16:9 UI coordinates, chain-attack bar heuristics, and team archetype rotations.
  - [`sMythicalBird/ZenlessZoneZero-Auto`](https://github.com/sMythicalBird/ZenlessZoneZero-Auto) — HSV yellow/red flash detection ranges and cross-streak heuristics.
  - [`YukiHataRin/star-rail-play`](https://github.com/YukiHataRin/star-rail-play) — Skill/preferences separation, Per-Monitor V2 DPI normalized UI helper, and batch collage marking.
  - [`Fly-onlyone/ZZZ_Bot_Python`](https://github.com/Fly-onlyone/ZZZ_Bot_Python) — Referenced for HoYoLab web check-in / redeem workflows only.
- **Sim-to-Real, World-Model & Modular RL Literature**:
  - *WorldCoder: A Model-Based LLM Agent: Building World Models by Writing Code and Interacting with the Environment* (Tang et al., **NeurIPS 2024**).
  - *EnvGen: Generating and Adapting Environments via LLMs for Training Embodied Agents* (Zala et al., **COLM 2024**).
  - *WALL-E: World Alignment by Rule Learning Improves World Model-based LLM Agents* (Zhou et al., 2024).
  - *RialTo: Reconciling Real-to-Sim-to-Real for Robust Robotic Manipulation* (Torne et al., **RSS 2024**).
- **Windows Automation Infrastructure**:
  - [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) & **`computer-control-mcp`** — Windows MCP servers for PowerShell orchestration and WGC window capture.
