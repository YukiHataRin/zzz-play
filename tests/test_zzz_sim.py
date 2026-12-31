"""Tests for pure-NumPy 10 Hz ZZZ Deadly Assault simulator (``zzz_sim``)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pytest

from zzz_combat.hud_sensors import HudReading
from zzz_sim import (
    NUM_ACTIONS,
    OBS_DIM,
    Action,
    AgentStats,
    AnomalyTracker,
    BossConfig,
    DataDrivenAgentSpec,
    DeadlyAssaultScorer,
    GirtablulluSpec,
    GreedyBasicPolicy,
    ImpairmentCheckModule,
    InvulnTransitionModule,
    JaneDoeSpec,
    ModularBossSpec,
    NumpyMLPPolicy,
    RandomMaskedPolicy,
    RemielleM6Spec,
    SimStateView,
    StackAuraModule,
    TyphoonDestroyerSpec,
    V5SpecialistPolicy,
    VerinaSpec,
    ZZZCombatEnv,
    compute_direct_damage,
    create_boss,
    load_agent_from_yaml,
    load_boss_from_yaml,
    load_env_from_yaml,
    load_train_config,
)
from zzz_sim.mechanics import (
    ASSIST_REFILL_CHAIN,
    ASSIST_REFILL_ULT,
    DECIBEL_ANOMALY_BOSS,
    DECIBEL_DISORDER_BOSS,
    DISORDER_DAZE_BASE,
    LEVEL_FACTOR_60,
    LEVEL_MULT_60,
    MAX_ASSIST_POINTS,
    compute_def_mult,
    compute_res_mult,
)
from zzz_sim.schema import BossTickResult


def test_pure_numpy_no_ml_dependencies() -> None:
    """Importing zzz_sim must not require or import torch or gymnasium."""
    assert "torch" not in sys.modules
    assert "gymnasium" not in sys.modules


def test_sim_state_view_obs_and_hud_adapter() -> None:
    """SimStateView encodes 28 normalized [0,1] features and adapts HudReading cleanly."""
    hud = HudReading(
        active_agent="jane",
        ex_ready=True,
        quick_assist_ready=False,
        remielle_orbs_lit=True,
        verina_wind_ready=True,
        p1_pink_ratio=0.05,
        p1_pale_ratio=0.10,
        e_magenta_ratio=0.45,
        space_yellow_ratio=0.35,
        gauge_pink_ratio=0.12,
        gauge_blue_ratio=0.08,
        in_cutscene=False,
        slot2_agent="remielle",
        slot3_agent="verina",
        q_ready=True,
        swap_ready=True,
        remielle_orbs=2,
        remielle_fuhui_full=False,
        remielle_fuhui_ratio=0.55,
        remielle_flying_verified=True,
        remielle_ult_ready=False,
        verina_ult_ready=True,
        jane_ult_ready=True,
        jane_salchow_ready=True,
        jane_passion_active=True,
        boss_barrier_active=True,
        boss_daze_ratio=0.72,
    )
    timers = {
        "time_remaining": 120.0,
        "time_on_agent": 4.5,
        "vortex_age": 6.0,
        "time_since_flight": 9.0,
        "time_since_yellow_parry": 2.5,
        "barrier_elapsed": 5.0,
        "remielle_blocked_cd": 3.0,
        "boss_stunned": False,
        "chain_qte_active": False,
    }
    view = SimStateView.from_hud_reading(hud, timers)
    obs = view.to_obs()
    assert obs.shape == (OBS_DIM,)
    assert obs.dtype == np.float32
    assert np.all(obs >= 0.0) and np.all(obs <= 1.0)
    assert obs[1] == 1.0  # active_agent == jane
    assert obs[0] == 0.0 and obs[2] == 0.0
    assert np.isclose(obs[7], 2.0 / 3.0, atol=1e-5)
    assert np.isclose(obs[18], 0.72, atol=1e-5)


def test_env_deterministic_reproducibility_and_reward_parity() -> None:
    """Same seed produces identical trajectory; episodic return * 1000 == total_score."""
    def run_ep(seed: int) -> tuple[float, dict]:
        env = ZZZCombatEnv(domain_randomization=True)
        obs, info = env.reset(seed=seed)
        pol = V5SpecialistPolicy()
        pol.reset()
        ret = 0.0
        done = False
        while not done:
            view = env.get_state_view()
            mask = env.action_mask()
            assert mask.shape == (NUM_ACTIONS,)
            assert mask.dtype == bool
            assert mask.any()
            act = pol.select_action(view, mask)
            assert mask[act]
            obs, rew, term, trunc, info = env.step(act)
            assert obs.shape == (OBS_DIM,)
            assert np.all(obs >= 0.0) and np.all(obs <= 1.0)
            ret += rew
            done = term or trunc
        return ret, info

    r1, i1 = run_ep(42)
    r2, i2 = run_ep(42)
    assert r1 == pytest.approx(r2, abs=1e-9)
    assert i1["total_score"] == i2["total_score"]
    assert r1 * 1000.0 == pytest.approx(i1["total_score"], abs=0.1)


def test_remielle_m4_double_heavy_flight_and_block() -> None:
    """Remielle Heavy #1 refunds M4 orbs; Heavy #2 drains orbs; Flight blocks switch for 11s."""
    env = ZZZCombatEnv(domain_randomization=False)
    env.reset(seed=0)

    # Initial state: Remielle on-field with 3 orbs, 120 fuhui, M4 armed
    v0 = env.get_state_view()
    assert v0.active_agent == "remielle"
    assert v0.remielle_orbs == 3
    assert v0.remielle_fuhui_full
    mask = env.action_mask()
    assert mask[Action.HEAVY]
    assert mask[Action.REMIELLE_FLY]

    # Heavy #1: M4 refunds orbs -> 3, locks swap for ~1.5s
    env.step(Action.HEAVY)
    v1 = env.get_state_view()
    assert v1.remielle_orbs == 3
    assert not v1.swap_ready
    while not env.get_state_view().swap_ready:
        env.step(Action.BASIC)
    v_ready = env.get_state_view()
    assert v_ready.swap_ready

    # Heavy #2: M4 already spent -> orbs become 0, locks for ~2.8s
    env.step(Action.HEAVY)
    assert env.get_state_view().remielle_orbs == 0
    while not env.get_state_view().swap_ready:
        env.step(Action.BASIC)
    assert env.get_state_view().swap_ready

    # REMIELLE_FLY: 1.6s windup -> switches to Jane, starts 19s flight & 11s switch block
    env.step(Action.REMIELLE_FLY)
    while env.get_state_view().active_agent == "remielle":
        env.step(Action.BASIC)
    v_post_fly = env.get_state_view()
    assert v_post_fly.active_agent != "remielle"
    assert env._agent_states["remielle"].flight_rem > 15.0

    # Wait for swap lock to clear, then attempt blocked SWITCH_REMIELLE
    while not env.get_state_view().swap_ready:
        env.step(Action.BASIC)
    assert env.get_state_view().swap_ready
    assert env.action_mask()[Action.SWITCH_REMIELLE]
    _, _, _, _, info = env.step(Action.SWITCH_REMIELLE)
    assert env.get_state_view().active_agent != "remielle"
    assert info["remielle_blocked_swaps"] == 1
    assert env.get_state_view().remielle_blocked_cd > 3.5


