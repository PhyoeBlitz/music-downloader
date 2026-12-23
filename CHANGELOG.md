# Changelog

All notable changes to Music Downloader. Versions follow [Semantic Versioning](https://semver.org).
Patch releases that only update yt-dlp are published automatically.

## [2.3.0] - 2026-12-23

### Added

- **Download a single song from its link**, no song list needed: paste it into the new **Song link**
  box in the app and click **Download song**, or use `--url URL…` on the command line (with
  `--category NAME` for a folder inside `--out`). The file is named after the song (`Duality.mp3`),
  with the cover and tags as usual. It doesn't change `failed.csv` of your song list.
- **Japanese website**: https://phyoeblitz.github.io/music-downloader/ja/, linked from the English page.

## [2.2.3] - 2026-12-21

### Security

Song lists shared by other people (and playlists with titles chosen by their uploaders) are now
treated as untrusted:

- Only YouTube and YouTube Music links are downloaded; any other link is skipped and listed in
  `failed.csv`. yt-dlp may only use its YouTube extractors, so YouTube sign-in cookies really are
  sent to YouTube only, as the privacy section always said.
- Album covers are fetched only over HTTPS from YouTube's image servers, never from `file:` or
  network-share (`\\server\share`) addresses, and are size-limited.
- FFmpeg, FFprobe and Node.js/Deno are never taken from the current folder, so a program planted
  next to a song list can't be run.
- A category or name such as `..`, `~`, `%APPDATA%` or `$HOME` can no longer place files outside
  the output folder.
- Titles and channel names written to a song list (Import playlist) and to `failed.csv` can no
  longer act as spreadsheet formulas in Excel.

## [2.2.2] - 2026-12-14

Automatic update so downloads keep working after YouTube changes.

- Update yt-dlp from 2026.12.6 to 2026.12.12.

## [2.2.1] - 2026-12-07

Automatic update so downloads keep working after YouTube changes.

- Update yt-dlp from 2026.11.23 to 2026.12.6.
- Update yt-dlp-ejs from 0.8.0 to 0.9.0.

## [2.2.0] - 2026-12-03

### New

- **Install with pip:** `pip install blitz-music-downloader`, then run `music-downloader-gui` (app) or
  `music-downloader` (command line). Works on macOS and Linux too (FFmpeg not included). Clicking the
  update notice on Windows runs `pip install --upgrade` and restarts the app.

### Changed

- The code moved into a `music_downloader` package. `python gui.py` and `python download_music.py`
  still work in a source checkout.

## [2.1.2] - 2026-12-03

### New

- **One-click updates.** Click "Version X is available" and the app downloads the new release, checks
  it against the release's SHA-256, closes and starts again with the new version. Your song lists and
  music next to the exe are kept. Installed with Scoop or winget? It runs `scoop update` /
  `winget upgrade` instead. (Updating *to* this version still needs the zip once, as before.)

## [2.1.1] - 2026-12-03

### Fixed

- **Songs with featured artists stay under the main artist.** The Album Artist tag is now set to the
  main artist ("SNARE" for "SNARE, Sai Sai Kham Leng"), so Apple Music, iTunes and other players no
  longer create a separate artist for each combination. The Artist tag and the "(feat. …)" in the
  title are kept.

## [2.1.0] - 2026-12-02

### New

- **App logo.** The exes, the window, the taskbar and *Help → About* now show the Music Downloader
  logo (the same one as the website) instead of the default icons.

## [2.0.0] - 2026-12-01

### New

- **Import playlists and albums.** *File → Import playlist or album* (or `--from-playlist URL`) turns a
  YouTube Music playlist, album, or an artist's releases page into a song list, with clean titles
  ("Unsainted", not "Slipknot - Unsainted [OFFICIAL VIDEO]"). Importing into an existing list only adds
  songs that aren't in it yet.
- **M4A in original quality.** Choose *M4A (original quality)* (or `--format m4a`) to save YouTube's own
  AAC audio without re-encoding: the best quality available, smaller files, and it plays in Apple Music
  and iTunes with its cover.
- **Retry failed songs.** Failed songs are listed in `failed.csv` in the output folder, with the reason
  and a tip (for example "age-restricted: use YouTube sign-in"). The app shows a *Retry failed* button.
- **Song list editor.** *Edit…* next to the song list (or *File → New song list*) adds, edits, deletes
  and reorders songs, so Excel isn't needed.
- **Tidy tags.** The CSV name is now written as the song title and the row position as the track number,
  so players show "Duality" instead of "Slipknot - Duality (Audio)". `--youtube-tags` keeps YouTube's
  title. New option *Use category as artist* (`--artist-from-category`).
- **Log file.** Every run is logged to `music-downloader.log` in the output folder (*File → Open log
  file*; `--log FILE` or `--no-log` on the command line).
- **Update check.** The app tells you when a new version is available (can be turned off in *Help*).
  `--check-update` and `--version` on the command line.
- **Drag and drop** a CSV file or a folder onto the window.
- **Remembers your settings** (folders, options, window size) between runs.
- **Japanese and Burmese** translations of the app (*Language* menu). It starts in your Windows language.
- **Scoop** install: `scoop bucket add music-downloader https://github.com/PhyoeBlitz/music-downloader`.

### Changed

- Re-running a list no longer waits before skipping songs that are already downloaded, so continuing a
  big list is much faster. Skipped songs are shown as "(already downloaded)" and the summary counts
  downloaded, skipped and failed songs.
- `--format` accepts `mp3` or `m4a`.
- The default output folder of the app is now `Music\Music Downloader` in your user folder.

### For developers

- Automated tests (`pytest`) and linting (`ruff`) run on every push and pull request.
- A weekly workflow updates yt-dlp and publishes a patch release when there's a new version.
- Releases update the Scoop manifest and submit the new version to winget automatically.

## [1.0.1] - 2026-11-27

- Windows version information in both exes.

## [1.0.0] - 2026-11-27

- First release: CSV song lists, one folder per category, album covers, numbered or plain names,
  renaming and adding covers to existing files, YouTube sign-in, Windows app and command line.
