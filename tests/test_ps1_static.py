"""Static verification tests for zzz_ui.ps1 (pure Python stdlib + pytest)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PS1_PATH = ROOT / "zzz_ui.ps1"

UTF8_BOM = b"\xef\xbb\xbf"

FORBIDDEN_PATTERNS = [
    r"ReadProcessMemory",
    r"WriteProcessMemory",
    r"OpenProcess",
    r"VirtualAlloc",
    r"CreateRemoteThread",
    r"dismantle",
    r"拆解",
    r"菲林",
]

MAINLAND_TERMS = [
    "程序",
    "數據",
    "文件",
    "界面",
    "線程",
    "默認",
    "支持",
]

EXPECTED_GROUPS = [
    "common",
    "compendium",
    "daily",
    "combat_sim",
    "routine_cleanup",
    "expert_challenge",
    "notorious_hunt",
    "disc",
    "hollow",
]

EXPECTED_DIRECT_KEYS = [
    "f1",
    "f2",
    "f3",
    "f4",
    "m",
    "b",
    "c",
    "j",
    "r",
    "esc",
    "space",
    "e",
    "q",
    "f",
    "shift",
    "tab",
    "1",
    "2",
    "3",
]

EXPECTED_COMPOSITE_AND_GENERIC = [
    "info",
    "list",
    "capture",
    "overlay",
    "scan-discs",
    "mark-discs",
    "claim-errands",
    "walk-engage",
    "combat-burst",
    "close-game",
    "key",
    "hold-w",
    "rclick",
    "mclick",
    "scroll",
    "click",
    "drag",
]


def _read_text() -> str:
    raw = PS1_PATH.read_bytes()
    assert raw.startswith(UTF8_BOM), "zzz_ui.ps1 must start with UTF-8 BOM"
    return raw.decode("utf-8-sig")


def _extract_ordered_block(text: str, var_name: str) -> str:
    pattern = re.compile(
        rf"\${re.escape(var_name)}\s*=\s*\[ordered\]@\{{(.*?)^\}}",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    assert match is not None, f"Could not locate ${var_name} = [ordered]@{{...}} block"
    return match.group(1)


def _strip_ps_comments_and_strings(text: str) -> str:
    """Remove PowerShell comments, block comments, here-strings, and quoted strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        # Block comment <# ... #>
        if ch == "<" and nxt == "#":
            end = text.find("#>", i + 2)
            i = n if end == -1 else end + 2
            continue

        # Here-string @" ... "@ or @' ... '@
        if ch == "@" and nxt in ('"', "'") and (i + 2 < n and text[i + 2] in ("\r", "\n")):
            quote = nxt
            terminator = f"{quote}@"
            i += 2
            while i < n:
                if text[i] in ("\r", "\n"):
                    j = i + 1
                    if text[i] == "\r" and j < n and text[j] == "\n":
                        j += 1
                    if text.startswith(terminator, j):
                        i = j + 2
                        break
                i += 1
            continue

        # Single-line comment #
        if ch == "#":
            while i < n and text[i] != "\n":
                i += 1
            continue

        # Single-quoted string '...'
        if ch == "'":
            i += 1
            while i < n:
                if text[i] == "'":
                    if i + 1 < n and text[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue

        # Double-quoted string "..."
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == "`" and i + 1 < n:
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _extract_switch_cases(text: str) -> set[str]:
    marker = "switch ($actionLower) {"
    start = text.find(marker)
    assert start != -1, "Could not locate switch ($actionLower) block"

    depth = 0
    end = -1
    i = text.index("{", start)
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
        i += 1
    assert end != -1, "Unclosed switch ($actionLower) block"

    block = text[start:end]
    # Top-level case labels sit at 4-space indentation inside the switch block
    return set(re.findall(r'^    "([^"]+)"\s*\{', block, flags=re.MULTILINE))


def test_utf8_bom_present() -> None:
    raw = PS1_PATH.read_bytes()
    assert raw.startswith(UTF8_BOM), "zzz_ui.ps1 must be encoded as UTF-8 with BOM"
    # Verify body decodes cleanly as UTF-8
    raw.decode("utf-8-sig")


def test_balanced_braces_and_parens() -> None:
    text = _read_text()
    stripped = _strip_ps_comments_and_strings(text)
    pairs = {"{": "}", "(": ")"}
    closing = {"}": "{", ")": "("}
    stack: list[str] = []
    for ch in stripped:
        if ch in pairs:
            stack.append(ch)
        elif ch in closing:
            assert stack and stack[-1] == closing[ch], f"Unmatched '{ch}' in zzz_ui.ps1"
            stack.pop()
    assert not stack, f"Unclosed delimiters in zzz_ui.ps1: {stack}"


def test_actions_valid_unique_and_grouped() -> None:
    text = _read_text()
    actions_block = _extract_ordered_block(text, "Actions")
    groups_block = _extract_ordered_block(text, "ActionGroups")

    action_entries = re.findall(
        r'^\s*"([^"]+)"\s*=\s*@\(([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\)',
        actions_block,
        flags=re.MULTILINE,
    )
    assert len(action_entries) >= 90, f"Expected >= 90 actions, found {len(action_entries)}"

    seen_actions: set[str] = set()
    for name, rx_s, ry_s in action_entries:
        assert name not in seen_actions, f"Duplicate action key: {name}"
        seen_actions.add(name)
        rx = float(rx_s)
        ry = float(ry_s)
        assert 0.0 <= rx <= 1.0, f"Action '{name}' rx out of range: {rx}"
        assert 0.0 <= ry <= 1.0, f"Action '{name}' ry out of range: {ry}"

    # Ensure every quoted key line in $Actions parsed as a valid @(rx, ry) tuple
    raw_action_keys = re.findall(r'^\s*"([^"]+)"\s*=', actions_block, flags=re.MULTILINE)
    assert len(raw_action_keys) == len(action_entries), (
        f"Some $Actions entries failed tuple validation: "
        f"{set(raw_action_keys) - seen_actions}"
    )

    group_entries = re.findall(
        r'^\s*"([^"]+)"\s*=\s*"([^"]+)"',
        groups_block,
        flags=re.MULTILINE,
    )
    seen_group_keys: set[str] = set()
    group_map: dict[str, str] = {}
    for name, grp in group_entries:
        assert name not in seen_group_keys, f"Duplicate $ActionGroups key: {name}"
        seen_group_keys.add(name)
        group_map[name] = grp

    assert seen_actions == seen_group_keys, (
        f"Mismatch between $Actions and $ActionGroups: "
        f"only_in_actions={seen_actions - seen_group_keys}, "
        f"only_in_groups={seen_group_keys - seen_actions}"
    )

    used_groups = set(group_map.values())
    assert used_groups == set(EXPECTED_GROUPS), (
        f"Unexpected group set: {used_groups} vs {set(EXPECTED_GROUPS)}"
    )


def test_disc_crop_rect_valid() -> None:
    text = _read_text()
    match = re.search(
        r"\$DiscCropRect\s*=\s*@\(([0-9.]+),\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+)\)",
        text,
    )
    assert match is not None, "Missing $DiscCropRect definition"
    rx, ry, rw, rh = (float(match.group(i)) for i in range(1, 5))
    assert 0.0 <= rx < 1.0 and 0.0 <= ry < 1.0
    assert 0.0 < rw <= 1.0 and 0.0 < rh <= 1.0
    assert rx + rw <= 1.0001 and ry + rh <= 1.0001


def test_scan_codes_valid_hex() -> None:
    text = _read_text()
    block = _extract_ordered_block(text, "ScanCodes")
    entries = re.findall(
        r'^\s*"([^"]+)"\s*=\s*(0x[0-9A-Fa-f]{2})\b',
        block,
        flags=re.MULTILINE,
    )
    raw_keys = re.findall(r'^\s*"([^"]+)"\s*=', block, flags=re.MULTILINE)
    assert len(entries) == len(raw_keys), "Every $ScanCodes entry must be valid hex 0xXX"

    scan_map = dict(entries)
    for k in EXPECTED_DIRECT_KEYS:
        if k.isdigit() or k in ("f1", "f2", "f3", "f4", "m", "b", "c", "j", "r", "esc", "space", "e", "q", "f", "shift", "tab"):
            assert k in scan_map, f"Missing scan code for '{k}'"
    for move_key in ("w", "a", "s", "d"):
        assert move_key in scan_map, f"Missing movement scan code for '{move_key}'"
    for name, val in entries:
        code = int(val, 16)
        assert 0x01 <= code <= 0xFF, f"Scan code for '{name}' out of byte range: {val}"


def test_documented_commands_handled_in_switch() -> None:
    text = _read_text()
    cases = _extract_switch_cases(text)

    # list / info / close-game are handled directly before switch
    for pre_handled in ("list", "info", "close-game"):
        assert f'$Action -eq "{pre_handled}"' in text, (
            f"Pre-switch handler missing for '{pre_handled}'"
        )

    for key in EXPECTED_DIRECT_KEYS:
        assert key in cases, f"Direct key action '{key}' missing in switch block"

    for cmd in EXPECTED_COMPOSITE_AND_GENERIC:
        if cmd in ("list", "info", "close-game"):
            continue
        assert cmd in cases, f"Command '{cmd}' missing in switch block"

    # Verify every command printed in list help text is actually handled
    list_section = text.split('Write-Output "Direct key actions', 1)[1].split("exit 0", 1)[0]
    help_cmds = re.findall(r'Write-Output\s+"  ([a-z0-9-]+)(?:\s|<)', list_section)
    for cmd in help_cmds:
        if cmd in ("f1", "list", "info", "close-game"):
            continue
        assert cmd in cases, f"Help-documented command '{cmd}' not handled in switch"


def test_no_forbidden_patterns() -> None:
    text = _read_text()
    for pat in FORBIDDEN_PATTERNS:
        found = re.findall(pat, text, flags=re.IGNORECASE)
        assert not found, f"Forbidden pattern '{pat}' found in zzz_ui.ps1: {found}"


def test_no_mainland_chinese_terms() -> None:
    text = _read_text()
    for term in MAINLAND_TERMS:
        assert term not in text, f"Mainland Chinese term '{term}' found in zzz_ui.ps1"


if __name__ == "__main__":
    checks = [
        test_utf8_bom_present,
        test_balanced_braces_and_parens,
        test_actions_valid_unique_and_grouped,
        test_disc_crop_rect_valid,
        test_scan_codes_valid_hex,
        test_documented_commands_handled_in_switch,
        test_no_forbidden_patterns,
        test_no_mainland_chinese_terms,
    ]
    for fn in checks:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"All {len(checks)} static checks passed.")