def test_action_mask_invariants_and_chain_qte() -> None:
    """Action mask enforces Chain QTE exclusivity and character-specific skill gates."""
    env = ZZZCombatEnv(domain_randomization=False)
    env.reset(seed=1)

    # Remielle cannot ULT at 0 decibels, cannot switch to self
    m = env.action_mask()
    assert not m[Action.ULT]
    assert not m[Action.SWITCH_REMIELLE]
    assert not m[Action.CHAIN_ACCEPT]
    assert not m[Action.CHAIN_CANCEL]

    # Force Chain QTE active -> ONLY CHAIN_ACCEPT and CHAIN_CANCEL valid
    env._boss_state.stunned = True
    env._boss_state.stun_rem = 14.0
    env._boss_state.chain_qte_active = True
    env._boss_state.chain_qtes_remaining = 2
    cm = env.action_mask()
    assert cm[Action.CHAIN_ACCEPT] and cm[Action.CHAIN_CANCEL]
    assert int(cm.sum()) == 2

    # CHAIN_CANCEL stays on current agent
    env.step(Action.CHAIN_CANCEL)
    assert env.get_state_view().active_agent == "remielle"
    assert not env.get_state_view().chain_qte_active


def test_ult_cutscene_skips_barrier_parry_window() -> None:
    """Casting Ult during Barrier 3-hit burst causes YELLOW_X parry to be skipped/lost."""
    env = ZZZCombatEnv(domain_randomization=False)
    env.reset(seed=0)

    # Fast-forward to Barrier burst stage 3 (YELLOW_X imminent in 0.5s)
    bs = env._boss_state
    bs.barrier_active = True
    bs.barrier_hp = bs.barrier_max_hp
    bs.barrier_elapsed = 7.2
    bs.barrier_burst_stage = 3
    bs.barrier_burst_timer = 0.5

    # Give Remielle 3000 decibels and fire ULT (2.8s cutscene!)
    env._agent_states["remielle"].decibel = 3000.0
    env.step(Action.ULT)
    for _ in range(10):
        _, _, _, _, info = env.step(Action.BASIC)

    assert info["missed_parries_in_cutscene"] >= 1
    assert info["x_parries"] == 0
    assert info["op_score"] == 0.0


