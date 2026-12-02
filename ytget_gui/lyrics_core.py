# File: ytget_gui/lyrics_core.py
"""Synchronized-lyrics fetch engine — the tool behind Tools › Fetch Lyrics.

Grown from the standalone get_lyrics.py script ("Ultra-Next-Gen Rich
Edition") and reworked into a library the Lyrics tool dialog drives:

- Recursively scans a music folder, reads artist/title tags via mutagen
  (read-only; files are never modified) and fetches synced (LRC) lyrics
  via the `syncedlyrics` package, writing a ".lrc" sidecar next to each
  track with an atomic rename.
- Asks for *synced* lyrics and independently verifies every result really
  contains ``[mm:ss.xx]`` timestamps before accepting it, so a provider
  handing back plain text never becomes a bogus .lrc.
- Cleans junk like "(feat. …)", "(Remastered 2011)", "[Explicit]" out of
  search queries and retries with the raw tags when the cleaned query
  misses.
- Retries network errors with exponential backoff + jitter, plus an
  optional minimum interval between provider requests (politeness).
- Cancels cleanly: in-flight lookups finish, unstarted ones are dropped,
  and reports are still written for whatever completed.

This module is Qt-free so tests can drive it headlessly; the Qt side
(workers/lyrics_worker.py) is a thin signal-emitting wrapper.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, List, Optional

from ytget_gui.lyrics_settings import DEFAULT_LYRICS_EXTENSIONS, LyricsSettings

__all__ = [
    "DEFAULT_EXTENSIONS",
    "FetchConfig",
    "FileResult",
    "RunStats",
    "looks_synced",
    "clean_for_search",
    "build_query_variants",
    "read_metadata",
    "collect_audio_files",
    "atomic_write_lrc",
    "search_lyrics",
    "write_reports",
    "run_fetch",
]

DEFAULT_EXTENSIONS = DEFAULT_LYRICS_EXTENSIONS

# Provider responses are written to .lrc sidecars; a real song lyric is a
# few kB, so anything past this is treated as a hostile/broken response.
MAX_LYRICS_BYTES = 512 * 1024

# A real LRC timestamp tag at the start of a line, e.g. "[01:23.45]" or
# "[01:23:456]". Header tags like "[ar:...]" / "[ti:...]" start with a
# letter, never a digit, so they cannot be mistaken for synced content.
LRC_TIMESTAMP_RE = re.compile(r"^\[\d{1,3}:\d{2}([.:]\d{1,3})?\]", re.MULTILINE)

# Junk commonly found in tags that hurts matching on lyric providers.
_JUNK_PATTERNS = [
    re.compile(r"\s*[\(\[]\s*feat\.?[^)\]]*[\)\]]", re.IGNORECASE),
    re.compile(r"\s*[\(\[]\s*ft\.?[^)\]]*[\)\]]", re.IGNORECASE),
    re.compile(r"\s*[\(\[]\s*remaster(ed)?[^)\]]*[\)\]]", re.IGNORECASE),
    re.compile(r"\s*[\(\[]\s*(explicit|clean)\s*[\)\]]", re.IGNORECASE),
    re.compile(
        r"\s*[\(\[]\s*(live|acoustic|radio edit|single version|album version|mono|stereo|bonus track)[^)\]]*[\)\]]",
        re.IGNORECASE,
    ),
]


# ============================================================
# Result types
# ============================================================

@dataclass
class RunStats:
    total: int = 0
    found: int = 0
    not_found: int = 0
    skipped: int = 0
    metadata_error: int = 0
    error: int = 0

    def as_summary(self) -> str:
        return (
            f"{self.total} file(s) · {self.found} found · {self.not_found} not found · "
            f"{self.skipped} already had .lrc · {self.metadata_error} tag errors · "
            f"{self.error} other errors"
        )


@dataclass
class FileResult:
    path: str
    status: str  # found | not_found | skipped | metadata_error | error
    detail: str = ""
    query: str = ""


# ============================================================
# Query construction & validation
# ============================================================

def looks_synced(lyrics: str) -> bool:
    """True when the text carries real [mm:ss.xx] line timestamps."""
    return bool(lyrics and LRC_TIMESTAMP_RE.search(lyrics))


def clean_for_search(text: str) -> str:
    """Strip '(feat. …)', '(Remastered 2011)', '[Explicit]' and friends."""
    cleaned = text
    for pattern in _JUNK_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip(" -")


def build_query_variants(artist: str, title: str, clean_query: bool = True) -> List[str]:
    """Search queries to try, in order: raw tags first, cleaned second."""
    variants = [f"{artist} - {title}"]
    if clean_query:
        c_artist = clean_for_search(artist)
        c_title = clean_for_search(title)
        if c_artist and c_title:
            cleaned = f"{c_artist} - {c_title}"
            if cleaned != variants[0]:
                variants.append(cleaned)
    return variants


# ============================================================
# Metadata & discovery
# ============================================================

def read_metadata(path: Path) -> tuple[str, str]:
    """Read (artist, title) from an audio file's tags, read-only."""
    import mutagen

    audio = mutagen.File(path, easy=True)
    if audio is None:
        raise ValueError("Unsupported or unreadable audio file")

    title = (audio.get("title") or [""])[0].strip()
    artist = (audio.get("artist") or [""])[0].strip()
    if not artist:
        artist = (audio.get("albumartist") or [""])[0].strip()
    return artist, title


