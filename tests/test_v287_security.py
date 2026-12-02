"""Security regression tests for the 2.8.7 hardening pass.

Each test pins one fix from the 2.8.7 security audit so the vulnerability
cannot silently reappear in a later refactor:

  - queue.json ``name_suffix`` path traversal (CWE-22)
  - spotdl yt-dlp/ffmpeg passthrough argument injection (CWE-78)
  - spotdl ``--output`` template escaping the downloads folder (CWE-22)
  - stored custom filename templates bypassing dialog validation (CWE-22)
  - proxy credentials appearing in the console log (CWE-532)
  - unqualified Windows power-action binaries (CWE-426)
  - Windows autostart registry quoting (CWE-78)
  - unbounded link-file import (CWE-400)
  - oversized lyric provider responses (CWE-400)
  - log file permissions (CWE-732)
"""

from __future__ import annotations

import json
import os
import platform
import tempfile
import unittest
from pathlib import Path
from unittest import mock

YT = "https://www.youtube.com/watch?v=AAAAAAAAAAA"


class NameSuffixTraversalTests(unittest.TestCase):
    """A shared/hand-edited queue.json must not steer -o outside the
    downloads directory, and must not inject yt-dlp template fields."""

    def _worker_template(self, suffix: str) -> str:
        from ytget_gui.settings import AppSettings
        from ytget_gui.workers import download_worker as dw

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = AppSettings(DATA_DIR=root / "data", DOWNLOADS_DIR=root / "dl")
            s.COOKIES_FROM_BROWSER = "firefox"  # avoid the forced-title branch
            worker = dw.DownloadWorker(
                {"url": YT, "title": "T", "format_code": "bestaudio",
                 "name_suffix": suffix},
                s,
            )
            flags = worker._output_flags(
                is_playlist=False, is_audio=True, is_yt_music=False, is_flat=False,
            )
            return flags[flags.index("-o") + 1]

    def test_traversal_suffix_is_neutralised_in_worker(self):
        template = self._worker_template("../../../etc/evil")
        # No traversal sequence and no separator may survive into the -o
        # template; the neutralised literal (".. .. etc evil") is harmless.
        self.assertNotIn("../", template)
        self.assertNotIn("..\\", template)
        self.assertNotIn("\\\\", template)
        name = template.rsplit("/", 1)[-1]
        self.assertNotIn("/", name.replace("%(ext)s", "x"))

    def test_template_field_injection_is_escaped(self):
        template = self._worker_template("%(ext)s")
        self.assertIn("%%(ext)s", template)
        # The unescaped field must not appear in the suffix position.
        self.assertNotIn(" %(ext)s.", template)

    def test_from_dict_sanitises_suffix(self):
        from ytget_gui.queue.model import QueueItem

        item = QueueItem.from_dict({"url": YT, "name_suffix": "../../pwn"})
        self.assertIsNotNone(item)
        assert item is not None
        # Separators are gone, so the leftover literal cannot traverse.
        self.assertNotIn("/", item.name_suffix)
        self.assertNotIn("\\", item.name_suffix)
        self.assertNotEqual(item.name_suffix, "..")
        self.assertNotIn("../", item.name_suffix)

    def test_from_dict_keeps_empty_suffix_empty(self):
        from ytget_gui.queue.model import QueueItem

        item = QueueItem.from_dict({"url": YT, "name_suffix": ""})
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item.name_suffix, "")

    def test_legitimate_suffix_survives(self):
        from ytget_gui.queue.model import QueueItem

        item = QueueItem.from_dict({"url": YT, "name_suffix": "1080p 2"})
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item.name_suffix, "1080p 2")