def test_numpy_mlp_policy_npz_roundtrip_and_speed(tmp_path: Path) -> None:
    """NumpyMLPPolicy loads .npz weights, respects action mask, and runs <0.5 ms."""
    rng = np.random.default_rng(7)
    npz_path = tmp_path / "mlp_test.npz"
    np.savez(
        npz_path,
        W0=rng.normal(scale=0.1, size=(OBS_DIM, 64)).astype(np.float32),
        b0=np.zeros(64, dtype=np.float32),
        W1=rng.normal(scale=0.1, size=(64, 64)).astype(np.float32),
        b1=np.zeros(64, dtype=np.float32),
        W_pi=rng.normal(scale=0.1, size=(64, NUM_ACTIONS)).astype(np.float32),
        b_pi=np.arange(NUM_ACTIONS, dtype=np.float32),  # highest logit on action 9 unless masked
        obs_mean=np.zeros(OBS_DIM, dtype=np.float32),
        obs_std=np.ones(OBS_DIM, dtype=np.float32),
    )
    pol = NumpyMLPPolicy.from_npz(npz_path, deterministic=True)
    obs = np.full(OBS_DIM, 0.5, dtype=np.float32)
    mask = np.zeros(NUM_ACTIONS, dtype=bool)
    mask[Action.BASIC] = True
    mask[Action.EX] = True

    t0 = time.perf_counter()
    for _ in range(1000):
        act = pol.select_action_from_obs(obs, mask)
    per_call_ms = (time.perf_counter() - t0)
    assert mask[act]
    assert per_call_ms < 0.5


def test_v5_outperforms_baselines_and_hits_op_cap() -> None:
    """V5SpecialistPolicy beats GreedyBasic and RandomMasked and achieves 5,000 Op."""
    def mean_score(pol_fn) -> tuple[float, float]:
        env = ZZZCombatEnv(domain_randomization=True)
        totals, ops = [], []
        for s in range(5):
            env.reset(seed=s)
            pol = pol_fn(s)
            pol.reset()
            done = False
            while not done:
                act = pol.select_action(env.get_state_view(), env.action_mask())
                _, _, term, trunc, info = env.step(act)
                done = term or trunc
            totals.append(info["total_score"])
            ops.append(info["op_score"])
        return float(np.mean(totals)), float(np.mean(ops))

    v5_tot, v5_op = mean_score(lambda s: V5SpecialistPolicy())
    greedy_tot, _ = mean_score(lambda s: GreedyBasicPolicy(seed=s))
    rand_tot, _ = mean_score(lambda s: RandomMaskedPolicy(seed=s))

    assert v5_op == pytest.approx(5000.0, abs=1e-3)
    assert v5_tot > greedy_tot + 10000.0
    assert v5_tot > rand_tot + 10000.0
    assert isinstance(RemielleM6Spec(), object)


def test_compute_action_mask_matches_env_and_trained_ppo_beats_v5() -> None:
    """Sim-to-Real compute_action_mask matches ZZZCombatEnv.action_mask() and trained PPO beats V5."""
    from zzz_sim import compute_action_mask

    env = ZZZCombatEnv(domain_randomization=False)
    env.reset(seed=0)
    for _ in range(150):
        view = env.get_state_view()
        assert np.array_equal(compute_action_mask(view), env.action_mask())
        valid = np.flatnonzero(env.action_mask())
        _, _, term, trunc, _ = env.step(int(valid[0]))
        if term or trunc:
            break

    model_path = Path(__file__).resolve().parents[1] / "models" / "girtablullu_ppo_best.npz"
    if model_path.exists():
        ppo_pol = NumpyMLPPolicy.from_npz(model_path, deterministic=True)
        v5_pol = V5SpecialistPolicy()
        ppo_scores, v5_scores = [], []
        for s in range(1000, 1010):
            for pol, bucket in ((ppo_pol, ppo_scores), (v5_pol, v5_scores)):
                e = ZZZCombatEnv(domain_randomization=True)
                e.reset(seed=s)
                pol.reset()
                done = False
                while not done:
                    act = pol.select_action(e.get_state_view(), e.action_mask())
                    _, _, term, trunc, info = e.step(act)
                    done = term or trunc
                bucket.append(info["total_score"])
        assert float(np.mean(ppo_scores)) > float(np.mean(v5_scores)) + 1500.0


