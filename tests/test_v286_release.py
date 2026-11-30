"""2.8.6 release tests: the Lyrics tool (engine, settings, wiring).

Covers the code paths of Tools › Fetch Synchronized Lyrics headlessly:
query cleaning, synced-lyrics validation, settings normalisation and
persistence, file discovery, atomic writes, reports, and a full
monkeypatched run of the fetch pipeline (found / not-found / skip /
tag-error). No network, no Qt.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from ytget_gui.lyrics_core import (
    FetchConfig,
    FileResult,
    RunStats,
    build_query_variants,
    clean_for_search,
    collect_audio_files,
    atomic_write_lrc,
    looks_synced,
    run_fetch,
    write_reports,
)
from ytget_gui.lyrics_settings import LyricsSettings

SYNCED = "[00:12.34]First line\n[00:15.00]Second line\n"
PLAIN = "First line\nSecond line\n"
HEADERS_ONLY = "[ar:Artist]\n[ti:Title]\nplain body, no timing\n"


def _make_library(root: Path) -> None:
    (root / "sub").mkdir(parents=True, exist_ok=True)
    for name in ("a.mp3", "b.flac", "c.opus"):
        (root / "sub" / name).write_bytes(b"fake audio")
    (root / "readme.txt").write_text("not audio", encoding="utf-8")
    (root / "cover.jpg").write_bytes(b"jpg")


# ----------------------------------------------------------------------
# 1. Query construction
# ----------------------------------------------------------------------


class CleanQueryTests(unittest.TestCase):
    def test_strips_feat_remaster_explicit_live(self) -> None:
        self.assertEqual(
            clean_for_search("Song (feat. Someone Else)"),
            "Song",
        )
        self.assertEqual(
            clean_for_search("Song (Remastered 2011)"),
            "Song",
        )
        self.assertEqual(clean_for_search("Song [Explicit]"), "Song")
        self.assertEqual(clean_for_search("Song (Live at Wembley)"), "Song")
        # Untouched text stays intact.
        self.assertEqual(clean_for_search("Bohemian Rhapsody"), "Bohemian Rhapsody")


class QueryVariantTests(unittest.TestCase):
    def test_cleaned_variant_appended_once(self) -> None:
        variants = build_query_variants("A (feat. B)", "T (Live)", clean_query=True)
        self.assertEqual(variants, ["A (feat. B) - T (Live)", "A - T"])

    def test_no_duplicate_variant_when_tags_are_clean(self) -> None:
        self.assertEqual(
            build_query_variants("Artist", "Title", clean_query=True),
            ["Artist - Title"],
        )

    def test_cleaning_disabled_keeps_raw_only(self) -> None:
        self.assertEqual(
            build_query_variants("A (feat. B)", "T", clean_query=False),
            ["A (feat. B) - T"],
        )


# ----------------------------------------------------------------------
# 2. Synced validation
# ----------------------------------------------------------------------


class LooksSyncedTests(unittest.TestCase):
    def test_real_timestamps_count(self) -> None:
        self.assertTrue(looks_synced(SYNCED))
        self.assertTrue(looks_synced("[1:02:034]word-level karaoke line\n"))

    def test_plain_text_rejected(self) -> None:
        self.assertFalse(looks_synced(PLAIN))

    def test_header_tags_are_not_timing(self) -> None:
        # [ar:...] / [ti:...] must never be mistaken for synced content.
        self.assertFalse(looks_synced(HEADERS_ONLY))

    def test_empty(self) -> None:
        self.assertFalse(looks_synced(""))
        self.assertFalse(looks_synced(None))  # type: ignore[arg-type]


# ----------------------------------------------------------------------
# 3. Settings
# ----------------------------------------------------------------------


class LyricsSettingsTests(unittest.TestCase):
    def test_defaults(self) -> None:
        s = LyricsSettings()
        self.assertEqual(s.LYRICS_WORKERS, 3)
        self.assertTrue(s.skip_existing())
        self.assertFalse(s.LYRICS_OVERWRITE)
        self.assertFalse(s.LYRICS_PLAIN_OK)
        self.assertTrue(s.LYRICS_CLEAN_QUERY)
        self.assertEqual(
            s.LYRICS_EXTENSIONS,
            [".opus", ".mp3", ".flac", ".m4a", ".ogg", ".wma", ".wav", ".aac"],
        )

    def test_from_dict_coercion_and_clamping(self) -> None:
        s = LyricsSettings.from_dict(
            {
                "LYRICS_WORKERS": 999,          # clamped
                "LYRICS_MAX_RETRIES": -3,       # clamped to 0
                "LYRICS_RETRY_DELAY": "not-a-number",  # falls back
                "LYRICS_OVERWRITE": "yes",      # string -> bool
                "LYRICS_EXTENSIONS": ["mp3", ".FLAC"],  # dotted + lowered
                "LYRICS_PROVIDERS": "Lrclib",   # bare string -> list of one
                "LYRICS_LANG": "  FA  ",
                "LYRICS_PLAIN_OK": True,
            }
        )
        self.assertEqual(s.LYRICS_WORKERS, 16)
        self.assertEqual(s.LYRICS_MAX_RETRIES, 0)
        self.assertEqual(s.LYRICS_RETRY_DELAY, 2.0)
        self.assertTrue(s.LYRICS_OVERWRITE)
        self.assertFalse(s.skip_existing())
        self.assertEqual(s.LYRICS_EXTENSIONS, [".mp3", ".flac"])
        self.assertEqual(s.LYRICS_PROVIDERS, ["Lrclib"])
        self.assertEqual(s.LYRICS_LANG, "fa")
        self.assertTrue(s.LYRICS_PLAIN_OK)

    def test_bad_data_falls_back_to_defaults(self) -> None:
        s = LyricsSettings.from_dict(None)
        self.assertEqual(s, LyricsSettings())
        junk = LyricsSettings.from_dict({"LYRICS_WORKERS": {}})
        self.assertEqual(junk.LYRICS_WORKERS, 3)

    def test_round_trip(self) -> None:
        s = LyricsSettings()
        s.LYRICS_PROVIDERS = ["Lrclib", "NetEase"]
        s.LYRICS_MIN_INTERVAL = 1.5
        clone = LyricsSettings.from_dict(s.to_dict())
        self.assertEqual(clone, s)

    def test_config_from_settings(self) -> None:
        s = LyricsSettings()
        s.LYRICS_OVERWRITE = True
        s.LYRICS_PLAIN_OK = True
        s.LYRICS_EXTENSIONS = ["mp3"]
        cfg = FetchConfig.from_settings(s, Path("/tmp/music"))
        self.assertFalse(cfg.skip_existing)      # overwrite on
        self.assertFalse(cfg.synced_only)        # plain accepted
        self.assertEqual(cfg.extensions, [".mp3"])
        self.assertEqual(cfg.music_dir, Path("/tmp/music"))


# ----------------------------------------------------------------------
# 4. Discovery, writes, reports
# ----------------------------------------------------------------------


class DiscoveryAndOutputTests(unittest.TestCase):
    def test_collect_filters_by_extension_recursively(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_library(root)
            files = collect_audio_files(root, [".mp3", ".flac", ".opus"])
            self.assertEqual(
                [f.name for f in files], ["a.mp3", "b.flac", "c.opus"]
            )
            # Extensions without the leading dot still work.
            files2 = collect_audio_files(root, "mp3".split())
            self.assertEqual([f.name for f in files2], ["a.mp3"])

    def test_atomic_write_leaves_no_tmp_and_correct_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "track.lrc"
            atomic_write_lrc(target, SYNCED)
            self.assertEqual(target.read_text(encoding="utf-8"), SYNCED)
            leftovers = list(Path(tmp).glob("*.tmp"))
            self.assertEqual(leftovers, [])

    def test_reports_written_per_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = [
                FileResult("x.mp3", "found", "", "A - T"),
                FileResult("y.mp3", "not_found", "", "B - T"),
                FileResult("z.mp3", "error", "boom", "C - T"),
                FileResult("w.mp3", "metadata_error", "missing tags"),
                FileResult("v.mp3", "skipped"),
            ]
            write_reports(root, results)
            report = json.loads((root / "lyrics_report.json").read_text("utf-8"))
            self.assertEqual(len(report), 5)
            self.assertEqual(report[0]["status"], "found")
            self.assertIn("y.mp3", (root / "lyrics_not_found.txt").read_text("utf-8"))
            failed = (root / "lyrics_failed.txt").read_text("utf-8")
            self.assertIn("z.mp3", failed)
            self.assertIn("w.mp3", failed)

    def test_no_report_files_for_empty_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_reports(root, [])
            self.assertFalse((root / "lyrics_report.json").exists())


# ----------------------------------------------------------------------
# 5. Full pipeline (provider + tags monkeypatched)
# ----------------------------------------------------------------------


class RunFetchTests(unittest.TestCase):
    def _library(self, tmp: Path) -> None:
        _make_library(tmp)
        (tmp / "sub" / "done.opus").write_bytes(b"fake")
        (tmp / "sub" / "done.lrc").write_text(SYNCED, encoding="utf-8")

    def test_found_not_found_skip_and_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._library(root)

            tags = {
                "a.mp3": ("Artist A", "Title A"),
                "b.flac": ("Artist B", "Title B"),
                "c.opus": ("Artist C", "Title C"),
                "done.opus": ("Artist D", "Title D"),
            }
            hits = {"Artist A - Title A": SYNCED}

            def fake_read_metadata(path: Path):
                name = path.name
                if name == "done.opus":
                    return tags[name]
                return tags[name]

            def fake_search(artist: str, title: str, cfg, stop=None):
                key = f"{artist} - {title}"
                if key in hits:
                    return hits[key]
                return None

            with mock.patch("ytget_gui.lyrics_core.read_metadata", fake_read_metadata), \
                 mock.patch("ytget_gui.lyrics_core.search_lyrics", fake_search):
                cfg = FetchConfig(music_dir=root, workers=2, dry_run=False)
                lines: list[str] = []
                stats, results = run_fetch(
                    cfg,
                    log=lines.append,
                    progress=lambda d, t: None,
                    stop=threading.Event(),
                    clock=lambda: 0.0,
                )

            # a.mp3 found, b.flac + c.opus not found, done.opus skipped
            self.assertEqual(stats.total, 4)
            self.assertEqual(stats.found, 1)
            self.assertEqual(stats.not_found, 2)
            self.assertEqual(stats.skipped, 1)
            self.assertEqual(stats.error, 0)
            self.assertEqual(
                (root / "sub" / "a.lrc").read_text(encoding="utf-8"), SYNCED
            )
            self.assertFalse((root / "sub" / "b.lrc").exists())
            # The skipped track keeps its original .lrc untouched.
            self.assertEqual((root / "sub" / "done.lrc").read_text("utf-8"), SYNCED)
            self.assertTrue((root / "lyrics_report.json").exists())

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_library(root)
            with mock.patch(
                "ytget_gui.lyrics_core.read_metadata",
                lambda p: ("Artist", "Title"),
            ), mock.patch(
                "ytget_gui.lyrics_core.search_lyrics",
                lambda a, t, cfg, stop=None: SYNCED,
            ):
                cfg = FetchConfig(music_dir=root, dry_run=True)
                stats, results = run_fetch(
                    cfg, log=lambda s: None, progress=lambda d, t: None,
                    stop=threading.Event(), clock=lambda: 0.0,
                )
            self.assertEqual(stats.found, 3)
            self.assertEqual(list(root.rglob("*.lrc")), [])

    def test_plain_lyrics_never_written_as_lrc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_library(root)
            # A provider that ignores the synced-only request and returns
            # plain text must not produce an .lrc file.
            with mock.patch(
                "ytget_gui.lyrics_core.read_metadata",
                lambda p: ("Artist", "Title"),
            ), mock.patch(
                "ytget_gui.lyrics_core.search_lyrics",
                lambda a, t, cfg, stop=None: PLAIN,
            ):
                cfg = FetchConfig(music_dir=root, dry_run=False)
                stats, _ = run_fetch(
                    cfg, log=lambda s: None, progress=lambda d, t: None,
                    stop=threading.Event(), clock=lambda: 0.0,
                )
            self.assertEqual(stats.found, 0)
            self.assertEqual(list(root.rglob("*.lrc")), [])

    def test_tag_error_counted_not_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_library(root)
            with mock.patch(
                "ytget_gui.lyrics_core.read_metadata",
                mock.MagicMock(side_effect=ValueError("Unsupported or unreadable audio file")),
            ):
                cfg = FetchConfig(music_dir=root, workers=1)
                stats, _ = run_fetch(
                    cfg, log=lambda s: None, progress=lambda d, t: None,
                    stop=threading.Event(), clock=lambda: 0.0,
                )
            self.assertEqual(stats.metadata_error, 3)
            self.assertEqual(stats.error, 0)

    def test_missing_folder_is_reported_not_raised(self) -> None:
        cfg = FetchConfig(music_dir=Path("/nonexistent/definitely/missing"))
        stats, results = run_fetch(
            cfg, log=lambda s: None, progress=lambda d, t: None,
            stop=threading.Event(), clock=lambda: 0.0,
        )
        self.assertEqual(stats.total, 0)

    def test_on_stats_streams_live_counters(self) -> None:
        """The dialog's live chips are driven by on_stats snapshots."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_library(root)
            snapshots: list[RunStats] = []
            with mock.patch(
                "ytget_gui.lyrics_core.read_metadata",
                lambda p: ("Artist", "Title"),
            ), mock.patch(
                "ytget_gui.lyrics_core.search_lyrics",
                lambda a, t, cfg, stop=None: SYNCED,
            ):
                cfg = FetchConfig(music_dir=root, workers=1, dry_run=True)
                stats, _ = run_fetch(
                    cfg, log=lambda s: None, progress=lambda d, t: None,
                    stop=threading.Event(), clock=lambda: 0.0,
                    on_stats=snapshots.append,
                )
            # First snapshot after the scan (total known, nothing processed),
            # then one per completed file.
            self.assertGreaterEqual(len(snapshots), 4)
            self.assertEqual(snapshots[0].total, 3)
            self.assertEqual(snapshots[0].found, 0)
            self.assertEqual(snapshots[-1].total, 3)
            self.assertEqual(snapshots[-1].found, 3)
            # Snapshots are copies, not the live stats object.
            self.assertIsNot(snapshots[-1], stats)


if __name__ == "__main__":
    unittest.main()
