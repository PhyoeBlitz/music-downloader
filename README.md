# Music Downloader

[![CI](https://github.com/PhyoeBlitz/music-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/PhyoeBlitz/music-downloader/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/PhyoeBlitz/music-downloader)](https://github.com/PhyoeBlitz/music-downloader/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/blitz-music-downloader)](https://pypi.org/project/blitz-music-downloader/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/PhyoeBlitz/music-downloader/blob/main/LICENSE)

Download songs from YouTube / YouTube Music as MP3 or M4A files **with album covers**, sorted into
one folder per artist (or any category you like), from a simple song list. Import a whole playlist
or album in one step. Comes with a Windows app (English, 日本語, မြန်မာ) and a command-line tool;
with `pip install blitz-music-downloader` it also runs on macOS and Linux.
Website: <https://phyoeblitz.github.io/music-downloader/> ([日本語](https://phyoeblitz.github.io/music-downloader/ja/)) ·
Guides and FAQ: [Wiki](https://github.com/PhyoeBlitz/music-downloader/wiki)

If it saves you time, a ⭐ on GitHub helps other people find it.

![Music Downloader downloading songs](https://raw.githubusercontent.com/PhyoeBlitz/music-downloader/main/docs/demo.gif)

## Features

- **Song lists** (CSV: `name,category,link`), so each category, e.g. the artist, gets its own folder
- **Download a single song** straight from its link, no list needed
- **Import a playlist, album or an artist's releases page** into a song list, with clean titles
- **Album covers embedded**, so artwork shows up in Apple Music / iTunes, Windows Media Player and other players
- **MP3, or M4A in original quality** (YouTube's own audio, no re-encoding)
- **Tidy tags**: the song title from your list and track numbers, optionally the category as artist
- **Numbered or plain file names**: `01_Duality_0001.mp3` or just `Duality.mp3`, and switch later without re-downloading
- **Add covers to songs you already downloaded**, without downloading them again
- **Resumable**: finished songs are skipped; stop any time and continue later
- **Retry failed songs**: failures are listed in `failed.csv` with the reason and a tip
- **Built-in song list editor**, drag and drop, remembered settings, log file, **one-click updates**
- **YouTube sign-in** via browser cookies or `cookies.txt` for age-restricted songs

## Install

On Windows 10/11 use winget, Scoop or the zip. On any system with Python 3.11+, use pip.

**winget** (installs FFmpeg too; available once the winget listing is approved):

```powershell
winget install PhyoeBlitz.MusicDownloader
```

**Scoop** (installs FFmpeg too):

```powershell
scoop bucket add music-downloader https://github.com/PhyoeBlitz/music-downloader
scoop install music-downloader
```

With winget or Scoop, open a new terminal and run `music-downloader-gui` (app) or
`music-downloader` (command line). Scoop also adds *Music Downloader* to the Start menu.

**pip** (Python 3.11+, also works on macOS and Linux; install FFmpeg yourself, e.g.
`winget install Gyan.FFmpeg`, `brew install ffmpeg` or `sudo apt install ffmpeg`):

```powershell
pip install blitz-music-downloader
music-downloader-gui
```

**Zip:** get **MusicDownloader-windows.zip** from the [latest release](https://github.com/PhyoeBlitz/music-downloader/releases/latest). It contains:

| File | What it is |
|---|---|
| `MusicDownloaderGUI.exe` | The app: double-click to open |
| `MusicDownloader.exe` | Command-line version |
| `README.txt` | Setup and usage |
| `CHANGELOG.md` | What's new |
| `sample.csv` | Example song list |

With the zip you also need **FFmpeg**: run `winget install Gyan.FFmpeg`, or copy `ffmpeg.exe` and
`ffprobe.exe` next to the exes. [Node.js](https://nodejs.org) is optional but makes YouTube downloads more reliable.

> The exes aren't code-signed, so Windows may show *"Windows protected your PC"*.
> To avoid it, unblock the zip **before** extracting: right-click it → **Properties** → tick
> **Unblock** → OK (or `Unblock-File .\MusicDownloader-windows.zip`). Otherwise click
> **More info → Run anyway**. Installing with winget or Scoop avoids the warning.
> Each release lists the zip's SHA-256 in `SHA256SUMS.txt`.

## Song list format

```csv
name,category,link
Duality,Slipknot,https://music.youtube.com/watch?v=B2lmOei7qfk
Psychosocial,Slipknot,https://music.youtube.com/watch?v=-XlW-cyAdiw
```

| Column | Meaning |
|---|---|
| `name` | Song title used for the file name and title tag (leave blank to use the video title) |
| `category` | Folder name, e.g. the artist (optional column) |
| `link` | YouTube or YouTube Music link; several links in one cell are allowed. Links to other sites are skipped and listed as failed |

Files are saved as `<output>/<category>/01_Song Title_0001.mp3`. The first number restarts per
category and follows the row order. The last number is unique across the whole list and is also
written to the file's Comment tag. Example lists are in [`examples/`](https://github.com/PhyoeBlitz/music-downloader/tree/main/examples).

You don't have to write the list by hand: use **File → Import playlist or album** (or
`--from-playlist`), or edit it in the app with **Edit…**.

## Using the app

1. Choose your **song list** and a **folder to save to** (or drop them onto the window).
   No list yet? **File → Import playlist or album**, or **File → New song list**.
2. Pick options: MP3 or M4A, numbered names, album covers, tags, parallel downloads.
3. Click **Download**. Click **Stop** to stop; finished songs are kept and the rest continue next time.
4. If some songs fail, click **Retry failed**. The log (**File → Open log file**) shows why.
5. Just one song? Paste its link into **Song link** and click **Download song**. It's saved as
   `Song.mp3` in your folder, with the options above.
6. **Existing files** menu: add album covers to songs already downloaded, or rename them between
   numbered and plain names.

Change the language in the **Language** menu. Settings are saved in
`%APPDATA%\MusicDownloader\settings.json`.

## Command line

```powershell
MusicDownloader.exe --csv songs.csv                                  # download to .\downloads
MusicDownloader.exe --csv songs.csv --out D:\Music --no-numbering    # plain names: Song.mp3
MusicDownloader.exe --csv songs.csv --format m4a                     # original quality
MusicDownloader.exe --csv songs.csv --cookies-from-browser firefox   # age-restricted songs
MusicDownloader.exe --url "https://music.youtube.com/watch?v=..."   # one song, no list
MusicDownloader.exe --from-playlist "https://music.youtube.com/playlist?list=..." --csv new.csv
MusicDownloader.exe --csv songs.csv --rename plain --dry-run         # preview a rename
MusicDownloader.exe --csv songs.csv --add-artwork                    # add covers, no re-download
MusicDownloader.exe -h                                               # all options
```

| Option | Description |
|---|---|
| `--csv FILE` | Song list (required unless `--url`). With `--from-playlist`: the list to create or add to |
| `--url URL…` | Download these songs without a list, named after the song (`Duality.mp3`) |
| `--out DIR` | Output folder (default `downloads`) |
| `--format mp3\|m4a` | `mp3` (default) or `m4a`: YouTube's original audio, no re-encoding |
| `--quality KBPS` | MP3 bitrate (default 192) |
| `--no-numbering` | Save as `Song.mp3` instead of `01_Song_0001.mp3` |
| `--no-artwork` | Don't embed album covers |
| `--youtube-tags` | Keep YouTube's title in the tags instead of the CSV name and track number |
| `--artist-from-category` | Write the category as the artist and album artist (by default the album artist is the song's main artist) |
| `--workers N` | Songs downloaded in parallel (default 2, keep it low) |
| `--cookies-from-browser BROWSER` | Use your browser's YouTube sign-in (`firefox`, `chrome`, `edge`, …) |
| `--cookies FILE` | Use an exported `cookies.txt` |
| `--log FILE` / `--no-log` | Log file (default `<out>\music-downloader.log`) / no log |
| `--from-playlist URL…` | Make or extend `--csv` from playlists, albums or an artist's releases page |
| `--category NAME` | With `--from-playlist`: one folder for everything instead of one per artist. With `--url`: the folder inside `--out` |
| `--rename plain\|numbered` | Rename existing files instead of downloading |
| `--dry-run` | With `--rename`: only show what would change |
| `--add-artwork` | Embed covers into existing files instead of downloading |
| `--check-update` / `--version` | Check for a newer version / show the version |
| `--js-runtime NAME` | JavaScript runtime for YouTube (default `auto`) |

Run the same list again to retry failed songs: finished ones are skipped instantly. Press
**Ctrl+C** to stop (twice to quit immediately).

## Run from source

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python gui.py                              # app
.\.venv\Scripts\python download_music.py --csv songs.csv   # command line
.\.venv\Scripts\python -m pytest                           # tests
.\.venv\Scripts\ruff check .                               # lint
```

Requires Python 3.11+ (needed by yt-dlp) and FFmpeg on PATH. The code is in the `music_downloader`
package; `gui.py` and `download_music.py` just start it. See [CONTRIBUTING.md](https://github.com/PhyoeBlitz/music-downloader/blob/main/CONTRIBUTING.md).

### Build the exes

```powershell
.\.venv\Scripts\pyinstaller --onefile --console  --name MusicDownloader    --icon music_downloader/assets/icon.ico --collect-all yt_dlp_ejs download_music.py
.\.venv\Scripts\pyinstaller --onefile --windowed --name MusicDownloaderGUI --icon music_downloader/assets/icon.ico --add-data "music_downloader/assets/icon.ico;music_downloader/assets" --add-data "music_downloader/assets/icon.png;music_downloader/assets" --collect-all yt_dlp_ejs --collect-all tkinterdnd2 gui.py
```

Releases are built by GitHub Actions when a `v*` tag is pushed (`.github/workflows/release.yml`).
Each release also updates the Scoop manifest in [`bucket/`](https://github.com/PhyoeBlitz/music-downloader/tree/main/bucket) and is sent to winget
([`packaging/winget`](https://github.com/PhyoeBlitz/music-downloader/tree/main/packaging/winget)). Every Monday, `.github/workflows/update-ytdlp.yml` checks
for a new yt-dlp and, if there is one, publishes a patch release automatically.

## Troubleshooting

| Message | Fix |
|---|---|
| `Could not find ffmpeg` | Install FFmpeg (see above) or put `ffmpeg.exe` / `ffprobe.exe` next to the exe |
| `Sign in to confirm you're not a bot` | Wait a while, lower `--workers`, or use YouTube sign-in |
| `Sign in to confirm your age` | Use `--cookies-from-browser firefox` (signed in to YouTube) or a fresh `cookies.txt` |
| `This video is unavailable` | The link no longer works: find the song again and replace the link |
| Downloads suddenly fail | Get the latest release (the app tells you when there is one) |

More details are in `music-downloader.log` in the output folder.

More fixes are in the [Troubleshooting](https://github.com/PhyoeBlitz/music-downloader/wiki/Troubleshooting) and [FAQ](https://github.com/PhyoeBlitz/music-downloader/wiki/FAQ) wiki pages.

## Privacy

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it. It connects to YouTube / YouTube
Music (and the thumbnail servers they use) to read playlists and download the songs you choose.
If you choose YouTube sign-in, your browser cookies or `cookies.txt` are sent only to YouTube.
The app also asks GitHub for the latest version number at startup; turn this off with
**Help → Check for updates at startup** (the command line only checks with `--check-update`).
When you click the update notice, the new release is downloaded from GitHub (and checked against its
published SHA-256) or, for Scoop / winget / pip installs, updated with `scoop update` /
`winget upgrade` / `pip install --upgrade` (pip installs on macOS and Linux open the download page instead).
Nothing is collected, stored or sent anywhere else.

## Disclaimer

This tool is for downloading content you have the right to download. Downloading from YouTube may
violate YouTube's Terms of Service, and sharing downloaded music may infringe copyright. You are
responsible for how you use it.

## Contributing

Bug reports, ideas, translations and pull requests are welcome. See [CONTRIBUTING.md](https://github.com/PhyoeBlitz/music-downloader/blob/main/CONTRIBUTING.md)
and the [Code of Conduct](https://github.com/PhyoeBlitz/music-downloader/blob/main/CODE_OF_CONDUCT.md). Please report security problems privately as
described in [SECURITY.md](https://github.com/PhyoeBlitz/music-downloader/blob/main/SECURITY.md). Changes are listed in [CHANGELOG.md](https://github.com/PhyoeBlitz/music-downloader/blob/main/CHANGELOG.md).

## License

[MIT](https://github.com/PhyoeBlitz/music-downloader/blob/main/LICENSE). Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org)
and [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2).
