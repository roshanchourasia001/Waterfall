"""Skydive-inspired glowing, color-shifting transparent cursor overlay for Windows."""

import ctypes
import math
import threading
import time
import tkinter as tk
from typing import Optional


def _hsv_to_hex(h: float, s: float, v: float) -> str:
    """Convert HSV (0..1) to a #RRGGBB hex color string."""
    i = int(h * 6.0)
    f = (h * 6.0) - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    i = i % 6
    if i == 0:
        r, g, b = v, t, p
    elif i == 1:
        r, g, b = q, v, p
    elif i == 2:
        r, g, b = p, v, t
    elif i == 3:
        r, g, b = p, q, v
    elif i == 4:
        r, g, b = t, p, v
    else:
        r, g, b = v, p, q
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


class GlowingCursorOverlay:
    """Transparent, click-through animated cursor & status ring for Waterfall."""

    def __init__(self, size: int = 96):
        self.size = size
        self.target_x: Optional[int] = None
        self.target_y: Optional[int] = None
        self.active = False
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def set_target(self, x: Optional[int] = None, y: Optional[int] = None, active: bool = True) -> None:
        """Update the cursor target coordinates and active glow state."""
        self.target_x = x
        self.target_y = y
        self.active = active

    def start(self) -> None:
        """Launch the overlay in a background daemon thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_tk, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the overlay loop."""
        self._stop_event.set()

    @staticmethod
    def _make_click_through(hwnd: int) -> None:
        """Set WS_EX_LAYERED | WS_EX_TRANSPARENT on Windows so clicks pass through."""
        try:
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOPMOST = 0x00000008
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST)
        except Exception:
            pass

    def _run_tk(self) -> None:
        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        bg_key = "#010101"
        root.configure(bg=bg_key)
        root.attributes("-transparentcolor", bg_key)

        canvas = tk.Canvas(
            root,
            width=self.size,
            height=self.size,
            bg=bg_key,
            highlightthickness=0,
        )
        canvas.pack()

        root.update_idletasks()
        self._make_click_through(root.winfo_id())

        cx = cy = self.size // 2
        outer_halo = canvas.create_oval(8, 8, self.size - 8, self.size - 8, outline="#00d2ff", width=3)
        inner_ring = canvas.create_oval(20, 20, self.size - 20, self.size - 20, outline="#3a7bd5", width=2)
        core_dot = canvas.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill="#00f5ff", outline="#ffffff", width=2)

        t0 = time.monotonic()

        def tick() -> None:
            if self._stop_event.is_set():
                root.destroy()
                return

            elapsed = time.monotonic() - t0
            # Breathing radius pulse + smooth Waterfall blue-cyan-indigo-violet color cycle
            pulse = 0.5 + 0.5 * math.sin(elapsed * 3.2)
            hue = 0.52 + 0.18 * math.sin(elapsed * 1.1)  # cycles smoothly across cyan -> blue -> indigo -> purple
            glow_color = _hsv_to_hex(hue % 1.0, 0.85, 0.65 + 0.35 * pulse)
            core_color = _hsv_to_hex((hue + 0.06) % 1.0, 0.70, 1.0)

            r_outer = 24 + int(14 * pulse)
            r_inner = 14 + int(7 * (1.0 - pulse))
            canvas.coords(outer_halo, cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer)
            canvas.coords(inner_ring, cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner)
            canvas.itemconfig(outer_halo, outline=glow_color, width=3 if self.active else 2)
            canvas.itemconfig(inner_ring, outline=core_color)
            canvas.itemconfig(core_dot, fill=core_color)

            # Follow target or top-center idle dock
            if self.target_x is not None and self.target_y is not None:
                wx = int(self.target_x - self.size // 2)
                wy = int(self.target_y - self.size // 2)
            else:
                screen_w = root.winfo_screenwidth()
                wx = (screen_w - self.size) // 2
                wy = 24
            root.geometry(f"{self.size}x{self.size}+{wx}+{wy}")

            root.after(16, tick)  # ~60 FPS smooth glow

        tick()
        root.mainloop()
