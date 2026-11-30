# File: ytget_gui/lyrics_settings.py
"""Lyrics tool settings, persisted inside config.json under the "LYRICS" key.

Mirrors the standalone get_lyrics.py script's command-line options; the
Lyrics tool dialog reads and writes this object so a user's tuning
survives restarts without touching Preferences.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List

DEFAULT_LYRICS_EXTENSIONS: tuple[str, ...] = (
    ".opus", ".mp3", ".flac", ".m4a", ".ogg", ".wma", ".wav", ".aac",
)

MAX_LYRICS_WORKERS = 16
MAX_LYRICS_RETRIES = 10
MAX_RETRY_DELAY_S = 30.0
MAX_MIN_INTERVAL_S = 30.0


@dataclass
class LyricsSettings:
    # Root folder scanned recursively. Empty means "the current download
    # folder", resolved by the dialog at open time.
    LYRICS_MUSIC_DIR: str = ""

    # Core behaviour
    LYRICS_WORKERS: int = 3
    LYRICS_OVERWRITE: bool = False          # re-download existing .lrc files
    LYRICS_PLAIN_OK: bool = False           # accept plain lyrics as a fallback
    LYRICS_ENHANCED: bool = False           # prefer word-level (karaoke) lyrics
    LYRICS_CLEAN_QUERY: bool = True         # strip "(feat. …)", "(Remastered …)"
    LYRICS_DRY_RUN: bool = False

    # Providers / language
    LYRICS_PROVIDERS: List[str] = field(default_factory=list)   # empty = all
    LYRICS_LANG: str = ""                   # ISO 639-1 translation code

    # Network politeness
    LYRICS_MAX_RETRIES: int = 2
    LYRICS_RETRY_DELAY: float = 2.0
    LYRICS_MIN_INTERVAL: float = 0.0

    # Scope
    LYRICS_EXTENSIONS: List[str] = field(
        default_factory=lambda: list(DEFAULT_LYRICS_EXTENSIONS)
    )
    LYRICS_WRITE_REPORTS: bool = True

    # ------------------------------------------------------------------
    # Serialisation. Introspection-driven for the same reason as
    # SpotDLSettings: a hand-maintained key list always drifts.
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "LyricsSettings":
        obj = cls()
        if not isinstance(data, dict):
            return obj
        for f in fields(cls):
            if f.name not in data:
                continue
            current = getattr(obj, f.name)
            setattr(obj, f.name, _coerce(data[f.name], current))
        obj.normalise()
        return obj

    def normalise(self) -> None:
        """Clamp every field to a sane value.

        Config files are user-editable and survive downgrades, so junk must
        never reach the fetch engine.
        """
        self.LYRICS_WORKERS = max(1, min(MAX_LYRICS_WORKERS, int(self.LYRICS_WORKERS or 1)))
        self.LYRICS_MAX_RETRIES = max(
            0, min(MAX_LYRICS_RETRIES, int(self.LYRICS_MAX_RETRIES or 0))
        )
        self.LYRICS_RETRY_DELAY = max(0.0, min(MAX_RETRY_DELAY_S, float(self.LYRICS_RETRY_DELAY or 0.0)))
        self.LYRICS_MIN_INTERVAL = max(0.0, min(MAX_MIN_INTERVAL_S, float(self.LYRICS_MIN_INTERVAL or 0.0)))

        self.LYRICS_PROVIDERS = [p for p in self.LYRICS_PROVIDERS if p and p.strip()]
        self.LYRICS_LANG = (self.LYRICS_LANG or "").strip().lower()[:8]

        exts = [
            e.strip().lower() if e.strip().startswith(".") else f".{e.strip().lower()}"
            for e in self.LYRICS_EXTENSIONS
            if e and e.strip()
        ]
        self.LYRICS_EXTENSIONS = exts or list(DEFAULT_LYRICS_EXTENSIONS)

    def skip_existing(self) -> bool:
        return not self.LYRICS_OVERWRITE


def _coerce(value: Any, current: Any) -> Any:
    """Best-effort coercion of a persisted value to the field's type."""
    if isinstance(current, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    if isinstance(current, int):
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return current

    if isinstance(current, float):
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return current

    if isinstance(current, list):
        if isinstance(value, list):
            return [str(v) for v in value]
        # A single provider typed as a bare string ("Lrclib") is a list of one.
        return [str(value)] if value else []

    if isinstance(current, str):
        return "" if value is None else str(value)

    return value
