# YTGet Security Audit Report — 2.8.7

**Date:** 2026-12-03
**Audited baseline:** commit `56287e7f61f5f252aea8421a02836984f4aedc9d` (`main`, tag 2.8.6)
**Delivered version:** 2.8.7 (this source tree)
**Scope:** complete repository — all 43 Python modules (~26,000 lines), tests, packaging, GitHub Actions workflows, documentation
**Method:** manual line-by-line review of all security-relevant code paths, pattern-based sweeps (`shell=True`, `eval`, `exec`, `pickle`, subprocess, network calls, file I/O, Qt rich-text sinks), OWASP-oriented reasoning with CWE classification, static analysis (bandit), dependency scanning (pip-audit), and a 345-test regression suite (35 new security tests).

---

## 1. Executive summary

The 2.8.6 codebase is **unusually well-hardened for a desktop downloader**. The audit confirmed the following pre-existing guarantees, which needed no change:

- **No shell invocation anywhere.** Every subprocess call is an argv list via `subprocess.Popen`/`run` with `shell=False` (centralised in `workers/proc.py`). No `os.system`, `os.popen`, `eval`, `exec`, `pickle` or `yaml.load` anywhere in the codebase.
- **yt-dlp hard-invoked safely:** `--ignore-config` on every run (defeats user-level yt-dlp config files containing `--exec`), URL placed after `--`, dangerous flags (`--exec`, `--batch-file`, `--config-locations`, `--plugin-dirs`, `--load-info-json`, …) blocklisted in user-supplied extra arguments (`utils/cli_args.py`), including short-flag clustering and optparse abbreviation prefixes.
- **Update mechanism:** TLS verification cannot be switched off for update traffic; download URLs are pinned to `https://github.com/<official-owner>/<official-repo>/releases/download/`; Deno zip extraction rejects absolute and `..` member names and caps entry size; downloads staged with `mkstemp` + `os.replace`.
- **URL validation:** scheme allowlist (http/https), rejection of embedded credentials, control characters and malformed netlocs; host-based (not substring) YouTube/Spotify classification that resists `evil.example/?x=youtube.com`.
- **Queue file parsing:** `options` dict filtered to a 6-key scalar allowlist; URLs re-validated; atomic persistence with `mkstemp`/`fsync`/`os.replace`; no unsafe deserialisation (plain JSON with per-key type coercion).
- **Power actions** (Shutdown/Sleep/Restart): allowlist-validated action names selecting hardcoded argv lists — no user data in any command.
- **Secrets:** cookie values never logged (only counts/sizes); cookies.txt 0600 on POSIX with atomic replace; subprocess arguments deliberately omitted from logs; `GITHUB_TOKEN` used only in an Authorization header.
- **No QWebEngineView** anywhere; no plugin loading of remote code.

The audit nevertheless found **8 vulnerabilities** (2 medium, 5 low, 1 informational-but-fixed) and **6 hardening gaps**, all of which are fixed in 2.8.7 with regression tests. The overall theme: *values that the GUI validates at entry were not always re-validated when they arrived from disk (`config.json`, `queue.json`) or from downloaded content.*

---

## 2. Vulnerabilities found and fixed

### V-01 — Path traversal via `queue.json` `name_suffix` (CWE-22) — Medium
**Where:** `ytget_gui/queue/model.py` (`from_dict`), `ytget_gui/workers/download_worker.py` (`_output_flags`).

A queue item's `name_suffix` (the quality tag appended when two formats of one URL share a container) was only length-trimmed on load. A hand-edited or downloaded/shared `queue.json` containing `"name_suffix": "../../../somewhere"` flowed verbatim into the yt-dlp `-o` output template, writing the next download **outside the downloads folder**. The "Load Queue…" feature makes this reachable by opening a queue file received from anyone.

A `%` in the suffix could additionally inject output-template fields (e.g. `%(filepath)s`).

**Fix:** the suffix is now passed through `safe_stem()` on queue load *and* re-sanitised in the worker where the template is assembled (defence in depth), and literal `%` is escaped to `%%` in the non-forced-title branch. Empty suffixes stay empty.
**Regression tests:** `test_v287_security.py::NameSuffixTraversalTests` (5 tests), plus a live execution check during the audit (the built yt-dlp command with a hostile suffix provably stays inside the downloads dir).

### V-02 — Argument injection via SpotDL passthrough settings (CWE-78) — Medium
**Where:** `ytget_gui/spotdl_settings.py`, `ytget_gui/workers/spotdl_worker.py`.

