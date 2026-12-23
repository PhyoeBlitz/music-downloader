#!/usr/bin/env python3
"""
Download songs from YouTube / YouTube Music into per-category folders, as MP3
or M4A with album covers, from a CSV list (or straight from a song link with
--url):

    name,category,link
    Song Title,Chill,https://music.youtube.com/watch?v=xxxx
    Another Song,Chill,https://music.youtube.com/watch?v=yyyy
    Workout Track,Workout,https://music.youtube.com/watch?v=zzzz

- "name" is the title used for the file name (blank = the video's own title).
  By default files are numbered: 01_Song Title_0007.mp3. The first number
  restarts per category and follows the row order, so sort the CSV the way you
  want the songs ordered. The last number (the "search code") is unique across
  the whole CSV and is also written to the file's Comment tag.
  --no-numbering saves plain "Song Title.mp3" instead.
- "category" (optional) is the folder: <out>/<category>/. Without the column,
  everything goes straight into <out>/. A blank value goes to "Uncategorized".
- "link" may hold several URLs separated by , ; or a newline. Only the first
  one gets the CSV name; the rest use the video title.
- Column names are matched case-insensitively, with aliases: "song name",
  "title" or "曲名" for name; "links", "url" or "リンク" for link; "カテゴリ"
  for category.
- Finished songs are recorded per folder in .downloaded.txt and skipped on the
  next run. A song is recorded only after it fully succeeds, so failed or
  interrupted songs are retried by simply running the same list again.
  Failures of the last run are listed in <out>/failed.csv with the reason.
- Each run is also logged to <out>/music-downloader.log (--no-log to turn off).
- Songs download in parallel (--workers, default 2), interleaved across
  categories, with short random pauses to stay under YouTube's rate limits.

Other modes (no downloading):
    --from-playlist URL   create or extend the CSV from a playlist/album
    --rename plain|numbered, --add-artwork   fix files that already exist
    --check-update, --version

Install: pip install blitz-music-downloader (or, in a source checkout, pip install -r
requirements.txt), and FFmpeg (ffmpeg + ffprobe) on PATH or next to the program.
"""

import argparse
import concurrent.futures
import contextlib
import csv
import datetime
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple, Optional

try:
    import yt_dlp
except ImportError:
    sys.exit("Missing dependency. Install it with:  pip install -r requirements.txt")

__version__ = "2.3.0"
REPO = "PhyoeBlitz/music-downloader"
WEBSITE = "https://phyoeblitz.github.io/music-downloader/"
FORMATS = ("mp3", "m4a")
LOG_NAME = "music-downloader.log"
FAILED_NAME = "failed.csv"


# --------------------------------------------------------------------------
# Paths and external tools
# --------------------------------------------------------------------------

def app_dir() -> Path:
    """Folder of the .exe when packaged with PyInstaller, else of this script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def tool_path(name: str):
    """Find an external tool (ffmpeg, ffprobe, node, ...): next to the app first, then on PATH.

    The current folder is never searched (on Windows shutil.which looks there first), so a
    planted ffmpeg.exe / ffmpeg.cmd in a song-list folder can't be run. Only real
    executables are accepted on Windows (.exe), not .bat/.cmd scripts.
    """
    exe = f"{name}.exe" if sys.platform == "win32" else name
    local = app_dir() / exe
    if local.is_file():
        return str(local)
    cwd = Path.cwd().resolve()
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or not os.path.isabs(entry):
            continue  # "", "." and other relative entries mean the current folder
        folder = Path(entry)
        try:
            if folder.resolve() == cwd:
                continue
        except OSError:
            continue
        candidate = folder / exe
        if candidate.is_file() and (sys.platform == "win32" or os.access(candidate, os.X_OK)):
            return str(candidate)
    return None


def resolve_js_runtime(choice: str):
    """Return yt-dlp's js_runtimes option for the chosen runtime ('auto' picks the first one found)."""
    if choice == "none":
        return None
    for name in (["deno", "node", "bun"] if choice == "auto" else [choice]):
        path = tool_path(name)
        if path:
            return {name: {"path": path}}
    if choice != "auto":
        print(f"Warning: JavaScript runtime '{choice}' not found; continuing without one.")
    else:
        print("Note: no JavaScript runtime (Node.js / Deno) found. Downloads usually still work, "
              "but installing Node.js (nodejs.org) makes YouTube extraction more reliable.\n")
    return None


# Hide the console window ffmpeg/ffprobe would otherwise flash up when
# running from the windowed (GUI) exe.
_NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


# --------------------------------------------------------------------------
# Stopping
# --------------------------------------------------------------------------

# Set on Ctrl+C or by the GUI's Stop button. Worker threads check it so queued
# songs don't start and running downloads abort at their next progress update.
STOP = threading.Event()


class Cancelled(Exception):
    pass


def _abort_if_stopped(_status):
    if STOP.is_set():
        raise Cancelled("stopped by user")


# --------------------------------------------------------------------------
# Version and updates
# --------------------------------------------------------------------------

def parse_version(text: str) -> tuple:
    """'v2.1.0' -> (2, 1, 0). Non-numeric parts are ignored."""
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:4]) or (0,)