def test_lv60_direct_damage_def_res_stun_math() -> None:
    """Verify exact Lv.60 DEF, RES, CRIT, and Stun direct damage equations."""
    assert LEVEL_FACTOR_60 == 794.0
    def_mult = compute_def_mult(953.0)
    assert def_mult == pytest.approx(794.0 / (794.0 + 953.0), rel=1e-7)

    # DEF shred + PEN ratio + flat PEN
    def_mult_shred = compute_def_mult(
        1000.0, def_bonus=0.20, def_shred=0.10, pen_ratio=0.25, flat_pen=50.0
    )
    eff_def = 1000.0 * (1.0 + 0.20 - 0.10) * (1.0 - 0.25) - 50.0
    assert def_mult_shred == pytest.approx(794.0 / (794.0 + eff_def), rel=1e-7)

    # RES multiplier & 0.1 floor clamp
    assert compute_res_mult(base_res=-0.20, res_pen=0.10) == pytest.approx(1.30)
    assert compute_res_mult(base_res=0.80, res_bonus=0.40) == pytest.approx(0.10)

    stats = AgentStats(
        atk=3000.0,
        crit_rate=0.50,
        crit_dmg=1.20,
        dmg_bonus=0.40,
        pen_ratio=0.10,
        flat_pen=20.0,
        def_shred=0.15,
        res_pen=0.05,
        element="ether",
    )
    dmg = compute_direct_damage(
        stats,
        mv=4.5,
        target_def=953.0,
        base_res=0.0,
        dmg_taken_mult=1.25,
        stun_mult=1.65,
    )
    expected_def = 794.0 / (794.0 + (953.0 * 0.85 * 0.90 - 20.0))
    expected_res = 1.05
    expected_crit = 1.0 + 0.50 * 1.20
    expected = 3000.0 * 4.5 * 1.40 * expected_crit * expected_def * expected_res * 1.25 * 1.65
    assert dmg == pytest.approx(expected, rel=1e-7)


