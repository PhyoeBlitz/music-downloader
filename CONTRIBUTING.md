# Contributing

Thanks for helping improve Music Downloader! Bug reports, ideas, documentation fixes and code are
all welcome.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting bugs and ideas

- **Bugs:** open a [bug report](https://github.com/PhyoeBlitz/music-downloader/issues/new?template=bug_report.yml).
  Include the log output and the command or settings you used.
- **Ideas:** open a [feature request](https://github.com/PhyoeBlitz/music-downloader/issues/new?template=feature_request.yml).
- **Security problems:** don't open an issue. See [SECURITY.md](SECURITY.md).

Before opening an issue, search the [existing issues](https://github.com/PhyoeBlitz/music-downloader/issues)
and check you're on the [latest release](https://github.com/PhyoeBlitz/music-downloader/releases/latest).
Many download errors come from YouTube changes and are fixed by a newer yt-dlp.

> **Never post cookies.** Remove `cookies.txt` contents, account names and private folder paths
> from anything you paste.

## Development setup

You need Windows, [Python 3.11+](https://www.python.org/downloads/) and FFmpeg
(`winget install Gyan.FFmpeg`). Node.js is optional but makes YouTube downloads more reliable.

```powershell
git clone https://github.com/PhyoeBlitz/music-downloader.git
cd music-downloader
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt

.\.venv\Scripts\python gui.py                                    # the app
.\.venv\Scripts\python download_music.py --csv examples\metal_playlist.csv --out test-out   # the CLI
.\.venv\Scripts\python -m pytest                                 # tests
.\.venv\Scripts
uff check .                                     # lint
```

## Project layout

| Path | What it is |
|---|---|
| `music_downloader/download_music.py` | Everything that does the work: CSV reading, downloading, covers and tags, renaming, playlist import, logging, the CLI |
| `music_downloader/gui.py` | Tkinter app; it builds CLI arguments and runs `download_music.main()` in a thread. Also the import dialog and song list editor |
| `music_downloader/i18n.py` | The app's translations (English, Japanese, Burmese) |
| `music_downloader/updater.py` | One-click updates (zip, Scoop, winget, pip) |
| `music_downloader/assets/` | The logo (made by `packaging/make_icon.py`) |
| `gui.py`, `download_music.py` | Start the app / CLI from a checkout; also the entry points of the exe builds |
| `tests/` | `pytest` tests; `test_ffmpeg.py` uses the real FFmpeg and is skipped without it |
| `examples/` | Sample song lists |
| `bucket/` | Scoop manifest (updated by each release) |
| `packaging/` | End-user `README.txt`, exe version metadata, release scripts, winget manifests |
| `docs/` | The landing page (GitHub Pages), screenshot and demo GIF |
| `.github/workflows/` | `ci.yml` (lint + tests), `release.yml` (build and publish), `update-ytdlp.yml` (weekly yt-dlp update) |

New features go into `music_downloader/download_music.py` first, as a CLI option. The app then calls the same code.

## Making a change

1. Fork the repo and create a branch: `git checkout -b fix-artwork-crop`.
2. Keep changes focused: one fix or feature per pull request.
3. Match the existing style: standard library first, type hints on new functions, short comments
   that explain *why*. No new dependencies without a good reason. `ruff check .` must pass.
4. Add or update tests in `tests/` for what you changed. The tests don't download anything:
   network calls are replaced with fakes (see `tests/test_import.py`), so they run in about a second.
5. Update the docs when behavior changes: `README.md`, `packaging/README.txt`, the `-h` help text,
   `docs/index.html` if it's user-visible, and add a line to `CHANGELOG.md`.
6. For changes that touch downloading, also try it for real with a small CSV of 2–3 songs:
   - with and without `--no-numbering`, MP3 and `--format m4a`
   - `--add-artwork` and `--rename plain|numbered --dry-run` on the downloaded files
   - stopping with **Ctrl+C** / the **Stop** button and running again (finished songs are skipped)
   - the app, if you changed anything it uses
7. Open a pull request and fill in the template. CI runs lint and tests on Windows.

### Translations

Translations live in `music_downloader/i18n.py`. To add a language, copy the `"en"` block, translate the values
(keep `{placeholders}` unchanged), add it to `STRINGS` and `LANGUAGES`, and run the tests:
`tests/test_gui.py` checks that every language has every key and placeholder. Improvements to the
Japanese and Burmese texts are very welcome.

### Building the exes (optional)

```powershell
.\.venv\Scripts\pyinstaller --onefile --console  --name MusicDownloader    --icon music_downloader/assets/icon.ico --collect-all yt_dlp_ejs download_music.py
.\.venv\Scripts\pyinstaller --onefile --windowed --name MusicDownloaderGUI --icon music_downloader/assets/icon.ico --add-data "music_downloader/assets/icon.ico;music_downloader/assets" --add-data "music_downloader/assets/icon.png;music_downloader/assets" --collect-all yt_dlp_ejs --collect-all tkinterdnd2 gui.py
```

Every pull request doesn't need this: releases are built by GitHub Actions.

## What not to commit

- downloaded music, `downloads/` folders, `.downloaded.txt`, `failed.csv` or log files
- `cookies.txt` or any other credentials
- build output (`build/`, `dist/`, `*.spec`) and `ffmpeg.exe` / `ffprobe.exe`

`.gitignore` covers these, but please check `git status` before committing.

## Releases (maintainer)

1. Set `__version__` in `music_downloader/download_music.py` and add a `## [x.y.z]` section to `CHANGELOG.md`
   (it becomes the release notes). Merge to `main`.
2. `git tag -a v1.2.3 -m "v1.2.3"` and `git push origin v1.2.3`.
3. GitHub Actions checks that the tag matches `__version__`, runs the tests, builds both exes,
   publishes the release, updates the Scoop manifest on `main`, and opens the winget update pull
   request (see `packaging/winget/README.md`).

yt-dlp updates don't need any of this: `update-ytdlp.yml` checks every Monday and, when there's a
new yt-dlp, bumps the patch version, updates the changelog and publishes the release by itself.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