def latest_release(timeout: float = 8):
    """Return (version, url) of the newest GitHub release."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"music-downloader/{__version__}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    return data["tag_name"].lstrip("v"), data["html_url"]


def check_for_update(timeout: float = 8):
    """Return (version, url) if a newer release exists, else None. Raises on network errors."""
    version, url = latest_release(timeout)
    if parse_version(version) > parse_version(__version__):
        return version, url
    return None


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------

class Row(NamedTuple):
    category: str          # folder name ("" = no category column)
    url: str
    final_name: Optional[str]  # file name without extension, or None = use the video title
    code: str              # global search code, e.g. "0007"
    title: Optional[str]   # the CSV name without numbering (for tags)
    track: int             # position within the category, starting at 1


def _safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (name or "").strip())
    if name and set(name) == {"."}:
        name = "_" * len(name)  # "." and ".." would point at this folder or its parent
    # yt-dlp expands environment variables in output paths: keep "$HOME" / "${TEMP}" literal
    # (names like "$uicideboy$" that expand to nothing stay as they are).
    if "$" in name and os.path.expandvars(name) != name:
        name = name.replace("$", "_")
    return name


def sanitize_folder_name(name: str) -> str:
    """Make a string safe to use as a folder name across OSes (never '.', '..' or a $VARIABLE)."""
    return _safe_name(name) or "Uncategorized"


def sanitize_filename(name: str) -> str:
    """Make a string safe to use as a filename across OSes."""
    return _safe_name(name)


YOUTUBE_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")
# Only YouTube's own extractors: a link to any other site is never fetched (and never gets
# the user's cookies). Also stops yt-dlp's generic extractor from following other pages.
YOUTUBE_ONLY = {"allowed_extractors": [r"youtube(:.*)?"]}


def _host_matches(host: str, domains) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in domains)


def is_youtube_url(url: str) -> bool:
    """True for http(s) links to YouTube / YouTube Music."""
    try:
        parts = urllib.parse.urlsplit((url or "").strip())
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and _host_matches(parts.hostname, YOUTUBE_HOSTS)


def _template_literal(text: str) -> str:
    """Text for a yt-dlp output template that must be used as-is: '%' is doubled, so neither
    template fields nor %VARIABLES% in names are expanded."""
    return text.replace("%", "%%")


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: str) -> str:
    """Keep a spreadsheet from running a cell as a formula: '=HYPERLINK(...)' -> \"'=HYPERLINK(...)\"."""
    value = value or ""
    return "'" + value if value.startswith(_FORMULA_START) else value


def csv_unsafe(value: str) -> str:
    """Undo csv_safe when reading a song list back."""
    value = value or ""
    return value[1:] if value.startswith("'") and value[1:].startswith(_FORMULA_START) else value


def split_links(cell: str):
    """Split a CSV cell that may contain multiple URLs."""
    if not cell:
        return []
    return [p.strip() for p in re.split(r"[,;\n]+", cell) if p.strip()]


def detect_columns(fieldnames):
    """Map our column roles to the CSV's actual header names (case-insensitive, with aliases)."""
    field_map = {fn.strip().lower(): fn for fn in fieldnames if fn}

    def pick(*names):
        return next((field_map[n] for n in names if n in field_map), None)

    return {
        "name": pick("song name", "name", "title", "曲名"),
        "category": pick("category", "カテゴリ"),
        "link": pick("links", "link", "url", "リンク"),
    }


def read_csv_rows(csv_path: Path, numbering: bool = True):
    """Yield a Row for every link in the CSV, tolerant of column naming."""
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            sys.exit("CSV appears to be empty or has no header row.")
        cols = detect_columns(reader.fieldnames)
        if not cols["link"]:
            sys.exit(f"Could not find a 'link' column. Found columns: {reader.fieldnames}")

        category_counters = {}
        global_counter = 0
        for row in reader:
            category = (sanitize_folder_name(csv_unsafe(row.get(cols["category"]) or ""))
                        if cols["category"] else "")
            track = category_counters.get(category, 0) + 1
            category_counters[category] = track
            title = csv_unsafe((row.get(cols["name"]) or "").strip()) if cols["name"] else ""
            if numbering and title:
                song_name = f"{str(track).zfill(2)}_{title}"
            else:
                # No CSV name: stays empty so the video's own title is used
                # (otherwise numbering alone would give a bare "01_0003.mp3").
                song_name = title
            urls = split_links(row.get(cols["link"]) or "")
            for index, url in enumerate(urls):
                # Unique per file (not per row), so every song gets its own code.
                global_counter += 1
                code = str(global_counter).zfill(4)
                # Only the first URL of a cell gets the CSV name (avoids duplicate names).
                if song_name and index == 0:
                    final_name = sanitize_filename(f"{song_name}_{code}" if numbering else song_name)
                    yield Row(category, url, final_name, code, title, track)
                else:
                    yield Row(category, url, None, code, None, track)


def video_id(url: str):
    """Extract the 11-character YouTube video id from a watch / youtu.be / shorts URL."""
    m = re.search(r"(?:[?&]v=|youtu\.be/|/shorts/)([\w-]{11})", url or "")
    return m.group(1) if m else None


# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------

_PROGRESS_LINE = re.compile(r"^\[download\]\s+\d+(\.\d+)?%")


class Tee:
    """Write everything to the original stream and a log file. Live progress
    lines (ending in '\\r', or yt-dlp's '[download]  42.0%' updates) go to the
    stream only, so the log stays readable."""

    encoding = "utf-8"

    def __init__(self, stream, log_file):
        self.stream = stream
        self.log_file = log_file
        self.buf = ""
        self.lock = threading.Lock()

    def write(self, s):
        if not s:
            return 0
        if self.stream is not None:
            self.stream.write(s)
        with self.lock:
            self.buf += s
            while True:
                m = re.search(r"[\r\n]", self.buf)
                if not m:
                    break
                piece, sep = self.buf[: m.start()], m.group()
                self.buf = self.buf[m.end():]
                if sep == "\n" and not _PROGRESS_LINE.match(piece.strip()):
                    self.log_file.write(piece + "\n")
                    self.log_file.flush()
        return len(s)

    def flush(self):
        if self.stream is not None:
            self.stream.flush()

    def isatty(self):
        return bool(self.stream is not None and getattr(self.stream, "isatty", lambda: False)())


