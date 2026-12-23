#!/usr/bin/env python3
"""Windows app for download_music.py (Tkinter).

The window builds the same command-line options as the CLI and runs
download_music.main() in a background thread, streaming its output into the
log box. Run with:  python gui.py
"""

import csv
import json
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import download_music as dm
from . import updater
from .i18n import LANGUAGES, Translator, detect_language

try:  # drag and drop (optional: the app works without it)
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BaseTk = TkinterDnD.Tk
except Exception:  # pragma: no cover - missing package or tkdnd binary
    DND_FILES, BaseTk = None, tk.Tk

APP_TITLE = "Music Downloader"
BROWSERS = ["firefox", "chrome", "edge", "brave", "opera", "vivaldi"]
QUALITIES = ["128", "192", "256", "320"]
PROGRESS_RE = re.compile(r"^\[(\d+)/(\d+)\]")
ISSUES_URL = f"https://github.com/{dm.REPO}/issues/new/choose"
APP_ID = "PhyoeBlitz.MusicDownloader"


def asset_path(name: str) -> Path:
    """A file from the package's assets/ folder (unpacked inside the PyInstaller exe too)."""
    meipass = getattr(sys, "_MEIPASS", None)
    base = Path(meipass) / "music_downloader" if meipass else Path(__file__).resolve().parent
    return base / "assets" / name

DEFAULTS = {
    "csv": "", "out": "", "numbering": True, "artwork": True, "workers": 2, "quality": "192",
    "format": "mp3", "csv_tags": True, "artist_tag": False, "cookie_mode": "none",
    "browser": "firefox", "cookie_file": "", "language": "", "check_updates": True, "geometry": "",
}


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "MusicDownloader" / "settings.json"


def load_settings() -> dict:
    data = dict(DEFAULTS)
    try:
        saved = json.loads(settings_path().read_text(encoding="utf-8"))
        data.update({k: v for k, v in saved.items() if k in DEFAULTS and isinstance(v, type(DEFAULTS[k]))})
    except (OSError, ValueError):
        pass
    return data


def save_settings(data: dict):
    try:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# --------------------------------------------------------------------------
# Helpers (no Tk needed: covered by tests)
# --------------------------------------------------------------------------

class QueueWriter:
    """File-like object that forwards text to the GUI thread through a queue.
    Text ending in '\\r' (yt-dlp's live progress line) is sent as a status
    update instead of being appended to the log."""

    encoding = "utf-8"

    def __init__(self, q: queue.Queue):
        self.q = q
        self.buf = ""

    def write(self, s):
        if not s:
            return 0
        self.buf += s
        while True:
            m = re.search(r"[\r\n]", self.buf)
            if not m:
                break
            piece, sep = self.buf[: m.start()], m.group()
            self.buf = self.buf[m.end():]
            if sep == "\r":
                if piece.strip():
                    self.q.put(("status", piece.strip()))
            else:
                self.q.put(("log", piece))
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


def build_args(v: dict, mode: str) -> list:
    """Turn the form values into download_music command-line arguments.
    mode: 'download', 'artwork', 'rename-plain' or 'rename-numbered'."""
    args = ["--csv", v["csv"], "--out", v["out"]]
    if mode == "download":
        args += ["--workers", str(v["workers"]), "--format", v["format"]]
        if v["format"] == "mp3":
            args += ["--quality", v["quality"]]
        if not v["numbering"]:
            args.append("--no-numbering")
        if not v["artwork"]:
            args.append("--no-artwork")
        if not v["csv_tags"]:
            args.append("--youtube-tags")
        if v["artist_tag"]:
            args.append("--artist-from-category")
    elif mode == "artwork":
        args += ["--add-artwork", "--format", v["format"]]
    elif mode == "rename-plain":
        args += ["--rename", "plain", "--format", v["format"]]
    elif mode == "rename-numbered":
        args += ["--rename", "numbered", "--format", v["format"]]
    if mode in ("download", "artwork"):
        args += cookie_args(v)
    return args


def song_args(urls, folder: str, v: dict) -> list:
    """Arguments to download songs straight from their links (File > Download a song)."""
    args = ["--url", *urls, "--out", v["out"], "--format", v["format"]]
    if v["format"] == "mp3":
        args += ["--quality", v["quality"]]
    if folder:
        args += ["--category", folder]
    if not v["artwork"]:
        args.append("--no-artwork")
    return args + cookie_args(v)


def cookie_args(v: dict) -> list:
    if v["cookie_mode"] == "browser":
        return ["--cookies-from-browser", v["browser"]]
    if v["cookie_mode"] == "file" and v["cookie_file"]:
        return ["--cookies", v["cookie_file"]]
    return []


def import_args(urls, csv_path: str, category: str, v: dict) -> list:
    args = ["--from-playlist", *urls, "--csv", csv_path]
    if category:
        args += ["--category", category]
    return args + cookie_args(v)