class SpotdlHardeningTests(unittest.TestCase):
    def test_exec_in_ytdlp_args_is_reset(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        s = SpotDLSettings.from_dict(
            {"SPOTDL_YT_DLP_ARGS": "--exec whoami"}
        )
        self.assertEqual(
            s.SPOTDL_YT_DLP_ARGS,
            "--sleep-interval 1 --max-sleep-interval 2",
        )

    def test_batch_file_and_config_are_reset(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        for hostile in (
            "--batch-file /etc/passwd",
            "--config-locations /tmp/evil.conf",
            "-a /etc/passwd",
            "--exec-before-download cmd",
        ):
            s = SpotDLSettings.from_dict({"SPOTDL_YT_DLP_ARGS": hostile})
            self.assertEqual(
                s.SPOTDL_YT_DLP_ARGS,
                "--sleep-interval 1 --max-sleep-interval 2",
                msg=hostile,
            )

    def test_benign_ytdlp_args_survive(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        s = SpotDLSettings.from_dict(
            {"SPOTDL_YT_DLP_ARGS": "--sleep-interval 3 --retries 5"}
        )
        self.assertEqual(s.SPOTDL_YT_DLP_ARGS, "--sleep-interval 3 --retries 5")

    def test_multiline_ffmpeg_args_reset(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        s = SpotDLSettings.from_dict({"SPOTDL_FFMPEG_ARGS": "-y\nrm -rf /"})
        self.assertEqual(s.SPOTDL_FFMPEG_ARGS, "")

    def test_output_template_traversal_resets_to_default(self):
        from ytget_gui.spotdl_settings import (
            DEFAULT_OUTPUT_TEMPLATE, SpotDLSettings,
        )

        for hostile in (
            "../../tmp/stolen.{output-ext}",
            "/etc/evil.{output-ext}",
            "C:\\Users\\x\\stolen.{output-ext}",
            "C:/abs/path.{output-ext}",
            "ok/../escape.{output-ext}",
        ):
            s = SpotDLSettings.from_dict({"SPOTDL_OUTPUT": hostile})
            self.assertEqual(
                s.SPOTDL_OUTPUT, DEFAULT_OUTPUT_TEMPLATE, msg=hostile
            )

    def test_output_template_subfolder_stays_allowed(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        s = SpotDLSettings.from_dict(
            {"SPOTDL_OUTPUT": "Spotify/{artists} - {title}.{output-ext}"}
        )
        self.assertEqual(
            s.SPOTDL_OUTPUT, "Spotify/{artists} - {title}.{output-ext}"
        )

    def test_invalid_proxy_cleared(self):
        from ytget_gui.spotdl_settings import SpotDLSettings

        s = SpotDLSettings.from_dict({"SPOTDL_PROXY": "not a url at all"})
        self.assertEqual(s.SPOTDL_PROXY, "")

    def test_worker_output_stays_inside_downloads_dir(self):
        from ytget_gui.settings import AppSettings
        from ytget_gui.spotdl_settings import SpotDLSettings
        from ytget_gui.workers.spotdl_worker import SpotDLWorker

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = AppSettings(DATA_DIR=root / "data", DOWNLOADS_DIR=root / "dl")
            s.SPOTDL = SpotDLSettings.from_dict(
                {"SPOTDL_OUTPUT": "../../escape.{output-ext}"}
            )
            worker = SpotDLWorker({"url": "https://open.spotify.com/track/x"}, s)
            cmd = worker._build_command(root / "spotdl")
            out = cmd[cmd.index("--output") + 1]
            self.assertTrue(
                str(out).startswith(str(s.DOWNLOADS_DIR)),
                msg=f"--output escaped the downloads dir: {out}",
            )
            self.assertNotIn("..", str(out))

    def test_worker_drops_exec_passthrough(self):
        from ytget_gui.settings import AppSettings
        from ytget_gui.spotdl_settings import SpotDLSettings
        from ytget_gui.workers.spotdl_worker import SpotDLWorker

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = AppSettings(DATA_DIR=root / "data", DOWNLOADS_DIR=root / "dl")
            s.SPOTDL = SpotDLSettings(SPOTDL_YT_DLP_ARGS="--exec whoami")
            worker = SpotDLWorker({"url": "https://open.spotify.com/track/x"}, s)
            cmd = worker._build_command(root / "spotdl")
            if "--yt-dlp-args" in cmd:
                value = cmd[cmd.index("--yt-dlp-args") + 1]
                self.assertNotIn("--exec", value)
            else:
                # The hostile passthrough was dropped entirely.
                pass


class FilenameTemplateLoadTests(unittest.TestCase):
    def test_custom_rule_template_with_traversal_falls_back(self):
        from ytget_gui import filename_rules as fr

        rules = fr.normalise_rules(
            {"youtube_video": {"format": "custom", "custom": "../%(title)s"}}
        )
        self.assertEqual(rules["youtube_video"]["format"], fr.GLOBAL_CHOICE)
        self.assertEqual(rules["youtube_video"]["custom"], "")

    def test_custom_rule_template_with_separator_falls_back(self):
        from ytget_gui import filename_rules as fr

        rules = fr.normalise_rules(
            {"youtube_video": {"format": "custom", "custom": "a/b %(title)s"}}
        )
        self.assertEqual(rules["youtube_video"]["format"], fr.GLOBAL_CHOICE)

    def test_valid_custom_rule_template_survives_load(self):
        from ytget_gui import filename_rules as fr

        rules = fr.normalise_rules(
            {"youtube_video": {"format": "custom", "custom": "%(uploader)s - %(title)s"}}
        )
        self.assertEqual(rules["youtube_video"]["format"], "custom")
        self.assertEqual(
            rules["youtube_video"]["custom"], "%(uploader)s - %(title)s"
        )

    def test_global_custom_template_validator(self):
        from ytget_gui import _version  # noqa: F401  (import chain check)
        from ytget_gui.settings import AppSettings

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = AppSettings(DATA_DIR=root / "data", DOWNLOADS_DIR=root / "dl")
            s.apply({"CUSTOM_FILENAME_TEMPLATE": "../%(title)s",
                     "FILENAME_FORMAT": "custom"})
            self.assertEqual(s.CUSTOM_FILENAME_TEMPLATE, "")
            # An unusable custom template must not produce a bare ".%(ext)s"
            # file: effective_choice degrades to the default naming.
            from ytget_gui import filename_rules as fr
            _choice, custom = fr.effective_choice(s, YT, False)
            self.assertEqual(custom, "")

            s.apply({"CUSTOM_FILENAME_TEMPLATE": "%(uploader)s - %(title)s"})
            self.assertEqual(
                s.CUSTOM_FILENAME_TEMPLATE, "%(uploader)s - %(title)s"
            )


class ProxyRedactionTests(unittest.TestCase):
    def test_credentials_removed(self):
        from ytget_gui.utils.text import redact_url_credentials

        self.assertEqual(
            redact_url_credentials("http://user:secret@proxy.local:8080"),
            "http://***@proxy.local:8080",
        )
        self.assertEqual(
            redact_url_credentials("socks5://alice@10.0.0.1:1080"),
            "socks5://***@10.0.0.1:1080",
        )

    def test_plain_url_unchanged(self):
        from ytget_gui.utils.text import redact_url_credentials

        for url in ("http://proxy.local:8080", "https://example.com/x", ""):
            self.assertEqual(redact_url_credentials(url), url)

    def test_credentials_with_path(self):
        from ytget_gui.utils.text import redact_url_credentials

        self.assertEqual(
            redact_url_credentials("http://u:p@example.com/a@b?c=d"),
            "http://***@example.com/a@b?c=d",
        )

    def test_active_options_summary_redacts(self):
        from ytget_gui.settings import AppSettings

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = AppSettings(DATA_DIR=root / "data", DOWNLOADS_DIR=root / "dl")
            s.PROXY_URL = "http://user:hunter2@proxy.local:3128"
            from ytget_gui.main_window import MainWindow

            holder = mock.Mock()
            holder.settings = s
            holder._pending_options = {}
            holder._describe_options = lambda opts: ""
            summary = MainWindow._active_options_summary(holder)
            joined = ", ".join(summary)
            self.assertIn("proxy http://***@proxy.local:3128", joined)
            self.assertNotIn("hunter2", joined)


class PowerActionCommandTests(unittest.TestCase):
    def test_windows_commands_resolve_from_system32(self):
        from ytget_gui import main_window

        with tempfile.TemporaryDirectory() as tmp:
            system32 = Path(tmp) / "System32"
            system32.mkdir()
            for name in ("shutdown.exe", "rundll32.exe"):
                binary = system32 / name
                binary.write_bytes(b"")
                binary.chmod(0o755)
            with mock.patch.object(
                platform, "system", return_value="Windows"
            ), mock.patch.dict(os.environ, {"SystemRoot": tmp}):
                for action, expected_binary in (
                    ("Shutdown", "shutdown.exe"),
                    ("Restart", "shutdown.exe"),
                ):
                    cmd = main_window.MainWindow._post_action_command(action)
                    self.assertEqual(cmd[0], str(system32 / expected_binary))
                sleep = main_window.MainWindow._post_action_command("Sleep")
                self.assertEqual(sleep[0], str(system32 / "rundll32.exe"))

    def test_linux_commands_are_absolute(self):
        from ytget_gui import main_window

        if platform.system().lower().startswith("win"):
            self.skipTest("POSIX-only check")
        with mock.patch.object(platform, "system", return_value="Linux"), \
             mock.patch("shutil.which", return_value="/usr/bin/systemctl"):
            for action in ("Shutdown", "Restart", "Sleep"):
                cmd = main_window.MainWindow._post_action_command(action)
                self.assertTrue(Path(cmd[0]).is_absolute(), msg=cmd)
                self.assertNotIn("", cmd)


class AutostartQuotingTests(unittest.TestCase):
    def test_windows_quoting_doubles_embedded_quotes(self):
        from ytget_gui import autostart

        with mock.patch.object(autostart, "is_windows", return_value=True):
            self.assertEqual(
                autostart._quote(['C:\\path with space\\app.exe', '--minimized']),
                '"C:\\path with space\\app.exe" "--minimized"',
            )

    def test_posix_quoting_uses_shlex(self):
        import shlex

        from ytget_gui import autostart

        argv = ["/opt/my app", "--delay 30"]
        with mock.patch.object(autostart, "is_windows", return_value=False):
            self.assertEqual(
                autostart._quote(argv), " ".join(shlex.quote(a) for a in argv)
            )


class LinkImportCapTests(unittest.TestCase):
    def test_import_is_capped(self):
        from ytget_gui.dialogs.link_io import MAX_IMPORT_LINKS, parse_link_file

        text = "\n".join(
            f"https://example.com/{i}" for i in range(MAX_IMPORT_LINKS + 500)
        )
        pairs, skipped = parse_link_file(text)
        self.assertEqual(len(pairs), MAX_IMPORT_LINKS)
        self.assertEqual(skipped, 500)

    def test_small_imports_unchanged(self):
        from ytget_gui.dialogs.link_io import parse_link_file

        pairs, skipped = parse_link_file(
            "https://example.com/a\n\nnot a url\nhttps://example.com/b\n"
        )
        self.assertEqual(len(pairs), 2)
        self.assertEqual(skipped, 1)


class LyricsSizeCapTests(unittest.TestCase):
    def test_oversized_lyrics_rejected(self):
        from ytget_gui.lyrics_core import MAX_LYRICS_BYTES, atomic_write_lrc

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.lrc"
            with self.assertRaises(ValueError):
                atomic_write_lrc(target, "x" * (MAX_LYRICS_BYTES + 1))
            self.assertFalse(target.exists())

    def test_normal_lyrics_written(self):
        from ytget_gui.lyrics_core import atomic_write_lrc

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.lrc"
            atomic_write_lrc(target, "[00:01.00] hello")
            self.assertEqual(target.read_text(encoding="utf-8"), "[00:01.00] hello")


class LogPermissionTests(unittest.TestCase):
    def test_rotating_handler_chmods_private(self):
        import logging

        from ytget_gui.crashlog import _PrivateRotatingFileHandler

        if os.name == "nt":
            self.skipTest("POSIX-only permission check")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.log"
            handler = _PrivateRotatingFileHandler(path, delay=True)
            record = logging.LogRecord(
                "t", logging.INFO, __file__, 1, "hello", None, None
            )
            handler.emit(record)
            mode = path.stat().st_mode & 0o777
            self.assertEqual(mode, 0o600)
            handler.close()

    def test_crash_file_restricted(self):
        from ytget_gui import crashlog

        if os.name == "nt":
            self.skipTest("POSIX-only permission check")
        with tempfile.TemporaryDirectory() as tmp:
            crashlog.install(Path(tmp))
            crash_path = Path(tmp) / "logs" / "crash.log"
            self.assertTrue(crash_path.exists())
            self.assertEqual(crash_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                (Path(tmp) / "logs").stat().st_mode & 0o777, 0o700
            )


class ImageLimitTests(unittest.TestCase):
    def test_pixel_ceiling_applied(self):
        from ytget_gui.utils.images import MAX_IMAGE_PIXELS, apply_image_limits

        apply_image_limits()
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        self.assertEqual(Image.MAX_IMAGE_PIXELS, MAX_IMAGE_PIXELS)
        self.assertLess(Image.MAX_IMAGE_PIXELS, 89_000_000)


class LyricsLogEscapingTests(unittest.TestCase):
    def test_append_log_escapes_markup(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 not installed")

        from ytget_gui.dialogs.lyrics_dialog import LyricsToolDialog

        app = QApplication.instance() or QApplication([])
        with mock.patch.object(LyricsToolDialog, "__init__", return_value=None):
            dialog = LyricsToolDialog.__new__(LyricsToolDialog)

        captured = {}

        class _Doc:
            def blockCount(self):
                return 1

        class _View:
            def document(self):
                return _Doc()

            def append(self, html_text):
                captured["html"] = html_text

            def moveCursor(self, *args):
                pass

        dialog.log_view = _View()
        dialog._append_log("<img src=x onerror=1> & 'quoted'", "#ff0000")
        rendered = captured["html"]
        self.assertIn("&lt;img src=x onerror=1&gt;", rendered)
        self.assertNotIn("<img", rendered)
        self.assertIn("&amp;", rendered)


class QueueOptionsAllowlistTests(unittest.TestCase):
    """Pin the pre-existing option allowlist as part of the audit."""

    def test_arbitrary_options_dropped(self):
        from ytget_gui.queue.model import QueueItem

        item = QueueItem.from_dict(
            {"url": YT, "options": {"DOWNLOADS_DIR": "/tmp", "unknown": 1,
                                    "DISABLE_SUBS": True}}
        )
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item.options, {"DISABLE_SUBS": True})


if __name__ == "__main__":
    unittest.main()
