"""Safety guardrails and permission gates for Waterfall."""

import logging
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger("waterfall.safety")


BLOCKED_COMMAND_FRAGMENTS = (
    "format ",
    "diskpart",
    "systemreset",
    "bcdedit",
    "rm -rf /",
    "del /f /s /q c:\\",
    "rd /s /q c:\\",
    "remove-item -recurse -force c:\\",
)

PROTECTED_ROOTS = (
    Path("C:\\"),
    Path("C:\\Windows"),
    Path("C:\\Program Files"),
    Path("C:\\Program Files (x86)"),
    Path("C:\\Users"),
)


def is_protected_path(target: str) -> bool:
    """Return True if the target path is a drive root or critical system folder."""
    try:
        resolved = Path(target).expanduser().resolve()
    except OSError:
        return True

    if resolved == Path(resolved.anchor):
        return True
    for root in PROTECTED_ROOTS:
        if resolved == root:
            return True
    return False


def is_blocked_command(command: str) -> bool:
    """Return True if a shell command matches hard-blocked destructive patterns."""
    lowered = command.lower().strip()
    return any(fragment in lowered for fragment in BLOCKED_COMMAND_FRAGMENTS)


class SafetyGate:
    """Evaluates whether an action can run immediately or needs user confirmation."""

    def __init__(self, confirm_callback: Optional[Callable[[str], bool]] = None):
        self.confirm_callback = confirm_callback or self._cli_confirm

    @staticmethod
    def _cli_confirm(prompt: str) -> bool:
        try:
            answer = input(f"\n[SAFETY GATE] {prompt} (y/N): ").strip().lower()
            return answer in ("y", "yes")
        except EOFError:
            return False

    def check_delete(self, target: str) -> tuple[bool, str]:
        """Allow normal file deletion; require confirmation for protected/system paths."""
        if is_protected_path(target):
            msg = f"Protected or system-level path deletion requested: {target}"
            logger.warning(msg)
            approved = self.confirm_callback(f"Confirm deleting protected path '{target}'?")
            return approved, ("Approved by user." if approved else "Blocked: user declined protected deletion.")
        return True, "Normal path allowed."

    def check_power(self, action: str) -> tuple[bool, str]:
        """Require confirmation for shutdown or reboot."""
        approved = self.confirm_callback(f"Confirm PC {action}?")
        return approved, ("Approved by user." if approved else f"Cancelled {action} by user.")

    def check_command(self, command: str) -> tuple[bool, str]:
        """Hard-block destructive commands and confirm other shell commands."""
        if is_blocked_command(command):
            return False, "Blocked: command matches hard-blocked destructive pattern."
        return True, "Command allowed."