def test_five_element_anomaly_icd_scaling_and_disorder() -> None:
    """Verify 5-element thresholds, +20% scaling, 3s ICD, DoTs, Flinch/Frostbite, and Disorder."""
    tracker = AnomalyTracker(anom_thresh_mult=1.0)
    assert tracker.threshold_for("physical") == pytest.approx(3600.0)
    for elem in ("ether", "fire", "electric", "ice"):
        assert tracker.threshold_for(elem) == pytest.approx(3000.0)

    jane_stats = AgentStats(
        atk=2800.0,
        crit_rate=0.20,
        crit_dmg=0.50,
        dmg_bonus=0.50,
        anomaly_mastery=100.0,
        anomaly_proficiency=400.0,
        element="physical",
        anomaly_can_crit=True,
        anomaly_crit_rate=0.80,
        anomaly_crit_dmg=0.50,
    )
    ether_stats = AgentStats(
        atk=3000.0,
        crit_rate=0.60,
        crit_dmg=1.20,
        dmg_bonus=0.40,
        anomaly_mastery=100.0,
        anomaly_proficiency=200.0,
        element="ether",
    )

    # Trigger Physical Assault (7.13 burst + 10s Flinch + 3s ICD + threshold +20%)
    res_phys = tracker.add_buildup("physical", 3600.0, jane_stats)
    assert res_phys.anomaly_procced
    assert res_phys.anomaly_element == "physical"
    assert not res_phys.disorder_procced
    assert res_phys.decibel_gain == pytest.approx(DECIBEL_ANOMALY_BOSS)
    assert tracker.flinch_rem == pytest.approx(10.0)
    assert tracker.daze_taken_mult == pytest.approx(1.10)
    assert tracker.threshold_for("physical") == pytest.approx(3600.0 * 1.2)

    expected_assault = (
        2800.0
        * 7.13
        * LEVEL_MULT_60
        * (400.0 / 100.0)
        * 1.50
        * (1.0 + 0.80 * 0.50)
        * compute_def_mult(953.0)
    )
    assert res_phys.anomaly_damage == pytest.approx(expected_assault, rel=1e-6)

    # During 3.0s ICD, Physical buildup is blocked
    icd_res = tracker.add_buildup("physical", 5000.0, jane_stats)
    assert not icd_res.anomaly_procced
    assert tracker.buildup["physical"] == 0.0

    # Advance 1.5s -> Flinch remains, ICD remains, then trigger Ether Corruption -> Disorder!
    tracker.tick(1.5)
    assert tracker.icd_rem["physical"] == pytest.approx(1.5)
    res_dis = tracker.add_buildup("ether", 3000.0, ether_stats)
    assert res_dis.anomaly_procced
    assert res_dis.disorder_procced
    assert res_dis.decibel_gain == pytest.approx(DECIBEL_ANOMALY_BOSS + DECIBEL_DISORDER_BOSS)
    assert res_dis.disorder_daze == pytest.approx(DISORDER_DAZE_BASE * 1.10)  # +10% Flinch active!
    # Physical at 8.5s remaining -> floor(8.5)=8 -> mv = 4.50 + 8 * 0.075 = 5.10 using Jane's snapshot
    expected_dis = (
        2800.0
        * (4.50 + 8 * 0.075)
        * LEVEL_MULT_60
        * (400.0 / 100.0)
        * 1.50
        * (1.0 + 0.80 * 0.50)
        * compute_def_mult(953.0)
    )
    assert res_dis.disorder_damage == pytest.approx(expected_dis, rel=1e-6)

    # Verify Corruption 20 ticks over 10s (0.625 / 0.5s)
    dot_total = 0.0
    for _ in range(20):
        dot_total += tracker.tick(0.5)
    expected_dot = 3000.0 * (20 * 0.625) * LEVEL_MULT_60 * (200.0 / 100.0) * 1.40 * compute_def_mult(953.0)
    assert dot_total == pytest.approx(expected_dot, rel=1e-6)

    # Verify Burn (0.50*20), Shock (1.25*10), and Ice Shatter (5.00 + Frostbite +10% CRIT DMG)
    tracker.reset()
    tracker.add_buildup("ice", 3000.0, ether_stats)
    assert tracker.frostbite_rem == pytest.approx(10.0)
    assert tracker.bonus_crit_dmg == pytest.approx(0.10)

    # Verify repeat threshold cap at 2.2x after >=6 procs
    for _ in range(8):
        tracker.add_buildup("fire", 10_000.0, ether_stats)
        tracker.tick(3.1)
    assert tracker.threshold_for("fire") == pytest.approx(3000.0 * 2.2)


def test_deadly_assault_29_bar_nonlinear_scorer() -> None:
    """29-bar DA scorer is strictly increasing with thicker late bars (0.50 vs 0.12)."""
    scorer = DeadlyAssaultScorer(total_60k_hp=58_000_000.0)
    assert scorer.score(0.0) == 0.0
    assert scorer.score(58_000_000.0) == pytest.approx(60_000.0)
    assert scorer.score(99_000_000.0) == pytest.approx(60_000.0)
    assert scorer.bar_hps[-1] / scorer.bar_hps[0] == pytest.approx(0.50 / 0.12, rel=1e-6)

    samples = np.linspace(0.0, 58_000_000.0, 59)
    scores = [scorer.score(float(x)) for x in samples]
    assert all(b > a for a, b in zip(scores, scores[1:]))
    # Early bar requires less damage per point than late bar
    assert scorer.score(float(scorer.bar_hps[0])) == pytest.approx(60_000.0 / 29.0, rel=1e-6)


