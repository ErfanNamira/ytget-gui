### v 2.8.7

A security and hardening release. A full audit of the 2.8.6 source tree
(OWASP-oriented, CWE-classified) confirmed the architecture's core
guarantees — no shell invocation anywhere, argv-list subprocess calls,
`--ignore-config` on every yt-dlp run, a blocklist on user-supplied
yt-dlp extra arguments, TLS pinned on for software updates, GitHub-repo
pinned download URLs, zip-slip-guarded Deno extraction — and closed
every gap the audit found. No feature was removed; behaviour only
changes where a security fix requires it, and every fix carries a
regression test (see `tests/test_v287_security.py`).

#### Security fixes

- **Path traversal via a shared queue file (CWE-22).** A hand-edited or
  downloaded `queue.json` could set an item's `name_suffix` to
  `../../../somewhere` and steer the next download's output template
  outside the downloads folder. The suffix is now sanitised on queue
  load *and* again where the worker builds the yt-dlp `-o` template,
  which also escapes literal `%` so a suffix can no longer inject
  output-template fields.
- **SpotDL argument injection (CWE-78).** The `SPOTDL_YT_DLP_ARGS`
  passthrough is forwarded to the yt-dlp that spotdl embeds, but was
  never screened; a hand-edited `config.json` could smuggle `--exec`
  (arbitrary command execution) into the next Spotify download. Both
  passthrough fields (`SPOTDL_YT_DLP_ARGS`, `SPOTDL_FFMPEG_ARGS`) are
  now validated on load with the same blocklist the main "extra
  yt-dlp arguments" field uses, and re-screened at the point of use.
- **SpotDL output template escape (CWE-22).** An absolute path or `..`
  segment in `SPOTDL_OUTPUT` escaped the downloads folder; the template
  is now re-validated on load and in the worker (subfolders via `/`
  remain supported).
- **Unsafe stored filename templates (CWE-22).** Custom filename
  templates were only validated in the Preferences dialog, so a
  hand-edited `config.json` could carry `../` or unknown fields
  straight into the output template. Both the per-site rule table and
  the global `CUSTOM_FILENAME_TEMPLATE` are now re-validated on load
  and degrade to the default naming when unusable.
- **Markup injection in the Lyrics tool log (CWE-79).** Titles and
  artists read from local audio tags (attacker-controllable in
  downloaded files) were appended to the log view as rich text; a
  crafted tag could spoof or deface the log. All log text is now
  HTML-escaped.
- **Proxy credentials in the console log (CWE-532).** The "Active:"
  startup line echoed the proxy URL verbatim, including any
  `user:password@` userinfo, and that log has a one-click Copy button
  meant for bug reports. Credentials are now redacted to `***` on the
  way to the log (the actual setting is untouched).
- **Unqualified Windows power-action binaries (CWE-426).** Shutdown /
  Restart / Sleep resolved `shutdown.exe` / `rundll32.exe` through the
  CreateProcess search order, which probes the current working
  directory first. They now resolve explicitly from
  `%SystemRoot%\System32`; the macOS commands resolve via `PATH`.
- **Windows autostart quoting (CWE-78).** The `Run`-key value is now
  built with proper Windows argv quoting (embedded quotes doubled) —
  the previous naive quoting could not split an argument early, but is
  now correct by construction.
- **Explorer `"/select"` argument injection (CWE-78, defence in
  depth).** The one string-form `Popen` left in the app quoted the
  selected path inside a command string; a quote character arriving
  via a hand-edited queue entry is now rejected and falls back to
  opening the containing folder.

#### Hardening

- **Log files are owner-only on POSIX (CWE-732).** `ytget.log`,
  `crash.log` and the `logs/` directory are created 0600/0700, and the
  rotation handler re-applies the mode after every rollover.
- **Windows cookie-jar ACL (CWE-732).** `cookies.txt` now gets a
  best-effort user-only ACL via `icacls` (POSIX already used 0600).
- **Decompression-bomb ceiling for embedded art (CWE-400).** Pillow's
  ~179 MP default ceiling is tightened to 40 MP for cover-art cropping
  and AVIF thumbnail conversion, so a crafted image raises inside the
  existing per-file error handling instead of costing hundreds of
  megabytes.
- **Link import capped (CWE-400).** The Import Links dialog parses at
  most 5000 links per file instead of building an unbounded table on
  the GUI thread.
- **Lyric size cap (CWE-400).** A provider response larger than 512 KiB
  is refused instead of being written verbatim to a `.lrc` sidecar.
- **Cache-key hashes flagged `usedforsecurity=False`** so they are not
  mistaken for (or weakened as) a security primitive.

#### Notes

- The update manager still verifies TLS and pins downloads to the
  official GitHub release repositories of yt-dlp, spotdl and Deno;
  checksums/signatures are not published by those projects in a form
  the app could verify offline, so supply-chain trust remains
  "GitHub over TLS".
- `requirements.txt` intentionally stays unpinned; install the latest
  releases to pick up upstream security fixes (this release was
  audited against yt-dlp 2026.11.x, PySide6 6.12, requests 2.32+).

### v 2.8.6

A feature release: the standalone get_lyrics.py script is now a first-class
tool inside YTGet. **Tools → Fetch Synchronized Lyrics…** opens a
dedicated, modeless dialog that scans any music folder, reads each
track's artist/title tags and fetches time-synced .lrc lyrics via the
syncedlyrics package, writing a matching sidecar next to every track.
The same release also carries a full interface refresh: the entire visual
system was re-graded against a rewritten design-token set — slate-tinted
glass surfaces, focus rings, pressed states, one radius ladder, restyled
tabs and text browsers — with no layout or behaviour changes.

#### The Lyrics tool (new)

- **A separate dialog does the whole job.** Pick a folder (defaults to
  the download folder), press Start, watch the live log and progress
  bar, stop any time. The dialog is modeless, so the queue keeps
  downloading while lyrics fetch; closing it mid-run stops the fetch
  and defers the actual close until the worker thread has ended —
  destroying a running QThread is a fatal Qt abort.
- **A dashboard, not a dump.** The run pane shows a gradient progress
  bar with a live percent chip and four color-coded counters — Found /
  Not found / Skipped / Errors — updated straight from the engine after
  every completed file (a new `on_stats` hook feeds a `counts` signal on
  the worker). The log is a proper dark terminal with monospace font;
  Copy and Clear buttons sit on its header. A syncedlyrics status chip
  in the dialog header flags a missing dependency immediately instead
  of burying the warning in the log, Start is an accent-gradient
  primary button, Stop a red danger button, and the options column
  scrolls so nothing is clipped at small window sizes.
- **Synced-only, verified twice.** The provider is asked for synced
  lyrics; a result that does not really contain `[mm:ss.xx]` line
  timestamps is refused inside search_lyrics *and* again on the write
  path, so a plain-text answer can never become a bogus .lrc file.
  "[ar:…]"/"[ti:…]" header tags are never mistaken for timing.
- **Query cleaning with a raw retry.** "(feat. …)", "(Remastered 2011)",
  "[Explicit]", "(Live …)" and friends are stripped from the search
  query; if the cleaned query misses, the raw tags are tried.
- **Resilient and polite.** Network errors retry with exponential
  backoff + jitter; an optional minimum interval between provider
  requests spaces lookups out. Audio files are opened read-only and
  never modified; .lrc writes go through a temp file + atomic rename.