def collect_audio_files(music_dir: Path, extensions: List[str] | tuple) -> List[Path]:
    """Every audio file under `music_dir` matching `extensions`, sorted."""
    exts = {
        e.lower() if e.startswith(".") else f".{e.lower()}"
        for e in extensions
        if e and str(e).strip()
    }
    if not exts:
        exts = {e.lower() for e in DEFAULT_EXTENSIONS}
    return sorted(
        p for p in music_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in exts
    )


# ============================================================
# Provider calls
# ============================================================

class _RateLimiter:
    """Thread-safe minimum-interval limiter shared across workers."""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        if self.min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            remaining = self._last + self.min_interval - now
            if remaining > 0:
                time.sleep(remaining)
            self._last = time.monotonic()


def _sleep_backoff(base_delay: float, attempt: int) -> None:
    if base_delay <= 0:
        return
    time.sleep(base_delay * (2 ** attempt) + random.uniform(0, base_delay))


def _call_provider(query: str, cfg: "FetchConfig") -> Optional[str]:
    import syncedlyrics

    kwargs: dict = {}
    if cfg.providers:
        kwargs["providers"] = list(cfg.providers)
    if cfg.lang:
        kwargs["lang"] = cfg.lang
    if cfg.enhanced:
        kwargs["enhanced"] = True

    cfg.rate_limiter.wait()

    if cfg.synced_only:
        try:
            return syncedlyrics.search(query, synced_only=True, **kwargs)
        except TypeError:
            # Older syncedlyrics releases don't expose synced_only at all;
            # fall back to the hybrid search — the caller still verifies the
            # result actually has timestamps before accepting it.
            return syncedlyrics.search(query, **kwargs)
    return syncedlyrics.search(query, **kwargs)


def search_lyrics(
    artist: str,
    title: str,
    cfg: "FetchConfig",
    stop: Optional[threading.Event] = None,
) -> Optional[str]:
    """Try every query variant with retries; None when nothing usable."""
    last_exc: Optional[Exception] = None

    for query in build_query_variants(artist, title, cfg.clean_query):
        if stop is not None and stop.is_set():
            return None
        for attempt in range(cfg.max_retries + 1):
            if stop is not None and stop.is_set():
                return None
            try:
                lyrics = _call_provider(query, cfg)
            except Exception as exc:  # noqa: BLE001 - retried, then surfaced
                last_exc = exc
                if attempt < cfg.max_retries:
                    _sleep_backoff(cfg.retry_delay, attempt)
                    continue
                break
            if lyrics and cfg.synced_only and not looks_synced(lyrics):
                # Provider handed back plain text despite the synced-only
                # request. Don't silently write an unsynced .lrc file.
                break
            if lyrics:
                return lyrics
            break

    if last_exc is not None:
        raise last_exc
    return None


# ============================================================
# File output
# ============================================================

def atomic_write_lrc(target: Path, text: str) -> None:
    """Write via a temp file + rename so an interrupt never corrupts.

    A hostile or misbehaving provider response is capped: lyrics are text,
    and anything past a few hundred kilobytes is not a song (CWE-400).
    """
    if len(text) > MAX_LYRICS_BYTES:
        raise ValueError(
            f"Lyrics response too large ({len(text)} bytes); refusing to write."
        )
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, target)