@contextlib.contextmanager
def log_to_file(path: Optional[Path], header: str):
    """Copy stdout/stderr into the log file at `path` (appending) while the block runs."""
    if path is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"\n===== {stamp}  Music Downloader {__version__}  {header} =====\n")
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout = Tee(old_out, f)
        sys.stderr = Tee(old_err, f)
        try:
            yield
        finally:
            sys.stdout, sys.stderr = old_out, old_err


# --------------------------------------------------------------------------
# Downloading
# --------------------------------------------------------------------------

def error_hint(message: str) -> str:
    """A short, practical hint for common YouTube errors ('' if none)."""
    m = (message or "").lower()
    if "confirm your age" in m or "age-restricted" in m or "inappropriate for some users" in m:
        return "age-restricted: use YouTube sign-in (--cookies-from-browser BROWSER)"
    if "not a bot" in m or "429" in m or "too many requests" in m:
        return "YouTube is rate-limiting: wait a while, use fewer workers, or sign in"
    if re.search(r"video (is )?unavailable|private video|has been removed|does not exist", m):
        return "the video is no longer available: replace the link"
    if "ffmpeg" in m or "ffprobe" in m:
        return "FFmpeg problem: reinstall FFmpeg"
    return ""


def song_tags(row: Row, csv_tags: bool, artist_from_category: bool) -> dict:
    """Extra metadata tags to write, based on the CSV row."""
    tags = {}
    if csv_tags:
        if row.title:
            tags["title"] = row.title
        tags["track"] = str(row.track)
    if artist_from_category and row.category:
        tags["artist"] = row.category
        tags["album_artist"] = row.category
    return tags


def main_artist(info: dict) -> str:
    """The song's main artist: the first of YouTube Music's artists ("SNARE" for "SNARE, Sai Sai Kham Leng").

    Written as the Album Artist, so Apple Music, iTunes and other players file songs with
    featured artists under the main artist instead of making a new artist for each combination.
    """
    artists = [a.strip() for a in (info.get("artists") or []) if isinstance(a, str) and a.strip()]
    # Without the list, keep the whole name: splitting on commas would break "Tyler, The Creator".
    return artists[0] if artists else (info.get("artist") or "").strip()


def archive_contains(archive_path: Path, url: str) -> bool:
    return archive_path.exists() and url in archive_path.read_text(encoding="utf-8").splitlines()


def download_song(url: str, out_dir: Path, audio_format: str = "mp3", quality: str = "192",
                  song_name: str = None, js_runtimes: dict = None, lock: threading.Lock = None,
                  global_code: str = None, numbering: bool = True, cookie_opts: dict = None,
                  artwork: bool = True, tags: dict = None, title_only: bool = False) -> str:
    """Download one song. Returns 'downloaded', or 'skipped' if it was already done.
    title_only: name the file after the song alone ("Duality.mp3"), for songs given by link."""
    if not is_youtube_url(url):
        raise ValueError(f"not a YouTube or YouTube Music link: {url}")
    # Absolute, so the template never starts with text from the CSV (yt-dlp expands a leading "~").
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Track finished songs ourselves (by URL) instead of yt-dlp's download_archive:
    # yt-dlp's version holds a lock for the whole download, which would serialize
    # every song in a folder. Here the lock only guards the tiny text file, and a
    # song is recorded only after download + conversion + tagging all succeeded.
    # Checked first, so re-running a mostly finished list doesn't wait at all.
    archive_path = out_dir / ".downloaded.txt"
    with (lock or contextlib.nullcontext()):
        if archive_contains(archive_path, url):
            return "skipped"

    folder = _template_literal(str(out_dir) + os.sep)
    if song_name:
        outtmpl = folder + _template_literal(song_name) + ".%(ext)s"
    elif title_only:
        # YouTube Music's song name ("Duality"), else the video title.
        outtmpl = folder + "%(track,title)s.%(ext)s"
    elif numbering:
        outtmpl = folder + f"%(title)s [%(id)s]_{_template_literal(global_code or '')}.%(ext)s"
    else:
        outtmpl = folder + "%(title)s [%(id)s].%(ext)s"

    if audio_format == "m4a":
        # Prefer YouTube's own AAC stream: it's saved as-is, without re-encoding.
        fmt = "bestaudio[ext=m4a]/bestaudio/best[acodec!=none]"
    else:
        # Falls back to a combined video+audio format when the audio-only stream
        # is blocked (e.g. HTTP 403 on some YouTube Music "video" entries); the
        # video is discarded by FFmpegExtractAudio anyway.
        fmt = "bestaudio/best[acodec!=none]"

    ydl_opts = {
        "format": fmt,
        "outtmpl": outtmpl,
        "ffmpeg_location": tool_path("ffmpeg"),
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": audio_format, "preferredquality": quality},
            {"key": "FFmpegMetadata"},  # title/artist/album tags from YouTube
        ],
        "noplaylist": True,
        "quiet": False,
        "no_warnings": False,
        # Raise on failure so it's reported and the song is never marked done.
        "ignoreerrors": False,
        "sleep_interval_requests": 1,
        "sleep_interval": 1,
        "max_sleep_interval": 5,
    }
    if js_runtimes:
        ydl_opts["js_runtimes"] = js_runtimes  # yt-dlp rejects js_runtimes=None
    if cookie_opts:
        ydl_opts.update(cookie_opts)
    ydl_opts.update(YOUTUBE_ONLY)
    if global_code:
        # The search code also goes into the Comment tag, so it can be found in a player.
        ydl_opts["postprocessor_args"] = {"ffmpeg": ["-metadata", f"comment={global_code}"]}

    # Stagger start times across workers so YouTube doesn't see a burst of requests.
    time.sleep(random.uniform(1.5, 4.0))
    if STOP.is_set():
        raise Cancelled("stopped by user")
    ydl_opts["progress_hooks"] = [_abort_if_stopped]

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

    if info and main_artist(info):
        tags = {"album_artist": main_artist(info), **(tags or {})}  # --artist-from-category wins
    if info and (artwork or tags):
        downloads = info.get("requested_downloads") or []
        final_path = downloads[0].get("filepath") if downloads else None
        if final_path and Path(final_path).exists():
            try:
                finalize_file(Path(final_path), info if artwork else None, tags)
            except Exception as e:
                # Missing artwork/tags shouldn't fail an otherwise good download.
                print(f"  (cover/tags not added for {Path(final_path).name}: {e})")

    with (lock or contextlib.nullcontext()):
        with archive_path.open("a", encoding="utf-8") as f:
            f.write(url + "\n")
    return "downloaded"