- **Reports and dry-run.** After a run the folder receives
  lyrics_report.json (status of every file), lyrics_not_found.txt and
  lyrics_failed.txt. Dry-run searches without writing anything.
- **Every option is persisted.** Workers, overwrite, plain-lyrics
  fallback, word-level karaoke preference, providers, translation
  language, retries, retry delay, min interval, extensions, query
  cleaning, dry-run and report writing all live in config.json under
  the new "LYRICS" key and reappear exactly as left.
- **Wiring follows the SpotDL pattern.** A dedicated LyricsSettings
  dataclass (introspection-driven serialisation, normalisation on
  load — a hand-edited config can never reach the engine), a Qt-free
  engine module (lyrics_core.py) so tests run headlessly, a thin
  QObject worker on its own QThread, and the startup banner now
  reports whether syncedlyrics is importable, next to the spotdl
  check. syncedlyrics was added to pyproject.toml, requirements.txt
  and the PyPI dependency list.

#### The interface refresh

A full visual pass over the same layout: no behaviour, spacing or
shortcut changed, every pixel re-graded against a rewritten design-token
set.

- **Slate-tinted glass.** The white overlay layers (GLASS_BG/BORDER and
  every hardcoded `rgba(255,255,255,…)` in dialogs, the lyrics tool, the
  update manager, the queue card chips and the About dialog) moved to a
  cool slate tint over a slightly bluer deep-indigo page gradient, so
  panels read as frosted indigo instead of grey. New FOCUS_BORDER /
  FOCUS_GLOW / ACCENT_SOFT tokens feed focus rings and soft accent fills.
- **One radius ladder.** 6/7 for chips, 9 for inputs and buttons,
  10-12 for cards, 14 for dialog cards and sidebars — previously radii
  drifted between 6, 8, 10, 11, 12, 16 within a single dialog.
- **Focus rings everywhere.** URL entry, search box, combos, and every
  Preferences/Advanced/Lyrics field get a cyan focus border plus a soft
  glow fill instead of the previous near-invisible border change.
- **Pressed states.** Primary, ghost, danger and icon buttons gain
  :pressed treatments, so a click now reads as a click.
- **Re-graded text tiers.** TEXT_MUTED and TEXT_FAINT are separate,
  visible steps; disabled text sits on its own slate tone, and the
  About/popup/disabled tones in the Fusion QPalette were re-tinted to
  match.
- **Restyled tab bars and text browsers.** About's tabs and the update
  manager log previously fell back to Fusion's light defaults inside
  dark dialogs; both now render dark glass, as does every QTextBrowser.
- **Refined detail work.** Status chips, progress tracks, scrollbar
  handles, menu hover, splitter hover, switch track colours (with a
  latent QColor-cannot-parse-rgba bug fixed), queue-card hover shadows
  and the lyrics tool's terminal/badges were tuned to the new tokens.
- **Docs screenshots regenerated.** The app-main/app-queue/app-prefs/
  app-advanced images were re-rendered from the current build and a new
  app-lyrics shot was added, on the website, both READMEs and the wiki.

#### Tests

- **tests/test_v286_release.py** — 23 new cases: query cleaning,
  variant building, synced validation (header tags vs. timing),
  settings coercion/clamping/round-trip, FetchConfig mapping, file
  discovery, atomic writes, report contents, live on_stats counter
  streaming, and full monkeypatched pipeline runs covering found /
  not-found / skipped / tag-error / dry-run / plain-text-refused /
  missing-folder paths.

### v 2.8.5

A queue-management, reliability and compatibility release. Recording
types can now be changed on queued items in place, queue cards show the
size for the codec you actually selected, long titles can no longer break
the queue layout, and subtitle downloads that trip HTTP 429 are skipped on
retries. It also fixes every known way the yt-dlp 2026.10.26+ YouTube
extractor could fail with "Requested format is not available", and gives
the recommended sleep pacing its own section in Advanced.

#### Queue management

- **Change the recording type of queued items (new).** Select one or more
  rows and use the bulk bar's TYPE button (or right-click → "Change
  recording type…") to switch them to any preset. Items keep their
  position, details, thumbnail and per-item options; only the selector
  moves. This replaces the old workaround of copying the URL, re-adding it
  with the correct type and deleting the wrong row. The item currently
  downloading is skipped, duplicates are refused, completed items are reset
  to Pending so the new type downloads, and the affected items' size
  estimates are refreshed.
- **The change-type dialog is ~30% wider.** The preset names ("Audio
  Playlist (MP3)", …) and both explanation labels previously squeezed
  into the dialog's natural size hint; the extra width keeps every preset
  label on one line at the default style metrics instead of a cramped,
  near-square box.

#### Accurate sizes

- **Queue card size now follows the chosen codec.** Metadata parsing keeps
  per-codec size ladders (AV1/VP9/AVC) alongside the overall ones, and the
  estimate uses the family the download's format sort actually prefers.
  Previously every card quoted the largest stream at the target height --
  usually AVC -- so an AV1 or VP9 preference showed a size far larger than
  what downloaded. WebM is handled too: H.264-in-WebM falls back to Auto
  and built-in WebM chains quote AV1/VP9 only. When the preferred codec has
  nothing under the cap, the estimate falls back to the all-codec ladder,
  matching the selector's own fallback.

#### Queue layout

- **Long titles no longer widen the queue past the window.** A long (or
  unbroken) title, URL or error string made the card report its full
  natural width, which gave the queue a horizontal scrollbar and pushed the
  action buttons out of view; on a small screen the list became unusable.
  Cards now render the title as a single elided line (tooltip keeps the
  full text), report bounded size hints, pin row widths to the viewport and
  update them when the window resizes. The horizontal scrollbar is off by
  design.

#### Rate-limited subtitles

- **HTTP 429 on subtitles disables them for that item's retries.** Subtitle
  downloads are extra requests per item and are usually what trips
  YouTube's rate limit while the media itself downloads fine. When the
  failure is "Unable to download (video) subtitles/captions … HTTP Error
  429", the worker's remaining in-process attempts drop the subtitle flags
  (spliced out of the built command, no rebuild) and the queue-level retry
  persists a per-item `DISABLE_SUBS` override so the fresh worker starts
  without them. A 429 elsewhere in the output does not touch subtitles, and
  other subtitle errors (e.g. 404) are unaffected.

#### Request pacing (preset or custom)

- **Request pacing now has its own card in Advanced, with a Custom option.**
  The recommended anti-429 spacing (`--sleep-subtitles 5 --sleep-requests
  0.75 --sleep-interval 10 --max-sleep-interval 20`) previously had to be
  typed into the Extra arguments field and was lost whenever that field
  was cleared or a config rebuilt; it is now a preset combo in a separate
  part under the same tab. One click applies the flags to every download
  command, the choice survives edits to the free-text field, and the same
  flags typed in Extra arguments still take precedence because the preset
  is appended before them (yt-dlp keeps the last value). Off by default:
  pacing slows large queues down.
- **Custom spacing is dialable per field.** Picking **Custom** reveals four
  spin boxes — subtitle sleep, request sleep, download interval and max
  interval — that start from the Sleep recipe's values, so a fresh Custom
  selection emits exactly the recommended spacing until you change one.
  Values are sanitised on load (junk falls back to the defaults, ranges are
  clamped) and a max interval below the base interval is repaired to match
  it, since yt-dlp requires max >= base.

#### yt-dlp 2026.10.26+ compatibility

Updating yt-dlp to a current release made every YouTube item fail at the
details stage with "Requested format is not available" even though
`yt-dlp -F` listed the usual formats. Three separate defences now cover
every known way that happens.

##### Deno runtime gate

- **A too-old bundled Deno is no longer forced onto yt-dlp.** yt-dlp
  2026.10.26+ rejects Deno below 2.3.0 as a JS challenge runtime and then
  silently falls back to YouTube's JS-less clients, which can expose no
  downloadable formats at all. YTGet now probes the Deno version (cached
  per binary state) and only pins `--js-runtimes deno:<path>` — and only
  puts its bin directory on PATH — when the binary clears the 2.3.0
  floor; otherwise yt-dlp's own runtime discovery (a newer system Deno,
  Node, …) is left free to find something usable. A startup banner warns
  when the bundled Deno is below the minimum, pointing at Help › Check
  for Updates.

