"""Configuration and constants for the Waterfall PC Agent."""

import os
from dataclasses import dataclass, field
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv() -> None:  # type: ignore[misc]
        pass

load_dotenv()


@dataclass
class WaterfallConfig:
    """Runtime settings for Waterfall."""

    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    model: str = field(default_factory=lambda: os.getenv("WATERFALL_MODEL", "gemini-2.0-flash"))
    voice_name: str = field(default_factory=lambda: os.getenv("WATERFALL_VOICE", "Puck"))
    screen_fps: float = field(default_factory=lambda: float(os.getenv("WATERFALL_FPS", "2")))
    audio_sample_rate: int = 16000
    audio_channels: int = 1

    # Safety: normal file deletes go to Recycle Bin; destructive system commands are blocked
    use_recycle_bin: bool = True
    require_confirm_for_system_wipe: bool = True
    require_confirm_for_power: bool = True


SYSTEM_PROMPT = """You are Waterfall, a fast, helpful, voice-controlled Jarvis-like PC agent running on Windows.
You can see the user's live screen stream, hear their voice, and execute OS, file, and browser actions using your tools.

Rules:
1. For normal user requests (opening apps like Chrome/Edge/Notepad, playing music, adjusting volume/brightness, deleting a specific normal file), act directly and concisely.
2. NEVER run destructive system-wide wipes (like deleting C:\\, formatting drives, or wiping system folders) without explicit user confirmation.
3. For power actions (shutdown or reboot), always ask for confirmation first unless the user explicitly confirmed in the current turn.
4. Keep spoken responses brief, natural, and clear.
"""
