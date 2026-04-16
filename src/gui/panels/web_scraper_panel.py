import os
import re
import time
import threading
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog
from urllib.parse import urlparse


# ── Palette ────────────────────────────────────────────────────────────────────
BG       = "#0a100a"
BG_CARD  = "#0d180d"
GREEN    = "#00e832"
GREEN_DIM= "#1a4a20"
GREEN_HV = "#00b828"
TEXT     = "#c8e8c8"
TEXT2    = "#3d7a3d"
RED      = "#f85149"
YELLOW   = "#d29922"
# ───────────────────────────────────────────────────────────────────────────────


class WebScraperPanel(ctk.CTkScrollableFrame):
    """Panel de configuration et contrôle du Web Scraper."""

    def __init__(self, parent, on_log, on_stats, on_running):
        super().__init__(
            parent,
            fg_color=BG,
            corner_radius=0,
            scrollbar_button_color=GREEN_DIM,
            scrollbar_button_hover_color=GREEN_HV,
        )
        self.on_log     = on_log
        self.on_stats   = on_stats
        self.on_running = on_running   # callback(bool)

        self.scraper         = None
        self.scraper_thread  = None
        self._current_output = "output"

        self.grid_columnconfigure(0, weight=1)
        self._build()

    # ── Construction UI ────────────────────────────────────────────────────────

    def _build(self):
        row = 0

        # ---- URL ----
        self._label(self, "URL CIBLE", row); row += 1
        self.url_entry = ctk.CTkEntry(
            self, placeholder_text="https://exemple.com",
            height=36, font=ctk.CTkFont("Consolas", 12),
            fg_color="#050e05", border_color=GREEN_DIM,
            text_color=TEXT
        )
        self.url_entry.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew"); row += 1

        # ---- Moteur ----
        self._label(self, "MOTEUR", row); row += 1
        self.engine_var = ctk.StringVar(value="requests")

        eng_frame = ctk.CTkFrame(self, fg_color="transparent")
        eng_frame.grid(row=row, column=0, padx=14, pady=(2, 2), sticky="w"); row += 1

        for val, lbl in [("requests", "Requests + BeautifulSoup"), ("selenium", "Selenium  (JavaScript)")]:
            ctk.CTkRadioButton(
                eng_frame, text=lbl, variable=self.engine_var, value=val,
                font=ctk.CTkFont("Consolas", 12),
                fg_color=GREEN, hover_color=GREEN_HV,
                border_color=GREEN_DIM, text_color=TEXT
            ).pack(anchor="w", pady=2)

        self.engine_badge = ctk.CTkLabel(
            eng_frame, text="Rapide · Sites statiques",
            font=ctk.CTkFont("Consolas", 10), text_color=TEXT2
        )
        self.engine_badge.pack(anchor="w", pady=(2, 4))
        self.engine_var.trace_add("write", self._on_engine_change)

        # ---- Dossier de sortie ----
        self._label(self, "DOSSIER DE SORTIE", row); row += 1

        folder_frame = ctk.CTkFrame(self, fg_color="transparent")
        folder_frame.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew")
        folder_frame.grid_columnconfigure(0, weight=1); row += 1

        self.folder_var = tk.StringVar(value="output")
        ctk.CTkEntry(
            folder_frame, textvariable=self.folder_var, height=34,
            font=ctk.CTkFont("Consolas", 11),
            fg_color="#050e05", border_color=GREEN_DIM, text_color=TEXT
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(
            folder_frame, text="…", width=40, height=34,
            fg_color=GREEN_DIM, hover_color=GREEN_HV, text_color=TEXT,
            command=self._browse_folder
        ).grid(row=0, column=1)

        # ---- Workers ----
        self._label(self, "THREADS PARALLÈLES", row); row += 1

        w_frame = ctk.CTkFrame(self, fg_color="transparent")
        w_frame.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew")
        w_frame.grid_columnconfigure(0, weight=1); row += 1

        self.workers_var = tk.IntVar(value=20)
        self.workers_label = ctk.CTkLabel(
            w_frame, text="20", width=32,
            font=ctk.CTkFont("Consolas", 13, "bold"), text_color=GREEN
        )
        self.workers_label.grid(row=0, column=1, padx=(8, 0))
        ctk.CTkSlider(
            w_frame, from_=1, to=50, number_of_steps=49,
            variable=self.workers_var,
            button_color=GREEN, button_hover_color=GREEN_HV,
            progress_color=GREEN_DIM,
            command=lambda v: self.workers_label.configure(text=str(int(v)))
        ).grid(row=0, column=0, sticky="ew")

        # ---- Timeout / Profondeur ----
        params = ctk.CTkFrame(self, fg_color="transparent")
        params.grid(row=row, column=0, padx=14, pady=(0, 10), sticky="ew")
        params.grid_columnconfigure((0, 1), weight=1); row += 1

        for col, lbl, attr, default, ph in [
            (0, "TIMEOUT (s)",      "timeout_entry", "15",  ""),
            (1, "PROFONDEUR MAX",   "depth_entry",   "0",   "0=illimité"),
        ]:
            ctk.CTkLabel(params, text=lbl, font=ctk.CTkFont("Consolas", 10, "bold"),
                         text_color=TEXT2).grid(row=0, column=col, sticky="w", padx=(0 if col else 0, 6), pady=(0, 2))
            e = ctk.CTkEntry(params, height=32, placeholder_text=ph,
                             font=ctk.CTkFont("Consolas", 11),
                             fg_color="#050e05", border_color=GREEN_DIM, text_color=TEXT)
            e.insert(0, default)
            e.grid(row=1, column=col, sticky="ew", padx=(0, 6) if col == 0 else 0)
            setattr(self, attr, e)

        # ---- Séparateur ----
        ctk.CTkFrame(self, height=1, fg_color=GREEN_DIM).grid(
            row=row, column=0, sticky="ew", padx=12, pady=8
        ); row += 1

        # ---- Boutons ----
        self.start_btn = ctk.CTkButton(
            self, text="▶  DÉMARRER",
            fg_color="#1a4a1a", hover_color="#0f3f0f",
            height=42, font=ctk.CTkFont("Consolas", 13, "bold"),
            text_color=GREEN, border_color=GREEN, border_width=1,
            command=self.start
        )
        self.start_btn.grid(row=row, column=0, padx=14, pady=(0, 6), sticky="ew"); row += 1

        self.stop_btn = ctk.CTkButton(
            self, text="⏹  ARRÊTER",
            fg_color="#3a1010", hover_color="#4a0808",
            height=42, font=ctk.CTkFont("Consolas", 13, "bold"),
            text_color=RED, border_color=RED, border_width=1,
            state="disabled",
            command=self.stop
        )
        self.stop_btn.grid(row=row, column=0, padx=14, pady=(0, 14), sticky="ew"); row += 1

        # ---- Cache ----
        ctk.CTkButton(
            self, text="Vider le cache",
            fg_color="#111811", hover_color="#1a221a",
            height=28, font=ctk.CTkFont("Consolas", 10),
            text_color=TEXT2,
            command=self._clear_cache
        ).grid(row=row, column=0, padx=14, pady=(0, 14), sticky="ew")

    # ── Helpers UI ─────────────────────────────────────────────────────────────

    def _label(self, parent, text: str, row: int):
        ctk.CTkLabel(
            parent, text=text,
            font=ctk.CTkFont("Consolas", 10, "bold"),
            text_color=TEXT2, anchor="w"
        ).grid(row=row, column=0, padx=14, pady=(10, 0), sticky="w")

    def _on_engine_change(self, *_):
        if self.engine_var.get() == "requests":
            self.engine_badge.configure(text="Rapide · Sites statiques")
        else:
            self.engine_badge.configure(text="Lent · Sites avec JavaScript")

    def _browse_folder(self):
        folder = filedialog.askdirectory(title="Dossier de sortie")
        if folder:
            self.folder_var.set(folder)

    # ── Logique scraping ───────────────────────────────────────────────────────

    @staticmethod
    def _site_folder_name(url: str) -> str:
        parsed = urlparse(url)
        netloc = parsed.netloc or parsed.path.split("/")[0]
        return re.sub(r"[^\w.\-]", "_", netloc) or "site"

    def start(self):
        url = self.url_entry.get().strip()
        if not url:
            self.on_log("URL manquante.", "error")
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        base_folder = self.folder_var.get().strip() or "output"
        site_name   = self._site_folder_name(url)
        output_folder = os.path.join(base_folder, site_name)
        self._current_output = output_folder

        engine     = self.engine_var.get()
        max_workers = int(self.workers_var.get())
        try:
            timeout = int(self.timeout_entry.get() or "15")
        except ValueError:
            timeout = 15
        try:
            depth_val = int(self.depth_entry.get() or "0")
            max_depth = None if depth_val == 0 else depth_val
        except ValueError:
            max_depth = None

        common = dict(
            output_folder  = output_folder,
            max_workers    = max_workers,
            timeout        = timeout,
            max_depth      = max_depth,
            log_callback   = self.on_log,
            stats_callback = self.on_stats,
        )

        if engine == "requests":
            from src.scrapers.requests_scraper import RequestsScraper
            self.scraper = RequestsScraper(**common)
        else:
            from src.scrapers.selenium_scraper import SeleniumScraper
            self.scraper = SeleniumScraper(**common)

        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.on_running(True)

        eng_label = "Requests + BS4" if engine == "requests" else "Selenium"
        self.on_log("─" * 56, "timestamp")
        self.on_log(f"URL    : {url}", "info")
        self.on_log(f"Moteur : {eng_label} | Sortie : {os.path.abspath(output_folder)}", "info")
        self.on_log(f"Workers: {max_workers} | Timeout: {timeout}s | Profondeur: {'∞' if max_depth is None else max_depth}", "info")
        self.on_log("─" * 56, "timestamp")

        self.scraper_thread = threading.Thread(
            target=self._run, args=(url,), daemon=True
        )
        self.scraper_thread.start()

    def _run(self, url: str):
        try:
            self.scraper.start(url)
        except Exception as e:
            self.on_log(f"Erreur fatale : {e}", "error")
        finally:
            self.after(0, self._on_done)

    def _on_done(self):
        if self.scraper:
            self.scraper.cleanup()
        self.on_running(False)
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.on_log("Scraping terminé.", "success")
        self.on_log("─" * 56, "timestamp")

    def stop(self):
        if self.scraper:
            self.scraper.stop()
        self.on_log("Arrêt demandé…", "warning")
        self.stop_btn.configure(state="disabled")

    def _clear_cache(self):
        if self.scraper:
            self.scraper.clear_cache()
        output = self._current_output
        for fname in ["downloaded.json", "failed.json"]:
            path = os.path.join(output, ".cache", fname)
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass
        self.on_log("Cache vidé.", "success")