##### Format-selection fallbacks

- **Metadata fetch recovers instead of retrying a doomed command.** When
  yt-dlp reports that no usable format matched, the fetch immediately
  retries without the pinned YouTube player client (and, if needed, once
  more unsigned) instead of burning the multi-minute retry backoff on a
  command that can never succeed. Items whose details only resolved via
  the fallback carry a per-item `DROP_PLAYER_CLIENT` option so their
  downloads start with yt-dlp's default clients.
- **Download retries drop the pinned client too.** An in-process retry
  and a queue-level retry of a "Requested format is not available"
  failure splice our `--extractor-args youtube:player_client=…` pair out
  of the built command (mirroring the subtitle-429 handling above),
  because re-running the identical command can only fail identically.
- **The reason a fetch failed is now visible.** Warnings are no longer
  suppressed for the details fetch, and the condensed queue-log error
  keeps the yt-dlp warning lines that explain *why* formats went missing
  (client skipped, PO token required, no JS runtime) next to the ERROR
  line.

##### Challenge-solver crash (yt-dlp #18123)

- **The EJS solver crash on YouTube's late-Nov-2026 players (05a4ffc0,
  b485e332, b17b74e6, 92eef845) is detected and reported.** The crash —
  `Error solving n challenge request … TypeError: a.addOnDisposeCallback
  is not a function` — strips every downloadable format ("Only images are
  available"), which used to be mis-diagnosed as "the request likely
  expired" and retried three times per item plus queue-level requeues,
  always failing identically. It is a yt-dlp bug fixed in 2026.11.23, not
  a network problem: the worker now skips its retries for it, the item's
  error message says to update yt-dlp from Help › Check for Updates, and
  the queue fails the item once instead of burning doomed attempts. A
  solver warning whose formats still download is unaffected.

##### Preferences

- **Player-client list aligned with current yt-dlp.** The android and ios
  entries were removed: every yt-dlp since 2025 serves their formats only
  behind a GVS PO token, so pinning either failed every download with
  "Requested format is not available". tv_samsung (part of the current
  anonymous default set) was added. Stored selections that are no longer
  offered are normalised back to Auto on load, which silently repairs
  configurations saved against the old list.

#### Tests and packaging

- New `tests/test_v285_release.py`: codec-aware estimates, per-codec
  parsing, in-place type changes (model + controller + worker command),
  subtitle 429 detection and retry flag handling, card width bounding,
  request-pacing preset flags, and the widened change-type dialog.
- New `tests/test_ytdlp_compat.py`: Deno version parsing and
  gating, runtime-flag/PATH behaviour, fetch fallback retry chain,
  worker/controller player-client dropping, client-list validation, and
  the challenge-solver crash detection (worker no-retry + controller
  fail-fast).
- Existing size tests extended for per-codec ladders and WebM behaviour.
- Updated app, package, Windows/macOS resource and website versions to
  2.8.5. See RELEASE_NOTES.md.

### v 2.8.4

- Added Preferences → Output → Video quality: Auto/AV1/VP9/H.264 codec
  preference and Balanced/Highest bitrate/Preferred codec first ordering.
  Resolution always takes precedence; unavailable preferred codecs fall back
  without forcing a lower resolution. Settings persist and WebM incompatibility
  is explained in the dialog.

- Fixed low-resolution downloads caused by codec-first slash fallbacks: compare
  all eligible codecs and DASH/HLS streams by resolution, FPS, then video bitrate.
- Preserve caps, handle higher-quality progressive streams, and keep built-in
  WebM selectors compatible with WebM codecs.
- Migrate exact old built-in queue selectors without rewriting custom formats.
- Align metadata cookie precedence and explicit Deno runtime with downloads.
- Reject nonfinite persisted sizes and impossible above-cap estimates.
- Added real yt-dlp selection regressions and local 1080p HLS + Opus/cover merge test.
- Updated app, package, Windows/macOS resource and website versions to 2.8.4.
- See RELEASE_NOTES.md and FIX_REPORT_2.8.4.md for retry guidance and test limits.

### v 2.8.3

A reliability and naming release. The app no longer closes on its own in the
middle of a download, filename templates can be set per source site and per
recording type, and crashes now leave a log behind. All existing settings and
queue files carry over unchanged.

#### Crash fixes

- **Silent crash when a download finished (often seen "mid-queue").**
  `QueueController` created each worker and `QThread` without a Qt parent, so
  Python owned them, then dropped its last reference to the worker in
  `_on_worker_finished` (while the worker thread could still be unwinding)
  and to the thread in a slot queued off `QThread.finished`, which Qt emits
  *before* the native thread ends. Queued `deleteLater` calls raced both.
  The result was a segfault or a fatal "QThread: Destroyed while thread is
  still running" abort with no Python traceback. A 300-item stress test
  crashed 2.8.2 on every run (exit 139). The controller now keeps strong
  references until the thread has finished, `wait()`s for it, and destroys
  worker and thread explicitly on the GUI thread (`QueueController._dispose`).
- **App quit when a dialog closed while minimised to the tray.** Qt's
  `quitOnLastWindowClosed` treated any closing dialog as the last window.
  It is now disabled; `MainWindow.closeEvent` already quits explicitly, and a
  new `aboutToQuit` backstop saves the queue and stops workers for quits that
  bypass it (logoff, session end).
- Cover-crop thread: same lifetime fix (no `deleteLater` racing a running
  `QThread`).
- `ThumbFetcher` QObjects are destroyed on the pool thread that created them
  instead of whenever (and wherever) the garbage collector ran.
- Worker slots (`_on_output`, `_on_exit`, retry relaunch) are guarded: an
  unexpected exception fails the item, kills its process and keeps the queue
  moving instead of leaving it stuck on "Downloading". Worker timers are
  stopped on the worker's own thread before `finished` is emitted.
- `styles.dpi_scale()` no longer raises when the running app is a
  `QCoreApplication` (headless tools/tests).

#### Per-site, per-type file naming

- New `ytget_gui/filename_rules.py` (Qt-free): presets, choices, template
  validation and a rule table for `youtube`, `ytmusic` and `other` ×
  `video`, `audio`.
- New setting `FILENAME_RULES`; every slot defaults to `global` (use the
  general Filename format), so behaviour is unchanged until a slot is set.
  Stale or hand-edited values are sanitised back to `global`.
- Preferences → Output → **Per-site naming**: a choice per slot plus its own
  custom template field, validated like the general one.
- New preset **Artist - Track # Title**
  (`%(artist,uploader)s - %(track_number,playlist_index)s %(title)s`),
  matching the GitHub request for music naming.
- The worker resolves the template from the URL's site and whether the item
  is audio. The "use the queue title when there are no cookies" shortcut now
  follows the *effective* choice, so an overridden slot is never replaced.
- Track-number derivation detects `track_number` inside alternatives such as
  `%(track_number,playlist_index)s`.

#### Diagnostics

- New `ytget_gui/crashlog.py`: rotating `logs/ytget.log`, `logs/crash.log`
  with `faulthandler` (all threads), `sys.excepthook`, `threading.excepthook`
  and a Qt message handler. Works in windowed builds where `sys.stderr` is
  `None`.
- **Help → Open Logs Folder**.

#### Code quality

- Template validation moved out of the dialog into `filename_rules`; the
  dialog and settings import it from there (old names still importable).
- New tests: `tests/test_v283_filename_rules.py`,
  `tests/test_v283_lifecycle.py` (includes the crash stress test, run in a
  subprocess so a segfault is reported as a failure).
- Version bumped to 2.8.3 in `_version.py`, `pyproject.toml`, `Info.plist`,
  `version_info.txt`, the installer script, README files and the website.

### v 2.8.2

A performance and reliability release. Long queues stay responsive after a
failure, update checks no longer hang when GitHub rate-limits you, Stop and
quit react immediately, cached thumbnails load without touching the network,
and several queue bugs that could remove or hide the wrong thing are fixed.
All existing features, settings and queue files carry over unchanged.

#### Update Manager

- No more freezing when GitHub is rate-limiting you or you're offline. The
  check ran four network lookups one after another on a QThread that had to
  be joined before the dialog could close, so closing it (or the app) waited
  out every socket timeout. Checks now run in parallel on daemon threads, the
  dialog closes instantly, and each row shows its installed version even when
  the network lookup fails.
- GitHub API rate limit: detected (403/429 with `X-RateLimit-Remaining: 0`)
  and bypassed by reading the latest tag from the release page redirect,
  which is not rate-limited. Download URLs are built from the tag. Results are
  cached for 10 minutes; `GITHUB_TOKEN`/`GH_TOKEN` is used when set.
- Clear offline, timeout, proxy, and SSL messages instead of raw exceptions.
- The post-install version probe (spotdl `--version` can take many seconds)
  no longer runs on the GUI thread. The dialog is deleted on close instead
  of leaking one instance per opening.

#### Downloads

- Playlists with two uploads that share a title (e.g. a single and the album
  version on a YouTube Music "Topic" channel) no longer fail forever with
  "Postprocessing: Conversion failed!". The second entry resolved to the first
  one's file, yt-dlp called it "already downloaded" and tried to re-tag it;
  for Opus, ffmpeg can't copy embedded cover art into Ogg, so it failed every
  time and the entry never reached the archive. The worker now reads the
  existing file's source-URL tag: if it's a different upload, that entry is
  downloaded separately as "Title [id]". If it's the same upload (a
  finished file missing from the archive), it's recorded as done.
