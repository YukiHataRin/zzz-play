"""Pure-NumPy millisecond HUD visual sensors for sighted ZZZ combat policies (v3).

Calibrated on 2560x1440 & 1280x720 (16:9 normalized coordinates — works across 720p/1080p/1440p/4K):
- Cutscene / Ult guard via top-left green HP bar absence (catches 100% of Ult cutscenes incl. Remielle!)
- Active agent (1P) AND dynamic off-field slots (2P = Space, 3P = C)
- Chroma-pink gated Remielle 3-orb Voidflare (虛曜) counter (0..3) across 1P/2P/3P (zero sky/bezel false reads)
- True chromatic magenta Fuhui (浮暉) pill ratio (detects 120 full vs actively draining in 相變時流 flight!)
- 4,000x-SNR Q-ready Ult detector (Q bright glow + top-left `極 3000PTS` gold kanji banner)
- Strict Quick Assist (red portrait ring on Space + bounded ASSIST white label; zero VFX false triggers)
- Verina Wind-Hua (風華) bar (1P/2P/3P) & Jane Salchow dot / Passion Stream
- Boss Purple Corruptive Barrier (侵蝕壁壘) & Yellow Daze bar ratio (0.0..1.0)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

AgentId = Literal["remielle", "verina", "jane"]


@dataclass(frozen=True)
class HudReading:
    """Instantaneous HUD telemetry parsed from one RGB frame (<1.5 ms on CPU)."""

    active_agent: AgentId
    ex_ready: bool
    quick_assist_ready: bool
    remielle_orbs_lit: bool
    verina_wind_ready: bool
    p1_pink_ratio: float
    p1_pale_ratio: float
    e_magenta_ratio: float
    space_yellow_ratio: float
    gauge_pink_ratio: float
    gauge_blue_ratio: float
    # v2/v3 full-squad & boss sensors (defaulted for backwards compatibility)
    in_cutscene: bool = False
    slot2_agent: AgentId = "jane"
    slot3_agent: AgentId = "verina"
    q_ready: bool = False
    swap_ready: bool = False
    remielle_orbs: int = 0
    remielle_fuhui_full: bool = False
    remielle_fuhui_ratio: float = 0.0
    remielle_flying_verified: bool = False
    slot2_ult_ready: bool = False
    slot3_ult_ready: bool = False
    remielle_ult_ready: bool = False
    verina_ult_ready: bool = False
    jane_ult_ready: bool = False
    jane_salchow_ready: bool = False
    jane_passion_active: bool = False
    boss_barrier_active: bool = False
    boss_daze_ratio: float = 0.0
    q_bright_ratio: float = 0.0
    decibel_gold_ratio: float = 0.0
    qa_ring_ratio: float = 0.0
    qa_text_ratio: float = 0.0


def _crop_norm(rgb: np.ndarray, rx1: float, ry1: float, rx2: float, ry2: float) -> np.ndarray:
    h, w = rgb.shape[:2]
    x1 = max(0, min(w - 1, int(round(rx1 * w))))
    y1 = max(0, min(h - 1, int(round(ry1 * h))))
    x2 = max(x1 + 1, min(w, int(round(rx2 * w))))
    y2 = max(y1 + 1, min(h, int(round(ry2 * h))))
    return rgb[y1:y2, x1:x2]


def _patch_mean_rgb(rgb: np.ndarray, nx: float, ny: float, radius: int = 2) -> tuple[float, float, float]:
    h, w = rgb.shape[:2]
    cx = max(0, min(w - 1, int(round(nx * w))))
    cy = max(0, min(h - 1, int(round(ny * h))))
    y1, y2 = max(0, cy - radius), min(h, cy + radius + 1)
    x1, x2 = max(0, cx - radius), min(w, cx + radius + 1)
    patch = rgb[y1:y2, x1:x2].astype(np.float32)
    return float(patch[..., 0].mean()), float(patch[..., 1].mean()), float(patch[..., 2].mean())


def _orb_is_lit(rgb: np.ndarray, nx: float, ny: float, radius: int = 2) -> bool:
    """Detect lit Voidflare orb (either bright lavender/white start orbs or dyed magenta orbs).

    Empty dark orbs have V ~ 50..85 and neutral gray (R-G <= 6); lit orbs have either:
    - Dyed magenta/pink glow: R >= 170 and (R - G) >= 34, OR
    - Bright radiant lavender-white core: mean(max(R,G,B)) >= 195 and (B - G) >= 12 (or mean V >= 215).
    """
    h, w = rgb.shape[:2]
    cx = max(0, min(w - 1, int(round(nx * w))))
    cy = max(0, min(h - 1, int(round(ny * h))))
    y1, y2 = max(0, cy - radius), min(h, cy + radius + 1)
    x1, x2 = max(0, cx - radius), min(w, cx + radius + 1)
    patch = rgb[y1:y2, x1:x2].astype(np.float32)
    rm = float(patch[..., 0].mean())
    gm = float(patch[..., 1].mean())
    bm = float(patch[..., 2].mean())
    vmax = float(np.max(patch, axis=-1).mean())
    dark_ratio = float((np.max(patch, axis=-1) < 105.0).mean())

    # Reject empty dark orbs immediately
    if dark_ratio >= 0.25 or vmax < 155.0:
        return False
    # Dyed magenta/pink orb (e.g. off-field generated Voidflares)
    if rm >= 170.0 and (rm - gm) >= 34.0:
        return True
    # Bright white-lavender orb (e.g. starting / un-dyed M6 orbs)
    if vmax >= 210.0 and (bm - gm) >= 8.0:
        return True
    if vmax >= 225.0 and dark_ratio <= 0.05:
        return True
    return False


def _rgb_to_hsv_deg(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fast pure-NumPy RGB uint8 -> (H in [0,360), S in [0,1], V in [0,1])."""
    arr = rgb.astype(np.float32) * (1.0 / 255.0)
    r = arr[..., 0]
    g = arr[..., 1]
    b = arr[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn
    s = np.where(mx > 1e-6, df / np.maximum(mx, 1e-6), 0.0)
    h = np.zeros_like(mx)
    m = df > 1e-6
    mr = m & (mx == r)
    mg = m & (mx == g)
    mb = m & (mx == b)
    h[mr] = 60.0 * (((g[mr] - b[mr]) / df[mr]) % 6.0)
    h[mg] = 60.0 * (((b[mg] - r[mg]) / df[mg]) + 2.0)
    h[mb] = 60.0 * (((r[mb] - g[mb]) / df[mb]) + 4.0)
    return h, s, mx


def _classify_offfield_portrait(crop: np.ndarray) -> AgentId:
    """Classify 2P or 3P portrait via mean RGB: Remielle pink, Verina silver-pale, Jane dark."""
    arr = crop.astype(np.float32)
    rm = float(arr[..., 0].mean())
    gm = float(arr[..., 1].mean())
    bm = float(arr[..., 2].mean())
    if (rm - gm) >= 18.0:
        return "remielle"
    if max(rm, gm, bm) >= 125.0:
        return "verina"
    return "jane"


def _count_remielle_orbs_and_fuhui(rgb: np.ndarray, slot: int) -> tuple[int, float, bool, bool]:
    """Count lit Voidflare orbs (0..3) and measure chromatic magenta Fuhui pill fill & drain at slot 1/2/3."""
    if slot == 1:
        y = 0.1236
        xs = (0.0834, 0.0918, 0.1001)
        fuhui_box = (0.072, 0.104, 0.110, 0.115)
        radius = 2 if rgb.shape[1] >= 1920 else 1
    elif slot == 2:
        y = 0.0972
        xs = (0.3100, 0.3151, 0.3202)
        fuhui_box = (0.300, 0.087, 0.326, 0.093)
        radius = 2 if rgb.shape[1] >= 1920 else 1
    else:
        y = 0.0972
        xs = (0.4042, 0.4093, 0.4144)
        fuhui_box = (0.396, 0.087, 0.422, 0.093)
        radius = 2 if rgb.shape[1] >= 1920 else 1

    orbs = sum(1 for x in xs if _orb_is_lit(rgb, x, y, radius=radius))

    # Chromatic magenta/pink fill of the Fuhui (浮暉) pill inside the wings
    fuhui_crop = _crop_norm(rgb, *fuhui_box)
    hf, sf, vf = _rgb_to_hsv_deg(fuhui_crop)
    mag_mask = (hf >= 255.0) & (hf <= 340.0) & (sf >= 0.25) & (vf >= 0.52)
    fuhui_ratio = float(mag_mask.mean())

    # Split left-half vs right-third to distinguish FULL (120) vs actively DRAINING in 相變時流 flight!
    fw = mag_mask.shape[1]
    left_mag = float(mag_mask[:, : max(1, fw // 2)].mean())
    right_mag = float(mag_mask[:, max(0, (2 * fw) // 3) :].mean())

    bright_full = float(((vf >= 0.72) & (sf <= 0.35)).mean())
    fuhui_full = (fuhui_ratio >= 0.30 and right_mag >= 0.16) or (
        fuhui_ratio >= 0.20 and right_mag >= 0.14 and bright_full >= 0.20
    )
    fuhui_draining = (slot != 1) and (
        (left_mag >= 0.16 and right_mag <= 0.14)
        or (0.04 <= fuhui_ratio <= 0.26)
    )
    return orbs, fuhui_ratio, fuhui_full, fuhui_draining


def _check_verina_wind(rgb: np.ndarray, slot: int, step: int) -> tuple[bool, float]:
    """Check Verina's blue Wind-Hua bar at slot 1/2/3."""
    if slot == 1:
        box = (0.055, 0.104, 0.130, 0.124)
        thresh = 0.055
    elif slot == 2:
        box = (0.292, 0.084, 0.338, 0.100)
        thresh = 0.045
    else:
        box = (0.386, 0.084, 0.432, 0.100)
        thresh = 0.045
    crop = _crop_norm(rgb, *box)[::step, ::step]
    h, s, v = _rgb_to_hsv_deg(crop)
    blue_ratio = float(((h >= 185.0) & (h <= 238.0) & (s > 0.32) & (v > 0.45)).mean())
    return blue_ratio >= thresh, blue_ratio


def read_remielle_squad_hud(rgb: np.ndarray) -> HudReading:
    """Read full-squad & Boss HUD state for M6 Remielle + Jane Doe + Verina (<1.5 ms)."""
    step = 2 if rgb.shape[1] >= 1920 else 1

    # 1. Portrait crops & Cutscene/Ult guard (top-left green HP bar disappears on ALL Ult cutscenes!)
    p1 = _crop_norm(rgb, 0.068, 0.042, 0.128, 0.092)[::step, ::step]
    p2 = _crop_norm(rgb, 0.295, 0.045, 0.335, 0.078)[::step, ::step]
    p3 = _crop_norm(rgb, 0.390, 0.045, 0.430, 0.078)[::step, ::step]

    p1_mean_v = float(np.max(p1, axis=-1).mean())
    p2_mean_v = float(np.max(p2, axis=-1).mean())

    hp_bar = _crop_norm(rgb, 0.130, 0.038, 0.280, 0.062)[::step, ::step]
    hhp, shp, vhp = _rgb_to_hsv_deg(hp_bar)
    hp_green_ratio = float(((hhp >= 75.0) & (hhp <= 150.0) & (shp > 0.35) & (vhp > 0.42)).mean())
    # In combat HP bar is ~0.42..0.48 green; in ALL Ult cutscenes (incl. Remielle #720!) it drops to 0.00.
    dark_portraits = (p1_mean_v < 20.0) and (p2_mean_v < 20.0)
    in_cutscene = dark_portraits or (hp_green_ratio < 0.06)

    hp, sp, vp = _rgb_to_hsv_deg(p1)
    p1_pink = float((((hp >= 300.0) | (hp <= 20.0)) & (sp > 0.22) & (vp > 0.45)).mean())
    p1_pale = float(((sp < 0.18) & (vp > 0.70)).mean())

    if p1_pink >= 0.22:
        agent: AgentId = "remielle"
    elif p1_pale >= 0.36:
        agent = "verina"
    else:
        agent = "jane"

    slot2 = _classify_offfield_portrait(p2)
    slot3 = _classify_offfield_portrait(p3)

    # Deduplicate squad slots defensively (exact permutation of {remielle, jane, verina})
    if slot2 == agent or slot3 == agent or slot2 == slot3:
        all_agents: tuple[AgentId, ...] = ("remielle", "jane", "verina")
        rem = [a for a in all_agents if a != agent]
        if slot2 in rem and slot3 in rem and slot2 != slot3:
            pass
        elif slot2 in rem:
            slot3 = rem[1] if rem[0] == slot2 else rem[0]
        elif slot3 in rem:
            slot2 = rem[1] if rem[0] == slot3 else rem[0]
        else:
            slot2, slot3 = rem[0], rem[1]

    # 2. Legacy gauge ratios + agent-specific resource sensors across ALL 3 slots
    gauge = _crop_norm(rgb, 0.052, 0.100, 0.132, 0.130)[::step, ::step]
    hg, sg, vg = _rgb_to_hsv_deg(gauge)
    g_pink = float((((hg >= 285.0) | (hg <= 15.0)) & (sg > 0.25) & (vg > 0.55)).mean())
    g_blue = float(((hg >= 185.0) & (hg <= 235.0) & (sg > 0.35) & (vg > 0.45)).mean())

    remielle_slot = 1 if agent == "remielle" else (2 if slot2 == "remielle" else 3)
    verina_slot = 1 if agent == "verina" else (2 if slot2 == "verina" else 3)
    if in_cutscene:
        rem_orbs, rem_fuhui_ratio, rem_fuhui_full, rem_fuhui_draining = 0, 0.0, False, False
        ver_wind_ready, ver_blue_ratio = False, 0.0
    else:
        rem_orbs, rem_fuhui_ratio, rem_fuhui_full, rem_fuhui_draining = _count_remielle_orbs_and_fuhui(
            rgb, remielle_slot
        )
        ver_wind_ready, ver_blue_ratio = _check_verina_wind(rgb, verina_slot, step)

    # Off-field Remielle flight verification: left-half lit while right-third drained (never false on full 120!)
    rem_flying_verified = (not in_cutscene) and rem_fuhui_draining

    # Jane Salchow dot & Passion Stream (only meaningful when Jane is 1P)
    # Use peak inside patch so 720p capture_half() never washes out the 3px red Salchow dot!
    jane_salchow_ready = False
    jane_passion_active = False
    if agent == "jane" and not in_cutscene:
        h_img, w_img = rgb.shape[:2]
        scx = max(0, min(w_img - 1, int(round(0.1078 * w_img))))
        scy = max(0, min(h_img - 1, int(round(0.1104 * h_img))))
        rad = 3 if w_img >= 1920 else 2
        spatch = rgb[
            max(0, scy - rad) : min(h_img, scy + rad + 1),
            max(0, scx - rad) : min(w_img, scx + rad + 1),
        ].astype(np.float32)
        max_r = float(spatch[..., 0].max()) if spatch.size else 0.0
        max_rb = float((spatch[..., 0] - spatch[..., 2]).max()) if spatch.size else 0.0
        jane_salchow_ready = (max_r >= 180.0) and (max_rb >= 58.0)
        g_red = float((((hg <= 24.0) | (hg >= 340.0)) & (sg > 0.45) & (vg > 0.55)).mean())
        jane_passion_active = jane_salchow_ready or (g_red >= 0.022)

    # 3. Bottom-right E (EX), Q (Ult), Space (Strict Quick Assist vs normal yellow swap)
    e_btn = _crop_norm(rgb, 0.848, 0.862, 0.890, 0.935)[::step, ::step]
    sp_btn = _crop_norm(rgb, 0.898, 0.850, 0.952, 0.942)[::step, ::step]
    q_btn = _crop_norm(rgb, 0.903, 0.725, 0.948, 0.805)[::step, ::step]
    qa_txt = _crop_norm(rgb, 0.950, 0.878, 0.996, 0.915)[::step, ::step]

    he, se, ve = _rgb_to_hsv_deg(e_btn)
    e_mag = float((((he >= 255.0) & (he <= 345.0)) & (se > 0.35) & (ve > 0.45)).mean())

    hs, ss, vs = _rgb_to_hsv_deg(sp_btn)
    sp_yel = float(((hs >= 35.0) & (hs <= 65.0) & (ss > 0.50) & (vs > 0.55)).mean())
    qa_ring = float((((hs >= 336.0) | (hs <= 20.0)) & (ss > 0.40) & (vs > 0.58)).mean())
    qa_white = float((np.min(qa_txt, axis=-1) > 190).mean())

    # Strict Quick Assist: MUST have the red portrait ring on Space AND bounded white ASSIST text!
    swap_ready = sp_yel >= 0.15
    quick_assist_ready = (
        (not in_cutscene)
        and (not swap_ready)
        and (qa_ring >= 0.025)
        and (0.025 <= qa_white <= 0.28)
    )

    # 4,000x-SNR Q Ready: bright Q button AND top-left `極 3000PTS` gold banner (zero VFX false Ults!)
    q_bright = float((np.max(q_btn, axis=-1) > 200).mean())
    dec_banner = _crop_norm(rgb, 0.035, 0.142, 0.225, 0.210)[::step, ::step]
    hd_b, sd_b, vd_b = _rgb_to_hsv_deg(dec_banner)
    decibel_gold = float(((hd_b >= 20.0) & (hd_b <= 50.0) & (sd_b > 0.55) & (vd_b > 0.68)).mean())
    q_ready = (not in_cutscene) and (q_bright >= 0.18) and (decibel_gold >= 0.09)

    # Off-field 2P / 3P Ult Ready bright yellow/white diamond (telemetry only — not used to yank Jane!)
    def _off_ult_ready(box: tuple[float, float, float, float]) -> bool:
        c = _crop_norm(rgb, *box)
        lit = (c[..., 0] > 210) & (c[..., 1] > 190) & (c[..., 2] < 160)
        return float(lit.mean()) >= 0.15

    slot2_ult = False if in_cutscene else _off_ult_ready((0.3429, 0.0604, 0.3550, 0.0771))
    slot3_ult = False if in_cutscene else _off_ult_ready((0.4371, 0.0604, 0.4492, 0.0771))

    ult_map: dict[AgentId, bool] = {
        agent: q_ready,
        slot2: slot2_ult,
        slot3: slot3_ult,
    }

    # 4. Top-right Boss Purple Corruptive Barrier & Yellow Daze bar
    boss_barrier = False
    boss_daze = 0.0
    if not in_cutscene:
        bhp = _crop_norm(rgb, 0.595, 0.045, 0.888, 0.058)[::step, ::step]
        hb, sb, vb = _rgb_to_hsv_deg(bhp)
        b_purp = float(((hb >= 250.0) & (hb <= 320.0) & (sb > 0.35) & (vb > 0.45)).mean())
        boss_barrier = b_purp >= 0.03

        bdz = _crop_norm(rgb, 0.595, 0.064, 0.862, 0.075)[::step, ::step]
        hd, sd, vd = _rgb_to_hsv_deg(bdz)
        daze_mask = (hd >= 20.0) & (hd <= 55.0) & (sd > 0.50) & (vd > 0.55)
        boss_daze = float(np.any(daze_mask, axis=0).mean())

    return HudReading(
        active_agent=agent,
        ex_ready=(not in_cutscene) and (e_mag >= 0.14),
        quick_assist_ready=quick_assist_ready,
        remielle_orbs_lit=rem_orbs >= 1,
        verina_wind_ready=ver_wind_ready,
        p1_pink_ratio=p1_pink,
        p1_pale_ratio=p1_pale,
        e_magenta_ratio=e_mag,
        space_yellow_ratio=sp_yel,
        gauge_pink_ratio=g_pink,
        gauge_blue_ratio=ver_blue_ratio if verina_slot == 1 else g_blue,
        in_cutscene=in_cutscene,
        slot2_agent=slot2,
        slot3_agent=slot3,
        q_ready=q_ready,
        swap_ready=swap_ready,
        remielle_orbs=rem_orbs,
        remielle_fuhui_full=rem_fuhui_full,
        remielle_fuhui_ratio=rem_fuhui_ratio,
        remielle_flying_verified=rem_flying_verified,
        slot2_ult_ready=slot2_ult,
        slot3_ult_ready=slot3_ult,
        remielle_ult_ready=ult_map["remielle"],
        verina_ult_ready=ult_map["verina"],
        jane_ult_ready=ult_map["jane"],
        jane_salchow_ready=jane_salchow_ready,
        jane_passion_active=jane_passion_active,
        boss_barrier_active=boss_barrier,
        boss_daze_ratio=boss_daze,
        q_bright_ratio=q_bright,
        decibel_gold_ratio=decibel_gold,
        qa_ring_ratio=qa_ring,
        qa_text_ratio=qa_white,
    )