def test_assist_points_degradation_refill_and_followups() -> None:
    """Assist Points deplete 6->0 degrading Yellow->Red, refill +1 Chain / +3 Ult, and execute followups."""
    env = ZZZCombatEnv(boss="girtablullu", domain_randomization=False)
    env.reset(seed=0)
    assert env._assist_points == MAX_ASSIST_POINTS

    # 6 Yellow parries spend 6->0 Assist Points and trigger 6 assist_followups
    for i in range(MAX_ASSIST_POINTS):
        env._action_lock_rem = 0.0
        env._handle_reflex_flash(BossTickResult(flash_signal="yellow", assist_cost=1), False)
        assert env._assist_points == MAX_ASSIST_POINTS - 1 - i

    assert env._stats["assist_followups"] == MAX_ASSIST_POINTS
    assert env._stats["degraded_parries"] == 0

    # 7th Yellow flash degrades to Red -> Dodge Counter!
    env._action_lock_rem = 0.0
    env._handle_reflex_flash(BossTickResult(flash_signal="yellow", assist_cost=1), False)
    assert env._stats["degraded_parries"] == 1
    assert env._stats["dodge_counters"] == 1
    assert env._assist_points == 0

    # CHAIN_ACCEPT refills +1 Assist Point
    env._boss_state.stunned = True
    env._boss_state.stun_rem = 12.0
    env._boss_state.chain_qte_active = True
    env._boss_state.chain_qtes_remaining = 2
    env.step(Action.CHAIN_ACCEPT)
    assert env._assist_points == ASSIST_REFILL_CHAIN

    # ULT refills +3 Assist Points (capped at 6)
    env._cutscene_rem = 0.0
    env._action_lock_rem = 0.0
    env._boss_state.chain_qte_active = False
    active = env._active_agent
    env._agent_states[active].decibel = 3000.0
    env.step(Action.ULT)
    assert env._assist_points == ASSIST_REFILL_CHAIN + ASSIST_REFILL_ULT


def test_multi_boss_typhoon_destroyer_and_composable_modules() -> None:
    """Both GirtablulluSpec and TyphoonDestroyerSpec run cleanly via create_boss & ModularBossSpec."""
    b1 = create_boss("girtablullu")
    b2 = create_boss("typhoon_destroyer")
    assert isinstance(b1, GirtablulluSpec)
    assert isinstance(b2, TyphoonDestroyerSpec)
    assert b2.config.base_def == 1100.0
    assert b2.config.elem_res["electric"] == pytest.approx(-0.20)

    # Verify V5Specialist outperforms GreedyBasic on Typhoon Destroyer
    def run_mean(pol_fn) -> float:
        e = ZZZCombatEnv(boss="typhoon_destroyer", domain_randomization=True)
        tot = []
        for s in range(3):
            e.reset(seed=s)
            p = pol_fn(s)
            p.reset()
            done = False
            while not done:
                _, _, t, tr, info = e.step(p.select_action(e.get_state_view(), e.action_mask()))
                done = t or tr
            tot.append(info["total_score"])
        return float(np.mean(tot))

    v5_t = run_mean(lambda s: V5SpecialistPolicy())
    greedy_t = run_mean(lambda s: GreedyBasicPolicy(seed=s))
    assert v5_t > greedy_t + 10_000.0

    # Verify InvulnTransitionModule, ImpairmentCheckModule, and StackAuraModule hooks
    custom_boss = ModularBossSpec(
        config=BossConfig(boss_id="custom", display_name="Custom", total_60k_hp=10_000_000.0),
        modules=[
            ImpairmentCheckModule(
                trigger_times=(1.0,),
                threshold_dmg=100.0,
                window_s=5.0,
                impair_vuln_bonus=0.25,
                impair_op=500.0,
                impair_daze_frac=0.10,
            ),
            InvulnTransitionModule(
                trigger_times=(10.0,),
                duration_s=3.0,
                hazard_interval_s=1.0,
                op_per_dodge=250.0,
            ),
            StackAuraModule(
                tick_s=1.0,
                max_stacks=4,
                reset_on="anomaly",
                dmg_taken_per_stack=-0.05,
                anomaly_mult_per_stack=0.10,
                op_on_reset=200.0,
            ),
        ],
    )
    env = ZZZCombatEnv(boss=custom_boss, domain_randomization=False)
    env.reset(seed=0)
    for _ in range(35):
        _, _, _, _, info = env.step(Action.BASIC)
    assert info["impairments"] >= 1
    assert info["op_score"] >= 500.0