- Leftover `*.temp.opus` intermediates and orphaned thumbnails from failed
  post-processing are cleaned up.
- Duplicate-title handling now works with the default settings. It parses
  yt-dlp's per-entry lines, but those were only printed when **Show yt-dlp
  output** was on (`--print` implies `--quiet`), so with the option off the
  item still failed with "Conversion failed!" and was retried until marked
  Error. yt-dlp's output is now always parsed; the setting only controls what
  is displayed. The same change fixes playlist progress (the bar now advances
  across the playlist) and the two-stream video bar, which stalled at 50%.
- MP3, M4A and FLAC files are no longer silently re-tagged with another
  upload's metadata. For those formats yt-dlp's re-tag of the other upload's
  file *succeeds*, overwriting its title, source URL and cover. The tags are
  now snapshotted the moment yt-dlp announces the existing file (in the
  reader thread, before its metadata step can run) and restored afterwards.
- If the separate "Title [id]" download fails, the entry is removed from the
  download archive again, so it is retried next time instead of being
  skipped forever. A "Title [id]" file that already exists from an earlier,
  interrupted run is recognised and recorded as done, and its `.temp`
  leftovers are removed.
- The red "ERROR: Postprocessing: Conversion failed!" line for a file that
  already exists is replaced with a one-line explanation of what happens to
  that track. Errors YTGet can't explain are still shown verbatim.
- Log lines are classified by yt-dlp's `ERROR:`/`WARNING:` markers, so a
  track whose title contains "error" or "warning" is no longer shown as a red
  error.
- The download archive is read once per job instead of once per reconciled
  entry.
- Audio normalisation no longer breaks every download. `-af loudnorm` was
  passed to every ffmpeg post-processor, including the stream-copying metadata
  and merge steps, where ffmpeg rejects filters. It's now limited to the
  encoding steps, and YouTube Opus gets re-encoded so the filter actually runs.
- Cover cropping now covers every track of a playlist, not just the last file,
  and also runs on the tracks that finished in a playlist that failed.
- Playlist items record their folder as the output, so Open shows the folder.

#### Responsiveness

- Moving one item in the queue (such as a failed item going to the back) no
  longer destroys and rebuilds every card on the GUI thread. That rebuild
  decoded every full-size thumbnail again and froze the window after a
  failure in a long queue. Only moved rows are re-created now (~300 ms → ~4 ms
  for 81 items in testing), and scaled thumbnails are cached.
- Queue saves are debounced and written on a background thread instead of
  serialising and fsyncing on the GUI thread after every change.
- Queue and settings saves ride out a target file that is briefly locked by
  antivirus, the search indexer or a cloud-sync client on Windows
  (`PermissionError` on the atomic rename), instead of losing that save.

#### Queue

- **Clear completed** could delete the wrong row. With two formats of one link
  queued (say 1080p and MP3), removing the finished MP3 looked the item up by
  URL, which resolved to the *first* format, so the still-pending 1080p row
  disappeared instead. Items are now removed by their own key.
- Removing many rows at once (bulk delete, Clear completed) is a single O(n)
  pass instead of one list scan per row.
- The card menu now offers **Play file**, **Show in folder** and **Copy file
  path** as soon as a download finishes. The menu was built when the card was
  created, so those entries only appeared after a restart.
- Removing queued rows while their details are still being fetched now really
  cancels those lookups. The cancel request was queued behind the fetch loop,
  so it only arrived after every pending lookup had already run -- deleting
  100 rows still fired 100 yt-dlp metadata calls. A cancel arriving just as a
  lookup starts is no longer lost either.
- Loading a queue file no longer leaves links stuck as "fetching" forever, so
  their details are retried like any other item's.

#### Performance and memory

- Thumbnails already in the cache are used directly. The cache was checked
  only after up to five HEAD requests per video, so every start re-probed the
  network for images already on disk (and showed nothing while offline).
- Console history is a bounded deque: once full, each new log line used to
  shift the whole history (up to 50 000 lines). Large bursts are trimmed
  before they reach the text widget, and changing **Console history** in
  Preferences now resizes the in-memory history as well.
