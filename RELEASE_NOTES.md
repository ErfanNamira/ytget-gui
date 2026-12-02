# ✨ What's New v2.8.7

## Release summary

YTGet 2.8.7 is a **security and hardening release**. A full audit of the
2.8.6 source tree — every module, every subprocess call, every trust
boundary — confirmed the app's core guarantees (no shell invocation
anywhere, argv-list subprocess execution, `--ignore-config` on every
yt-dlp run, a blocklist on user-supplied extra arguments, TLS always on
for update checks, downloads pinned to the official GitHub release
repositories) and closed every gap the audit found.

Eight security fixes and six hardening measures landed, each with a
regression test. **No feature was removed and no setting changes
meaning**: existing `config.json`, queue files and profiles carry over
unchanged. The only user-visible changes are that proxy credentials no
longer appear in the console log, log files are owner-only on Linux/macOS,
and path-traversal values in hand-edited config/queue files now fall back
to safe defaults instead of being honoured.

---

## 🔒 Security fixes

| # | Fix | CWE | Severity |
|---|-----|-----|----------|
| 1 | A shared/hand-edited `queue.json` could set a `name_suffix` of `../../../somewhere` and write downloads **outside the downloads folder**. The suffix is now sanitised on queue load and again where the worker builds the yt-dlp `-o` template (which also neutralises `%`-template injection). | CWE-22 | Medium |
| 2 | The SpotDL `--yt-dlp-args` passthrough was never screened: a hand-edited `config.json` could smuggle `--exec` into the embedded yt-dlp (arbitrary command execution at the next Spotify download). Both passthrough fields are now validated with the same blocklist as the main extra-arguments field, on load **and** at the point of use. | CWE-78 | Medium |
| 3 | An absolute path or `..` in the SpotDL output template escaped the downloads folder; the template is re-validated on load and in the worker (subfolders via `/` still work). | CWE-22 | Low |
| 4 | Custom filename templates were only validated in the dialog; a hand-edited `config.json` could carry `../` or unknown fields into the output template. The per-site rule table and the global custom template are now re-validated on load. | CWE-22 | Low |
| 5 | Titles/artists from local audio tags were rendered as rich text in the Lyrics tool log; a crafted tag could spoof the log. All log text is now HTML-escaped. | CWE-79 | Medium |
| 6 | Proxy URLs echoed `user:password@` credentials into the console log (which has a Copy button for bug reports). Credentials are redacted to `***`. | CWE-532 | Low/Medium |
| 7 | Windows power actions (Shutdown/Restart/Sleep) resolved `shutdown.exe`/`rundll32.exe` through the CreateProcess search order, which probes the CWD first. They now resolve from `%SystemRoot%\System32`; macOS commands resolve via `PATH`. | CWE-426 | Low |
| 8 | The Windows autostart `Run`-key value is now built with correct argv quoting (embedded quotes doubled). | CWE-78 | Info |

## 🛡️ Hardening

- **Log files are owner-only on POSIX** — `ytget.log`, `crash.log` and the `logs/` directory are created `0600`/`0700`, and the rotation handler re-applies the mode after every rollover (CWE-732).
- **`cookies.txt` gets a best-effort user-only ACL on Windows** via `icacls` (POSIX already used `0600`) (CWE-732).
- **Decompression-bomb ceiling** — Pillow's ~179 MP default is tightened to 40 MP for cover-art cropping and AVIF thumbnail conversion (CWE-400).
- **Import Links caps at 5,000 links** per file instead of building an unbounded table on the GUI thread (CWE-400).
- **Lyric provider responses are capped at 512 KiB** before being written to `.lrc` sidecars (CWE-400).
- **Cache-key SHA-1 digests are flagged `usedforsecurity=False`** so they cannot be confused with a security primitive.

## 🧪 Verification

- All **345 tests pass** (310 pre-existing + 35 new security regression tests in `tests/test_v287_security.py`).
- `bandit` reports no high-severity findings; `pip-audit` reports no known vulnerabilities in the project's own requirement set.

## ⚠️ Known limitations

- Tool updates are delivered over TLS from the official GitHub release repositories of yt-dlp / spotdl / Deno; those projects do not publish signatures the app could verify offline, so supply-chain trust remains "GitHub over TLS".
- Proxy credentials are still passed on the yt-dlp/spotdl command line (the CLIs offer no environment alternative) and are therefore visible in local process listings on multi-user machines.
- `requirements.txt` stays intentionally unpinned; install the latest releases to pick up upstream security fixes.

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
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-2.8.7-windows-setup.exe">
          <img src="https://img.shields.io/badge/Download-Setup-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows Installer Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>ZIP</td>
      <td><strong>~255 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-windows.zip">
          <img src="https://img.shields.io/badge/Download-ZIP-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows ZIP Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~165 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-windows.7z">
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
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-linux.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-FCC624?style=flat-square&logo=linux&logoColor=black" alt="Linux tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~190 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-linux.7z">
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
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-macOS-arm64.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-000000?style=flat-square&logo=apple&logoColor=white" alt="macOS ARM tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~105 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-macOS-arm64.7z">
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
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-macOS-x86_64.tar.gz">
          <img src="https://img.shields.io/badge/Download-tar.gz-555555?style=flat-square&logo=apple&logoColor=white" alt="macOS Intel tar.gz Download">
        </a>
      </td>
    </tr>
    <tr>
      <td>7z</td>
      <td><strong>~110 MB</strong></td>
      <td>
        <a href="https://github.com/ErfanNamira/ytget-gui/releases/download/2.8.7/YTGet-macOS-x86_64.7z">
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