def write_reports(music_dir: Path, results: List[FileResult]) -> None:
    """Drop the three report files next to the scanned library."""
    failed = [r for r in results if r.status in ("error", "metadata_error")]
    not_found = [r for r in results if r.status == "not_found"]

    if failed:
        with (music_dir / "lyrics_failed.txt").open("w", encoding="utf-8") as f:
            for r in failed:
                f.write(f"{r.path}\n    {r.detail}\n\n")

    if not_found:
        with (music_dir / "lyrics_not_found.txt").open("w", encoding="utf-8") as f:
            for r in not_found:
                f.write(f"{r.query}\n    {r.path}\n\n")

    if results:
        payload = [r.__dict__ for r in results]
        with (music_dir / "lyrics_report.json").open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)


# ============================================================
# Configuration
# ============================================================

@dataclass
class FetchConfig:
    music_dir: Path
    workers: int = 3
    skip_existing: bool = True
    synced_only: bool = True
    enhanced: bool = False
    providers: List[str] = field(default_factory=list)
    lang: str = ""
    max_retries: int = 2
    retry_delay: float = 2.0
    min_interval: float = 0.0
    extensions: List[str] = field(default_factory=lambda: list(DEFAULT_EXTENSIONS))
    clean_query: bool = True
    dry_run: bool = False
    write_reports: bool = True
    rate_limiter: _RateLimiter = field(
        default_factory=lambda: _RateLimiter(0.0), repr=False, compare=False
    )

    @classmethod
    def from_settings(cls, settings: LyricsSettings, music_dir: Path) -> "FetchConfig":
        # Normalise the extension list locally (don't mutate the shared
        # settings object): config values can arrive dotless or uppercase.
        exts = [
            e.strip().lower() if str(e).strip().startswith(".") else f".{str(e).strip().lower()}"
            for e in settings.LYRICS_EXTENSIONS
            if str(e).strip()
        ]
        cfg = cls(
            music_dir=music_dir,
            workers=settings.LYRICS_WORKERS,
            skip_existing=settings.skip_existing(),
            synced_only=not settings.LYRICS_PLAIN_OK,
            enhanced=settings.LYRICS_ENHANCED,
            providers=list(settings.LYRICS_PROVIDERS),
            lang=settings.LYRICS_LANG,
            max_retries=settings.LYRICS_MAX_RETRIES,
            retry_delay=settings.LYRICS_RETRY_DELAY,
            min_interval=settings.LYRICS_MIN_INTERVAL,
            extensions=exts or list(DEFAULT_EXTENSIONS),
            clean_query=settings.LYRICS_CLEAN_QUERY,
            dry_run=settings.LYRICS_DRY_RUN,
            write_reports=settings.LYRICS_WRITE_REPORTS,
        )
        cfg.rate_limiter = _RateLimiter(cfg.min_interval)
        return cfg


# ============================================================
# Per-file pipeline
# ============================================================