- Queue cards stat the output file once per refresh instead of three times.
- yt-dlp output parsing skips the progress regexes for lines that cannot be
  progress, and output-path tracking uses a set instead of list scans, which
  matters for playlists with thousands of entries.
- Single-document metadata (`--dump-single-json`, often several MB) is parsed
  directly instead of being split into lines first.
- Cover cropping de-duplicates its file list in linear time.
- Cancelled thumbnail jobs no longer stay in the pool's bookkeeping forever.

#### Stability

- Stop, Skip and quitting now interrupt the YouTube Music "Top songs / Mix /
  Radio" detection probe. It ran untracked, so it could hold the worker and
  app shutdown for up to 30 seconds.
- The post-queue and scheduled power actions run without blocking the window.
  They used `subprocess.run` on the GUI thread (up to 30 s; a sleep command
  may only return after the machine wakes) and flashed a console window on
  Windows.
- Quitting is bounded. If a background thread ignores cancellation, the app
  gives it about ten seconds and then exits cleanly with the queue and
  settings already saved, instead of sitting forever as a disabled window.
  Each retry also polls instead of blocking the UI for a full budget.
- macOS **Run at login**: install paths containing `&` or `<` no longer
  produce an invalid LaunchAgent, and `launchctl` calls are time-limited.
- Linux **Show in folder**: file paths are sent to the file manager as proper
  `file://` URIs, so names with spaces, `#` or non-ASCII characters are
  selected correctly.

#### Code quality

- `--doctor` and the missing-Qt startup message pointed to `START_HERE.md`,
  `TROUBLESHOOTING.md` and `install.py`, none of which exist. They now give
  the real install command and the README / issue tracker.
- Unused imports removed; type-only Qt imports in the launcher are declared
  for type checkers, keeping `--version` and `--doctor` Qt-free.
- New regression tests (`tests/test_v282_fixes.py`) cover the fixes above.
- `tests/test_tag_guard.py` covers tag snapshot/restore for MP3, Opus, FLAC
  and M4A, the duplicate-title log handling and archive bookkeeping.
- Version bumped to 2.8.2 in `_version.py`, `pyproject.toml`, `Info.plist`,
  `version_info.txt`, the installer script and the website.

### v 2.8.1

A maintenance release: the scheduler now actually runs its power action, the
tray's Exit really ends the process, the taskbar icon is correct on the first
launch after a boot, metadata is no longer re-fetched on every start (and is
retried when it failed), yt-dlp's own log can be turned back on, and queue
items can show their thumbnail.

#### Scheduler

- A scheduled shutdown/sleep/restart no longer cancels itself. The power
  action shared the post-queue guard that refuses to act unless every item in
  the queue completed, so a scheduled 07:00 sleep did nothing whenever items
  were still pending -- which is the normal state for a scheduled run. A
  scheduled action is now carried out as instructed; the post-queue action
  keeps its guard.
- Events are no longer lost when a tick arrives late. The scheduler compares
  each scheduled time against the previous tick as well as the current one,
  so a busy moment or a stalled timer can no longer step over the five-minute
  catch-up window.
- A gap longer than two minutes between ticks is treated as the machine having
  slept rather than the app having been late, so waking at noon does not fire
  the 03:00 action.
- A clock moved backwards (DST, a manual change, an NTP correction) now resets
  the day's bookkeeping instead of muting the scheduler until the next day.
- `Close` as a post-queue or scheduled action now exits the app properly
  instead of closing the window into the tray.

#### Queue metadata

- Titles are no longer re-fetched at every start. Whether an item had been
  resolved was inferred from the absence of a download size, so every item on
  a site that does not advertise one looked unfetched forever and was queried
  again on each launch. Items now record that their details were resolved, and
  that flag is stored with the queue.
- Details that could not be fetched are retried. A fetch that failed -- almost
  always a temporary rate-limit -- used to be abandoned permanently, leaving a
  card showing nothing but its URL until the link was removed and re-added.
  Failed items are now retried with a growing backoff (1, 5, 15, 30 minutes,
  then hourly) and the retry schedule survives a restart.
- Retries go out in small batches, so a long queue coming back from an outage
  cannot fire hundreds of yt-dlp calls at once.
- The warning now says when the next attempt will be made.

#### Interface

- New **Preferences -> Advanced -> Interface -> Show yt-dlp output in the log
  panel**. Off by default, since per-item progress is already on the queue
  card and a playlist run otherwise floods the console. Turn it on for the
  full line-by-line trail, including every entry of a playlist. Errors and
  warnings are always logged either way.
- New **View thumbnail** entry in a queue card's `...` menu. It shows the
  cached image at a size bounded by the screen, with its dimensions, the cache
  path and an "Open in viewer" button. An item with no cached thumbnail logs a
  note and requests the image again instead of failing.

#### Windows

- Exit from the tray now ends the process. Qt only reports "last window
  closed" for a visible window, so quitting while the window was hidden in the
  tray left the event loop running and YTGet sitting in Task Manager with no
  UI. The app now quits explicitly and exits hard once its state is saved, so
  a background helper parked in a socket read cannot hold the process open.
- The taskbar icon is correct on the first launch after a boot. The app
  registered a version-specific Application User Model ID, so every release
  introduced an identity Windows had never seen and, with a cold icon cache,
  showed the placeholder icon. The ID is now the stable `ErfanNamira.YTGet`
  and the installer stamps the same ID onto the Start menu, desktop and
  startup shortcuts.
- The icon is validated when loaded, so an unreadable file falls through to
  the next candidate rather than installing an empty icon.
- No more `QThreadStorage: entry N destroyed before end of thread` on exit.
  The thumbnail pool's workers are plain Python threads that touch Qt
  objects, so Qt keeps thread-local storage for them; they are now joined
  (briefly, on a budget) before the application tears that storage down. The
  hard exit is a five-second watchdog rather than the normal path, so a clean
  shutdown runs to completion while a helper stuck in a socket read still
  cannot keep the process alive.

### v 2.8.0

System tray, clipboard watcher, scheduler, run-at-login, plain-text link
import/export, a Windows installer, per-item advanced options, several
formats of one link in the queue, download-size estimates, an unlisted-site
policy, and a faster cold start.

#### Windows installer

- Added `packaging/windows/ytget.iss`, an Inno Setup 6 script that builds
  `YTGet-<version>-windows-setup.exe`.
- Installs per user (`PrivilegesRequired=lowest`), so no UAC prompt is needed,
  with optional desktop and run-at-login shortcuts and a proper uninstaller.
- The release workflow now builds, verifies and checksums the installer
  alongside the existing ZIP and 7z assets. The debug workflow builds it too,
  so it can be tested before tagging.

#### Queue

- The same link can now be queued in several formats at once. Queue identity
  moved from the URL to url+format, so 1080p and MP3 of one video are two
  independent rows; only an identical url+format pair is refused as a
  duplicate.
- Metadata and thumbnails are still fetched once per URL and fanned out to
  every format of it. A newly added format immediately inherits the title and
  thumbnail a sibling row already has.
- Removing one format keeps the other row's thumbnail and in-flight metadata
  fetch alive; the cached image is only deleted when no row for that URL is
  left.
- Each card now shows the estimated download size next to the format, for
  example `YouTube 1440p QHD  ·  ~1.24 GiB`. The estimate reuses the metadata
  JSON that is already fetched, so no extra yt-dlp call is made: the largest
  stream for the selected height plus the best audio-only stream, or audio
  alone for audio presets. Sites that only publish progressive streams are not
  double-counted, and a bitrate x duration fallback is used when no size is
  advertised. Playlists show no size.
