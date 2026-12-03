# Security policy

## Supported versions

Only the [latest release](https://github.com/PhyoeBlitz/music-downloader/releases/latest) gets
security fixes. Please update before reporting, in case the problem is already fixed.

| Version | Supported |
|---|---|
| Latest release | ✅ |
| Older releases | ❌ |

## Reporting a vulnerability

**Please don't open a public issue for security problems.**

Report it privately through GitHub instead:
[**Report a vulnerability**](https://github.com/PhyoeBlitz/music-downloader/security/advisories/new)
(repository **Security** tab → **Report a vulnerability**).

Please include:

- what the problem is and what an attacker could do with it
- steps to reproduce (a sample CSV, command or file if relevant)
- the version you tested and your Windows version

You can expect a first reply within **7 days**. If the report is confirmed, a fix is released as
soon as possible and you'll be credited in the release notes and the advisory, unless you'd
rather stay anonymous.

## Scope

In scope: this repository's code (the `music_downloader` package), the release build workflow and
the released exes and PyPI package.

Out of scope, please report these upstream instead:

- [yt-dlp](https://github.com/yt-dlp/yt-dlp/security) and [FFmpeg](https://ffmpeg.org/security.html)
- YouTube itself

## Keeping yourself safe

- Download the app only from this repository's
  [releases](https://github.com/PhyoeBlitz/music-downloader/releases), or with winget.
  Each release is built by GitHub Actions from the tagged source code.
- `cookies.txt` files and your browser's cookies give access to your Google account. Never share
  them, and never attach them to issues.
