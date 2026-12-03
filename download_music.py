"""Run the command-line tool from a source checkout:  python download_music.py --csv songs.csv

The code lives in the music_downloader package. This file is also the entry point of the
MusicDownloader.exe build.
"""
from music_downloader.download_music import main

if __name__ == "__main__":
    main()