- Duration and uploader are now shown on the card. Both were parsed and then
  dropped, because the metadata signal had no room for them.
- The format label is now part of the row search text.
- Added `ytget_gui/naming.py`. A second format of the same URL keeps the
  default `%(title)s.%(ext)s` naming unless it would land on the same
  container as an item already queued for that URL; in that case the
  quality tag is appended, e.g. `Title QHD.mkv` next to `Title.mkv`.
  Different containers (`.mkv` and `.mp3`) cannot collide, so neither is
  renamed. Tags come from the format label, with a numeric suffix as the
  last resort, so no two rows can target one path.
- The download archive is skipped for such an item. The URL is already
  recorded from the first format, so with `ENABLE_ARCHIVE` on yt-dlp would
  otherwise refuse the second quality as "already recorded".
- Queue cards now carry the queue key rather than the URL, so removing,
  opening, retrying or revealing the second format of a URL no longer acts
  on the first one.

#### Advanced options are per item

- Clip start/end, playlist item selection and reverse order now apply only to
  the items added while they are set, instead of being written to the shared
  settings and silently applying to every item in the queue.
- Pending overrides are stamped onto each queue item as it is added and applied
  to that item's settings snapshot at download time.
- The Advanced button shows a dot and a tooltip listing what is armed.
- Persisted overrides are whitelisted and type-checked on load, so a
  hand-edited `queue.json` cannot inject arbitrary settings.

#### Unlisted sites

- Replaced the "only known sites" switch with an explicit policy in
  **Preferences → Watcher**: queue unlisted sites automatically (the default),
  ask first, or ignore them.
- On "ask", the watcher reports the hosts involved and nothing is queued until
  it is confirmed.
- The old boolean is still honoured on upgrade: `true` becomes "ignore".

#### Performance

- Faster cold start: the Preferences, About, Update Manager and Advanced
  dialogs and the cover-crop worker are no longer imported before the first
  paint, and the clipboard watcher, scheduler, tray setup and the environment
  probe (which shells out to yt-dlp and ffmpeg) now run on the first idle tick
  instead of inside the window constructor.
- The queue list is patched in place on add and remove instead of destroying
  and re-creating every card on each queue change.
- Row lookups use an index instead of a linear scan on every progress tick and
  thumbnail callback.
- Search text is memoised per row, so filtering a long queue is no longer
  quadratic in keystrokes.

#### Album art

- Covers are now cropped to 1:1 as each item finishes downloading instead
  of in one pass at the end of the queue. Stopping the queue no longer
  leaves already-downloaded audio uncropped.
- Only the files that item produced are opened, rather than rescanning the
  whole downloads folder on every run.
- Items finishing while a pass is still running are queued behind it, so
  two threads can never rewrite the same tags at once. A pending power
  action still waits for cropping to finish.

#### Fixed

- The size estimate never appeared: `main_window` called
  `formats.estimate_download_size()` without importing `formats`, so every
  metadata callback raised `NameError` before the size was stored. The
  metadata signal payload was also built through an unimported helper in
  `title_fetch_manager`.
- Items restored from a queue saved by an older build carry no size. The
  unfinished ones now get a background details refresh at start-up, so
  sizes appear for an existing queue instead of only for new additions.
- Installer: the exe was listed twice in `[Files]`; an upgrade kept the
  previous build's `_internal` tree, which can crash the app with mixed Qt
  DLLs; an uninstall left YTGet's own run-at-login registry value behind;
  and `x64compatible` is now guarded for Inno Setup below 6.3. Uninstall
  also offers to delete the per-user profile in `%LOCALAPPDATA%\YTGet`.
- The release workflow excluded the versioned installer from the uploaded
  assets while the notes linked to exactly that filename, so the installer
  download 404'd.
- **Show in folder** did nothing on Windows. Explorer was launched with a
  hidden-window flag and with `/select,` quoted as a separate argument, which
  Explorer rejects. It is now invoked correctly, and the hidden-window flag was
  also removed from the `open`/`xdg-open` fallbacks.
- Removing an item from the queue left its thumbnail on screen. `takeItem()`
  dropped the list row but left the card widget, and its pixmap, parented to
  the viewport. Rows now free their widget, and the cached image file is
  purged.
- A metadata fetch that finished after its item was removed could re-create the
  deleted card. Pending fetches are now cancelled on removal.
- `utils.text.short()` could return a string longer than the requested limit.
- Open-ended playlist ranges such as `5:` and `:3` were rejected as invalid.

#### System tray

- Added `ytget_gui/tray.py`: a tray icon built from the app `icon.ico`, with a
  graceful no-op fallback when the desktop session has no tray host.
- Tray menu: live status line, show/hide window, start, pause, skip, stop,
  "When the queue finishes" submenu, clipboard watcher toggle, queue clipboard
  now, clear finished, open download folder, Preferences, and Exit.
- Added a dynamic tooltip and optional balloon notifications for queue,
  watcher, and scheduler events.
- Added minimise-to-tray and close-to-tray options. Only the tray Exit action
  (or a real quit) bypasses close-to-tray.
- Left/double/middle-clicking the tray icon toggles the window.
- Added a Tray page in Preferences for all of the above.
- The post-queue power action is now persisted in the config instead of
  resetting to Keep on every launch.

#### Clipboard watcher

- Added `ytget_gui/watcher.py`: captures supported links from the clipboard and
  queues them automatically.
- Added `ytget_gui/sites.py` with 76 recognised yt-dlp-supported sites and
  host-suffix matching, so a URL that merely mentions `youtube.com` in a query
  string is never misclassified.
- Added a Watcher page in Preferences: enable/disable, poll interval,
  auto-start the queue, notifications, per-category default formats (YouTube,
  YouTube Music, Spotify, everything else), skip playlists, ignore duplicates,
  and a checkable site allowlist with select all/none.
- Added Tools menu entries: "Clipboard Watcher" (Ctrl+Shift+V) and "Queue
  Clipboard Now" for a one-shot capture.
- `enqueue_urls` accepts an optional format label, so watcher additions can use
  a per-site preset while manual additions keep using the main window format
  box.
- Captures are de-duplicated against queue history and capped at 25 links per
  clipboard change. Both `dataChanged` and a poll timer are used, because the
  signal alone is unreliable on Windows and X11.

#### Scheduler and run at login

- Added `ytget_gui/scheduler.py` and a Scheduler page in Preferences.
- Start the queue and stop the queue at set times, each independently
  toggleable.
- Runs daily, or only on chosen weekdays.
- Power manager: Shutdown, Sleep, Restart, or Close at a set time. This runs
  even when the queue has not finished; downloads are stopped first and any
  pending post-queue action is cleared so two power commands cannot race.
- Events fire at most once per calendar day, with a five-minute catch-up window
  so a briefly suspended machine still triggers. Events already in the past are
  seeded as fired at launch, so enabling the scheduler at noon does not
  immediately run that morning's stop.
- Added `ytget_gui/autostart.py` and a Run at login card: a startup entry via
  the Windows `HKCU` Run key, a macOS LaunchAgent, or a Linux XDG autostart
  `.desktop` file, with start-hidden-in-tray and a configurable delay
  (0-600 s, default 30 s). The active path is shown in Preferences, and
  failures are logged instead of blocking a Preferences save.