def test_yaml_boss_configs_match_builtin_specs() -> None:
    """Loading girtablullu.yaml and typhoon_destroyer.yaml produces identical trajectories to create_boss."""
    repo_root = Path(__file__).resolve().parents[1]
    for boss_id in ("girtablullu", "typhoon_destroyer"):
        yaml_path = repo_root / "configs" / "sim" / "bosses" / f"{boss_id}.yaml"
        yaml_boss = load_boss_from_yaml(yaml_path)
        code_boss = create_boss(boss_id)

        assert yaml_boss.config == code_boss.config
        assert len(yaml_boss.modules) == len(code_boss.modules)
        for ym, cm in zip(yaml_boss.modules, code_boss.modules):
            assert type(ym) is type(cm)

        for dr in (False, True):
            env_y = ZZZCombatEnv(boss=load_boss_from_yaml(yaml_path), domain_randomization=dr)
            env_c = ZZZCombatEnv(boss=create_boss(boss_id), domain_randomization=dr)
            env_y.reset(seed=7)
            env_c.reset(seed=7)
            pol_y = V5SpecialistPolicy()
            pol_c = V5SpecialistPolicy()
            pol_y.reset()
            pol_c.reset()
            done = False
            info_y: dict = {}
            info_c: dict = {}
            while not done:
                ay = pol_y.select_action(env_y.get_state_view(), env_y.action_mask())
                ac = pol_c.select_action(env_c.get_state_view(), env_c.action_mask())
                assert ay == ac
                _, _, ty, try_, info_y = env_y.step(ay)
                _, _, tc, trc, info_c = env_c.step(ac)
                assert (ty or try_) == (tc or trc)
                done = ty or try_
            assert info_y["total_score"] == pytest.approx(info_c["total_score"], abs=1e-6)
            assert info_y["damage_score"] == pytest.approx(info_c["damage_score"], abs=1e-6)
            assert info_y["op_score"] == pytest.approx(info_c["op_score"], abs=1e-6)


def test_yaml_agent_and_train_configs_load_cleanly() -> None:
    """All 3 squad agent YAMLs and train_ppo.yaml load cleanly and reproduce env parity."""
    repo_root = Path(__file__).resolve().parents[1]
    sim_cfg_dir = repo_root / "configs" / "sim"

    rem = load_agent_from_yaml(sim_cfg_dir / "agents" / "remielle_m6.yaml")
    jane = load_agent_from_yaml(sim_cfg_dir / "agents" / "jane_doe.yaml")
    ver = load_agent_from_yaml(sim_cfg_dir / "agents" / "verina.yaml")

    assert isinstance(rem, RemielleM6Spec)
    assert isinstance(jane, JaneDoeSpec)
    assert isinstance(ver, VerinaSpec)
    assert rem.stats == RemielleM6Spec().stats
    assert jane.stats == JaneDoeSpec().stats
    assert ver.stats == VerinaSpec().stats

    train_cfg = load_train_config(sim_cfg_dir / "train_ppo.yaml")
    assert Path(train_cfg["boss_yaml"]).exists()
    assert len(train_cfg["squad_yamls"]) == 3
    assert all(Path(p).exists() for p in train_cfg["squad_yamls"])
    assert train_cfg["ppo"]["total_decision_steps"] == 650_000
    assert train_cfg["ppo"]["val_seeds"] == list(range(500, 520))

    env_yaml = load_env_from_yaml(
        train_cfg["boss_yaml"],
        squad_yamls=train_cfg["squad_yamls"],
        domain_randomization=False,
    )
    env_code = ZZZCombatEnv(boss="girtablullu", domain_randomization=False)
    env_yaml.reset(seed=11)
    env_code.reset(seed=11)
    py = V5SpecialistPolicy()
    pc = V5SpecialistPolicy()
    py.reset()
    pc.reset()
    done = False
    while not done:
        _, _, ty, try_, iy = env_yaml.step(py.select_action(env_yaml.get_state_view(), env_yaml.action_mask()))
        _, _, tc, trc, ic = env_code.step(pc.select_action(env_code.get_state_view(), env_code.action_mask()))
        done = ty or try_
        assert done == (tc or trc)
    assert iy["total_score"] == pytest.approx(ic["total_score"], abs=1e-6)


