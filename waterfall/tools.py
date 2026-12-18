"""Windows OS, file, media, and browser automation tools for Waterfall."""

import os
import subprocess
from pathlib import Path
from typing import Any

import pyautogui
from loguru import logger
from send2trash import send2trash

from waterfall.safety import SafetyGate

# Move mouse to any screen corner to immediately abort PyAutoGUI actions
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


class WaterfallTools:
    """Collection of OS and desktop tools exposed to Gemini Live."""

    def __init__(self, safety: Optional[SafetyGate] = None, overlay: Any = None):
        from waterfall.safety import SafetyGate as _SG
        self.safety = safety or _SG()
        self.overlay = overlay

    def _notify_cursor(self, x: Optional[int] = None, y: Optional[int] = None, active: bool = True) -> None:
        if self.overlay is not None:
            self.overlay.set_target(x=x, y=y, active=active)

    def open_app(self, app_name: str) -> dict[str, Any]:
        """Open a Windows application such as chrome, msedge, notepad, calc, or explorer."""
        aliases = {
            "chrome": "chrome",
            "google chrome": "chrome",
            "edge": "msedge",
            "microsoft edge": "msedge",
            "notepad": "notepad",
            "calculator": "calc",
            "explorer": "explorer",
            "whatsapp": "whatsapp:",
        }
        target = aliases.get(app_name.strip().lower(), app_name.strip())
        try:
            subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
            logger.info(f"Opened app: {target}")
            return {"status": "opened", "app": target}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def open_folder(self, folder_path: str) -> dict[str, Any]:
        """Open a folder in Windows File Explorer."""
        path = Path(folder_path).expanduser()
        if not path.exists():
            return {"status": "error", "message": f"Folder does not exist: {path}"}
        os.startfile(str(path))
        return {"status": "opened", "folder": str(path)}

    def write_and_open_note(self, file_path: str, content: str) -> dict[str, Any]:
        """Create or update a text file and open it in Notepad."""
        path = Path(file_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        subprocess.Popen(["notepad.exe", str(path)])
        return {"status": "written_and_opened", "path": str(path)}

    def delete_path(self, target_path: str) -> dict[str, Any]:
        """Move a file/folder to Recycle Bin; requires confirmation for system/protected paths."""
        allowed, reason = self.safety.check_delete(target_path)
        if not allowed:
            return {"status": "blocked", "reason": reason}
        path = Path(target_path).expanduser()
        if not path.exists():
            return {"status": "error", "message": f"Path not found: {path}"}
        send2trash(str(path))
        return {"status": "moved_to_recycle_bin", "path": str(path)}

    def click_at(self, x: int, y: int, double_click: bool = False) -> dict[str, Any]:
        """Move the animated cursor and click at screen coordinates (x, y)."""
        self._notify_cursor(x=x, y=y, active=True)
        pyautogui.moveTo(x, y, duration=0.25)
        if double_click:
            pyautogui.doubleClick(x, y)
        else:
            pyautogui.click(x, y)
        return {"status": "clicked", "x": x, "y": y, "double_click": double_click}

    def type_text(self, text: str, press_enter: bool = False) -> dict[str, Any]:
        """Type text into the currently focused window."""
        pyautogui.write(text, interval=0.02)
        if press_enter:
            pyautogui.press("enter")
        return {"status": "typed", "length": len(text), "enter": press_enter}

    def set_volume(self, level_percent: int) -> dict[str, Any]:
        """Set system master volume (0 to 100) on Windows."""
        level = max(0, min(100, int(level_percent)))
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            volume.SetMasterVolumeLevelScalar(level / 100.0, None)
            return {"status": "volume_set", "percent": level}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def set_brightness(self, level_percent: int) -> dict[str, Any]:
        """Set display brightness (0 to 100)."""
        level = max(0, min(100, int(level_percent)))
        try:
            import screen_brightness_control as sbc
            sbc.set_brightness(level)
            return {"status": "brightness_set", "percent": level}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def disconnect_wifi(self) -> dict[str, Any]:
        """Disconnect from the current Wi-Fi network on Windows."""
        subprocess.run(["netsh", "wlan", "disconnect"], check=False, capture_output=True)
        return {"status": "wifi_disconnected"}

    def power_action(self, action: str) -> dict[str, Any]:
        """Shutdown or reboot the PC after user confirmation."""
        act = action.strip().lower()
        if act not in ("shutdown", "reboot", "restart"):
            return {"status": "error", "message": "Action must be 'shutdown' or 'reboot'."}
        allowed, reason = self.safety.check_power(act)
        if not allowed:
            return {"status": "cancelled", "reason": reason}
        flag = "/s" if act == "shutdown" else "/r"
        subprocess.Popen(["shutdown", flag, "/t", "3"])
        return {"status": f"{act}_scheduled", "delay_seconds": 3}
