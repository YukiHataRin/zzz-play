"""zzz-combat CLI 單元測試。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from zzz_combat.cli import main

EXPECTED_RESULT_KEYS = {
    "status",
    "elapsed_sec",
    "ticks",
    "dodges",
    "parries",
    "chains",
    "ultimates",
    "ex_specials",
    "attacks",
    "switches",
    "preset",
    "notes",
}


def test_cli_list_presets_json(capsys) -> None:
    rc = main(["list-presets", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    names = [p["name"] for p in payload["presets"]]
    assert set(names) == {"universal", "attack-onfield", "anomaly-onfield", "stun-onfield", "remielle-m6"}


def test_cli_dry_run_json(capsys) -> None:
    rc = main(["dry-run", "--preset", "anomaly-onfield", "--seconds", "0.12", "--tick-hz", "20", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload.keys()) == EXPECTED_RESULT_KEYS
    assert payload["preset"] == "anomaly-onfield"
    assert payload["status"] == "timeout"
    assert payload["ticks"] >= 1
    assert payload["attacks"] >= 1


def test_cli_run_dry_run_flag_json(capsys) -> None:
    rc = main(
        [
            "run",
            "--preset",
            "universal",
            "--max-seconds",
            "0.12",
            "--tick-hz",
            "20",
            "--failsafe-px",
            "10",
            "--dry-run",
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload.keys()) == EXPECTED_RESULT_KEYS
    assert payload["preset"] == "universal"


def test_cli_analyze_image_json(tmp_path: Path, capsys) -> None:
    arr = np.full((720, 1280, 3), 20, dtype=np.uint8)
    arr[357:363, 400:880] = (255, 230, 40)
    arr[220:500, 637:643] = (255, 230, 40)
    img_path = tmp_path / "yellow_flash.png"
    Image.fromarray(arr, mode="RGB").save(img_path)

    rc = main(["analyze-image", str(img_path), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["frame_size"] == {"width": 1280, "height": 720}
    assert payload["primary_signal"] == "yellow_flash"
    assert payload["flash"]["signal"] == "yellow_flash"


def test_cli_missing_image_returns_error_json(tmp_path: Path, capsys) -> None:
    rc = main(["analyze-image", str(tmp_path / "nope.png"), "--json"])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert "error" in payload


def test_cli_no_mainland_chinese_terms_in_package() -> None:
    forbidden = ("程序", "數據", "文件", "界面", "線程", "默認", "支持")
    pkg_dir = Path(__file__).resolve().parent.parent / "src" / "zzz_combat"
    for py_file in pkg_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for term in forbidden:
            assert term not in text, f"{py_file.name} 出現非台灣慣用詞：{term}"
