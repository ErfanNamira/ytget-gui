# ✨ What's New v2.8.6

## Release summary

YTGet 2.8.6 introduces a new first-class tool, `get_lyrics`, for retrieving synchronized lyrics for music files. **Tools → Fetch Synchronized Lyrics…** opens a dedicated dialog that scans any music folder, reads the artist/title tags off every audio file and fetches **time-synced .lrc lyrics** for it — writing a matching sidecar next to each track. The dialog never blocks the app: the queue keeps downloading while lyrics fetch, and every option (workers, providers, translation language, dry-run, politeness spacing…) persists in `config.json` and reappears exactly as you left it. The startup banner now also reports whether the `syncedlyrics` engine is importable, and 23 new release tests cover the whole lyrics pipeline.

This release also carries a **full interface refresh**: one refined design-token system — slate-tinted glass surfaces, re-graded text tiers, focus rings on every field, pressed states on every button, a single radius ladder, and restyled tabs, menus, tooltips and text browsers — applied across the main window, Preferences, Advanced, the Lyrics tool, the update manager and About, with zero changes to layout or behaviour.

All existing settings, profiles and queue files carry over unchanged.

---

## ⚡ Highlights

### 🎨 The interface refresh

Every surface of the app was reworked against one rewritten design-token set, without touching a single layout, spacing value or shortcut:

- **Slate-tinted glass.** Panels now read as frosted indigo rather than grey-white overlays, over a slightly bluer deep-indigo page gradient — the queue cards, chips, inputs and the console all sit in the same family.
- **Focus rings everywhere.** Click or tab into the URL field, the search box, any combo box or any Preferences/Advanced/Lyrics field: a cyan focus border with a soft glow fill now makes the focused control unmistakable.
- **Pressed states on every button.** Primary, ghost, danger and icon buttons all respond to the click itself, not just the hover.
- **One radius ladder.** Chips 6-7px, inputs and buttons 9px, cards 10-14px — no more drifting corner radii within one dialog.
- **Re-graded text tiers.** Muted and faint are genuinely different steps now; disabled text has its own slate tone.
- **Restyled tabs, menus, tooltips and text browsers.** The About dialog's tabs and the update manager's log used to render Fusion's light defaults inside dark dialogs — they now render dark glass, like everything else.
- **Smoother hover feedback.** Refined queue-card elevation shadows, brighter scrollbar handles, tinted switch tracks and polished status chips.

The screenshots on the website, in both READMEs and in the wiki were re-rendered from this build.

### 🎤 The Lyrics tool (new)

Pick a folder — it defaults to your download folder — press **Start**, and watch the run pane: a gradient progress bar with a live percent chip, four color-coded counters (**Found** / **Not found** / **Skipped** / **Errors**) that update after every track, and a dark terminal-style log with **Copy** and **Clear** buttons as every track gets its `.lrc`:

- **Synced-only, verified twice.** The provider is asked for synced lyrics, and a result that doesn't really contain `[mm:ss.xx]` line timestamps is refused inside the search *and* again on the write path — a plain-text answer can never be saved as a bogus `.lrc`. `[ar:…]` / `[ti:…]` header tags are never mistaken for timing.
- **Query cleaning with a raw retry.** "(feat. …)", "(Remastered 2011)", "[Explicit]", "(Live …)" and similar noise is stripped from the search query; if the cleaned query misses, the raw tags are tried.
- **Resilient and polite.** Network errors retry with exponential backoff + jitter, and an optional minimum interval spaces out provider requests so you stay under rate limits.
- **Safe by design.** Audio files are opened read-only — tags are never touched. `.lrc` writes go through a temp file and an atomic rename, so an interrupted write can never leave a corrupt file. **Stop** finishes the in-flight lookups and still writes reports for everything completed.
- **Reports and dry-run.** After a run the folder receives `lyrics_report.json` (status of every file — `found`, `not_found`, `skipped`, `metadata_error`, `error` — plus the query used), `lyrics_not_found.txt` and `lyrics_failed.txt`. **Dry run** searches without writing anything, so you can preview coverage first.
- **Works with your whole library.** Any format mutagen can tag-read: opus, mp3, flac, m4a, ogg, wma, wav, aac — configurable in the dialog.

### 🪟 A separate dialog that stays out of the way