`SPOTDL_YT_DLP_ARGS` is forwarded verbatim as the value of spotdl's `--yt-dlp-args`, which spotdl passes to its embedded yt-dlp. Unlike the main "extra yt-dlp arguments" field, it was never screened. A hand-edited `config.json` (or a "recommended settings" snippet pasted from a forum) containing `--exec <command>` would execute that command at the next Spotify download. `SPOTDL_FFMPEG_ARGS` was likewise unparsed.

**Fix:** both fields are validated on load (`normalise()`), and re-screened at the point of use in the worker, with the exact blocklist logic used for `EXTRA_YTDLP_ARGS` (`--exec*`, `--batch-file`/`-a`, `--config-locations`, `--plugin-dirs`, `--load-info-json`, simulation/printing flags, `--`), including abbreviation and clustered-short-flag handling. Unusable values reset to the safe default; the worker additionally drops them rather than trusting an unsanitised snapshot.
**Regression tests:** `SpotdlHardeningTests` (8 tests).

### V-03 — SpotDL output template escape (CWE-22) — Low
**Where:** `ytget_gui/workers/spotdl_worker.py` (`_build_command`).

`SPOTDL_OUTPUT` was joined onto `DOWNLOADS_DIR` with `Path(...) / template`. An absolute template (`/etc/...`, `C:\...`) silently *replaced* the downloads dir (pathlib semantics), and `../` segments escaped it.

**Fix:** new `_sanitise_output_template()` rejects absolute paths (Windows and POSIX forms), any `..` segment, and control characters; subfolder templates (`Spotify/{artists}…`) remain supported. Applied on settings load and again in the worker.
**Regression tests:** `SpotdlHardeningTests::test_output_template_*` (2 tests) + worker-level test.

### V-04 — Stored custom filename templates bypass dialog validation (CWE-22) — Low
**Where:** `ytget_gui/filename_rules.py` (`normalise_rules`), `ytget_gui/settings.py`.

`validate_template()` (field allowlist, separator ban, `%%` masking) was only enforced by the Preferences dialog. A hand-edited `config.json` custom template containing `/`, `..` or unknown fields reached the yt-dlp `-o` template unsanitised — both the per-site rule table and the global `CUSTOM_FILENAME_TEMPLATE`.

**Fix:** `normalise_rules()` now re-validates every stored custom template (invalid → falls back to "use general setting"), and `CUSTOM_FILENAME_TEMPLATE` gained a settings-level `_VALIDATORS` entry that blanks unusable values (which `effective_choice` already treats as "not configured").
**Regression tests:** `FilenameTemplateLoadTests` (4 tests).

### V-05 — Markup injection in the Lyrics tool log (CWE-79) — Medium
**Where:** `ytget_gui/dialogs/lyrics_dialog.py` (`_append_log`).

The lyrics log used `QTextEdit.append()` (rich text) with unescaped text. Titles/artists are read from local audio-file tags — i.e. from **downloaded, attacker-authored content** — so a tag like `<img src=…>` / `<a href=…>` was rendered as markup, enabling log spoofing. (The main console and the update manager already escaped; this dialog was the one omission.)

**Fix:** all text and the colour parameter are HTML-escaped.
**Regression tests:** `LyricsLogEscapingTests`.

### V-06 — Proxy credentials leaked to the console log (CWE-532) — Low/Medium
**Where:** `ytget_gui/main_window.py` (`_active_options_summary`).

The "Active: …" startup/preferences line echoed `PROXY_URL` verbatim. The proxy validator explicitly permits `http://user:password@host`, and the console has a one-click **Copy** button intended for bug reports — so credentials ended up in pasted logs.

**Fix:** new `redact_url_credentials()` (`utils/text.py`) replaces the userinfo with `***` (authority-scoped, so `@` in a path is not misparsed); the setting itself is untouched.
**Regression tests:** `ProxyRedactionTests` (4 tests).

### V-07 — Unqualified Windows power-action binaries (CWE-426) — Low
**Where:** `ytget_gui/main_window.py` (`_post_action_command`).

`shutdown` / `rundll32.exe` were launched by bare name, so Windows' CreateProcess search order (application dir, **current working directory**, system dirs, PATH) resolved them. A planted `shutdown.exe` in the CWD would run with the user's privileges.

**Fix:** binaries now resolve explicitly from `%SystemRoot%\System32` (with a bare-name fallback only if that is missing); macOS `osascript`/`pmset` resolve via `shutil.which` with `/usr/bin` fallback.
**Regression tests:** `PowerActionCommandTests` (2 tests, incl. a fake System32 tree).

### V-08 — Latent quoting weaknesses (CWE-78) — Informational
**Where:** `ytget_gui/utils/opener.py` (`explorer /select,"{path}"`), `ytget_gui/autostart.py` (`_quote`).

