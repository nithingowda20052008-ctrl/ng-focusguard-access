from __future__ import annotations
import os, sys, subprocess, threading, queue, venv, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

BASE = Path(__file__).resolve().parent
VENV_DIR = BASE / ".venv"
REQ = BASE / "requirements.txt"
MAIN = BASE / "ng_focusguard.py"
README = BASE / "README_FIRST.txt"
DOCS = BASE / "docs"
LOG = queue.Queue()

# FocusGuard V5 visual system: deep midnight, electric cyan, violet accents.
C = {
    "bg": "#070D18", "surface": "#0D1728", "surface2": "#12223A",
    "surface3": "#172B48", "border": "#243A59", "text": "#F2F7FF",
    "muted": "#9DB0CC", "cyan": "#69E7F5", "blue": "#83A5FF",
    "violet": "#B39BFF", "green": "#66E0A5", "amber": "#FFD27A",
    "red": "#FF8294", "dark": "#06101B", "console": "#050B13"
}

def venv_python() -> Path:
    return VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

class FocusGuardLauncher:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("NG FocusGuard | Interaction Console")
        self.root.geometry("1280x820")
        self.root.minsize(1060, 720)
        self.root.configure(bg=C["bg"])
        self.app_process: subprocess.Popen | None = None
        self.worker_running = False
        self.current_view = "OVERVIEW"
        self._style()
        self._build()
        self._poll_log()
        self._refresh_state()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _style(self):
        s = ttk.Style()
        try: s.theme_use("clam")
        except tk.TclError: pass
        s.configure("FG.Horizontal.TProgressbar", troughcolor=C["surface3"], background=C["cyan"],
                    bordercolor=C["surface3"], lightcolor=C["cyan"], darkcolor=C["cyan"], thickness=8)

    def label(self, parent, text, size=10, color=None, bold=False, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or C["bg"], fg=color or C["text"],
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

    def button(self, parent, text, command, kind="secondary", **kw):
        palette = {
            "primary": (C["cyan"], C["dark"], "#A1F3FA"),
            "secondary": (C["surface3"], C["text"], "#254368"),
            "violet": (C["violet"], C["dark"], "#CBBEFF"),
            "danger": ("#472637", "#FFD9E0", "#633247"),
        }
        bg, fg, active = palette[kind]
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                         activebackground=active, activeforeground=fg,
                         disabledforeground="#60718C", relief="flat", bd=0,
                         padx=15, pady=10, font=("Segoe UI", 9, "bold"),
                         cursor="hand2", **kw)

    def panel(self, parent, bg=None, **kw):
        return tk.Frame(parent, bg=bg or C["surface"], highlightthickness=1,
                        highlightbackground=C["border"], **kw)

    def _build(self):
        # New V5 structure: compact top bar + dashboard grid; no old left sidebar/hero layout.
        top = tk.Frame(self.root, bg=C["surface"], height=76)
        top.pack(fill="x")
        top.pack_propagate(False)
        brand = tk.Frame(top, bg=C["surface"]); brand.pack(side="left", padx=24, pady=12)
        tk.Label(brand, text="NG", bg=C["cyan"], fg=C["dark"], width=3, height=1,
                 font=("Segoe UI", 18, "bold"), padx=7, pady=5).pack(side="left")
        brand_text = tk.Frame(brand, bg=C["surface"]); brand_text.pack(side="left", padx=12)
        self.label(brand_text, "FOCUSGUARD", 12, C["text"], True, C["surface"]).pack(anchor="w")
        self.label(brand_text, "GESTURE • VOICE • CONTEXT", 8, C["muted"], True, C["surface"]).pack(anchor="w", pady=(2,0))

        nav = tk.Frame(top, bg=C["surface"]); nav.pack(side="left", padx=(34,0), fill="y")
        self.nav_buttons = {}
        for name, cmd in [("OVERVIEW", lambda: self.set_view("OVERVIEW")),
                          ("GESTURES", lambda: self.open_doc("QUICK_START.html")),
                          ("VOICE INPUT", lambda: self.open_doc("QUICK_START.html")),
                          ("PRIVACY", lambda: self.open_doc("PRIVACY.html"))]:
            b = tk.Button(nav, text=name, command=cmd, bg=C["surface"], fg=C["muted"],
                          activebackground=C["surface2"], activeforeground=C["cyan"],
                          relief="flat", bd=0, padx=13, pady=26,
                          font=("Segoe UI", 8, "bold"), cursor="hand2")
            b.pack(side="left")
            self.nav_buttons[name] = b

        top_right = tk.Frame(top, bg=C["surface"]); top_right.pack(side="right", padx=22)
        self.status_dot = tk.Label(top_right, text="●", fg=C["amber"], bg=C["surface"], font=("Segoe UI", 12, "bold"))
        self.status_dot.pack(side="left", padx=(0,7))
        self.status_pill = self.label(top_right, "CHECKING ENVIRONMENT", 8, C["amber"], True, C["surface"])
        self.status_pill.pack(side="left")

        body = tk.Frame(self.root, bg=C["bg"], padx=24, pady=20)
        body.pack(fill="both", expand=True)
        head = tk.Frame(body, bg=C["bg"]); head.pack(fill="x", pady=(0,16))
        head_left = tk.Frame(head, bg=C["bg"]); head_left.pack(side="left")
        self.label(head_left, "DESKTOP INTERACTION / CONTROL CENTER", 8, C["cyan"], True).pack(anchor="w")
        self.label(head_left, "Your workspace, under control.", 22, C["text"], True).pack(anchor="w", pady=(4,2))
        self.label(head_left, "A local gesture-and-speech prototype with a context check before text insertion.", 9, C["muted"]).pack(anchor="w")
        self.clock_badge = self.label(head, "LOCAL WINDOWS SESSION  ·  V5.0", 8, C["blue"], True, C["bg"])
        self.clock_badge.pack(side="right", anchor="e", pady=10)

        grid = tk.Frame(body, bg=C["bg"]); grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=7, uniform="main")
        grid.columnconfigure(1, weight=4, uniform="main")
        grid.rowconfigure(1, weight=1)

        # Big welcome panel, distinct from the previous narrow hero card.
        welcome = self.panel(grid, C["surface2"], padx=22, pady=20)
        welcome.grid(row=0, column=0, sticky="nsew", padx=(0,10), pady=(0,10))
        welcome_top = tk.Frame(welcome, bg=C["surface2"]); welcome_top.pack(fill="x")
        self.label(welcome_top, "NG / FOCUSGUARD", 8, C["cyan"], True, C["surface2"]).pack(side="left")
        self.label(welcome_top, "DESKTOP INTELLIGENCE", 8, C["muted"], True, C["surface2"]).pack(side="right")
        self.label(welcome, "Move naturally.\nSpeak deliberately.", 24, C["text"], True, C["surface2"], justify="left").pack(anchor="w", pady=(13,6))
        self.label(welcome, "FocusGuard links hand movement with reviewed voice input. A transcript stays in draft until you confirm it and the original Windows target still matches.", 9, C["muted"], bg=C["surface2"], justify="left", wraplength=620).pack(anchor="w")
        chips = tk.Frame(welcome, bg=C["surface2"]); chips.pack(anchor="w", pady=(16,0))
        for tx, ac in [("HAND TRACKING", C["cyan"]), ("VOICE DRAFT", C["violet"]), ("FOCUS CHECK", C["green"])]:
            tk.Label(chips, text="  " + tx + "  ", bg=C["surface3"], fg=ac, padx=7, pady=6,
                     font=("Segoe UI", 7, "bold")).pack(side="left", padx=(0,7))

        # Session control card.
        control = self.panel(grid, C["surface"], padx=18, pady=18)
        control.grid(row=0, column=1, sticky="nsew", pady=(0,10))
        self.label(control, "SESSION CONTROL", 8, C["cyan"], True, C["surface"]).pack(anchor="w")
        self.label(control, "Start your local controller", 14, C["text"], True, C["surface"]).pack(anchor="w", pady=(5,3))
        self.label(control, "Install once, then launch the camera workflow whenever you need it.", 8, C["muted"], bg=C["surface"], justify="left", wraplength=320).pack(anchor="w", pady=(0,12))
        self.install_btn = self.button(control, "↓   INSTALL / REPAIR COMPONENTS", self.install, "primary")
        self.install_btn.pack(fill="x", pady=(0,8))
        row = tk.Frame(control, bg=C["surface"]); row.pack(fill="x")
        self.start_btn = self.button(row, "▶  START", self.start_app, "violet"); self.start_btn.pack(side="left", fill="x", expand=True, padx=(0,5))
        self.stop_btn = self.button(row, "■  STOP", self.stop_app, "danger"); self.stop_btn.pack(side="left", fill="x", expand=True, padx=(5,0)); self.stop_btn.configure(state="disabled")
        self.progress = ttk.Progressbar(control, mode="indeterminate", style="FG.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(16,5))
        self.progress_text = self.label(control, "Ready when you are.", 8, C["muted"], bg=C["surface"])
        self.progress_text.pack(anchor="w")

        # Feature tiles row.
        features = tk.Frame(grid, bg=C["bg"]); features.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(0,10))
        for i in range(3): features.columnconfigure(i, weight=1, uniform="feat")
        feature_data = [
            ("01", "GESTURE NAVIGATION", "Index moves the cursor. Pinch clicks. Two fingers scroll.", C["cyan"]),
            ("02", "REVIEWED VOICE", "Speech becomes a visible draft, not instant keystrokes.", C["violet"]),
            ("03", "TARGET VERIFICATION", "The active app and focused control are checked before commit.", C["green"]),
        ]
        for i, (num, title, desc, accent) in enumerate(feature_data):
            card = self.panel(features, C["surface"], padx=16, pady=14)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 6 if i < 2 else 0))
            self.label(card, num, 17, accent, True, C["surface"]).pack(anchor="w")
            self.label(card, title, 8, C["text"], True, C["surface"]).pack(anchor="w", pady=(4,6))
            self.label(card, desc, 8, C["muted"], bg=C["surface"], justify="left", wraplength=270).pack(anchor="w")

        # Bottom row: quick steps and live console.
        bottom = tk.Frame(grid, bg=C["bg"]); bottom.grid(row=2, column=0, columnspan=2, sticky="nsew")
        bottom.columnconfigure(0, weight=5, uniform="bottom")
        bottom.columnconfigure(1, weight=7, uniform="bottom")
        guide = self.panel(bottom, C["surface"], padx=17, pady=14); guide.grid(row=0, column=0, sticky="nsew", padx=(0,10))
        self.label(guide, "QUICK START", 8, C["cyan"], True, C["surface"]).pack(anchor="w")
        self.label(guide, "Your first safe test", 13, C["text"], True, C["surface"]).pack(anchor="w", pady=(4,8))
        for n, t in [("1", "Install the components and wait for READY."), ("2", "Open a text field, such as Notepad."), ("3", "Press Ctrl + Alt + Shift + D to dictate."), ("4", "Review; fist confirms, open palm cancels.")]:
            line = tk.Frame(guide, bg=C["surface"]); line.pack(fill="x", pady=3)
            tk.Label(line, text=n, bg=C["surface3"], fg=C["cyan"], width=2, padx=5, pady=3, font=("Segoe UI",8,"bold")).pack(side="left", anchor="n")
            self.label(line, t, 8, C["muted"], bg=C["surface"], justify="left", wraplength=360).pack(side="left", padx=8, anchor="w")
        guide_actions = tk.Frame(guide, bg=C["surface"]); guide_actions.pack(anchor="w", pady=(8,0))
        self.button(guide_actions, "OPEN QUICK GUIDE", lambda: self.open_doc("QUICK_START.html")).pack(side="left", padx=(0,6))
        self.button(guide_actions, "OPEN WEBSITE", lambda: self.open_doc("index.html"), "secondary").pack(side="left")

        log_panel = self.panel(bottom, C["console"], padx=14, pady=12); log_panel.grid(row=0, column=1, sticky="nsew")
        log_head = tk.Frame(log_panel, bg=C["console"]); log_head.pack(fill="x")
        self.label(log_head, "LIVE ACTIVITY STREAM", 8, C["cyan"], True, C["console"]).pack(side="left")
        self.label(log_head, "LOCAL LOG", 7, C["green"], True, C["console"]).pack(side="right")
        self.log_box = tk.Text(log_panel, height=8, bg=C["console"], fg="#C8D8F0", insertbackground=C["text"],
                               relief="flat", bd=0, font=("Cascadia Mono", 8), wrap="word", padx=2, pady=7)
        self.log_box.pack(fill="both", expand=True, pady=(5,0)); self.log_box.configure(state="disabled")
        self.write_log("NG FocusGuard V5.0 interface initialized.")
        self.write_log("Select Install / Repair Components to prepare the local environment.")

        footer = tk.Frame(body, bg=C["bg"]); footer.pack(fill="x", pady=(12,0))
        self.label(footer, "CAMERA AND MOUSE CONTROL RUN LOCALLY ON THIS WINDOWS PC", 7, C["muted"], True).pack(side="left")
        self.label(footer, "PROTOTYPE BUILD 5.0", 7, C["muted"], True).pack(side="right")
        self.set_view("OVERVIEW")

    def set_view(self, view):
        self.current_view = view
        for name, b in self.nav_buttons.items():
            selected = (name == view)
            b.configure(fg=C["cyan"] if selected else C["muted"],
                        bg=C["surface2"] if selected else C["surface"],
                        activebackground=C["surface2"])

    def write_log(self, line: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line.rstrip() + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll_log(self):
        try:
            while True: self.write_log(LOG.get_nowait())
        except queue.Empty: pass
        self.root.after(120, self._poll_log)

    def _set_status(self, text: str, color: str):
        self.status_dot.configure(fg=color)
        self.status_pill.configure(text=text.upper(), fg=color)

    def _refresh_state(self):
        if venv_python().exists():
            self._set_status("ENVIRONMENT READY", C["green"])
            self.start_btn.configure(state="normal")
            self.progress_text.configure(text="Dependencies detected. Ready to launch.")
        else:
            self._set_status("SETUP REQUIRED", C["amber"])
            self.start_btn.configure(state="disabled")
            self.progress_text.configure(text="Install the components to prepare this computer.")

    def install(self):
        if self.worker_running: return
        if sys.version_info[:2] != (3, 11):
            messagebox.showerror("Python version", f"This prototype is configured for Python 3.11 64-bit.\nCurrent launcher Python: {sys.version.split()[0]}\n\nStart with: py -3.11 NG_FocusGuard_Launcher.py")
            return
        if not MAIN.exists() or not REQ.exists():
            messagebox.showerror("Missing files", "ng_focusguard.py or requirements.txt is missing. Extract the full package folder first.")
            return
        self.worker_running = True
        self.install_btn.configure(state="disabled")
        self.start_btn.configure(state="disabled")
        self.progress.start(12)
        self.progress_text.configure(text="Installing packages and checking imports…")
        self._set_status("INSTALLING", C["cyan"])
        threading.Thread(target=self._install_worker, daemon=True).start()

    def _install_worker(self):
        try:
            if not venv_python().exists():
                LOG.put("Creating local Python environment (.venv)…")
                venv.EnvBuilder(with_pip=True).create(VENV_DIR)
            py = str(venv_python())
            commands = [
                [py, "-m", "pip", "install", "--upgrade", "pip"],
                [py, "-m", "pip", "install", "-r", str(REQ)],
                [py, "-c", "import cv2, mediapipe, pyautogui, pyperclip, speech_recognition, pyaudio; print('All imports OK')"],
            ]
            for cmd in commands:
                LOG.put("$ " + " ".join(cmd))
                proc = subprocess.Popen(cmd, cwd=BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
                assert proc.stdout is not None
                for line in proc.stdout: LOG.put(line.rstrip())
                code = proc.wait()
                if code != 0: raise RuntimeError(f"A setup command failed (exit code {code}). See the live activity stream.")
            LOG.put("SETUP COMPLETE — all required imports passed.")
            self.root.after(0, self._install_done, True, "Setup complete")
        except Exception as exc:
            LOG.put(f"SETUP ERROR: {type(exc).__name__}: {exc}")
            self.root.after(0, self._install_done, False, str(exc))

    def _install_done(self, success: bool, message: str):
        self.worker_running = False
        self.progress.stop()
        self.install_btn.configure(state="normal")
        if success:
            self._set_status("READY TO LAUNCH", C["green"])
            self.start_btn.configure(state="normal")
            self.progress_text.configure(text="All components passed the import check.")
        else:
            self._set_status("SETUP INCOMPLETE", C["amber"])
            self.start_btn.configure(state="disabled")
            self.progress_text.configure(text="Setup did not finish. Check the activity stream.")
            messagebox.showerror("Setup incomplete", message + "\n\nIf Windows security blocks a downloaded file, do not disable protection. Ask your device administrator or college IT support.")

    def start_app(self):
        if self.app_process and self.app_process.poll() is None:
            messagebox.showinfo("Already running", "FocusGuard is already running. Check the live camera window.")
            return
        py = venv_python()
        if not py.exists():
            messagebox.showwarning("Not installed", "Click Install / Repair Components first.")
            return
        self.app_process = subprocess.Popen([str(py), str(MAIN)], cwd=BASE)
        self.write_log("Started camera and gesture controller.")
        self._set_status("CONTROLLER RUNNING", C["green"])
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.progress_text.configure(text="Live controller is running in its camera window.")
        self.root.after(800, self._watch_process)

    def _watch_process(self):
        if self.app_process is None: return
        code = self.app_process.poll()
        if code is None:
            self.root.after(800, self._watch_process)
            return
        self.write_log(f"Controller ended (exit code {code}).")
        self.app_process = None
        self.stop_btn.configure(state="disabled")
        self.start_btn.configure(state="normal" if venv_python().exists() else "disabled")
        self._set_status("CONTROLLER STOPPED", C["amber"])
        self.progress_text.configure(text="Controller stopped. You can start it again.")

    def stop_app(self):
        if self.app_process and self.app_process.poll() is None:
            self.app_process.terminate()
            self.write_log("Stop requested for FocusGuard controller.")
        self.stop_btn.configure(state="disabled")

    def open_doc(self, filename):
        path = DOCS / filename
        if path.exists():
            webbrowser.open(path.as_uri())
        else:
            messagebox.showinfo("Guide unavailable", f"Could not find {path.name} in the docs folder.")

    def open_readme(self):
        if README.exists():
            try: os.startfile(README)
            except Exception: webbrowser.open(README.as_uri())
        else:
            self.open_doc("QUICK_START.html")

    def close(self):
        if self.app_process and self.app_process.poll() is None:
            if not messagebox.askyesno("Close FocusGuard", "The gesture controller is running. Stop it and close the workspace?"):
                return
            self.app_process.terminate()
        self.root.destroy()

if __name__ == "__main__":
    if os.name != "nt": raise SystemExit("NG FocusGuard is a Windows-only desktop prototype.")
    root = tk.Tk()
    FocusGuardLauncher(root)
    root.mainloop()
