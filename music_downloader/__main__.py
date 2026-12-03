"""python -m music_downloader ...  runs the command-line tool."""
import sys

from .download_music import main

sys.argv[0] = "music-downloader"  # shown in --help and --version instead of "__main__.py"
main()