def parse_urls(text: str) -> list:
    return [u for u in re.split(r"\s+", text or "") if u.startswith("http")]


def read_song_list(path: Path):
    """Return (fieldnames, columns, rows) of a CSV for the editor."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    cols = dm.detect_columns(fieldnames)
    for role in ("name", "category", "link"):
        if not cols[role]:
            cols[role] = role
            fieldnames.append(role)
    return fieldnames, cols, rows


def write_song_list(path: Path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self._set_icon()
        self.minsize(880, 680)
        self.settings = load_settings()
        self.t = Translator(self.settings["language"] or detect_language())
        self.geometry(self.settings["geometry"] or "980x780")
        self.q = queue.Queue()
        self.worker = None
        self.after_job = None
        self.update_url = self.update_version = None
        self.updating = False
        self.log_text = []  # (text, tag) kept across language switches

        # Route all output (ours and yt-dlp's) into the log box. In the
        # windowed exe sys.stdout/stderr are None, so this is also required
        # for anything to print at all.
        sys.stdout = sys.stderr = QueueWriter(self.q)

        s = self.settings
        self.csv_var = tk.StringVar(value=s["csv"])
        self.out_var = tk.StringVar(value=s["out"] or str(Path.home() / "Music" / "Music Downloader"))
        self.numbering_var = tk.BooleanVar(value=s["numbering"])
        self.artwork_var = tk.BooleanVar(value=s["artwork"])
        self.workers_var = tk.IntVar(value=min(max(s["workers"], 1), 4))
        self.quality_var = tk.StringVar(value=s["quality"] if s["quality"] in QUALITIES else "192")
        self.format_var = tk.StringVar(value=s["format"] if s["format"] in dm.FORMATS else "mp3")
        self.csv_tags_var = tk.BooleanVar(value=s["csv_tags"])
        self.artist_tag_var = tk.BooleanVar(value=s["artist_tag"])
        self.cookie_mode_var = tk.StringVar(value=s["cookie_mode"])
        self.browser_var = tk.StringVar(value=s["browser"])
        self.cookie_file_var = tk.StringVar(value=s["cookie_file"])
        self.check_updates_var = tk.BooleanVar(value=s["check_updates"])
        self.lang_var = tk.StringVar(value=self.t.lang)
        self.status_var = tk.StringVar()

        self._apply_fonts()
        self._build()
        self.out_var.trace_add("write", lambda *_: self._refresh_failed())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if DND_FILES:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        self.after(100, self._poll)
        if self.check_updates_var.get():
            self.after(1500, lambda: self._check_updates(quiet=True))
        self.after(20000, updater.cleanup)  # leftovers of the last update (its script is long done)

    # ---------- layout ----------
    def _set_icon(self):
        """The logo in the title bar, the taskbar and every dialog."""
        self.logo = None
        try:
            if sys.platform == "win32":
                self.iconbitmap(default=str(asset_path("icon.ico")))  # crisp at every size
            self.logo = tk.PhotoImage(file=str(asset_path("icon.png")))
            self.iconphoto(True, self.logo)
        except tk.TclError:  # missing file: keep Tk's default icon
            pass

    def _apply_fonts(self):
        """Burmese needs a font that has Myanmar script; Segoe UI doesn't."""
        import tkinter.font as tkfont
        family = "Myanmar Text" if self.t.lang == "my" else "Segoe UI"
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=family)
            except tk.TclError:
                pass
        # Treeview rows don't grow with the font or display scaling by themselves.
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        ttk.Style(self).configure("Treeview", rowheight=line + 6)

    def _build(self):
        t = self.t
        self._build_menu()
        pad = {"padx": 8, "pady": 4}
        self.root_frame = root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)

        ttk.Label(root, text=t("csv_label")).grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(root, textvariable=self.csv_var).grid(row=0, column=1, sticky="ew", **pad)
        b = ttk.Frame(root)
        b.grid(row=0, column=2, sticky="e")
        ttk.Button(b, text=t("browse"), command=self._pick_csv).pack(side="left", padx=(8, 0))
        ttk.Button(b, text=t("edit"), command=self._edit_list).pack(side="left", padx=(6, 8))

        ttk.Label(root, text=t("out_label")).grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(root, textvariable=self.out_var).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(root, text=t("browse"), command=self._pick_out).grid(row=1, column=2, sticky="w", **pad)

        opts = ttk.LabelFrame(root, text=t("options"), padding=8)
        opts.grid(row=2, column=0, columnspan=3, sticky="ew", **pad)
        # Two equal columns for the checkboxes; the format and workers rows get
        # their own frames so long translations don't squeeze each other.
        opts.columnconfigure((0, 1), weight=1, uniform="opts")
        fmt = ttk.Frame(opts)
        fmt.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(fmt, text=t("format")).pack(side="left")
        ttk.Radiobutton(fmt, text=t("format_mp3"), value="mp3", variable=self.format_var,
                        command=self._update_widgets).pack(side="left", padx=(8, 0))
        ttk.Radiobutton(fmt, text=t("format_m4a"), value="m4a", variable=self.format_var,
                        command=self._update_widgets).pack(side="left", padx=(12, 0))
        ttk.Label(fmt, text=t("quality")).pack(side="left", padx=(28, 4))
        self.quality_box = ttk.Combobox(fmt, values=QUALITIES, width=6, textvariable=self.quality_var,
                                        state="readonly")
        self.quality_box.pack(side="left")

        for i, (key, var) in enumerate([("numbering", self.numbering_var), ("artwork", self.artwork_var),
                                        ("csv_tags", self.csv_tags_var), ("artist_tag", self.artist_tag_var)]):
            ttk.Checkbutton(opts, text=t(key), variable=var).grid(
                row=1 + i // 2, column=i % 2, sticky="w", padx=(0, 12), pady=(6, 0))
        wk = ttk.Frame(opts)
        wk.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(wk, text=t("workers")).pack(side="left")
        ttk.Spinbox(wk, from_=1, to=4, width=4, textvariable=self.workers_var,
                    state="readonly").pack(side="left", padx=(6, 0))

        ck = ttk.LabelFrame(root, text=t("signin"), padding=8)
        ck.grid(row=3, column=0, columnspan=3, sticky="ew", **pad)
        ck.columnconfigure(4, weight=1)
        for col, (label, value) in enumerate([(t("none"), "none"), (t("from_browser"), "browser")]):
            ttk.Radiobutton(ck, text=label, value=value, variable=self.cookie_mode_var,
                            command=self._update_widgets).grid(row=0, column=col * 2, sticky="w")
        self.browser_box = ttk.Combobox(ck, values=BROWSERS, width=10, textvariable=self.browser_var,
                                        state="readonly")
        self.browser_box.grid(row=0, column=3, sticky="w", padx=(0, 16))
        ttk.Radiobutton(ck, text=t("cookies_file"), value="file", variable=self.cookie_mode_var,
                        command=self._update_widgets).grid(row=1, column=2, sticky="w", pady=(4, 0))
        self.cookie_entry = ttk.Entry(ck, textvariable=self.cookie_file_var)
        self.cookie_entry.grid(row=1, column=3, columnspan=2, sticky="ew", pady=(4, 0))
        self.cookie_btn = ttk.Button(ck, text=t("browse"), command=self._pick_cookies)
        self.cookie_btn.grid(row=1, column=5, padx=(8, 0), pady=(4, 0))

        btns = ttk.Frame(root)
        btns.grid(row=4, column=0, columnspan=3, sticky="ew", **pad)
        self.download_btn = ttk.Button(btns, text=t("download"), command=lambda: self._start("download"))
        self.download_btn.pack(side="left")
        self.stop_btn = ttk.Button(btns, text=t("stop"), command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        self.retry_btn = ttk.Button(btns, text=t("retry", n=0), command=lambda: self._start("download"))
        self.retry_btn.pack(side="left")
        self.song_btn = ttk.Button(btns, text=t("song_menu"), command=self._song_dialog)
        self.song_btn.pack(side="left", padx=6)
        ttk.Button(btns, text=t("open_folder"), command=self._open_out).pack(side="right")
        self.tools_btn = ttk.Menubutton(btns, text=t("existing"))
        menu = tk.Menu(self.tools_btn, tearoff=False)
        menu.add_command(label=t("add_covers"), command=lambda: self._start("artwork"))
        menu.add_separator()
        menu.add_command(label=t("rename_plain"), command=lambda: self._start("rename-plain"))
        menu.add_command(label=t("rename_numbered"), command=lambda: self._start("rename-numbered"))
        self.tools_btn["menu"] = menu
        self.tools_btn.pack(side="right", padx=6)

        self.progress = ttk.Progressbar(root, mode="determinate")
        self.progress.grid(row=5, column=0, columnspan=3, sticky="ew", **pad)
        ttk.Label(root, textvariable=self.status_var, foreground="#555").grid(
            row=6, column=0, columnspan=3, sticky="w", padx=8)

        logf = ttk.Frame(root)
        logf.grid(row=7, column=0, columnspan=3, sticky="nsew", **pad)
        root.rowconfigure(7, weight=1)
        self.log = tk.Text(logf, wrap="word", height=10, state="disabled",
                           font=("Consolas", 9), background="#fbfbfb")
        sb = ttk.Scrollbar(logf, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log.tag_configure("err", foreground="#b00020")
        self.log.tag_configure("ok", foreground="#1b7f3b")
        self.log.tag_configure("dim", foreground="#777")
        for text, tag in self.log_text:
            self._insert(text, tag)

        self.update_label = tk.Label(root, text="", fg="#0a58ca", cursor="hand2")
        self.update_label.grid(row=8, column=0, columnspan=3, sticky="w", padx=8)
        self.update_label.bind("<Button-1>", lambda e: self._update_now())
        if self.update_url:
            self.update_label.configure(text=t("update_available", v=self.update_version))

        self.status_var.set(t("ready"))
        self._update_widgets()
        self._refresh_failed()
        running = bool(self.worker and self.worker.is_alive())
        self._set_running(running)

    def _build_menu(self):
        t = self.t
        bar = tk.Menu(self)
        m = tk.Menu(bar, tearoff=False)
        m.add_command(label=t("song_menu"), command=self._song_dialog)
        m.add_command(label=t("import_playlist"), command=self._import_dialog)
        m.add_command(label=t("new_list"), command=lambda: SongListEditor(self, None))
        m.add_command(label=t("edit_list"), command=self._edit_list)
        m.add_separator()
        m.add_command(label=t("open_log"), command=self._open_log)
        m.add_command(label=t("open_folder"), command=self._open_out)
        m.add_separator()
        m.add_command(label=t("exit"), command=self._on_close)
        bar.add_cascade(label=t("menu_file"), menu=m)
        m = tk.Menu(bar, tearoff=False)
        for code, name in LANGUAGES.items():
            m.add_radiobutton(label=name, value=code, variable=self.lang_var, command=self._change_language)
        bar.add_cascade(label=t("menu_language"), menu=m)
        m = tk.Menu(bar, tearoff=False)
        m.add_command(label=t("check_updates"), command=lambda: self._check_updates(quiet=False))
        m.add_checkbutton(label=t("auto_check"), variable=self.check_updates_var)
        m.add_separator()
        m.add_command(label=t("website"), command=lambda: webbrowser.open(dm.WEBSITE))
        m.add_command(label=t("report_bug"), command=lambda: webbrowser.open(ISSUES_URL))
        m.add_command(label=t("about"), command=self._about)
        bar.add_cascade(label=t("menu_help"), menu=m)
        self.configure(menu=bar)

    def _change_language(self):
        self.t = Translator(self.lang_var.get())
        self.settings["language"] = self.t.lang
        self._apply_fonts()
        self.root_frame.destroy()
        self._build()

    # ---------- pickers ----------
    def _pick_csv(self):
        t = self.t
        p = filedialog.askopenfilename(title=t("choose_csv"),
                                       filetypes=[(t("csv_types"), "*.csv"), (t("all_types"), "*.*")])
        if p:
            self.csv_var.set(p)

    def _pick_out(self):
        p = filedialog.askdirectory(title=self.t("choose_folder"))
        if p:
            self.out_var.set(p)

    def _pick_cookies(self):
        t = self.t
        p = filedialog.askopenfilename(title=t("choose_cookies"),
                                       filetypes=[(t("text_types"), "*.txt"), (t("all_types"), "*.*")])
        if p:
            self.cookie_file_var.set(p)
            self.cookie_mode_var.set("file")
            self._update_widgets()

    def _on_drop(self, event):
        for p in self.tk.splitlist(event.data):
            path = Path(p)
            if path.is_dir():
                self.out_var.set(str(path))
            elif path.suffix.lower() == ".csv":
                self.csv_var.set(str(path))
        return event.action

    def _update_widgets(self):
        mode = self.cookie_mode_var.get()
        self.browser_box.configure(state="readonly" if mode == "browser" else "disabled")
        st = "normal" if mode == "file" else "disabled"
        self.cookie_entry.configure(state=st)
        self.cookie_btn.configure(state=st)
        self.quality_box.configure(state="readonly" if self.format_var.get() == "mp3" else "disabled")

    def _refresh_failed(self):
        try:
            n = dm.count_failed(Path(self.out_var.get().strip() or "."))
        except (OSError, csv.Error):
            n = 0
        self.retry_btn.configure(text=self.t("retry", n=n))
        if n:
            self.retry_btn.pack(side="left", before=self.song_btn)
        else:
            self.retry_btn.pack_forget()
        return n

    def _open_out(self):
        out = Path(self.out_var.get())
        out.mkdir(parents=True, exist_ok=True)
        os.startfile(out)

    def _open_log(self):
        log = Path(self.out_var.get()) / dm.LOG_NAME
        if log.exists():
            os.startfile(log)
        else:
            messagebox.showinfo(APP_TITLE, self.t("no_log"))

    def _edit_list(self):
        p = self.csv_var.get().strip()
        SongListEditor(self, Path(p) if p and Path(p).exists() else None)

    # ---------- running ----------
    def _values(self):
        return {
            "csv": self.csv_var.get().strip(), "out": self.out_var.get().strip(),
            "numbering": self.numbering_var.get(), "artwork": self.artwork_var.get(),
            "workers": self.workers_var.get(), "quality": self.quality_var.get(),
            "format": self.format_var.get(), "csv_tags": self.csv_tags_var.get(),
            "artist_tag": self.artist_tag_var.get(), "cookie_mode": self.cookie_mode_var.get(),
            "browser": self.browser_var.get(), "cookie_file": self.cookie_file_var.get().strip(),
        }

    def _save(self):
        self.settings.update(self._values())
        self.settings["check_updates"] = self.check_updates_var.get()
        self.settings["language"] = self.t.lang
        if self.state() == "normal":
            self.settings["geometry"] = self.geometry()
        save_settings(self.settings)

    def _busy(self):
        return bool(self.worker and self.worker.is_alive())

    def _start(self, mode):
        t = self.t
        if self._busy():
            return
        v = self._values()
        if not v["csv"] or not Path(v["csv"]).exists():
            messagebox.showwarning(APP_TITLE, t("choose_csv_first"))
            return
        if not v["out"]:
            messagebox.showwarning(APP_TITLE, t("choose_out"))
            return
        if v["cookie_mode"] == "file" and not Path(v["cookie_file"]).exists():
            messagebox.showwarning(APP_TITLE, t("cookies_missing"))
            return
        if mode.startswith("rename") and not messagebox.askyesno(APP_TITLE, t("confirm_rename", out=v["out"])):
            return
        self._save()
        self.run_job(build_args(v, mode), f"=== {mode.replace('-', ' ').title()} ===")

    def run_job(self, argv, title, after=None):
        """Run download_music.main(argv) in a background thread."""
        if self.updating:  # the app is about to restart into the new version
            return
        dm.STOP.clear()
        self.after_job = after
        self.progress.configure(value=0, maximum=1)
        self._append(f"\n{title}\n", "dim")
        self._set_running(True)
        self.worker = threading.Thread(target=self._run, args=(argv,), daemon=True)
        self.worker.start()

    def _run(self, argv):
        ok = False
        try:
            dm.main(argv)
            ok = True
        except SystemExit as e:  # argparse / sys.exit("message") inside main()
            if e.code in (None, 0):
                ok = True
            else:
                self.q.put(("log", f"ERROR: {e.code}" if isinstance(e.code, str) else "Stopped with an error."))
        except Exception as e:
            self.q.put(("log", f"ERROR: {e}"))
        finally:
            self.q.put(("done", ok))

    def _stop(self):
        dm.STOP.set()
        self.status_var.set(self.t("stopping"))
        self.stop_btn.configure(state="disabled")

    def _set_running(self, running):
        self.download_btn.configure(state="disabled" if running else "normal")
        self.retry_btn.configure(state="disabled" if running else "normal")
        self.tools_btn.configure(state="disabled" if running else "normal")
        self.song_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")
        if running:
            self.status_var.set(self.t("working"))

    # ---------- updates ----------
    def _check_updates(self, quiet: bool):
        def work():
            try:
                self.q.put(("update", (dm.check_for_update(), quiet)))
            except Exception as e:
                self.q.put(("update_error", (str(e), quiet)))
        threading.Thread(target=work, daemon=True).start()

    def _update_now(self):
        """Clicking "Version X is available": install it, or open the download page."""
        t = self.t
        if not self.update_version or self.updating:
            return
        if updater.install_kind() == "source":
            webbrowser.open(self.update_url)
            return
        if self._busy():
            messagebox.showinfo(APP_TITLE, t("update_busy"))
            return
        if not messagebox.askyesno(APP_TITLE, t("update_confirm", v=self.update_version)):
            return
        self.updating = True
        self.status_var.set(t("update_downloading", p=0))

        def progress(done, total):
            if total:
                self.q.put(("update_progress", (done, total)))

        def work():
            try:
                updater.start_update(self.update_version, progress)
                self.q.put(("update_started", None))
            except Exception as e:
                self.q.put(("update_install_error", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _about(self):
        AboutDialog(self)

    # ---------- import ----------
    def _song_dialog(self):
        if not self._busy():
            SongDialog(self)

    def _import_dialog(self):
        if not self._busy():
            ImportDialog(self)

    # ---------- output ----------
    def _insert(self, text, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", text, tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _append(self, text, tag=None):
        self.log_text.append((text, tag))
        del self.log_text[:-3000]
        self._insert(text, tag)

    def _poll(self):
        t = self.t
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    line = payload
                    tag = "err" if re.search(r"FAILED|ERROR|Could not|Tip:", line) else (
                        "ok" if " <- " in line or "artwork added" in line or line.startswith("Added ") else
                        "dim" if "(already downloaded)" in line else None)
                    m = PROGRESS_RE.match(line)
                    if m:
                        self.progress.configure(value=int(m.group(1)), maximum=int(m.group(2)))
                        self.status_var.set(t("progress", i=m.group(1), n=m.group(2)))
                    self._append(line + "\n", tag)
                elif kind == "status":
                    self.status_var.set(payload[:150])
                elif kind == "done":
                    self._set_running(False)
                    failed = self._refresh_failed()
                    self.status_var.set(t("finished_failed", n=failed) if failed else t("finished"))
                    if self.after_job:
                        callback, self.after_job = self.after_job, None
                        callback(payload)
                elif kind == "update":
                    update, quiet = payload
                    if update:
                        self.update_version, self.update_url = update
                        self.update_label.configure(text=t("update_available", v=update[0]))
                    elif not quiet:
                        messagebox.showinfo(APP_TITLE, t("up_to_date", v=dm.__version__))
                elif kind == "update_progress":
                    done, total = payload
                    self.progress.configure(value=done, maximum=total)
                    self.status_var.set(t("update_downloading", p=done * 100 // total))
                elif kind == "update_started":
                    # The update script is waiting for this process to end.
                    self._save()
                    self.destroy()
                    os._exit(0)
                elif kind == "update_install_error":
                    self.updating = False
                    self.progress.configure(value=0)
                    self.status_var.set("")
                    if messagebox.askyesno(APP_TITLE, t("update_install_failed", e=payload)):
                        webbrowser.open(self.update_url)
                elif kind == "update_error":
                    error, quiet = payload
                    if not quiet:
                        messagebox.showwarning(APP_TITLE, t("update_failed", e=error))
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _on_close(self):
        if self._busy():
            if not messagebox.askyesno(APP_TITLE, self.t("still_running")):
                return
            dm.STOP.set()
        self._save()
        self.destroy()
        os._exit(0)  # don't wait for in-flight downloads to wind down


# --------------------------------------------------------------------------
# Import playlist dialog
# --------------------------------------------------------------------------

class AboutDialog(tk.Toplevel):
    """Help > About: the logo, version and a link to the website."""

    def __init__(self, app: App):
        super().__init__(app)
        t = app.t
        self.title(t("about"))
        self.transient(app)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        if app.logo:
            self.logo = app.logo.subsample(2)  # 128 px
            ttk.Label(f, image=self.logo).grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 16))
        ttk.Label(f, text=t("about_text", v=dm.__version__, url=dm.WEBSITE), justify="left",
                  wraplength=460).grid(row=0, column=1, sticky="nw")
        b = ttk.Frame(f)
        b.grid(row=1, column=1, sticky="se", pady=(16, 0))
        ttk.Button(b, text=t("website"), command=lambda: webbrowser.open(dm.WEBSITE)).pack(side="left")
        ok = ttk.Button(b, text=t("ok"), command=self.destroy)
        ok.pack(side="left", padx=(8, 0))
        f.rowconfigure(1, weight=1)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.destroy())
        ok.focus_set()
        self.grab_set()


class SongDialog(tk.Toplevel):
    """File > Download a song: download songs from their links, no song list needed.
    Uses the main window's folder, format, cover and sign-in settings."""

    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        t = app.t
        self.title(t("song_title"))
        self.transient(app)
        self.resizable(True, False)
        self.minsize(520, 0)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(0, weight=1)

        ttk.Label(f, text=t("song_url")).grid(row=0, column=0, sticky="w")
        self.urls = tk.Text(f, height=3, width=64, wrap="word", font=("Consolas", 9))
        self.urls.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        try:
            clip = [u for u in parse_urls(app.clipboard_get()) if dm.video_id(u)]
            if clip:
                self.urls.insert("1.0", "\n".join(clip))
        except tk.TclError:
            pass

        ttk.Label(f, text=t("song_folder", out=app.out_var.get().strip())).grid(row=2, column=0, sticky="w")
        self.folder = tk.StringVar()
        ttk.Entry(f, textvariable=self.folder).grid(row=3, column=0, sticky="ew", pady=(4, 0))

        btns = ttk.Frame(f)
        btns.grid(row=4, column=0, sticky="e", pady=(14, 0))
        ttk.Button(btns, text=t("song_button"), command=self._go).pack(side="left")
        ttk.Button(btns, text=t("cancel"), command=self.destroy).pack(side="left", padx=(8, 0))
        self.bind("<Escape>", lambda e: self.destroy())
        self.urls.focus_set()
        self.grab_set()

    def _go(self):
        app, t = self.app, self.app.t
        v = app._values()
        urls = parse_urls(self.urls.get("1.0", "end"))
        if not urls:
            messagebox.showwarning(APP_TITLE, t("song_need_url"), parent=self)
            return
        bad = [u for u in urls if not (dm.is_youtube_url(u) and dm.video_id(u))]
        if bad:
            messagebox.showwarning(APP_TITLE, t("song_bad_url", url=bad[0]), parent=self)
            return
        if not v["out"]:
            messagebox.showwarning(APP_TITLE, t("choose_out"), parent=self)
            return
        if v["cookie_mode"] == "file" and not Path(v["cookie_file"]).exists():
            messagebox.showwarning(APP_TITLE, t("cookies_missing"), parent=self)
            return
        self.destroy()
        app._save()
        app.run_job(song_args(urls, self.folder.get().strip(), v), f"=== {t('song_title')} ===")


class ImportDialog(tk.Toplevel):
    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        t = app.t
        self.title(t("import_title"))
        self.transient(app)
        self.resizable(True, False)
        self.minsize(560, 0)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(0, weight=1)

        ttk.Label(f, text=t("import_url")).grid(row=0, column=0, columnspan=2, sticky="w")
        self.urls = tk.Text(f, height=3, width=70, wrap="word", font=("Consolas", 9))
        self.urls.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 10))
        try:
            clip = app.clipboard_get()
            if parse_urls(clip):
                self.urls.insert("1.0", clip.strip())
        except tk.TclError:
            pass

        box = ttk.LabelFrame(f, text=t("import_folders"), padding=8)
        box.grid(row=2, column=0, columnspan=2, sticky="ew")
        box.columnconfigure(1, weight=1)
        self.mode = tk.StringVar(value="artist")
        self.folder = tk.StringVar()
        ttk.Radiobutton(box, text=t("folder_artist"), value="artist", variable=self.mode).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text=t("folder_custom"), value="custom", variable=self.mode).grid(
            row=1, column=0, sticky="w", pady=(4, 0))
        e = ttk.Entry(box, textvariable=self.folder)
        e.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(4, 0))
        e.bind("<FocusIn>", lambda _: self.mode.set("custom"))

        ttk.Label(f, text=t("import_target")).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        current = app.csv_var.get().strip()
        default = current or str(Path(app.out_var.get() or Path.home()) / "songs.csv")
        self.target = tk.StringVar(value=default)
        ttk.Entry(f, textvariable=self.target).grid(row=4, column=0, sticky="ew", pady=(4, 0))
        ttk.Button(f, text=app.t("browse"), command=self._pick).grid(row=4, column=1, padx=(8, 0), pady=(4, 0))

        btns = ttk.Frame(f)
        btns.grid(row=5, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text=t("import_button"), command=self._go).pack(side="left")
        ttk.Button(btns, text=t("cancel"), command=self.destroy).pack(side="left", padx=(8, 0))
        self.urls.focus_set()
        self.grab_set()

    def _pick(self):
        t = self.app.t
        p = filedialog.asksaveasfilename(parent=self, title=t("import_target"), defaultextension=".csv",
                                         confirmoverwrite=False,
                                         filetypes=[(t("csv_types"), "*.csv"), (t("all_types"), "*.*")])
        if p:
            self.target.set(p)

    def _go(self):
        app, t = self.app, self.app.t
        urls = parse_urls(self.urls.get("1.0", "end"))
        target = self.target.get().strip()
        category = self.folder.get().strip() if self.mode.get() == "custom" else ""
        if not urls:
            messagebox.showwarning(APP_TITLE, t("import_need_url"), parent=self)
            return
        if not target:
            messagebox.showwarning(APP_TITLE, t("import_need_file"), parent=self)
            return
        if self.mode.get() == "custom" and not category:
            messagebox.showwarning(APP_TITLE, t("import_need_folder"), parent=self)
            return
        self.destroy()
        app.status_var.set(t("importing"))

        def done(ok):
            if ok and Path(target).exists():
                app.csv_var.set(target)

        app.run_job(import_args(urls, target, category, app._values()), f"=== {t('import_title')} ===", after=done)


# --------------------------------------------------------------------------
# Song list editor
# --------------------------------------------------------------------------

class SongListEditor(tk.Toplevel):
    def __init__(self, app: App, path):
        super().__init__(app)
        self.app = app
        self.path = path
        self.dirty = False
        t = app.t
        if path:
            self.fieldnames, self.cols, self.rows = read_song_list(path)
        else:
            self.fieldnames, self.cols, self.rows = ["name", "category", "link"], \
                {"name": "name", "category": "category", "link": "link"}, []
        self.geometry("900x520")
        self.minsize(640, 360)

        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        for text, cmd in [(t("add"), self._add), (t("edit_row"), self._edit), (t("delete"), self._delete),
                          (t("up"), lambda: self._move(-1)), (t("down"), lambda: self._move(1))]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        self.count = ttk.Label(bar, foreground="#555")
        self.count.pack(side="left", padx=12)

        # The bottom bar is packed before the list so it keeps its space when the window is small.
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x")
        ttk.Button(bottom, text=t("use_list"), command=self._use).pack(side="left")
        ttk.Button(bottom, text=t("close"), command=self._close).pack(side="right")
        ttk.Button(bottom, text=t("save_as"), command=self._save_as).pack(side="right", padx=6)
        ttk.Button(bottom, text=t("save"), command=self._save).pack(side="right")

        tf = ttk.Frame(f)
        tf.pack(fill="both", expand=True, pady=8)
        self.tree = ttk.Treeview(tf, columns=("name", "category", "link"), show="headings", selectmode="extended")
        for col, label, width in [("name", t("col_name"), 260), ("category", t("col_category"), 160),
                                  ("link", t("col_link"), 380)]:
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, stretch=True)
        sb = ttk.Scrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self.tree.bind("<Delete>", lambda e: self._delete())

        self.protocol("WM_DELETE_WINDOW", self._close)
        self._refresh()

    def _title(self):
        name = self.path.name if self.path else self.app.t("untitled")
        self.title(self.app.t("editor_title", file=name) + (" *" if self.dirty else ""))

    def _values(self, row):
        return tuple(row.get(self.cols[k], "") for k in ("name", "category", "link"))

    def _refresh(self, select=None):
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), values=self._values(row))
        if select is not None and 0 <= select < len(self.rows):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))
        self.count.configure(text=self.app.t("rows_count", n=len(self.rows)))
        self._title()

    def _selected(self):
        return sorted(int(i) for i in self.tree.selection())

    def _changed(self, select=None):
        self.dirty = True
        self._refresh(select)

    def _add(self):
        last = self.rows[self._selected()[-1]] if self._selected() else (self.rows[-1] if self.rows else {})
        values = RowDialog.ask(self, ("", last.get(self.cols["category"], ""), ""))
        if values:
            row = {fn: "" for fn in self.fieldnames}
            row.update(zip((self.cols["name"], self.cols["category"], self.cols["link"]), values, strict=True))
            pos = self._selected()[-1] + 1 if self._selected() else len(self.rows)
            self.rows.insert(pos, row)
            self._changed(pos)

    def _edit(self):
        sel = self._selected()
        if not sel:
            return
        row = self.rows[sel[0]]
        values = RowDialog.ask(self, self._values(row))
        if values:
            row.update(zip((self.cols["name"], self.cols["category"], self.cols["link"]), values, strict=True))
            self._changed(sel[0])

    def _delete(self):
        sel = self._selected()
        for i in reversed(sel):
            del self.rows[i]
        if sel:
            self._changed(min(sel[0], len(self.rows) - 1))

    def _move(self, step):
        sel = self._selected()
        if len(sel) != 1:
            return
        i, j = sel[0], sel[0] + step
        if 0 <= j < len(self.rows):
            self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
            self._changed(j)

    def _save(self):
        if not self.path:
            return self._save_as()
        write_song_list(self.path, self.fieldnames, self.rows)
        self.dirty = False
        self._title()
        self.app.status_var.set(self.app.t("saved", file=self.path.name))
        return True

    def _save_as(self):
        t = self.app.t
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                         filetypes=[(t("csv_types"), "*.csv"), (t("all_types"), "*.*")])
        if not p:
            return False
        self.path = Path(p)
        return self._save()

    def _use(self):
        if (self.dirty or not self.path) and not self._save():
            return
        self.app.csv_var.set(str(self.path))
        self.destroy()

    def _close(self):
        if self.dirty:
            answer = messagebox.askyesnocancel(APP_TITLE, self.app.t("unsaved"), parent=self)
            if answer is None or (answer and not self._save()):
                return
        self.destroy()


