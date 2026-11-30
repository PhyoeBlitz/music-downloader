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

You need Windows, [Python 3.10+](https://www.python.org/downloads/) and FFmpeg
(`winget install Gyan.FFmpeg`). Node.js is optional but makes YouTube downloads more reliable.

```powershell
git clone https://github.com/PhyoeBlitz/music-downloader.git
cd music-downloader
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

.\.venv\Scripts\python gui.py                                    # the app
.\.venv\Scripts\python download_music.py --csv examples\metal_playlist.csv --out test-out   # the CLI
```

## Project layout

| Path | What it is |
|---|---|
| `download_music.py` | Everything that does the work: CSV reading, downloading, artwork, renaming, the CLI |
| `gui.py` | Tkinter window; it builds CLI arguments and runs `download_music.main()` in a thread |
| `examples/` | Sample song lists |
| `packaging/` | End-user `README.txt`, exe version metadata, winget manifests |
| `docs/` | The landing page (GitHub Pages) and screenshot |
| `.github/workflows/release.yml` | Builds the exes and publishes a release when a `v*` tag is pushed |

New features go into `download_music.py` first, as a CLI option. The GUI then calls the same code.

## Making a change

1. Fork the repo and create a branch: `git checkout -b fix-artwork-crop`.
2. Keep changes focused: one fix or feature per pull request.
3. Match the existing style: standard library first, type hints on new functions, short comments
   that explain *why*. No new dependencies without a good reason.
4. Update the docs when behavior changes: `README.md`, `packaging/README.txt`, the `-h` help text,
   and `docs/index.html` if it's user-visible.
5. Test it by hand (there's no automated test suite yet):
   - a small CSV of 2–3 songs, with and without `--no-numbering`
   - `--add-artwork` and `--rename plain|numbered --dry-run` on the downloaded files
   - stopping with **Ctrl+C** / the **Stop** button and running again (finished songs are skipped)
   - the GUI, if you changed anything it uses
6. Open a pull request and fill in the template.

### Building the exes (optional)

```powershell
.\.venv\Scripts\pip install pyinstaller
.\.venv\Scripts\pyinstaller --onefile --console  --name MusicDownloader    --collect-all yt_dlp_ejs download_music.py
.\.venv\Scripts\pyinstaller --onefile --windowed --name MusicDownloaderGUI --collect-all yt_dlp_ejs gui.py
```

Every pull request doesn't need this: releases are built by GitHub Actions.

## What not to commit

- downloaded music, `downloads/` folders or `.downloaded.txt` files
- `cookies.txt` or any other credentials
- build output (`build/`, `dist/`, `*.spec`) and `ffmpeg.exe` / `ffprobe.exe`

`.gitignore` covers these, but please check `git status` before committing.

## Releases (maintainer)

1. Update the version references if needed and merge to `main`.
2. `git tag -a v1.2.3 -m "v1.2.3"` and `git push origin v1.2.3`.
3. GitHub Actions builds both exes, publishes the release, and opens the winget update pull
   request (see `packaging/winget/README.md`).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