The one remaining string-form `Popen` embedded the selected path inside a quoted command string; a `"` in the path could break out into extra Explorer arguments (Windows forbids `"` in filenames, but the path can arrive from a hand-edited queue file). The Windows autostart quoter did not escape embedded quotes.

**Fix:** the Explorer path now rejects any path containing `"` and falls back to opening the parent folder; autostart uses correct Windows argv quoting (wrap + double embedded quotes).
**Regression tests:** `AutostartQuotingTests` (2 tests); the Explorer guard is Windows-only and covered by code review (not unit-testable on POSIX without heavy mocking).

---

## 3. Hardening measures

| ID | Measure | CWE | Where |
|----|---------|-----|-------|
| H-01 | Log files (`ytget.log`, `crash.log`) and the `logs/` dir are created 0600/0700 on POSIX, and the rotation handler re-applies the mode after every rollover. | CWE-732 | `crashlog.py` |
| H-02 | `cookies.txt` gets a best-effort user-only ACL on Windows via `icacls` (best-effort, non-fatal). POSIX already used 0600. | CWE-732 | `workers/cookies.py` |
| H-03 | Explicit 40 MP decompression-bomb ceiling (Pillow default ~179 MP) for cover-art cropping and AVIF thumbnail conversion. | CWE-400 | `utils/images.py`, `cover_crop_worker.py`, `thumb_fetcher.py` |
| H-04 | Import Links parses at most 5,000 links per file (was unbounded table construction on the GUI thread). | CWE-400 | `dialogs/link_io.py` |
| H-05 | Lyric provider responses larger than 512 KiB are refused before being written to `.lrc` sidecars. | CWE-400 | `lyrics_core.py` |
| H-06 | Cache-key SHA-1 digests flagged `usedforsecurity=False` so they are not misread as a security primitive (also silences the one bandit HIGH). | — | `utils/text.py` |

---

## 4. Verified-secure areas (no changes needed)

- **Command construction (yt-dlp):** `--ignore-config`, `--` before URL, blocklisted extra args, per-postprocessor scoped `--postprocessor-args`, `shlex.join` for embedded lists. Verified end-to-end by executing worker-built commands with yt-dlp 2026.11.23.
- **Subprocess lifecycle:** every worker registers its Popen under a lock immediately, kills the whole process tree (POSIX process group / Windows `taskkill /T`) with SIGTERM→SIGKILL escalation and zombie reaping; timeouts on every blocking `communicate`.
- **Update manager:** TLS forced on for update checks and downloads; per-tool GitHub repo path pinning; redirect-based latest-version fallback; zip-slip-guarded Deno extraction with size cap; `mkstemp` staging; installs only into the private `DATA_DIR/bin`.
- **Networking:** all in-process HTTP via `requests` with explicit timeouts and `verify` from the central TLS resolver; a custom CA keeps verification **on**; `IGNORE_SSL_ERRORS` is a user opt-in that never applies to update traffic.
- **Clipboard watcher:** URL validation + host-based site classification + per-pass cap (25) + dedup + ask/block policies.
- **Cookies:** value filtering (auth-relevant names only), count/byte budgets, atomic write, 0600, no secret logging, passed to subprocesses by path only.
- **Crash handling:** bounded logs, no cookie/token content in any log path.
- **Queue persistence:** atomic writes with generation guard; options allowlist; `name_suffix` now sanitised (V-01); no path from queue data is ever used to delete files.
- **GitHub Actions workflows:** versions derived from `ytget_gui/_version.py` (single source of truth); no pull_request_target usage; no secrets echoed.

---

## 5. Tests and verification performed (actual results)

| Check | Result |
|---|---|
| Baseline test suite (2.8.6, before changes) | **310 passed, 117 subtests passed** (Python 3.12, PySide6 6.12.1, offscreen Qt, Linux) |
| Full suite after fixes + version bump | **345 passed, 117 subtests passed** (310 original + 35 new security tests; zero regressions) |
| `compileall` + import of every module | **OK, no failures** |
| Offscreen GUI startup (real `MainWindow`, shown 1.5 s) | **OK — window title "YTGet · 2.8.7"** |
| Real yt-dlp execution of worker-built commands (metadata fetch + generic download) | **Command construction and execution verified**; YouTube answered the sandbox IP with its "confirm you're not a bot" check and Wikimedia/Google sample hosts with HTTP 429 — the app relayed and classified these correctly. A completed media transfer could not be observed from this environment (see §6). |
| bandit (r, medium+ filters reviewed; all findings triaged) | **0 HIGH remaining** (SHA-1 flagged `usedforsecurity=False`); remaining LOW items are audited patterns (argv-list subprocess, best-effort except/pass) |
| pip-audit on `requirements.txt` (no-deps) | **No known vulnerabilities** |
| pip-audit on the sandbox environment (transitive) | Advisories exist for the *sandbox's pre-installed* `urllib3 2.6.3`, `certifi 2026.2.25`, `idna 3.11`, `requests 2.32.5` (fix versions: urllib3 ≥ 2.8.0, certifi ≥ 2026.10.18, idna ≥ 3.15, requests ≥ 2.33.0). The project pins nothing, so fresh installs pick up the patched releases. |
| Packaging metadata consistency | `ReleaseVersionTests` green: `_version.py` = 2.8.7, `pyproject.toml` = 2.8.7.0, `Info.plist` = 2.8.7, `version_info.txt` filevers (2, 8, 7, 0), installer default updated |

