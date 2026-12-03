Music Downloader
================

Downloads songs from YouTube / YouTube Music as MP3 or M4A (with album cover),
into one folder per category (for example, per artist), from a song list.
Website: https://phyoeblitz.github.io/music-downloader/

1. SETUP (once)
---------------
Music Downloader needs FFmpeg. Do ONE of these:
  a) Open PowerShell and run:   winget install Gyan.FFmpeg
     then close and reopen PowerShell.
  b) Or download FFmpeg from https://www.gyan.dev/ffmpeg/builds/ and copy
     ffmpeg.exe and ffprobe.exe (from its "bin" folder) into this folder,
     next to MusicDownloader.exe.

Optional but recommended: install Node.js (https://nodejs.org). It makes
YouTube downloads more reliable.

2. MAKE A SONG LIST
-------------------
The easiest way: open the app and use
  File > Import playlist or album   (paste a YouTube Music playlist or album link)
or
  File > New song list              (type songs in yourself)

You can also make a CSV in Excel ("Save As" > "CSV UTF-8") with this header row:

  name,category,link
  Duality,Slipknot,https://music.youtube.com/watch?v=B2lmOei7qfk

  name      song title used for the file name and the title tag
  category  folder name (for example, the artist)
  link      YouTube or YouTube Music link

See sample.csv in this folder.

3. RUN - THE EASY WAY (window)
------------------------------
Double-click MusicDownloaderGUI.exe.
  * "Song list (CSV)": click Browse (or drop the CSV onto the window).
    "Edit..." opens the song list editor.
  * "Save to folder": where the songs go.
  * Format: MP3, or M4A (original quality, no re-encoding; plays in Apple Music).
  * Click Download. Click Stop to stop (finished songs are kept).
  * Some songs failed? Click "Retry failed". File > Open log file shows why.
  * "Existing files" menu: add album covers to songs you already downloaded,
    or switch file names between numbered and plain - no re-download.
  * Language menu: English, Japanese, Burmese.
  * The app tells you when a new version is available.

4. RUN - COMMAND LINE (same features)
-------------------------------------
Open PowerShell in this folder (Shift + right-click > "Open PowerShell window here") and run:

  .\MusicDownloader.exe --csv sample.csv

Songs are saved to the "downloads" folder:  downloads\<category>\01_Song_0001.mp3

Useful options:
  --out D:\Music             save somewhere else
  --format m4a               original quality instead of MP3
  --no-numbering             file names without numbers:  Song.mp3
  --artist-from-category     write the category as the artist tag
  --workers 2                songs downloaded at the same time (keep it low)
  --cookies-from-browser firefox   for age-restricted songs (sign in to YouTube in Firefox first)
  --from-playlist URL --csv new.csv   make a song list from a playlist or album
  --rename plain / numbered  rename already-downloaded files, no re-download
  --add-artwork              add album covers to already-downloaded files
  --check-update             check for a newer version

Run  .\MusicDownloader.exe -h  to see all options.
Press Ctrl+C to stop. Run the same command again to continue or retry
failed songs; finished songs are skipped.

Each run is logged to music-downloader.log in the output folder. Songs that
failed are listed in failed.csv there, with the reason.

TROUBLESHOOTING
---------------
* "Windows protected your PC": click "More info" > "Run anyway". The program
  isn't code-signed, so Windows warns about it. To avoid the warning, unblock
  the zip BEFORE extracting it: right-click the zip > Properties > tick
  "Unblock" > OK (or in PowerShell: Unblock-File .\MusicDownloader-windows.zip).
* "Could not find ffmpeg": do step 1.
* "Sign in to confirm you're not a bot": wait a while, use --workers 1, or add
  --cookies-from-browser firefox.
* "Sign in to confirm your age": use YouTube sign-in (from browser).
* "This video is unavailable": the link no longer works; replace it.
* Downloads suddenly stop working: get the latest version. When the app shows
  "Version X is available", click it: the app downloads the update, closes
  and starts again with the new version. Your song lists and music in this
  folder are kept.

Privacy: the program connects to YouTube to read playlists and download songs,
and the app asks GitHub for the latest version number at startup (turn this
off in Help > Check for updates at startup). Clicking the update notice
downloads the new release from GitHub. Nothing else is sent anywhere.

Licenses: LICENSE (MIT) and THIRD-PARTY-NOTICES.txt.
