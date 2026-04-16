import os
import time
import queue
import datetime
import tkinter as tk
import customtkinter as ctk

from src.gui.panels.web_scraper_panel import WebScraperPanel
from src.gui.panels.youtube_panel     import YoutubePanel


# ── Palette ────────────────────────────────────────────────────────────────────
BG_MAIN    = "#070d07"
BG_SIDEBAR = "#0a100a"
BG_CARD    = "#0d180d"
BG_TAB_ON  = "#0f2e0f"
BG_TAB_OFF = "#0a120a"
GREEN      = "#00e832"
GREEN_DIM  = "#1a4a20"
GREEN_HV   = "#00b828"
TEXT       = "#c8e8c8"
TEXT2      = "#3d7a3d"
CONSOLE_BG = "#030803"
RED        = "#f85149"
YELLOW     = "#d29922"
# ───────────────────────────────────────────────────────────────────────────────

_LOGO_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "logo.png")

# Modes déclarés ici — ajouter de nouveaux modes ici seulement
MODES = [
    ("web",     "🌐  WEB SCRAPING"),
    ("youtube", "🎬  YOUTUBE"),
    # ("tiktok",  "🎵  TIKTOK"),   ← exemple d'ajout futur
]


class MainWindow(ctk.CTk):
    """Fenêtre principale de Vido Scrappeur."""

    def __init__(self):
        super().__init__()
        self.title("Vido Scrappeur")
        self.geometry("1200x760")
        self.minsize(1050, 680)
        self.configure(fg_color=BG_MAIN)
        self._set_app_icon()

        self.log_queue   = queue.Queue()
        self.stats_queue = queue.Queue()
        self._is_running = False
        self._start_time: float | None = None
        self._current_mode = "web"

        self._tab_buttons: dict[str, ctk.CTkButton] = {}
        self._panels:      dict[str, ctk.CTkFrame]  = {}

        self._build_layout()
        self._poll_queues()

    # ── Icône ──────────────────────────────────────────────────────────────────

    def _set_app_icon(self):
        try:
            from PIL import Image, ImageTk
            if os.path.exists(_LOGO_PATH):
                img = Image.open(_LOGO_PATH).resize((32, 32))
                self._icon = ImageTk.PhotoImage(img)
                self.iconphoto(True, self._icon)
        except Exception:
            pass

    # ── Layout ─────────────────────────────────────────────────────────────────

    def _build_layout(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main_area()

    # ── Sidebar ────────────────────────────────────────────────────────────────

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=300, fg_color=BG_SIDEBAR, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        # row 0 = logo, row 1 = tabs, row 2 = panel container (expands)
        sidebar.grid_rowconfigure(2, weight=1)

        self._build_logo_header(sidebar)
        self._build_mode_tabs(sidebar)
        self._build_panel_container(sidebar)

    def _build_logo_header(self, parent):
        header = ctk.CTkFrame(parent, fg_color="#050f05", corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        # Logo image
        try:
            from PIL import Image
            if os.path.exists(_LOGO_PATH):
                img = Image.open(_LOGO_PATH).resize((58, 58), Image.LANCZOS)
                self._logo_ctk = ctk.CTkImage(img, size=(58, 58))
                ctk.CTkLabel(header, image=self._logo_ctk, text="").grid(
                    row=0, column=0, rowspan=2, padx=(10, 8), pady=8
                )
        except Exception:
            pass

        ctk.CTkLabel(
            header, text="VIDO",
            font=ctk.CTkFont("Consolas", 16, "bold"),
            text_color="white", anchor="w"
        ).grid(row=0, column=1, sticky="sw", pady=(10, 0))

        ctk.CTkLabel(
            header, text="SCRAPPEUR",
            font=ctk.CTkFont("Consolas", 18, "bold"),
            text_color=GREEN, anchor="w"
        ).grid(row=1, column=1, sticky="nw", pady=(0, 0))

        ctk.CTkLabel(
            header, text="< CREER >  ─  v3.0",
            font=ctk.CTkFont("Consolas", 9),
            text_color=TEXT2, anchor="w"
        ).grid(row=2, column=1, sticky="w", pady=(0, 8))

        # Séparateur sous le header pour éviter de chevaucher le logo.
        ctk.CTkFrame(header, height=2, fg_color=GREEN).grid(
            row=3, column=0, columnspan=2, sticky="ew", padx=0, pady=(0, 0)
        )

    def _build_mode_tabs(self, parent):
        tabs = ctk.CTkFrame(parent, fg_color="#050d05", corner_radius=0)
        tabs.grid(row=1, column=0, sticky="ew")
        tabs.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tabs, text="MODE",
            font=ctk.CTkFont("Consolas", 9, "bold"),
            text_color=TEXT2, anchor="w"
        ).grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

        for i, (key, label) in enumerate(MODES):
            btn = ctk.CTkButton(
                tabs,
                text=label,
                fg_color=BG_TAB_OFF,
                hover_color=BG_TAB_ON,
                text_color=TEXT2,
                anchor="w",
                corner_radius=6,
                height=40,
                font=ctk.CTkFont("Consolas", 12, "bold"),
                border_width=1,
                border_color=BG_TAB_OFF,
                command=lambda k=key: self._switch_mode(k),
            )
            btn.grid(row=i + 1, column=0, padx=10, pady=3, sticky="ew")
            self._tab_buttons[key] = btn

        ctk.CTkFrame(tabs, height=1, fg_color=GREEN_DIM).grid(
            row=len(MODES) + 1, column=0, sticky="ew", padx=8, pady=(8, 0)
        )

    def _build_panel_container(self, parent):
        container = ctk.CTkFrame(parent, fg_color=BG_SIDEBAR, corner_radius=0)
        container.grid(row=2, column=0, sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        callbacks = dict(
            on_log     = lambda m, l: self.log_queue.put((m, l)),
            on_stats   = lambda s:    self.stats_queue.put(s),
            on_running = self._set_running,
        )

        self._panels["web"]     = WebScraperPanel(container, **callbacks)
        self._panels["youtube"] = YoutubePanel(container, **callbacks)

        for panel in self._panels.values():
            panel.grid(row=0, column=0, sticky="nsew")

        self._switch_mode("web")

    # ── Zone principale ────────────────────────────────────────────────────────

    def _build_main_area(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=10)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        self._build_stats_row(main)
        self._build_console(main)
        self._build_progress_bar(main)

    def _build_stats_row(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.stat_labels: dict[str, ctk.CTkLabel] = {}

        cards = [
            ("pages",  "Pages visitées",       "0",   "#0b1e38"),
            ("files",  "Fichiers / Vidéos",    "0",   "#0b2e16"),
            ("failed", "Erreurs",              "0",   "#2e0b0b"),
            ("time",   "Temps écoulé",         "0s",  "#1a1030"),
        ]

        for i, (key, label, default, bg) in enumerate(cards):
            card = ctk.CTkFrame(row, fg_color=bg, corner_radius=10)
            card.grid(row=0, column=i, padx=4, pady=2, sticky="ew")

            val = ctk.CTkLabel(
                card, text=default,
                font=ctk.CTkFont("Consolas", 26, "bold"),
                text_color=GREEN if key != "failed" else RED
            )
            val.pack(pady=(10, 2))

            ctk.CTkLabel(
                card, text=label,
                font=ctk.CTkFont("Consolas", 10),
                text_color=TEXT2
            ).pack(pady=(0, 10))

            self.stat_labels[key] = val

    def _build_console(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=BG_CARD, corner_radius=10)
        frame.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        # En-tête
        hdr = ctk.CTkFrame(frame, fg_color="transparent")
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(6, 2))
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hdr, text="> CONSOLE",
            font=ctk.CTkFont("Consolas", 12, "bold"),
            text_color=GREEN
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            hdr, text="Effacer", width=70, height=24,
            fg_color=GREEN_DIM, hover_color=GREEN_HV,
            font=ctk.CTkFont("Consolas", 10), text_color=TEXT,
            command=self._clear_console
        ).grid(row=0, column=1)

        # Texte
        self.console = tk.Text(
            frame,
            bg=CONSOLE_BG, fg=TEXT,
            font=("Consolas", 11),
            wrap="word", state="disabled",
            relief="flat", padx=12, pady=6,
            selectbackground="#264f78",
            insertbackground=GREEN,
            cursor="arrow"
        )
        self.console.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(2, 8))

        self.console.tag_configure("timestamp", foreground="#1a4a1a")
        self.console.tag_configure("info",      foreground=TEXT)
        self.console.tag_configure("success",   foreground=GREEN)
        self.console.tag_configure("warning",   foreground=YELLOW)
        self.console.tag_configure("error",     foreground=RED)

        scrollbar = ctk.CTkScrollbar(frame, command=self.console.yview,
                                     button_color=GREEN_DIM, button_hover_color=GREEN_HV)
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 6), pady=(2, 8))
        self.console.configure(yscrollcommand=scrollbar.set)

    def _build_progress_bar(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=2, column=0, sticky="ew")
        frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(
            frame, height=8, corner_radius=4,
            fg_color="#0a180a", progress_color=GREEN
        )
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.progress_bar.set(0)

        self.status_label = ctk.CTkLabel(
            frame, text="Prêt", width=90,
            font=ctk.CTkFont("Consolas", 10),
            text_color=TEXT2
        )
        self.status_label.grid(row=0, column=1)

    # ── Mode switching ─────────────────────────────────────────────────────────

    def _switch_mode(self, mode_key: str):
        for key, btn in self._tab_buttons.items():
            if key == mode_key:
                btn.configure(
                    fg_color=BG_TAB_ON,
                    border_color=GREEN,
                    text_color=GREEN
                )
            else:
                btn.configure(
                    fg_color=BG_TAB_OFF,
                    border_color=BG_TAB_OFF,
                    text_color=TEXT2
                )

        for key, panel in self._panels.items():
            if key == mode_key:
                panel.tkraise()

        self._current_mode = mode_key

    # ── État running / timer ───────────────────────────────────────────────────

    def _set_running(self, running: bool):
        self._is_running = running
        if running:
            self._start_time = time.time()
            self.progress_bar.configure(mode="indeterminate")
            self.progress_bar.start()
            self.status_label.configure(text="En cours…", text_color=GREEN)
            self._tick_timer()
        else:
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate")
            self.progress_bar.set(1.0)
            self.status_label.configure(text="Terminé ✓", text_color=GREEN)

    def _tick_timer(self):
        if not self._is_running or self._start_time is None:
            return
        elapsed = int(time.time() - self._start_time)
        h, rem = divmod(elapsed, 3600)
        m, s   = divmod(rem, 60)
        if h:
            txt = f"{h}h {m:02d}m {s:02d}s"
        elif m:
            txt = f"{m}m {s:02d}s"
        else:
            txt = f"{s}s"
        self.stat_labels["time"].configure(text=txt)
        self.after(1000, self._tick_timer)

    # ── Polling queues ─────────────────────────────────────────────────────────

    def _poll_queues(self):
        try:
            while True:
                msg, level = self.log_queue.get_nowait()
                self._log(msg, level)
        except queue.Empty:
            pass

        try:
            while True:
                stats = self.stats_queue.get_nowait()
                if "pages_visited"   in stats:
                    self.stat_labels["pages"].configure(text=str(stats["pages_visited"]))
                if "files_downloaded" in stats:
                    self.stat_labels["files"].configure(text=str(stats["files_downloaded"]))
                if "failed"           in stats:
                    self.stat_labels["failed"].configure(text=str(stats["failed"]))
        except queue.Empty:
            pass

        self.after(100, self._poll_queues)

    # ── Console ────────────────────────────────────────────────────────────────

    def _log(self, message: str, level: str = "info"):
        prefixes = {
            "info"     : "  ",
            "success"  : "✓ ",
            "warning"  : "⚠ ",
            "error"    : "✗ ",
            "timestamp": "",
        }
        ts     = datetime.datetime.now().strftime("%H:%M:%S")
        prefix = prefixes.get(level, "  ")

        self.console.configure(state="normal")
        if level == "timestamp":
            self.console.insert("end", f"{message}\n", "timestamp")
        else:
            self.console.insert("end", f"[{ts}] ", "timestamp")
            self.console.insert("end", f"{prefix}{message}\n", level)
        self.console.see("end")
        self.console.configure(state="disabled")

    def _clear_console(self):
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")