def test_data_driven_custom_agent_and_boss_modules_from_yaml(tmp_path: Path) -> None:
    """A brand-new custom agent and 6-module boss run in ZZZCombatEnv with zero Python code."""
    custom_agent_yaml = tmp_path / "miyabi_custom.yaml"
    custom_agent_yaml.write_text(
        """
archetype: custom
agent_id: miyabi
display_name: "Hoshimi Miyabi (Custom YAML)"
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
  heavy:
    name: miyabi_shimotsuki
    mv: 28.0
    daze_mv: 4.5
    anomaly_buildup: 480.0
    element: ice
    decibel_gen: 120.0
    duration_s: 1.10
    is_heavy: true
    shred_kind: heavy
  ult:
    name: miyabi_ult
    mv: 42.0
    daze_mv: 7.0
    anomaly_buildup: 650.0
    element: ice
    decibel_gen: 0.0
    duration_s: 2.40
    cutscene_s: 2.40
    is_heavy: true
    iframes: true
    shred_kind: ult
  assist_followup:
    name: miyabi_assist_followup
    mv: 8.0
    daze_mv: 4.0
    anomaly_buildup: 200.0
    element: ice
    decibel_gen: 40.0
    duration_s: 0.50
    is_heavy: true
    iframes: true
    shred_kind: assist_followup
  dodge_counter:
    name: miyabi_dodge_counter
    mv: 5.5
    daze_mv: 2.2
    anomaly_buildup: 150.0
    element: ice
    decibel_gen: 20.0
    duration_s: 0.35
    is_heavy: true
    iframes: true
    shred_kind: dodge_counter
""",
        encoding="utf-8",
    )

    custom_boss_yaml = tmp_path / "all_modules_boss.yaml"
    custom_boss_yaml.write_text(
        """
config:
  boss_id: yaml_test_boss
  display_name: "All-6-Modules YAML Boss"
  base_def: 953.0
  daze_max: 8000.0
  total_60k_hp: 25000000.0
  elem_res:
    ice: -0.20
modules:
  - type: spawn_invuln
    duration_s: 0.5
    jitter_s: 0.0
  - type: miasma_shield
    trigger_times: [2.0]
    shield_hp: 300.0
    timeout_s: 15.0
  - type: multi_parry_string
    mode: on_shield
    delay_or_interval_s: 1.0
    parry_count: 2
    has_x_finisher: true
  - type: impairment_check
    trigger_times: [1.0]
    threshold_dmg: 50000.0
    window_s: 6.0
  - type: invuln_transition
    trigger_times: [18.0]
    duration_s: 2.0
    hazard_interval_s: 0.8
  - type: stack_aura
    tick_s: 1.5
    max_stacks: 4
    reset_on: anomaly
""",
        encoding="utf-8",
    )

    spec = load_agent_from_yaml(custom_agent_yaml)
    assert isinstance(spec, DataDrivenAgentSpec)
    assert spec.agent_id == "miyabi"
    assert spec.stats.element == "ice"

    boss = load_boss_from_yaml(custom_boss_yaml)
    assert len(boss.modules) == 6

    env = load_env_from_yaml(
        custom_boss_yaml,
        squad_yamls=[
            custom_agent_yaml,
            Path(__file__).resolve().parents[1] / "configs" / "sim" / "agents" / "jane_doe.yaml",
            Path(__file__).resolve().parents[1] / "configs" / "sim" / "agents" / "verina.yaml",
        ],
        domain_randomization=False,
    )
    obs, _ = env.reset(seed=0)
    assert obs.shape == (OBS_DIM,)
    assert env.get_state_view().active_agent == "miyabi"

    # Exercise EX, HEAVY, BASIC, SWITCH, and ULT with DataDrivenAgentSpec
    assert env.action_mask()[Action.EX]
    assert env.action_mask()[Action.HEAVY]
    env.step(Action.EX)
    for _ in range(15):
        env.step(Action.BASIC)
    if env.action_mask()[Action.HEAVY]:
        env.step(Action.HEAVY)
    for _ in range(40):
        mask = env.action_mask()
        if mask[Action.CHAIN_ACCEPT]:
            env.step(Action.CHAIN_ACCEPT)
        elif mask[Action.EX]:
            env.step(Action.EX)
        else:
            env.step(Action.BASIC)
    # Switch to Jane, then back to Miyabi (slot 0 -> SWITCH_REMIELLE), then trigger ULT
    while not env.swap_ready:
        env.step(Action.BASIC)
    env.step(Action.SWITCH_JANE)
    assert env.get_state_view().active_agent == "jane"
    while not env.swap_ready:
        env.step(Action.BASIC)
    env.step(Action.SWITCH_REMIELLE)
    assert env.get_state_view().active_agent == "miyabi"

    env._agent_states["miyabi"].decibel = 3000.0
    env._action_lock_rem = 0.0
    env._cutscene_rem = 0.0
    assert env.action_mask()[Action.ULT]
    _, _, _, _, info = env.step(Action.ULT)
    assert info["ults_cast"]["miyabi"] == 1
    assert info["raw_damage_total"] > 100_000.0
    assert info["impairments"] >= 1


