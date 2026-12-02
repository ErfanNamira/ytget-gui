# Security Policy

YTGet is a cross-platform desktop YouTube downloader built with Python and
PySide6, wrapping yt-dlp, spotDL, FFmpeg and Deno. This document explains how
to report security vulnerabilities in YTGet, what is in scope, and how we
handle reports.

---

## Supported Versions

Only the latest release receives security fixes. Older versions do not get
back-ported patches — update to the newest release instead.

| Version | Supported          |
| ------- | ------------------ |
| 2.8.7   | ✅ Current release |
| < 2.8.7 | ❌ Not supported   |

Development happens on the `main` branch; pre-release code there is not
covered by this policy until it ships in a tagged release.

---

## Reporting a Vulnerability

**Do not open a public GitHub issue, pull request, or discussion for a
security vulnerability.**

Please report privately through either channel below:

1. **GitHub Private Vulnerability Reporting (preferred)** — go to the
   [Security tab](https://github.com/ErfanNamira/ytget-gui/security/advisories)
   of this repository and click **"Report a vulnerability"**. This keeps your
   report, our assessment, and any fix coordination private.
2. **Email** — write to **erfannamira@gmail.com** with `[YTGet security]` in
   the subject line. If the report contains sensitive details, say so and we
   will reply with further instructions before you send them.

### What to include

- The affected component or file (e.g. `ytget_gui/workers/download_worker.py`,
  the update manager, the Windows installer script) and the affected version.
- A step-by-step reproduction, ideally with the exact URL, filename, playlist,
  or input that triggers the issue. A proof-of-concept script is welcome.
- The impact you believe the issue has, and any conditions required (OS,
  settings, browser used for cookie import, etc.).

### What to expect

| Stage | Target |
| ----- | ------ |
| Acknowledgement of your report | within 72 hours |
| Initial assessment (accepted / declined / needs more info) | within 7 days |
| Fix or mitigation, if accepted | in the next patch release where practical |

We will keep you informed of progress and credit you in the release notes and
changelog entry unless you prefer to remain anonymous.

### Disclosure

We follow **coordinated disclosure**. Please give us a reasonable window
(90 days by default) to fix the issue before publishing details. Once a fix is
released, we are happy to publish a GitHub Security Advisory crediting your
report. We do not pursue legal action against good-faith research conducted
within the scope below.

---

## Scope

### In scope

- **YTGet application code** — everything in the `ytget_gui/` package,
  including:
  - URL input handling, validation, and the sites/redirects the app accepts;
  - filename generation, path handling, and where downloaded files are
    written (path traversal via crafted titles/filenames);
  - subprocess invocation of external tools (yt-dlp, spotDL, FFmpeg, Deno) —
    argument injection, untrusted output parsing;
  - cookie import via `browser_cookie3` and how cookies are stored/passed
    to downloaders;
  - the lyrics tool (`syncedlyrics` provider queries) and cover-art fetching;
  - the update manager (download, verification, and installation of tool
    updates);
  - configuration and temp-file handling, crash logs, and anything that could
    leak credentials or PII.
- **Packaging and CI** — the Windows installer script
  (`packaging/windows/ytget.iss`), `pyproject.toml`, `MANIFEST.in`,
  `version_info.txt`, and the GitHub Actions workflows in `.github/`
  (including `pypi`, `release`, `pages`, `debug`).
- **Published release artifacts** — correctness and reachability of the
  SHA-256 checksum files published alongside each release asset.
- **Security-relevant defaults** — anything a user gets without opting in
  that weakens their machine's security posture.

### Out of scope

- **Vulnerabilities in dependencies themselves** — yt-dlp, PySide6/Qt,
  spotDL, syncedlyrics, browser_cookie3, requests, Pillow, mutagen.
  Report those to the upstream projects. *However*, unsafe ways YTGet calls
  or configures these libraries **are** in scope.
- **Vulnerabilities in FFmpeg or Deno binaries** supplied by third parties —
  report upstream; issues in how YTGet invokes or bundles them are in scope.
- Bypassing YouTube's anti-bot measures, rate limits, or Terms of Service.
- Issues that require an attacker to already have code execution, physical
  access, or an administrator account on the victim's machine.
- Social engineering, phishing, spam, or brute-force denial of service.
- Vulnerabilities in forks, third-party builds, or copies of YTGet
  distributed outside this repository's GitHub Releases and the official
  PyPI package [`ytget-gui`](https://pypi.org/project/ytget-gui/).
- Missing security hardening that has no realistic exploitation path.

---

## Security-relevant behavior users should know

These are design decisions, not vulnerabilities, but reviewers should be
aware of them before filing reports:

- **No in-app self-update for YTGet itself.** The update manager opens the
  GitHub release page; the user downloads and installs manually. The manager
  *can* download and install updates for bundled tools (yt-dlp, spotDL,
  Deno) over HTTPS from GitHub.
- **Cookie import.** If you enable browser cookie support, YTGet reads
  cookies from your local browser profile via `browser_cookie3`. Cookies are
  used locally for downloads and are never sent anywhere other than the site
  you are downloading from.
- **External tools run as local subprocesses.** yt-dlp, spotDL, FFmpeg and
  Deno are separate executables; YTGet passes arguments to them and parses
  their output.
- **Local configuration.** Settings live in a local `config.json` under your
  user profile. YTGet collects no telemetry.
- **Release artifacts are published with SHA-256 checksums** (`.sha256`
  files next to each asset) so you can verify downloads.

### Secure usage recommendations

- Download YTGet only from the
  [official GitHub Releases](https://github.com/ErfanNamira/ytget-gui/releases)
  or PyPI, and verify the published SHA-256 checksum before running an
  installer.
- Keep yt-dlp (and the other bundled tools) updated — extractor and security
  fixes land there frequently.
- Only enable cookie import if you understand that your YouTube/YouTube
  Music session becomes available to the app.
- Review the output folder and naming templates before archiving channels or
  playlists with untrusted titles.

---

## Attributions & History

Accepted reports are credited in the changelog entry of the release that
fixes them and, when appropriate, in a published GitHub Security Advisory.