- Added `--minimized` and `--delay SECONDS` command line flags. The delay is
  applied before Qt starts, and `--minimized` hides to the tray, falling back
  to a minimised window when no tray host exists.

#### Link import and export

- Added `ytget_gui/dialogs/link_io.py`.
- **File > Import Links from Text File…** (Ctrl+I): one link per line, with a
  review dialog offering a per-link format, one format for all links via
  "Apply to all", per-line exclusion, select all/none, and a live selected
  count.
- Links already in the queue are listed but unticked and marked; in-file
  duplicates are collapsed; blank lines and `#`, `;`, `//` comments are
  ignored; bare lines such as `www.example.com/watch` get `https://`
  prepended; lines that are not links are counted and reported rather than
  silently dropped.
- The importer also reads `url | Format` and tab-separated form, so an exported
  file round-trips with its formats.
- **File > Export Links to Text File…** (Ctrl+E): export everything in the
  queue, the current selection, or only waiting/finished/failed items, each
  option showing its item count. Optionally writes the format after each link
  and a `#` comment header with the date and count. `.txt` is appended when the
  extension is omitted.

#### Settings

- Added tray, watcher, scheduler, and startup keys with validation, including
  clamped delays and intervals, weekday lists, and `HH:MM` time coercion that
  falls back to the default instead of raising on a hand-edited config.

#### Architecture

- Added `ytget_gui/_version.py` as the single source for app name, organization, repository, and version.
- Added `ytget_gui/app.py` for CLI parsing, Qt bootstrap, palette setup, icon discovery, application identity, and single-instance handling.
- Reduced `ytget_gui/main.py` and `ytget_gui/__main__.py` to compatibility entry points into the new bootstrap.
- Added `ytget_gui/queue/model.py` and `queue/controller.py`.
- Moved `QueueItem` out of `download_worker.py` into the queue model.
- Added `workers/base.py`, `workers/log_buffer.py`, and `workers/proc.py` as shared infrastructure.
- Added `formats.py`, `theme.py`, dialog helpers, UI switch, CLI-argument parsing, text helpers, and cross-platform open/reveal helpers.
- Removed duplicated queue, worker, style, dialog, and format-selection responsibilities from the main window and settings classes.

#### Queue model and controller

- Added typed statuses: Pending, Downloading, Completed, Error, and Cancelled.
- Added persistent fields for stage, uploader, duration, queue attempts, last error, add time, output path, and output count.
- Added O(1) URL lookup, identity-safe indexing, deterministic sorting, block moves, visual reorder, retry reset, and completed-item clearing.
- Added atomic `queue.json` persistence with `fsync` and `os.replace`.
- Added recovery of interrupted jobs and legacy statuses.
- Added separate controller signals for item changes, structural changes, overall progress, run state, logging, and completion.
- Added explicit pause, skip, stop, retry, cancellation, shutdown, and finish-once semantics.

#### Download worker

- Replaced direct worker `run()` orchestration with timer-driven startup and shared base-worker behavior.
- Added a machine-readable progress sentinel and parser.
- Added playlist-entry and multi-stream progress weighting.
- Added structured output-file discovery and extension-change fallback.
- Added domain-aware referers and HLS preference controls.
- Added explicit groups for selection, output, runtime, network, subtitle, thumbnail, audio, video, and post-processing flags.
- Added interruptible browser-cookie refresh.
- Added delayed transient retries with cancellation polling.
- Fixed an uninitialized flat-playlist directory path affecting YouTube Music mixes/radios.
- Added playlist track-number writing and candidate renaming paths.

#### SpotDL worker

- Migrated to shared base-worker, process, environment, cancellation, log, and progress behavior.
- Improved process output parsing and cleanup.
- Normalized executable discovery and settings snapshots.

#### Metadata, titles, and thumbnails

- Added a structured `FetchResult` and cancellable fetch flow.
- Improved best-thumbnail ranking and condensed user-facing fetch errors.
- Metadata failure is non-fatal: the queued item remains downloadable.
- Added explicit cancellation of title and thumbnail fetches when queue items are removed.
- Reworked title-queue draining and process registration.
- Added cache-safe filenames, canonical YouTube watch URLs, AVIF support, and multiple thumbnail fallback paths.

#### Settings

- Replaced scattered serialization with declared plain/path key lists and validator maps.
- Added schema/version metadata to saved configuration.
- Added atomic writes and corrupt-file quarantine.
- Added helper binary discovery through environment, PATH, and bundled locations.
- Added safe defaults and normalization for paths, retries, formats, browsers, proxy, archive, HLS, and SpotDL.
- Extracted format construction from settings.

#### UI and styling

- Rebuilt main-window layout and menus.
- Reworked queue cards to update from `QueueItem`, show richer metadata/stage/progress, and expose output actions.
- Added responsive dialog layout, shared cards/dividers/forms, and centralized QSS.
- Added `Palette`, DPI scaling, typography helpers, and reusable component styles.
- Rebuilt Preferences, Advanced Options, About, and Update Manager on shared UI primitives.

#### Utilities and security

- Added safe non-shell CLI argument splitting and blocked app-owned yt-dlp flags that could conflict with worker control.
- Added cross-platform process-tree termination and hidden-console handling.
- Added safe path resolution, writable-directory checks, filename sanitization, and platform labels.
- Hardened URL and proxy validation.
- Hardened cookies as credentials with pruning, atomic writes, and restrictive permissions.
- Hardened updater downloads and Deno archive extraction.

#### Packaging and automation

- Bumped application metadata in `pyproject.toml`, `Info.plist`, and `version_info.txt` to 2.8.0.
- Added the new `queue` package to setuptools package data.
- Added a Windows debug PyInstaller workflow.
- Removed the Nuitka workflow.
- Removed the old test workflow.
- Removed the bundled Windows Inno Setup installer directory and dependency-download PowerShell script.
- Updated the PyPI workflow file minimally.
- Source comparison totals: **53 changed paths**, **11,189 insertions**, and **11,486 deletions**.

### v 2.7.8
- Queue progress bar no longer stuck at 0% during downloads. The worker's
  progress updates (e.g. "45% ETA 00:12") were being misread as a status
  label instead of a percentage, so the progress bar was never actually
  updated. Progress now updates live as each download proceeds.
- Fixed a bug where a failed download (e.g. yt-dlp exiting with an error)
  would restart from the beginning instead of moving on. The queue only
  advanced past an item on success, so on failure the same item — including
  full playlists — was picked back up and re-downloaded from scratch,
  looping repeatedly until stopped manually. The queue now always advances
  after a download finishes, whether it succeeded or failed.
### v 2.7.7 **Glassmorphism UI Update**
- This release introduces a massive visual overhaul of the entire application, transitioning from the opaque "Obsidian Steel" theme to a vibrant Glassmorphism design language. 
### v 2.7.6 **Custom CA certificate support**
- Custom CA certificate support for local MITM/domain-fronting proxies (e.g. MITM-DomainFronting). A new Custom CA certificate field in Preferences → Network lets you point at a self-signed cert (e.g. mycert.crt) so TLS validation keeps working against that specific certificate instead of being disabled outright.
### v 2.7.3 **Opus Audio, SpotDL Reliability & UI Refinements**
- **🎧 Opus audio support**
  - Added `audio_opus` format code for single-track Opus downloads (`--audio-format opus`).
  - Added `playlist_opus` format code for downloading playlists as Opus.
  - New settings presets: 🎧 Single Audio (Opus) and 🎶 Audio Playlist (Opus – YouTube/Music).
  - `.opus` added to the recognized audio file extensions used during post-processing.