class RowDialog(tk.Toplevel):
    """Small form for one song: name, category, link."""

    @classmethod
    def ask(cls, parent, values):
        d = cls(parent, values)
        parent.wait_window(d)
        return d.result

    def __init__(self, parent, values):
        super().__init__(parent)
        t = parent.app.t
        self.t = t
        self.result = None
        self.title(t("song"))
        self.transient(parent)
        self.resizable(True, False)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        self.vars = []
        for r, (label, value) in enumerate(zip((t("col_name"), t("col_category"), t("col_link")), values,
                                               strict=True)):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=value)
            e = ttk.Entry(f, textvariable=v, width=60)
            e.grid(row=r, column=1, sticky="ew", padx=(8, 0), pady=3)
            if r == 0:
                e.focus_set()
            self.vars.append(v)
        btns = ttk.Frame(f)
        btns.grid(row=3, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(btns, text=t("ok"), command=self._ok).pack(side="left")
        ttk.Button(btns, text=t("cancel"), command=self.destroy).pack(side="left", padx=(8, 0))
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def _ok(self):
        values = tuple(v.get().strip() for v in self.vars)
        if not values[2]:
            messagebox.showwarning(APP_TITLE, self.t("need_link"), parent=self)
            return
        self.result = values
        self.destroy()


def enable_dpi_awareness():
    """Render sharply on scaled (125%/150%) displays instead of being bitmap-stretched by Windows."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def set_app_id():
    """Group the window under its own taskbar icon (not Python's) when run with Python."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def main():
    enable_dpi_awareness()
    set_app_id()
    App().mainloop()


if __name__ == "__main__":
    main()