**Test environment limitations (stated explicitly):**
- Tests ran on **Python 3.12.16**; the project declares `requires-python >= 3.13`. No 3.13-only syntax is used in the audited code and the full suite passes on 3.12, but I could not run the suite on 3.13 in this environment.
- PySide6 ran headless (`QT_QPA_PLATFORM=offscreen`) on Linux; Windows/macOS-specific code paths (registry autostart, Explorer selection, icacls, osascript) were verified by code review and mocked tests, **not** on their native platforms.
- Full network downloads could not be completed (see above); FFmpeg-dependent integration tests (`test_tag_guard`, `test_v284_media_integration`) skip themselves when ffmpeg is absent and passed where runnable.
- PyInstaller/Inno Setup packaging was not executed (no Windows toolchain in this environment); packaging configs were validated by inspection and the version-consistency tests.

---

## 6. Remaining vulnerabilities, limitations and unverified areas

1. **Supply-chain trust for tool updates.** yt-dlp/spotdl/Deno binaries are downloaded over TLS from their official GitHub release repositories, but **no checksum/signature verification** is performed — those projects do not publish signatures in a form the app could verify offline. A compromise of GitHub or of those repositories would propagate. Fixing this requires upstream publishing of signed artifacts; documented as accepted risk.
2. **Proxy credentials on the command line.** `--proxy` is passed to yt-dlp/spotdl on the argv (the CLIs offer no environment-variable alternative), so credentials are visible in local process listings on multi-user machines. Documented; no safe fix available without upstream CLI changes.
3. **`requirements.txt` is unpinned.** Deliberate maintainer choice; users must keep dependencies current to receive upstream security fixes (see §5 for the current advisory floor).
4. **Clipboard watcher "allow" policy (default).** Any copied http(s) URL from an allowlisted site is auto-queued; this is the feature's purpose, but users who copy sensitive private links should keep the watcher off or set the unlisted policy to ask/block.
5. **Browser cookie export** stores a pruned YouTube/Google cookie jar on disk (permissions hardened in this release). Any on-disk credential store is a target for malware running as the same user; this is inherent to the feature.
6. **Not verified in this audit:** native behaviour on Windows/macOS; PyInstaller frozen-build behaviour; the `browser_cookie3` keychain-access paths against real browser profiles; large-playlist memory behaviour beyond the code's existing bounds.

---

## 7. Files changed in 2.8.7

**Security fixes:** `ytget_gui/queue/model.py`, `ytget_gui/workers/download_worker.py`, `ytget_gui/spotdl_settings.py`, `ytget_gui/workers/spotdl_worker.py`, `ytget_gui/filename_rules.py`, `ytget_gui/settings.py`, `ytget_gui/dialogs/lyrics_dialog.py`, `ytget_gui/main_window.py`, `ytget_gui/utils/text.py`, `ytget_gui/utils/opener.py`, `ytget_gui/autostart.py`

**Hardening:** `ytget_gui/crashlog.py`, `ytget_gui/workers/cookies.py`, `ytget_gui/utils/images.py` (new), `ytget_gui/workers/cover_crop_worker.py`, `ytget_gui/workers/thumb_fetcher.py`, `ytget_gui/dialogs/link_io.py`, `ytget_gui/lyrics_core.py`

**Tests:** `tests/test_v287_security.py` (new, 35 tests), `tests/test_v284_quality.py` (version pins)

**Version/docs:** `ytget_gui/_version.py`, `pyproject.toml`, `version_info.txt`, `Info.plist`, `packaging/windows/ytget.iss`, `CHANGELOG.md`, `RELEASE_NOTES.md`, `README.md`, `README.fa.md`, `docs/index.html`, `docs/fa.html`

**Bottom line:** 2.8.7 closes every finding this audit could confirm and verify. It is not a claim of complete security — the areas in §6 remain, and are documented rather than hidden.