- **Playlist/format code cleanup**
  - Merged the `youtube_music` format code into `playlist_mp3`; the optional artist/title metadata-parsing step (`YT_MUSIC_METADATA`) now applies to any playlist audio download (MP3 or Opus) instead of being tied to a specific format code.
  - Consolidated the 🎶 Audio Playlist (MP3 – YouTube) and 🎶 Audio Playlist (MP3 – YouTube Music) presets into a single 🎶 Audio Playlist (MP3 – YouTube/Music) preset.
  - `_is_audio_download()` now recognizes `audio_opus` and `playlist_opus`; playlist detection now checks for `playlist_mp3`/`playlist_opus` instead of `playlist_mp3`/`youtube_music`.
- **SpotDL reliability improvements**
  - `SPOTDL_THREADS` default raised from 6 to 12 to match known-good throughput.
  - `SPOTDL_AUDIO_PROVIDERS` default changed to `["youtube-music", "youtube"]`, adding an automatic fallback so a single provider hiccup doesn't cause a track to silently fail with no audio source.
  - Fixed false "success" reporting: spotdl exits 0 even when individual tracks fail. SpotDL runs now scan output for per-track failure markers and report "⚠️ finished, but N track(s) had errors" when applicable.
  - Removed a dead, unused `ffmpeg_dir` variable from the SpotDL command builder.
- **🎨 Dark theme lightened**
  - Surfaces across the app now read as rich dark grey/blue rather than near-black, updated consistently across `main_window.py`, `styles.py`, and `main.py`.
  - Accent colors and text greys were left unchanged.
- **Update Manager & About dialog cleanup**
  - Removed FFmpeg/FFprobe from the Update Manager; it's no longer checked, downloaded, or auto-installed.
  - Fixed a console window briefly flashing open when checking for updates on Windows.
  - Removed the "System" and "Dependencies" tabs and the "Check for Updates" button from the About dialog, which is now streamlined to just "About" and "License".
- **Fixed YouTube Music track numbering**
  - Track numbers were incorrectly tagged with a fixed/bogus value instead of actual playlist position. Now explicitly mapped from yt-dlp's `playlist_index` via `--parse-metadata`.

### v 2.7.0 **Spotify Support via SpotDL**
- Added full Spotify track and playlist downloading support using spotDL
- Seamlessly downloads Spotify content by resolving tracks through YouTube audio sources.
- **🔒 Optional SSL Certificate Bypass**
- Added new setting: Preferences → Network → Ignore SSL certificate errors (unsafe)
- When enabled, YTGet launches yt-dlp with: --no-check-certificates
- Useful for restrictive networks, broken proxy chains, DPI filtering, or misconfigured TLS environments.
- Disabled by default for security reasons.
- **🎨 Completely Redesigned Main UI**
- Introduced a refreshed and more modern interface across the application.
- Improved visual hierarchy, spacing, responsiveness, and queue readability.
- **🚀 New Cross-Platform Update Manager**
- Rebuilt the update system from scratch with full cross-platform support.
- The new update manager can independently update: yt-dlp, ffmpeg, deno and SpotDL

### v 2.6.1 **Dependency Updates**
- **Updated runtimes**: Deno upgraded to v2.8.1 and yt-dlp upgraded to 2026.03.17.

### v 2.6.0 **Thumbnail Reliability, UI Polish & Performance**
- **Fixed thumbnail fetching**
  - Thumbnails are now correctly fetched and displayed for YouTube videos and playlists.
  - Implemented **canonical URL normalization** for metadata and thumbnail extraction.
    - URLs containing `v=<video_id>` are converted to  
      `https://www.youtube.com/watch?v=<video_id>`
    - Prevents yt-dlp from misinterpreting playlist parameters such as  
      `&list=...` and `&start_radio=1`.
  - Greatly improves reliability for mixed playlist/watch URLs.

- **yt-dlp metadata pipeline improvements**
  - Metadata extraction and thumbnail writing now both use the canonicalized URL.
  - Cleaner error handling and reduced log noise.

- **UI improvement – automatic URL elision in QueueCard**
  - Long URLs are middle-elided using `QFontMetrics.elidedText`.
  - Prevents horizontal scrollbars and layout breakage.
  - Full URLs are preserved in a tooltip for easy copying.

- **Stability fix – prevent crash caused by invalid UTF-8 output**
  - Fixed crashes caused by malformed UTF-8 bytes in `yt-dlp` output.
  - Replaced all `subprocess.run(..., text=True, encoding="utf-8")` calls with binary mode (`text=False`) to avoid premature decoding in Python’s reader thread.

- **Performance – log buffering & throttling**
  - Implemented high-performance log buffering in `DownloadWorker` to prevent UI freezes during high-frequency output.
  - Added configurable throttles:
    - `_log_flush_ms` (default: 300 ms)
    - `status_throttle_ms` (default: 500 ms)
  - Introduced safety caps (`_max_entries_per_flush`, `_max_emit_bytes`) to keep the log window responsive during massive output bursts.
    
- **Prefer HTTP Live Streaming (HLS)**: Prefer HLS/m3u8 streams on configured domains to avoid 404s.

### v 2.5.3.0 **Dependency Updates**
- **Updated runtimes**: Deno upgraded to v2.6.8 and yt-dlp upgraded to 2026.02.04.

### v 2.5.2.0 **Deno JavaScript Runtime Integration**  
- **Automatic Deno detection**: the app now detects a bundled or configured `deno` binary and exposes its availability in the startup console.  
- **yt-dlp uses local Deno**: when present, `yt-dlp` is invoked with `--js-runtimes deno:/path/to/deno` so JS‑based extractors run against the local Deno runtime.  
- **Process PATH injection**: the Deno parent directory is added to the child process `PATH` (same approach as PhantomJS) so subprocesses can locate Deno reliably.

### v 2.5.1.3 - Persisted cookie settings and worker sync
* Persist cookie-related preferences immediately when changed in the Preferences dialog.
* Record a timestamped “last imported” cookie marker when cookies are exported from a browser.
* Ensure all worker modules that may refresh cookies (download, title-fetch, metadata) update AppSettings and persist the new cookie info as a best-effort operation.

### v 2.5.1.2 - Dynamic cookies, safer exports, and automatic refresh
* Added a secure cookie management flow that imports browser cookies, prunes them to avoid oversized headers, and optionally refreshes them automatically before metadata fetches and downloads.
* Integrated cookie refresh into title/metadata fetch workers and the download worker so authenticated downloads are more reliable without repeated manual exports.
* Fixed HTTP 413 failures caused by huge exported cookie dumps and improved UX around importing, persisting, and clearing cookies.

### v 2.5.1.1 - Console Log Limit and Performance Improvements
* Added a hard limit to the in-memory console log so the app keeps at most 200 log lines.
* Reduced UI work when appending logs by appending the newest entry directly when console filter is "All".
* Trimmed oldest entries automatically to prevent unbounded memory growth and excessive QTextEdit re-renders.