def process_file(
    path: Path,
    cfg: FetchConfig,
    stats: RunStats,
    results: List[FileResult],
    results_lock: threading.Lock,
    stop: threading.Event,
    log: Callable[[str], None],
) -> None:
    if stop.is_set():
        return

    lrc_path = path.with_suffix(".lrc")
    name = path.name

    if cfg.skip_existing and lrc_path.exists():
        stats.skipped += 1
        with results_lock:
            results.append(FileResult(str(path), "skipped"))
        log(f"⏭ Skip (already has .lrc): {name}")
        return

    try:
        artist, title = read_metadata(path)
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the pass
        stats.metadata_error += 1
        with results_lock:
            results.append(FileResult(str(path), "metadata_error", f"Metadata error: {exc}"))
        log(f"🏷 Tag error: {name}: {exc}")
        return

    if not artist or not title:
        stats.metadata_error += 1
        detail = f"Missing metadata: artist={artist!r}, title={title!r}"
        with results_lock:
            results.append(FileResult(str(path), "metadata_error", detail))
        log(f"🏷 Tag error: {name}: missing artist/title")
        return

    query = f"{artist} - {title}"
    log(f"🔎 Searching: {query}")

    try:
        lyrics = search_lyrics(artist, title, cfg, stop)
    except Exception as exc:  # noqa: BLE001
        stats.error += 1
        with results_lock:
            results.append(FileResult(str(path), "error", str(exc), query))
        log(f"💥 Error: {query}: {exc}")
        return

    if not lyrics:
        stats.not_found += 1
        with results_lock:
            results.append(FileResult(str(path), "not_found", "", query))
        log(f"🚫 Not found: {query}")
        return

    # Independent second verification: search_lyrics already refuses plain
    # text while synced-only is on, but the promise is that a plain-text
    # result is NEVER written as an .lrc -- so the write path checks too,
    # no matter which route the lyrics arrived by.
    if cfg.synced_only and not looks_synced(lyrics):
        stats.not_found += 1
        with results_lock:
            results.append(
                FileResult(str(path), "not_found", "provider returned unsynced text", query)
            )
        log(f"🚫 Only unsynced lyrics available: {query}")
        return

    if cfg.dry_run:
        stats.found += 1
        with results_lock:
            results.append(FileResult(str(path), "found", "dry-run: not written", query))
        log(f"🧪 Found (dry-run, not written): {query}")
        return

    try:
        atomic_write_lrc(lrc_path, lyrics)
    except OSError as exc:
        stats.error += 1
        with results_lock:
            results.append(FileResult(str(path), "error", f"LRC write error: {exc}", query))
        log(f"💾 Write error: {name}: {exc}")
        return

    stats.found += 1
    with results_lock:
        results.append(FileResult(str(path), "found", "", query))
    log(f"✅ Found: {query}")


# ============================================================
# Orchestrator
# ============================================================

def run_fetch(
    cfg: FetchConfig,
    log: Callable[[str], None],
    progress: Callable[[int, int], None],
    stop: threading.Event,
    clock: Callable[[], float] = time.monotonic,
    on_stats: Optional[Callable[["RunStats"], None]] = None,
) -> tuple[RunStats, List[FileResult]]:
    """Scan, fetch and report. Returns (stats, results).

    `log`, `progress` and `on_stats` are called from worker threads, so
    the Qt side marshals them onto the GUI thread with queued signal
    connections. `on_stats` receives a snapshot copy of the running
    counters after every completed file, so a dialog can show live
    found / not-found tallies.
    """
    stats = RunStats()
    results: List[FileResult] = []
    results_lock = threading.Lock()

    def report_stats() -> None:
        if on_stats is not None:
            on_stats(replace(stats))

    try:
        files = collect_audio_files(cfg.music_dir, cfg.extensions)
    except OSError as exc:
        log(f"⚠ Could not scan folder: {exc}")
        return stats, results

    stats.total = len(files)
    report_stats()
    log(f"📁 {len(files)} audio file(s) under {cfg.music_dir}")

    if not files:
        return stats, results

    start = clock()
    with ThreadPoolExecutor(max_workers=cfg.workers) as executor:
        futures = {
            executor.submit(
                process_file, path, cfg, stats, results, results_lock, stop, log
            ): path
            for path in files
        }
        done = 0
        for future in as_completed(futures):
            path = futures[future]
            try:
                future.result()
            except CancelledError:
                pass
            except Exception as exc:  # noqa: BLE001 - one bad file must not stop the pass
                stats.error += 1
                with results_lock:
                    results.append(FileResult(str(path), "error", f"Unexpected error: {exc}"))
                log(f"💥 Unexpected error: {path.name}: {exc}")
            finally:
                done += 1
                report_stats()
                progress(done, stats.total)

    elapsed = max(0.0, clock() - start)
    if stop.is_set():
        log(f"⛔ Stopped early after {len(results)} file(s), {elapsed / 60:.1f} min elapsed.")
    else:
        log(f"🎉 Done in {elapsed / 60:.1f} min. {stats.as_summary()}")

    if cfg.write_reports and not cfg.dry_run:
        try:
            write_reports(cfg.music_dir, results)
            if results:
                log(
                    "📝 Reports: lyrics_report.json"
                    + (" · lyrics_failed.txt" if any(r.status in ('error', 'metadata_error') for r in results) else "")
                    + (" · lyrics_not_found.txt" if any(r.status == 'not_found' for r in results) else "")
                )
        except OSError as exc:
            log(f"⚠ Could not write reports: {exc}")

    return stats, results
