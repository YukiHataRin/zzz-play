"""``zzz-combat`` 命令列介面（台灣繁體中文）。"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

from zzz_combat.controller import MockBackend, WindowsBackend
from zzz_combat.engine import CombatEngine
from zzz_combat.presets import list_presets, load_preset
from zzz_combat.vision import analyze_frame, load_frame_from_image


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_error(message: str, as_json: bool) -> int:
    if as_json:
        _print_json({"error": message})
    else:
        print(f"錯誤：{message}", file=sys.stderr)
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zzz-combat",
        description="絕區零（Zenless Zone Zero）輕量級純視覺自動戰鬥工具（無 ML 模型、無記憶體讀寫）",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="子指令")

    p_run = sub.add_parser("run", help="啟動即時自動戰鬥迴圈")
    p_run.add_argument(
        "--preset",
        default="universal",
        help="預設檔名稱或 YAML／JSON 檔案路徑（預設：universal）",
    )
    p_run.add_argument(
        "--max-seconds",
        type=float,
        default=60.0,
        help="最長執行秒數（預設：60.0）",
    )
    p_run.add_argument(
        "--tick-hz",
        type=float,
        default=20.0,
        help="迴圈更新頻率 Hz（預設：20.0）",
    )
    p_run.add_argument(
        "--failsafe-px",
        type=int,
        default=10,
        help="左上角游標緊急中止閾值像素（預設：10）",
    )
    p_run.add_argument(
        "--dry-run",
        action="store_true",
        help="使用 MockBackend 執行模擬戰鬥（不需開啟遊戲視窗）",
    )
    p_run.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")

    p_list = sub.add_parser("list-presets", help="列出所有內建戰鬥預設檔")
    p_list.add_argument("--json", action="store_true", help="以 JSON 格式輸出")

    p_dry = sub.add_parser(
        "dry-run", help="於 MockBackend 模擬指定秒數的戰鬥迴圈（不需遊戲視窗）"
    )
    p_dry.add_argument(
        "--preset",
        default="universal",
        help="預設檔名稱或 YAML／JSON 檔案路徑（預設：universal）",
    )
    p_dry.add_argument(
        "--seconds",
        type=float,
        default=3.0,
        help="模擬執行秒數（預設：3.0）",
    )
    p_dry.add_argument(
        "--tick-hz",
        type=float,
        default=20.0,
        help="模擬迴圈更新頻率 Hz（預設：20.0）",
    )
    p_dry.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")

    p_img = sub.add_parser(
        "analyze-image", help="對本機截圖（PNG／JPG）執行離線視覺偵測與除錯"
    )
    p_img.add_argument("path", help="截圖檔案路徑")
    p_img.add_argument("--json", action="store_true", help="以 JSON 格式輸出分析結果")

    return parser


def _cmd_list_presets(args: argparse.Namespace) -> int:
    presets = list_presets()
    if args.json:
        _print_json({"presets": [p.to_dict() for p in presets]})
        return 0

    print("內建戰鬥預設檔：")
    for p in presets:
        print(f"  - {p.name}: {p.description}")
    return 0


def _format_combat_result(data: dict[str, Any]) -> str:
    lines = [
        f"狀態：{data['status']}（預設檔：{data['preset']}）",
        f"耗時：{data['elapsed_sec']}s / ticks={data['ticks']}",
        (
            f"動作統計：普攻={data['attacks']} 招架={data['parries']} 閃避={data['dodges']} "
            f"連攜={data['chains']} 強化特技={data['ex_specials']} 終結技={data['ultimates']} "
            f"切人={data['switches']}"
        ),
    ]
    if data["notes"]:
        lines.append("備註：" + "；".join(data["notes"]))
    return "\n".join(lines)


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        preset = load_preset(args.preset)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _print_error(str(exc), args.json)

    try:
        if args.dry_run:
            backend = MockBackend()
            engine = CombatEngine(
                input_backend=backend,
                capture_backend=backend,
                preset=preset,
                tick_hz=args.tick_hz,
                max_seconds=args.max_seconds,
                failsafe_px=args.failsafe_px,
                dry_run=True,
            )
        else:
            backend_win = WindowsBackend()
            engine = CombatEngine(
                input_backend=backend_win,
                capture_backend=backend_win,
                preset=preset,
                tick_hz=args.tick_hz,
                max_seconds=args.max_seconds,
                failsafe_px=args.failsafe_px,
                dry_run=False,
            )
    except (RuntimeError, ValueError) as exc:
        return _print_error(str(exc), args.json)

    result = engine.run().to_dict()
    if args.json:
        _print_json(result)
    else:
        print(_format_combat_result(result))
    return 0


def _cmd_dry_run(args: argparse.Namespace) -> int:
    try:
        preset = load_preset(args.preset)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _print_error(str(exc), args.json)

    try:
        backend = MockBackend()
        engine = CombatEngine(
            input_backend=backend,
            capture_backend=backend,
            preset=preset,
            tick_hz=args.tick_hz,
            max_seconds=args.seconds,
            dry_run=True,
        )
    except ValueError as exc:
        return _print_error(str(exc), args.json)

    result = engine.run().to_dict()
    if args.json:
        _print_json(result)
    else:
        print(_format_combat_result(result))
    return 0


def _cmd_analyze_image(args: argparse.Namespace) -> int:
    try:
        frame = load_frame_from_image(args.path)
        analysis = analyze_frame(frame)
    except Exception as exc:
        return _print_error(str(exc), args.json)

    if args.json:
        _print_json(analysis)
    else:
        print(f"影像尺寸：{analysis['frame_size']['width']}x{analysis['frame_size']['height']}")
        print(f"主要訊號：{analysis['primary_signal']}（信心度：{analysis['confidence']}）")
        print(
            f"閃光：signal={analysis['flash']['signal']} "
            f"yellow_px={analysis['flash']['yellow_pixels']} "
            f"red_px={analysis['flash']['red_pixels']}"
        )
        print(
            f"連攜技：detected={analysis['chain_attack']['detected']} "
            f"run={analysis['chain_attack']['longest_run_px']}/{analysis['chain_attack']['required_run_px']}px "
            f"blocked_all_red={analysis['chain_attack']['blocked_by_all_red']}"
        )
        print(
            f"戰鬥結束：signal={analysis['battle_end']['signal']} "
            f"source={analysis['battle_end']['source']}"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "list-presets":
        return _cmd_list_presets(args)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "dry-run":
        return _cmd_dry_run(args)
    if args.command == "analyze-image":
        return _cmd_analyze_image(args)
    return _print_error(f"未知子指令：{args.command}", False)


if __name__ == "__main__":
    raise SystemExit(main())