# --------------------------------------------------------------------------
# Covers and tags
# --------------------------------------------------------------------------

def _best_thumbnail_url(info: dict):
    """Pick the largest thumbnail, preferring JPEG (ffmpeg reads both)."""
    thumbs = [t for t in (info.get("thumbnails") or []) if t.get("url")]
    if not thumbs:
        return info.get("thumbnail")
    thumbs.sort(key=lambda t: ((t.get("width") or 0) * (t.get("height") or 0),
                               t["url"].split("?")[0].endswith(".jpg")))
    return thumbs[-1]["url"]


THUMBNAIL_HOSTS = ("ytimg.com", "ggpht.com", "googleusercontent.com")
MAX_COVER_BYTES = 20 * 1024 * 1024


def is_thumbnail_url(url: str) -> bool:
    """Only https images from YouTube's servers are fetched (never file:, UNC or other hosts)."""
    try:
        parts = urllib.parse.urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme == "https" and _host_matches(parts.hostname, THUMBNAIL_HOSTS)


def has_artwork(audio_path: Path) -> bool:
    r = subprocess.run(
        [tool_path("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "v",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(audio_path)],
        capture_output=True, text=True, **_NO_WINDOW,
    )
    return bool(r.stdout.strip())


def finalize_file(audio_path: Path, info: Optional[dict] = None, tags: Optional[dict] = None,
                  thumbnail: Optional[Path] = None):
    """Embed a square cover and/or extra tags in one ffmpeg pass.

    Cover: `info`'s best thumbnail (or a local `thumbnail` image) is cropped to a
    centered square (YouTube Music puts the square album cover in the middle of
    a 16:9 image) and embedded as the front cover, so it shows in Apple Music /
    iTunes and other players. Without a cover, existing streams are kept as-is.
    """
    audio_path = Path(audio_path)
    with tempfile.TemporaryDirectory() as tmp:
        cover = thumbnail
        if info is not None and cover is None:
            url = _best_thumbnail_url(info)
            if not url:
                raise RuntimeError("no thumbnail available")
            if not is_thumbnail_url(url):
                raise RuntimeError(f"cover not from YouTube, skipped: {url[:80]}")
            cover = Path(tmp) / "thumb"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read(MAX_COVER_BYTES + 1)
            if len(data) > MAX_COVER_BYTES:
                raise RuntimeError("cover image too large")
            cover.write_bytes(data)

        out = Path(tmp) / ("out" + audio_path.suffix)
        cmd = [tool_path("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-i", str(audio_path)]
        if cover is not None:
            cmd += ["-i", str(cover), "-map", "0:a", "-map", "1:0", "-c:a", "copy",
                    "-c:v", "mjpeg", "-q:v", "2", "-vf", r"crop=min(iw\,ih):min(iw\,ih)",
                    "-disposition:v", "attached_pic",
                    "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)"]
        else:
            cmd += ["-map", "0", "-c", "copy"]
        for key, value in (tags or {}).items():
            cmd += ["-metadata", f"{key}={value}"]
        if audio_path.suffix.lower() == ".mp3":
            cmd += ["-id3v2_version", "3"]  # ID3v2.3: the version Apple Music reads most reliably
        r = subprocess.run(cmd + [str(out)], capture_output=True, text=True, **_NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[-300:] or "ffmpeg failed")
        shutil.move(str(out), str(audio_path))


def embed_artwork(audio_path: Path, info: dict):
    """Embed the video's thumbnail as a square front cover (kept for compatibility)."""
    finalize_file(audio_path, info=info)


# --------------------------------------------------------------------------
# Existing files: covers and renaming
# --------------------------------------------------------------------------

def find_downloaded_file(folder: Path, numbered_name, plain_name, url, code, ext):
    """Locate a song's file whether it currently has the numbered or plain name."""
    for name in (numbered_name, plain_name):
        if name and (folder / f"{name}.{ext}").exists():
            return folder / f"{name}.{ext}"
    vid = video_id(url)
    if vid and folder.exists():
        for suffix in (f" [{vid}]_{code}.{ext}", f" [{vid}].{ext}"):
            matches = list(folder.glob("*" + glob.escape(suffix)))
            if matches:
                return matches[0]
    return None


def add_artwork_to_existing(csv_path: Path, out: Path, ext: str, cookie_opts: dict):
    """Embed cover art into already-downloaded files, without re-downloading audio."""
    numbered_rows = list(read_csv_rows(csv_path, numbering=True))
    plain_rows = list(read_csv_rows(csv_path, numbering=False))
    total = len(numbered_rows)
    added = skipped = missing = failed = 0
    ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True, **(cookie_opts or {}),
                **YOUTUBE_ONLY}
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for i, (row, plain) in enumerate(zip(numbered_rows, plain_rows, strict=True), start=1):
            if STOP.is_set():
                print("\nStopped.")
                break
            folder = (out / row.category) if row.category else out
            path = find_downloaded_file(folder, row.final_name, plain.final_name, row.url, row.code, ext)
            if not path:
                missing += 1
                print(f"[{i}/{total}] not found: {row.category}/{plain.final_name or row.url}")
                continue
            if has_artwork(path):
                skipped += 1
                continue
            try:
                if not is_youtube_url(row.url):
                    raise ValueError("not a YouTube or YouTube Music link")
                time.sleep(random.uniform(1.0, 2.5))  # stay under YouTube's rate limits
                info = ydl.extract_info(row.url, download=False, process=False)
                finalize_file(path, info=info)
                added += 1
                print(f"[{i}/{total}] artwork added: {row.category}/{path.name}")
            except Exception as e:
                failed += 1
                print(f"[{i}/{total}] FAILED: {row.category}/{path.name}: {e}")
    print(f"\nArtwork added: {added}. Already had artwork: {skipped}. "
          f"Not found: {missing}. Failed: {failed}.")


def rename_files(csv_path: Path, out: Path, to_numbered: bool, ext: str, dry_run: bool = False):
    """Switch already-downloaded files between numbered and plain names, without
    re-downloading. Uses the CSV (same file, same row order as the download) to
    work out each file's numbered name (01_Song_0001.mp3) and plain name
    (Song.mp3), then renames whichever one exists to the other."""
    numbered_rows = list(read_csv_rows(csv_path, numbering=True))
    plain_rows = list(read_csv_rows(csv_path, numbering=False))

    renamed = already = missing = conflicts = 0
    for row, plain in zip(numbered_rows, plain_rows, strict=True):
        folder = (out / row.category) if row.category else out
        if row.final_name:
            src_name, dst_name = ((plain.final_name, row.final_name) if to_numbered
                                  else (row.final_name, plain.final_name))
            src = folder / f"{src_name}.{ext}"
            dst = folder / f"{dst_name}.{ext}"
        else:
            # Row had no CSV name, so the file is named after the video title:
            # "<title> [<id>]_0001.mp3" (numbered) or "<title> [<id>].mp3" (plain).
            vid = video_id(row.url)
            if not vid:
                missing += 1
                continue
            numbered_suffix, plain_suffix = f" [{vid}]_{row.code}.{ext}", f" [{vid}].{ext}"
            src_suffix, dst_suffix = ((plain_suffix, numbered_suffix) if to_numbered
                                      else (numbered_suffix, plain_suffix))
            matches = list(folder.glob("*" + glob.escape(src_suffix))) if folder.exists() else []
            if not matches:
                dst_matches = list(folder.glob("*" + glob.escape(dst_suffix))) if folder.exists() else []
                if dst_matches:
                    already += 1
                else:
                    missing += 1
                    print(f"  not found: {folder / ('*' + src_suffix)}")
                continue
            src = matches[0]
            dst = folder / (src.name[: -len(src_suffix)] + dst_suffix)

        if dst.exists():
            if src.exists():
                conflicts += 1
                print(f"  SKIP (target already exists): {src.name} -> {dst.name}")
            else:
                already += 1
            continue
        if not src.exists():
            missing += 1
            print(f"  not found: {src}")
            continue
        print(f"  {'[dry run] ' if dry_run else ''}{folder.name}/{src.name} -> {dst.name}")
        if not dry_run:
            src.rename(dst)
        renamed += 1

    action = "Would rename" if dry_run else "Renamed"
    print(f"\n{action} {renamed} file(s). Already named correctly: {already}. "
          f"Not found: {missing}. Skipped (name clash): {conflicts}.")


# --------------------------------------------------------------------------
# Failed songs report
# --------------------------------------------------------------------------

def write_failed_report(out: Path, failures):
    """Write <out>/failed.csv (name, category, link, error), or remove it when nothing failed.
    Returns the path, or None."""
    path = out / FAILED_NAME
    if not failures:
        if path.exists():
            path.unlink()
        return None
    out.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["name", "category", "link", "error"])
        for row, message in failures:
            hint = error_hint(message)
            w.writerow([csv_safe(row.title or ""), csv_safe(row.category), csv_safe(row.url),
                        csv_safe(f"{message} ({hint})" if hint else message)])
    return path


def count_failed(out: Path) -> int:
    """Number of songs listed in <out>/failed.csv (0 if none)."""
    path = Path(out) / FAILED_NAME
    if not path.exists():
        return 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        return max(0, sum(1 for _ in csv.reader(f)) - 1)


# --------------------------------------------------------------------------
# Importing playlists / albums into a CSV
# --------------------------------------------------------------------------

_JUNK_WORDS = (r"official|video|audio|lyrics?|visuali[sz]er|vertical|music\s*video|\bmv\b|\bhd\b|\b4k\b"
               r"|explicit|clean|full\s*song")
_JUNK_BRACKETS = re.compile(r"\s*[\(\[【]([^\)\]】]*(" + _JUNK_WORDS + r")[^\)\]】]*)[\)\]】]", re.I)


def clean_artist(name: str) -> str:
    """'Slipknot - Topic' -> 'Slipknot'; 'SlipknotVEVO' -> 'Slipknot'."""
    name = re.sub(r"\s*-\s*Topic$", "", (name or "").strip())
    name = re.sub(r"\s*VEVO$", "", name, flags=re.I)
    return name.strip()


def clean_title(title: str, artist: str = "") -> str:
    """Make a video title look like a song title:
    'Slipknot - Unsainted [OFFICIAL VIDEO]' -> 'Unsainted'.
    Keeps meaningful extras such as '(feat. X)', '(Live)' or '(Remastered)'."""
    t = _JUNK_BRACKETS.sub("", (title or "").strip())
    t = re.sub(r"\s*\|.*$", "", t)  # "Song | Album Name" -> "Song"
    if artist:
        t = re.sub(r"^\s*" + re.escape(artist) + r"\s*[-–—:]\s*", "", t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip(" -–—")
    return t or (title or "").strip()


def _is_playlist_entry(entry: dict) -> bool:
    url = entry.get("url") or ""
    return entry.get("ie_key") == "YoutubeTab" or ("list=" in url and "watch?" not in url)


def playlist_rows(url: str, category: Optional[str] = None, cookie_opts: dict = None):
    """Return [(name, category, link)] for a playlist, album, or a channel's
    releases page (each album on it is expanded). Uses flat extraction only."""
    if not is_youtube_url(url):
        raise ValueError(f"not a YouTube or YouTube Music link: {url}")
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, **(cookie_opts or {}), **YOUTUBE_ONLY}
    rows = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries and info.get("id") and info.get("_type") != "playlist":
            entries = [info]  # a single video link
        queue = [(info, e) for e in entries]
        while queue:
            parent, e = queue.pop(0)
            if _is_playlist_entry(e):
                time.sleep(1)  # one request per album: keep it gentle
                sub = ydl.extract_info(e["url"], download=False)
                queue.extend((sub, se) for se in (sub.get("entries") or []) if se)
                continue
            vid = e.get("id") if re.fullmatch(r"[\w-]{11}", e.get("id") or "") else video_id(e.get("url") or "")
            if not vid:
                continue
            artist = clean_artist(e.get("channel") or e.get("uploader") or parent.get("channel")
                                  or parent.get("uploader") or "")
            folder = category or artist or clean_artist(parent.get("title") or "") or "Uncategorized"
            rows.append((clean_title(e.get("title") or "", artist), folder,
                         f"https://music.youtube.com/watch?v={vid}"))
    return rows


def import_playlists(urls, csv_path: Path, category: Optional[str] = None, cookie_opts: dict = None):
    """Create csv_path, or append to it, with every song of the given playlists.
    Songs already in the CSV (same video) are skipped. Returns the number added."""
    csv_path = Path(csv_path)
    existing_ids, fieldnames, cols = set(), ["name", "category", "link"], None
    if csv_path.exists() and csv_path.stat().st_size > 0:
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or fieldnames
            cols = detect_columns(fieldnames)
            if not cols["link"]:
                sys.exit(f"{csv_path} has no 'link' column; choose a new file name.")
            for r in reader:
                for link in split_links(r.get(cols["link"]) or ""):
                    existing_ids.add(video_id(link) or link)
    new_file = cols is None
    if new_file:
        cols = {"name": "name", "category": "category", "link": "link"}

    added = 0
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "a" if not new_file else "w", newline="",
              encoding="utf-8" if not new_file else "utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for url in urls:
            print(f"Reading {url} ...")
            rows = playlist_rows(url, category, cookie_opts)
            new = 0
            for name, folder, link in rows:
                key = video_id(link) or link
                if key in existing_ids:
                    continue
                existing_ids.add(key)
                out = {fn: "" for fn in fieldnames}
                if cols["name"]:
                    out[cols["name"]] = csv_safe(name)
                if cols["category"]:
                    out[cols["category"]] = csv_safe(folder)
                out[cols["link"]] = link
                writer.writerow(out)
                new += 1
            added += new
            print(f"  {len(rows)} song(s) found, {new} added.")
    print(f"\nAdded {added} song(s) to {csv_path}.")
    return added


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

EPILOG = """\
CSV format (header row required):
  name,category,link
  Duality,Slipknot,https://music.youtube.com/watch?v=B2lmOei7qfk

  name      song title used for the file name (blank = use the video title)
  category  folder name, e.g. the artist (optional column)
  link      YouTube / YouTube Music URL (several allowed, separated by , ; or newline)

Output: <out>/<category>/01_Song Title_0001.mp3
        (or <out>/<category>/Song Title.mp3 with --no-numbering)

Examples:
  %(prog)s --csv metal.csv
  %(prog)s --csv metal.csv --out D:\\Music --no-numbering
  %(prog)s --csv metal.csv --format m4a            original quality, no re-encoding
  %(prog)s --csv metal.csv --cookies-from-browser firefox
  %(prog)s --csv metal.csv --artist-from-category  category = artist tag

Download songs straight from their links (no CSV):
  %(prog)s --url "https://music.youtube.com/watch?v=..."
  %(prog)s --url URL1 URL2 --out D:\\Music --category Slipknot

Make a song list from a playlist, an album or an artist's releases page:
  %(prog)s --from-playlist "https://music.youtube.com/playlist?list=..." --csv new.csv
  %(prog)s --from-playlist URL1 URL2 --csv new.csv --category "Road trip"

Fix files that already exist (no re-download):
  %(prog)s --csv metal.csv --rename plain --dry-run
  %(prog)s --csv metal.csv --rename numbered
  %(prog)s --csv metal.csv --add-artwork

Finished songs are skipped on re-run, so running the same list again retries
only the songs that failed (they're listed in <out>/failed.csv). Press Ctrl+C
to stop (twice to quit immediately).
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        # the exe keeps its own name; pip's launchers and `python -m` would show python.exe / __main__.py
        prog=None if getattr(sys, "frozen", False) else "music-downloader",
        description="Download songs from YouTube / YouTube Music as MP3 or M4A with album covers, "
                    "into one folder per category.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--csv", type=Path,
                        help="The song list (columns: name, category, link). With --from-playlist: "
                             "the CSV to create or add to.")
    parser.add_argument("--url", nargs="+", metavar="URL",
                        help="Download these songs (YouTube / YouTube Music song links) without a "
                             "CSV. Saved as 'Song Title.mp3' in --out (or --out/--category).")
    parser.add_argument("--out", default=Path("downloads"), type=Path,
                        help="Base output directory (default: downloads)")
    parser.add_argument("--format", default="mp3", choices=FORMATS,
                        help="mp3 (default), or m4a: YouTube's original AAC audio, saved without "
                             "re-encoding (best quality, smaller files; plays in Apple Music/iTunes)")
    parser.add_argument("--quality", default="192",
                        help="MP3 bitrate in kbps (default: 192). Ignored for m4a.")
    parser.add_argument("--workers", type=int, default=2,
                        help="Songs downloaded in parallel (default: 2). Keep this low to avoid "
                             "YouTube rate-limiting or bot-detection challenges.")
    parser.add_argument("--no-numbering", action="store_true",
                        help="Save as 'Song Title.mp3' instead of '01_Song Title_0001.mp3'. "
                             "The search code is still written to the Comment tag.")
    parser.add_argument("--no-artwork", action="store_true",
                        help="Don't embed the album cover (YouTube thumbnail, cropped square).")
    parser.add_argument("--youtube-tags", action="store_true",
                        help="Keep YouTube's video title in the title tag. By default the CSV name "
                             "is used as the title and the row's position in its category as the "
                             "track number, so players show 'Duality', not 'Slipknot - Duality (Audio)'.")
    parser.add_argument("--artist-from-category", action="store_true",
                        help="Write the category as the artist and album artist tags "
                             "(useful when categories are artists).")
    cookie_group = parser.add_mutually_exclusive_group()
    cookie_group.add_argument("--cookies-from-browser", metavar="BROWSER[:PROFILE]",
                              help="Use YouTube cookies from your browser, e.g. firefox, chrome, edge, "
                                   "brave, or 'chrome:Profile 1'. Needed for age-restricted songs.")
    cookie_group.add_argument("--cookies", type=Path, metavar="FILE",
                              help="Use a Netscape-format cookies.txt file exported from your browser.")
    parser.add_argument("--js-runtime", default="auto",
                        choices=["auto", "node", "deno", "bun", "quickjs", "quickjs-ng", "none"],
                        help="JavaScript runtime yt-dlp uses for YouTube's player challenges "
                             "(default: auto = Deno, Node.js or Bun, whichever is installed).")
    parser.add_argument("--log", type=Path, metavar="FILE",
                        help=f"Log file (default: <out>/{LOG_NAME}, appended to each run)")
    parser.add_argument("--no-log", action="store_true", help="Don't write a log file.")

    modes = parser.add_argument_group("other modes (no downloading)")
    modes.add_argument("--from-playlist", nargs="+", metavar="URL",
                       help="Create the --csv file (or add to it) from YouTube / YouTube Music "
                            "playlists, albums or an artist's releases page. Songs already in "
                            "the CSV are skipped.")
    modes.add_argument("--category", metavar="NAME",
                       help="With --from-playlist: put every song in this folder instead of one "
                            "folder per artist. With --url: the folder inside --out to save to.")
    modes.add_argument("--rename", choices=["plain", "numbered"],
                       help="Rename files already in --out: 'plain' turns 01_Song_0001.mp3 into "
                            "Song.mp3, 'numbered' does the reverse. Use the same CSV (same row "
                            "order) the files were downloaded with.")
    modes.add_argument("--dry-run", action="store_true",
                       help="With --rename: only show what would be renamed.")
    modes.add_argument("--add-artwork", action="store_true",
                       help="Embed album covers into files already in --out "
                            "(files that already have one are skipped).")
    modes.add_argument("--check-update", action="store_true",
                       help="Check GitHub for a newer version and exit.")
    return parser


def cookie_options(args) -> dict:
    opts = {}
    if args.cookies_from_browser:
        browser, _, profile = args.cookies_from_browser.partition(":")
        opts["cookiesfrombrowser"] = (browser.lower(), profile or None, None, None)
    elif args.cookies:
        if not args.cookies.exists():
            sys.exit(f"Cookies file not found: {args.cookies}")
        opts["cookiefile"] = str(args.cookies)
    return opts


def main(argv=None):
    """Command-line entry point. argv lets the GUI pass options directly."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.check_update:
        try:
            update = check_for_update()
        except Exception as e:
            sys.exit(f"Couldn't check for updates: {e}")
        if update:
            print(f"Version {update[0]} is available (you have {__version__}): {update[1]}")
        else:
            print(f"You have the latest version ({__version__}).")
        return

    if args.url:
        if args.csv or args.rename or args.add_artwork or args.from_playlist:
            parser.error("--url downloads songs without a CSV: don't combine it with --csv, "
                         "--rename, --add-artwork or --from-playlist")
        for url in args.url:
            if not is_youtube_url(url):
                parser.error(f"not a YouTube or YouTube Music link: {url}")
            if not video_id(url):
                parser.error(f"not a song link: {url}\n"
                             "For a playlist or album, make a song list with --from-playlist.")
    elif not args.csv:
        parser.error("--csv (or --url) is required")
    if args.dry_run and not args.rename:
        parser.error("--dry-run only works together with --rename")
    if sum(bool(x) for x in (args.rename, args.add_artwork, args.from_playlist)) > 1:
        parser.error("use --rename, --add-artwork and --from-playlist in separate runs")
    if args.category and not (args.from_playlist or args.url):
        parser.error("--category only works together with --from-playlist or --url")
    if args.workers < 1:
        parser.error("--workers must be at least 1")

    cookie_opts = cookie_options(args)

    if args.from_playlist:
        import_playlists(args.from_playlist, args.csv, args.category, cookie_opts)
        return

    if args.csv and not args.csv.exists():
        sys.exit(f"CSV file not found: {args.csv}")

    if not args.rename:
        # Downloading and embedding artwork both need ffmpeg/ffprobe.
        missing_tools = [t for t in ("ffmpeg", "ffprobe") if not tool_path(t)]
        if missing_tools:
            next_to_app = (f"Put ffmpeg.exe and ffprobe.exe in the same folder as this program ({app_dir()}),\nor "
                           if getattr(sys, "frozen", False) else "")
            sys.exit(
                f"Could not find {' and '.join(missing_tools)}.\n"
                f"{next_to_app}install FFmpeg (e.g. 'winget install Gyan.FFmpeg', 'brew install ffmpeg' "
                f"or 'sudo apt install ffmpeg') and open a new terminal."
            )

    log_path = None if args.no_log else (args.log or args.out / LOG_NAME)
    mode = "rename" if args.rename else "add-artwork" if args.add_artwork else "download"
    with log_to_file(log_path, f"{mode}  {args.csv or ' '.join(args.url)}"):
        if args.rename:
            rename_files(args.csv, args.out, args.rename == "numbered", args.format, args.dry_run)
        elif args.add_artwork:
            add_artwork_to_existing(args.csv, args.out, args.format, cookie_opts)
        else:
            run_downloads(args, cookie_opts)


def url_rows(urls, category: Optional[str] = None):
    """Rows for songs given by link (--url): no CSV name, numbering or search code."""
    folder = sanitize_folder_name(category) if category else ""
    return [Row(folder, url, None, "", None, i) for i, url in enumerate(urls, 1)]


def run_downloads(args, cookie_opts: dict):
    js_runtimes = resolve_js_runtime(args.js_runtime)
    single = bool(args.url)
    if single:
        rows = url_rows(args.url, args.category)
    else:
        rows = list(read_csv_rows(args.csv, numbering=not args.no_numbering))
    if not rows:
        sys.exit("No links found in the CSV.")

    # Interleave rows round-robin across categories (A,B,C,A,B,C,...) so the
    # first tasks submitted already span every category.
    by_category = {}
    for row in rows:
        by_category.setdefault(row.category, []).append(row)
    rows = [row for group in zip_longest(*by_category.values()) for row in group if row is not None]

    if not single:
        print(f"Found {len(rows)} link(s) across {len(by_category)} categor(y/ies), "
              f"using {args.workers} parallel worker(s).\n")

    # One lock per category: songs in a category share .downloaded.txt.
    locks = {category: threading.Lock() for category in by_category}
    downloaded = skipped = 0
    failures = []

    executor = concurrent.futures.ThreadPoolExecutor(max_workers=args.workers)
    try:
        future_to_row = {
            executor.submit(
                download_song,
                row.url,
                (args.out / row.category) if row.category else args.out,
                args.format,
                args.quality,
                row.final_name,
                js_runtimes,
                locks[row.category],
                row.code,
                not args.no_numbering and not single,
                cookie_opts,
                not args.no_artwork,
                song_tags(row, not args.youtube_tags and not single, args.artist_from_category),
                **({"title_only": True} if single else {}),
            ): row
            for row in rows
        }

        # Wait with a short timeout in a loop instead of blocking indefinitely:
        # on Windows a blocking wait swallows Ctrl+C until every song finishes.
        pending = set(future_to_row)
        i = 0
        while pending:
            if STOP.is_set():
                # Stop requested from outside (the GUI's Stop button): cancel
                # queued songs; running ones abort via the progress hook.
                executor.shutdown(wait=False, cancel_futures=True)
                if not single:
                    write_failed_report(args.out, failures)
                print("\nStopped. Finished songs are kept; unfinished ones will be retried next run.")
                return
            done, pending = concurrent.futures.wait(
                pending, timeout=0.5, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for future in done:
                i += 1
                row = future_to_row[future]
                label = row.final_name or "(video title)"
                prefix = " ".join([f"[{i}/{len(rows)}]"] + [f"[{x}]" for x in (row.category, row.code) if x]
                                  + [label])
                try:
                    result = future.result()
                except Cancelled:
                    continue
                except Exception as e:
                    message = re.sub(r"^ERROR:\s*", "", str(e)).strip()
                    failures.append((row, message))
                    hint = error_hint(message)
                    print(f"{prefix} -> FAILED: {message}" + (f"\n    Tip: {hint}" if hint else ""))
                    continue
                if result == "skipped":
                    skipped += 1
                    print(f"{prefix} (already downloaded)")
                else:
                    downloaded += 1
                    print(f"{prefix} <- {row.url}")
    except KeyboardInterrupt:
        STOP.set()
        executor.shutdown(wait=False, cancel_futures=True)
        if not single:
            write_failed_report(args.out, failures)
        print("\nCtrl+C pressed - stopping. Finished songs are kept; unfinished ones "
              "will be retried on the next run.")
        try:
            # Give running downloads a moment to abort cleanly via the progress hook.
            deadline = time.time() + 5
            while time.time() < deadline and any(t.is_alive() for t in executor._threads):
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass  # second Ctrl+C: exit right away
        os._exit(130)

    executor.shutdown(wait=True)
    report = None if single else write_failed_report(args.out, failures)
    print(f"\nDone. Downloaded: {downloaded}. Already downloaded: {skipped}. Failed: {len(failures)}.")
    if report:
        print(f"Failed songs are listed in {report}.\n"
              "Run the same list again to retry them (finished songs are skipped).")


if __name__ == "__main__":
    main()