The tool runs in its own modeless window, so you can keep queuing and downloading while a 10,000-track library churns through. Closing the dialog mid-run stops the fetch cleanly and closes for real once the worker thread has ended. Reopening it brings back the same window — and the same settings — every time. A status chip in the dialog header flags a missing `syncedlyrics` dependency immediately, and the options column scrolls so nothing is clipped at small window sizes.

### 🩺 Startup diagnostics

The console banner that already reports yt-dlp, ffmpeg and spotdl now also reports whether **syncedlyrics** is importable, with the one-line fix if it isn't.

### ✅ Other changes

- 23 new release tests (`tests/test_v286_release.py`) covering query cleaning, sync validation, settings persistence and normalisation, file discovery, atomic writes, report contents, live counter streaming, and full monkeypatched pipeline runs (found / not-found / skipped / tag-error / dry-run / plain-text-refused / missing-folder).
- `syncedlyrics` added to the dependency list (`pyproject.toml`, `requirements.txt`), so PyPI installs pull it automatically.
- Version metadata updated across the app, package, Windows/macOS resources and website.

---

### 📋 Notes

- The Lyrics tool needs the `syncedlyrics` package. Standalone builds bundle it; a from-source install needs `pip install syncedlyrics` (the startup banner tells you when it's missing).
- Reports are only written for real runs — dry-run deliberately touches nothing on disk.
- Tracks that already have an `.lrc` are skipped by default; tick **Overwrite existing .lrc files** to re-fetch them.
- If you only want lyrics for a few formats, edit the **Extensions** field (space-separated, with or without the leading dot).

---

### 📥 Official Downloads
<table align="center">
  <thead>
    <tr>
      <th>Operating System</th>
      <th>Architecture</th>
      <th>Format</th>
      <th>File Size</th>
      <th>Download</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td rowspan="3">🪟 <strong>Windows</strong></td>
      <td rowspan="3"><code>x86_64</code></td>
      <td>Installer</td>
      <td><strong>~215 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-2.8.6-windows-setup.exe">
          <img src="https://img.shields.io/badge/Download-Setup-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows Installer Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>ZIP</td>
      <td><strong>~255 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-windows.zip">
          <img src="https://img.shields.io/badge/Download-ZIP-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows ZIP Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~165 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-windows.7z">
          <img src="https://img.shields.io/badge/Download-7z-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows 7z Download">
        </a>
      </td>
    </tr>
    <tr>
      <td rowspan="2">🐧 <strong>Linux</strong></td>
      <td rowspan="2"><code>x86_64</code></td>
      <td>tar.gz</td>
      <td><strong>~255 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-linux.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-FCC624?style=flat-square&logo=linux&logoColor=black" alt="Linux tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~190 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-linux.7z">
          <img src="https://img.shields.io/badge/Download-7z-FCC624?style=flat-square&logo=linux&logoColor=black" alt="Linux 7z Download">
        </a>
      </td>
    </tr>
    <tr>
      <td rowspan="2">🍎 <strong>macOS</strong> (Apple Silicon)</td>
      <td rowspan="2"><code>arm64</code></td>
      <td>tar.gz</td>
      <td><strong>~155 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-macOS-arm64.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-000000?style=flat-square&logo=apple&logoColor=white" alt="macOS ARM tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~105 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-macOS-arm64.7z">
          <img src="https://img.shields.io/badge/Download-7z-000000?style=flat-square&logo=apple&logoColor=white" alt="macOS ARM 7z Download">
        </a>
      </td>
    </tr>
    <tr>
      <td rowspan="2">🍎 <strong>macOS</strong> (Intel)</td>
      <td rowspan="2"><code>x86_64</code></td>
      <td>tar.gz</td>
      <td><strong>~155 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-macOS-x86_64.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-555555?style=flat-square&logo=apple&logoColor=white" alt="macOS Intel tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~110 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.6/YTGet-macOS-x86_64.7z">
          <img src="https://img.shields.io/badge/Download-7z-555555?style=flat-square&logo=apple&logoColor=white" alt="macOS Intel 7z Download">
        </a>
      </td>
    </tr>
  </tbody>
</table>

---

### 📊 VirusTotal Scan
🔗 [View scan results on VirusTotal](https://www.virustotal.com)  
_The archive contains `.exe` files, which may still occasionally be flagged by some antivirus engines as **false positives**. These are not actual threats._
