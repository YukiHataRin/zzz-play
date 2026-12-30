"""輸入與螢幕擷取後端抽象層（Mock 與 Windows SendInput/GDI/mss）。

安全規範：
- 絕不使用任何記憶體讀寫 API（無 ``ReadProcessMemory`` / ``WriteProcessMemory``）。
- 僅以 DirectInput 硬體掃描碼（``SendInput`` + ``KEYEVENTF_SCANCODE``）模擬鍵鼠操作。
- ``WindowsBackend`` 於 macOS / Linux 可安全匯入，僅於實例化時檢查平台。
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Callable, Protocol, Sequence

import numpy as np

from zzz_combat.models import Frame

# 對照 docs/reference-research.md §1.2 DirectInput (PS/2 Set 1) 掃描碼表
SCAN_CODES: dict[str, int] = {
    "esc": 0x01,
    "1": 0x02,
    "2": 0x03,
    "3": 0x04,
    "tab": 0x0F,
    "q": 0x10,
    "w": 0x11,
    "e": 0x12,
    "r": 0x13,
    "a": 0x1E,
    "s": 0x1F,
    "d": 0x20,
    "f": 0x21,
    "j": 0x24,
    "shift": 0x2A,
    "c": 0x2E,
    "b": 0x30,
    "m": 0x32,
    "space": 0x39,
    "f1": 0x3B,
    "f2": 0x3C,
    "f3": 0x3D,
    "f4": 0x3E,
}

WINDOW_TITLE_CANDIDATES: tuple[str, ...] = ("ZenlessZoneZero", "絕區零", "绝区零")
PROCESS_NAME_TARGET = "zenlesszonezero.exe"


class InputBackend(Protocol):
    """鍵鼠輸入後端介面。"""

    def focus_window(self) -> bool:
        """將遊戲視窗帶至前景。"""
        ...

    def key_down(self, key: str) -> None:
        """按下指定按鍵（不自動放開）。"""
        ...

    def key_up(self, key: str) -> None:
        """放開指定按鍵。"""
        ...

    def press_key(self, key: str, duration_sec: float = 0.025) -> None:
        """短按指定按鍵。"""
        ...

    def click_mouse(self, button: str = "left", duration_sec: float = 0.025) -> None:
        """點擊滑鼠按鍵（``left`` / ``right`` / ``middle``）。"""
        ...

    def mouse_down(self, button: str = "left") -> None:
        """按下滑鼠按鍵（不自動放開）。"""
        ...

    def mouse_up(self, button: str = "left") -> None:
        """放開滑鼠按鍵。"""
        ...

    def release_all(self) -> None:
        """釋放所有目前長按中的按鍵（切人前必呼叫以避免按鍵衝突）。"""
        ...

    def get_cursor_pos(self) -> tuple[int, int]:
        """取得目前游標螢幕座標 ``(x, y)``，供左上角 failsafe 檢查。"""
        ...


class CaptureBackend(Protocol):
    """遊戲畫面擷取後端介面。"""

    def capture(self) -> Frame:
        """擷取目前遊戲視窗客戶區為 RGB ``uint8`` :class:`Frame`。"""
        ...


@dataclass(frozen=True)
class RecordedAction:
    """``MockBackend`` 記錄的單一動作。"""

    timestamp: float
    kind: str  # "key_down" | "key_up" | "press_key" | "click_mouse" | "release_all" | "focus"
    target: str
    duration_sec: float = 0.0


class MockBackend:
    """用於單元測試與 ``dry-run`` 模式之模擬輸入／擷取後端。"""

    def __init__(
        self,
        frames: Sequence[Frame] | Callable[[int], Frame] | None = None,
        cursor_pos: tuple[int, int] = (500, 500),
        default_size: tuple[int, int] = (1280, 720),
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._frames_seq = list(frames) if isinstance(frames, Sequence) else None
        self._frames_fn = frames if callable(frames) else None
        self._frame_idx = 0
        self._cursor_pos = cursor_pos
        self._default_size = default_size
        self._time_fn = time_fn
        self.held_keys: set[str] = set()
        self.held_mouse_buttons: set[str] = set()
        self.actions: list[RecordedAction] = []
        self._blank = np.zeros((default_size[1], default_size[0], 3), dtype=np.uint8)

    def set_cursor_pos(self, x: int, y: int) -> None:
        self._cursor_pos = (x, y)

    def focus_window(self) -> bool:
        self.actions.append(RecordedAction(self._time_fn(), "focus", "mock"))
        return True

    def key_down(self, key: str) -> None:
        norm = key.lower()
        self.held_keys.add(norm)
        self.actions.append(RecordedAction(self._time_fn(), "key_down", norm))

    def key_up(self, key: str) -> None:
        norm = key.lower()
        self.held_keys.discard(norm)
        self.actions.append(RecordedAction(self._time_fn(), "key_up", norm))

    def press_key(self, key: str, duration_sec: float = 0.025) -> None:
        norm = key.lower()
        self.actions.append(RecordedAction(self._time_fn(), "press_key", norm, duration_sec))

    def click_mouse(self, button: str = "left", duration_sec: float = 0.025) -> None:
        norm = button.lower()
        self.actions.append(RecordedAction(self._time_fn(), "click_mouse", norm, duration_sec))

    def mouse_down(self, button: str = "left") -> None:
        norm = button.lower()
        self.held_mouse_buttons.add(norm)
        self.actions.append(RecordedAction(self._time_fn(), "mouse_down", norm))

    def mouse_up(self, button: str = "left") -> None:
        norm = button.lower()
        self.held_mouse_buttons.discard(norm)
        self.actions.append(RecordedAction(self._time_fn(), "mouse_up", norm))

    def release_all(self) -> None:
        self.held_keys.clear()
        self.held_mouse_buttons.clear()
        self.actions.append(RecordedAction(self._time_fn(), "release_all", "all"))

    def get_cursor_pos(self) -> tuple[int, int]:
        return self._cursor_pos

    def capture(self) -> Frame:
        idx = self._frame_idx
        self._frame_idx += 1
        if self._frames_fn is not None:
            return self._frames_fn(idx)
        if self._frames_seq is not None and idx < len(self._frames_seq):
            return self._frames_seq[idx]
        return Frame(data=self._blank.copy(), timestamp=self._time_fn())


def _is_windows() -> bool:
    return sys.platform == "win32"


class WindowsBackend:
    """Windows 原生後端：Per-Monitor V2 DPI、SendInput 掃描碼與 mss／GDI 擷取。

    於非 Windows 環境可正常匯入模組，僅在建構實例時擲出 ``RuntimeError``。
    """

    def __init__(
        self,
        title_candidates: Sequence[str] = WINDOW_TITLE_CANDIDATES,
        process_name: str = PROCESS_NAME_TARGET,
    ) -> None:
        if not _is_windows():
            raise RuntimeError("WindowsBackend 僅支援 Windows 作業系統；測試請使用 MockBackend 或 --dry-run。")

        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        self._wintypes = wintypes
        self._user32 = ctypes.windll.user32
        self._gdi32 = ctypes.windll.gdi32
        self._kernel32 = ctypes.windll.kernel32
        self._title_candidates = tuple(title_candidates)
        self._process_name = process_name.lower()
        self._held_keys: set[str] = set()
        self._held_mouse_buttons: set[str] = set()
        self._hwnd: int | None = None
        self._mss = None

        self._enable_dpi_awareness()
        self._hwnd = self._find_game_window()
        if not self._hwnd:
            raise RuntimeError(
                f"找不到絕區零遊戲視窗（標題：{', '.join(self._title_candidates)} 或行程：{self._process_name}）"
            )

    def _enable_dpi_awareness(self) -> None:
        try:
            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
            self._user32.SetProcessDpiAwarenessContext(self._ctypes.c_void_p(-4))
        except Exception:
            try:
                self._user32.SetProcessDPIAware()
            except Exception:
                pass

    def _get_process_image_basename(self, pid: int) -> str:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = self._kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        try:
            buf_len = self._wintypes.DWORD(512)
            buf = self._ctypes.create_unicode_buffer(512)
            ok = self._kernel32.QueryFullProcessImageNameW(handle, 0, buf, self._ctypes.byref(buf_len))
            if not ok:
                return ""
            full = buf.value
            return full.rsplit("\\", 1)[-1].lower()
        finally:
            self._kernel32.CloseHandle(handle)

    def _find_game_window(self) -> int | None:
        matched: list[int] = []
        ctypes = self._ctypes
        wintypes = self._wintypes

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def enum_cb(hwnd: int, _lparam: int) -> bool:
            if not self._user32.IsWindowVisible(hwnd):
                return True
            length = self._user32.GetWindowTextLengthW(hwnd)
            title = ""
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                self._user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
            if any(cand in title for cand in self._title_candidates):
                matched.append(int(hwnd))
                return False
            pid = wintypes.DWORD(0)
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value and self._get_process_image_basename(pid.value) == self._process_name:
                if title:
                    matched.append(int(hwnd))
                    return False
            return True

        self._user32.EnumWindows(enum_cb, 0)
        return matched[0] if matched else None

    def get_client_rect_screen(self) -> tuple[int, int, int, int]:
        """回傳客戶區螢幕座標 ``(left, top, width, height)``。"""
        assert self._hwnd is not None
        rect = self._wintypes.RECT()
        pt = self._wintypes.POINT(0, 0)
        self._user32.GetClientRect(self._hwnd, self._ctypes.byref(rect))
        self._user32.ClientToScreen(self._hwnd, self._ctypes.byref(pt))
        width = int(rect.right - rect.left)
        height = int(rect.bottom - rect.top)
        return int(pt.x), int(pt.y), width, height

    def focus_window(self) -> bool:
        if not self._hwnd:
            return False
        SW_RESTORE = 9
        if self._user32.IsIconic(self._hwnd):
            self._user32.ShowWindow(self._hwnd, SW_RESTORE)
        self._user32.SwitchToThisWindow(self._hwnd, True)
        return True

    def _send_key_event(self, scan_code: int, key_up: bool) -> None:
        ctypes = self._ctypes
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_SCANCODE = 0x0008
        INPUT_KEYBOARD = 1

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]

        flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if key_up else 0)
        inp = INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUTUNION(
                ki=KEYBDINPUT(wVk=0, wScan=scan_code, dwFlags=flags, time=0, dwExtraInfo=0)
            ),
        )
        self._user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def _send_mouse_flag(self, flag: int) -> None:
        ctypes = self._ctypes
        INPUT_MOUSE = 0

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]

        inp = INPUT(
            type=INPUT_MOUSE,
            union=_INPUTUNION(
                mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flag, time=0, dwExtraInfo=0)
            ),
        )
        self._user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def key_down(self, key: str) -> None:
        norm = key.lower()
        if norm not in SCAN_CODES:
            raise ValueError(f"不支援的按鍵名稱：{key}")
        self._send_key_event(SCAN_CODES[norm], key_up=False)
        self._held_keys.add(norm)

    def key_up(self, key: str) -> None:
        norm = key.lower()
        if norm not in SCAN_CODES:
            raise ValueError(f"不支援的按鍵名稱：{key}")
        self._send_key_event(SCAN_CODES[norm], key_up=True)
        self._held_keys.discard(norm)

    def press_key(self, key: str, duration_sec: float = 0.025) -> None:
        self.key_down(key)
        time.sleep(max(0.0, duration_sec))
        self.key_up(key)

    def _mouse_flags(self, button: str) -> tuple[int, int]:
        norm = button.lower()
        flag_map = {
            "left": (0x0002, 0x0004),    # LEFTDOWN, LEFTUP
            "right": (0x0008, 0x0010),   # RIGHTDOWN, RIGHTUP
            "middle": (0x0020, 0x0040),  # MIDDLEDOWN, MIDDLEUP
        }
        if norm not in flag_map:
            raise ValueError(f"不支援的滑鼠按鍵：{button}")
        return flag_map[norm]

    def mouse_down(self, button: str = "left") -> None:
        norm = button.lower()
        down_flag, _ = self._mouse_flags(norm)
        self._send_mouse_flag(down_flag)
        self._held_mouse_buttons.add(norm)

    def mouse_up(self, button: str = "left") -> None:
        norm = button.lower()
        _, up_flag = self._mouse_flags(norm)
        self._send_mouse_flag(up_flag)
        self._held_mouse_buttons.discard(norm)

    def click_mouse(self, button: str = "left", duration_sec: float = 0.025) -> None:
        self.mouse_down(button)
        time.sleep(max(0.0, duration_sec))
        self.mouse_up(button)

    def release_all(self) -> None:
        for key in list(self._held_keys):
            try:
                self._send_key_event(SCAN_CODES[key], key_up=True)
            finally:
                self._held_keys.discard(key)
        for btn in list(self._held_mouse_buttons):
            try:
                _, up_flag = self._mouse_flags(btn)
                self._send_mouse_flag(up_flag)
            finally:
                self._held_mouse_buttons.discard(btn)

    def get_cursor_pos(self) -> tuple[int, int]:
        pt = self._wintypes.POINT(0, 0)
        self._user32.GetCursorPos(self._ctypes.byref(pt))
        return int(pt.x), int(pt.y)

    def capture(self) -> Frame:
        left, top, width, height = self.get_client_rect_screen()
        if width <= 0 or height <= 0:
            raise RuntimeError(f"遊戲視窗客戶區尺寸異常：{width}x{height}（可能已最小化）")

        # 優先嘗試 mss（高速螢幕擷取），若未安裝則退回 ctypes GDI BitBlt
        try:
            if self._mss is None:
                import mss

                self._mss = mss.mss()
            monitor = {"left": left, "top": top, "width": width, "height": height}
            raw = self._mss.grab(monitor)
            bgra = np.asarray(raw, dtype=np.uint8)
            rgb = bgra[..., 2::-1].copy()
            return Frame(data=rgb, timestamp=time.monotonic())
        except ImportError:
            return self._capture_gdi(left, top, width, height)

    def capture_half(self) -> Frame:
        """Fast 2x-downsampled capture (e.g. 2560x1440 -> 1280x720) saving ~11ms/frame on RGB copy."""
        left, top, width, height = self.get_client_rect_screen()
        if width <= 0 or height <= 0:
            raise RuntimeError(f"遊戲視窗客戶區尺寸異常：{width}x{height}（可能已最小化）")

        try:
            if self._mss is None:
                import mss

                self._mss = mss.mss()
            monitor = {"left": left, "top": top, "width": width, "height": height}
            raw = self._mss.grab(monitor)
            bgra = np.asarray(raw, dtype=np.uint8)
            step = 2 if width >= 1920 else 1
            rgb = bgra[::step, ::step, 2::-1].copy()
            return Frame(data=rgb, timestamp=time.monotonic())
        except ImportError:
            full = self._capture_gdi(left, top, width, height)
            step = 2 if full.width >= 1920 else 1
            return Frame(data=full.data[::step, ::step].copy(), timestamp=full.timestamp)

    def _capture_gdi(self, left: int, top: int, width: int, height: int) -> Frame:
        ctypes = self._ctypes
        SRCCOPY = 0x00CC0020
        DIB_RGB_COLORS = 0

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", ctypes.c_uint32),
                ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32),
            ]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [
                ("bmiHeader", BITMAPINFOHEADER),
                ("bmiColors", ctypes.c_uint32 * 3),
            ]

        hdc_src = self._user32.GetDC(0)
        hdc_mem = self._gdi32.CreateCompatibleDC(hdc_src)
        hbmp = self._gdi32.CreateCompatibleBitmap(hdc_src, width, height)
        old_obj = self._gdi32.SelectObject(hdc_mem, hbmp)
        try:
            self._gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_src, left, top, SRCCOPY)
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = width
            bmi.bmiHeader.biHeight = -height  # top-down DIB
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0

            buf = ctypes.create_string_buffer(width * height * 4)
            self._gdi32.GetDIBits(hdc_mem, hbmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
            bgra = np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 4))
            rgb = bgra[..., 2::-1].copy()
            return Frame(data=rgb, timestamp=time.monotonic())
        finally:
            self._gdi32.SelectObject(hdc_mem, old_obj)
            self._gdi32.DeleteObject(hbmp)
            self._gdi32.DeleteDC(hdc_mem)
            self._user32.ReleaseDC(0, hdc_src)
