#!/usr/bin/env python3
"""A tiny Tkinter front-end for songsterr_dl.

Paste one or more Songsterr URLs / song IDs, pick a folder, hit Download.
Run it with:   python songsterr_gui.py   (or pythonw on Windows for no console)
"""
import os
import sys
import queue
import threading

import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox

# When bundled by PyInstaller, __file__ lives in a temp unpack dir, so base the
# default save location on the exe's real location (or the user's Downloads).
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, APP_DIR)


def default_out_dir():
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    base = downloads if os.path.isdir(downloads) else APP_DIR
    return os.path.join(base, "Songsterr Tabs")

# Import the shared download logic; surface a friendly error if PyGuitarPro
# (or anything else) is missing, since the GUI may be launched without a console.
try:
    from songsterr_dl import download_one
    IMPORT_ERROR = None
except Exception as e:  # pragma: no cover
    download_one = None
    IMPORT_ERROR = e


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        root.title("Songsterr → Guitar Pro")
        root.minsize(580, 480)

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text="Songsterr URLs or song IDs (one per line):").grid(
            row=0, column=0, columnspan=2, sticky="w")
        self.urls = tk.Text(frame, height=5, wrap="none")
        self.urls.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 10))

        ttk.Label(frame, text="Save to folder:").grid(row=2, column=0, sticky="w")
        self.outvar = tk.StringVar(value=default_out_dir())
        ttk.Entry(frame, textvariable=self.outvar).grid(row=3, column=0, sticky="ew")
        ttk.Button(frame, text="Browse…", command=self.browse).grid(
            row=3, column=1, padx=(6, 0))

        self.jsonvar = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text="Also save raw Songsterr JSON",
                        variable=self.jsonvar).grid(row=4, column=0, sticky="w", pady=(10, 10))

        btns = ttk.Frame(frame)
        btns.grid(row=5, column=0, columnspan=2, sticky="ew")
        self.dlbtn = ttk.Button(btns, text="Download", command=self.start)
        self.dlbtn.pack(side="left")
        ttk.Button(btns, text="Open folder", command=self.open_folder).pack(
            side="left", padx=6)

        self.prog = ttk.Progressbar(frame, mode="indeterminate")
        self.prog.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 8))

        self.logbox = scrolledtext.ScrolledText(frame, height=12, state="disabled",
                                                wrap="word")
        self.logbox.grid(row=7, column=0, columnspan=2, sticky="nsew")
        frame.rowconfigure(7, weight=1)

        if IMPORT_ERROR is not None:
            self.dlbtn.configure(state="disabled")
            self.append(f"Cannot start: {type(IMPORT_ERROR).__name__}: {IMPORT_ERROR}")
            self.append("Install the dependency with:  pip install PyGuitarPro")

        self.root.after(100, self.poll)

    # --- helpers ---------------------------------------------------------
    def browse(self):
        d = filedialog.askdirectory(initialdir=self.outvar.get() or APP_DIR)
        if d:
            self.outvar.set(d)

    def open_folder(self):
        path = self.outvar.get()
        if path and os.path.isdir(path):
            try:
                os.startfile(path)  # Windows
            except AttributeError:
                messagebox.showinfo("Folder", path)
        else:
            messagebox.showinfo("Open folder",
                                "That folder doesn't exist yet — download something first.")

    def append(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    # --- download flow ---------------------------------------------------
    def start(self):
        raw = self.urls.get("1.0", "end")
        targets = [tok for line in raw.splitlines()
                   for tok in line.replace(",", " ").split() if tok.strip()]
        if not targets:
            messagebox.showwarning("Nothing to download",
                                   "Paste at least one Songsterr URL or song ID.")
            return
        out = self.outvar.get().strip() or "."
        self.dlbtn.configure(state="disabled")
        self.prog.start(12)
        self.append(f"Starting {len(targets)} download(s) → {out}")
        threading.Thread(target=self.worker,
                         args=(targets, out, self.jsonvar.get()), daemon=True).start()

    def worker(self, targets, out, dump_json):
        # Always treat the chosen path as a folder.
        try:
            os.makedirs(out, exist_ok=True)
        except OSError as e:
            self.q.put(("log", f"   ! cannot create folder: {e}"))
            self.q.put(("done", (0, len(targets))))
            return
        multi = len(targets) > 1
        ok = fail = 0
        for t in targets:
            try:
                download_one(t, out, multi, dump_json,
                             log=lambda m: self.q.put(("log", m)))
                ok += 1
            except Exception as e:
                fail += 1
                self.q.put(("log", f"   ! failed for {t}: {type(e).__name__}: {e}"))
        self.q.put(("done", (ok, fail)))

    def poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.append(payload)
                elif kind == "done":
                    ok, fail = payload
                    self.append(f"Done — {ok} succeeded, {fail} failed.\n")
                    self.prog.stop()
                    self.dlbtn.configure(state="normal")
        except queue.Empty:
            pass
        self.root.after(100, self.poll)


def _selftest(argv):
    """Headless check used to verify the bundled exe really works. Downloads one
    song to a folder and reports via exit code (0 ok). No window."""
    import tempfile
    out = argv[1] if len(argv) > 1 else os.path.join(tempfile.gettempdir(), "songsterr_selftest")
    os.makedirs(out, exist_ok=True)
    marker = os.path.join(out, "_selftest_result.txt")
    try:
        path = download_one("2580013", out, log=lambda m: None)
        ok = os.path.exists(path) and os.path.getsize(path) > 0
        open(marker, "w").write("OK" if ok else "FAIL: empty file")
        return 0 if ok else 2
    except Exception as e:
        try:
            open(marker, "w").write(f"FAIL: {type(e).__name__}: {e}")
        except OSError:
            pass
        return 3


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(_selftest(sys.argv[1:]))

    root = tk.Tk()
    for theme in ("vista", "winnative", "clam"):  # prefer a native look
        try:
            ttk.Style().theme_use(theme)
            break
        except tk.TclError:
            continue
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
