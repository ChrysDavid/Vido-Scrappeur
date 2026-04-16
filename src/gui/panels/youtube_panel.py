import os
import threading
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog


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

FORMATS = {
    "Meilleure qualité"  : "bestvideo+bestaudio/best",
    "1080p"              : "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
    "720p"               : "bestvideo[height<=720]+bestaudio/best[height<=720]",
    "480p"               : "bestvideo[height<=480]+bestaudio/best[height<=480]",
    "Audio seulement (MP3)": "bestaudio/best",
}


class YoutubePanel(ctk.CTkScrollableFrame):
    """Panel de téléchargement YouTube via yt-dlp."""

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
        self.on_running = on_running

        self._thread    = None
        self._cancelled = threading.Event()
        self._dl_count  = 0
        self._err_count = 0

        self.grid_columnconfigure(0, weight=1)
        self._build()

    # ── Construction UI ────────────────────────────────────────────────────────

    def _build(self):
        row = 0

        # ---- URL ----
        self._label(self, "URL YOUTUBE", row); row += 1
        self.url_entry = ctk.CTkEntry(
            self, placeholder_text="https://www.youtube.com/watch?v=...",
            height=36, font=ctk.CTkFont("Consolas", 12),
            fg_color="#050e05", border_color=GREEN_DIM, text_color=TEXT
        )
        self.url_entry.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew"); row += 1

        # ---- Type ----
        self._label(self, "TYPE DE TÉLÉCHARGEMENT", row); row += 1
        self.type_var = ctk.StringVar(value="video")

        type_frame = ctk.CTkFrame(self, fg_color="transparent")
        type_frame.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="w"); row += 1

        for val, lbl, desc in [
            ("video",    "📹 Vidéo unique",   "Télécharge une seule vidéo"),
            ("playlist", "📋 Playlist",       "Télécharge toute une playlist"),
            ("audio",    "🎵 Audio (MP3)",    "Extrait l'audio seulement"),
        ]:
            rb = ctk.CTkRadioButton(
                type_frame, text=lbl, variable=self.type_var, value=val,
                font=ctk.CTkFont("Consolas", 12),
                fg_color=GREEN, hover_color=GREEN_HV,
                border_color=GREEN_DIM, text_color=TEXT
            )
            rb.pack(anchor="w", pady=2)

        # ---- Qualité ----
        self._label(self, "QUALITÉ / FORMAT", row); row += 1
        self.quality_var = ctk.StringVar(value="Meilleure qualité")
        self.quality_menu = ctk.CTkOptionMenu(
            self,
            values=list(FORMATS.keys()),
            variable=self.quality_var,
            fg_color=GREEN_DIM,
            button_color=GREEN_DIM,
            button_hover_color=GREEN_HV,
            dropdown_fg_color="#0d180d",
            dropdown_hover_color=GREEN_DIM,
            text_color=TEXT,
            font=ctk.CTkFont("Consolas", 12),
            height=34,
        )
        self.quality_menu.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew"); row += 1

        # Hide quality selector when audio mode is selected
        self.type_var.trace_add("write", self._on_type_change)

        # ---- Dossier de sortie ----
        self._label(self, "DOSSIER DE SORTIE", row); row += 1

        folder_frame = ctk.CTkFrame(self, fg_color="transparent")
        folder_frame.grid(row=row, column=0, padx=14, pady=(2, 10), sticky="ew")
        folder_frame.grid_columnconfigure(0, weight=1); row += 1

        self.folder_var = tk.StringVar(value="downloads")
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

        # ---- Séparateur ----
        ctk.CTkFrame(self, height=1, fg_color=GREEN_DIM).grid(
            row=row, column=0, sticky="ew", padx=12, pady=10
        ); row += 1

        # ---- Info yt-dlp ----
        self._yt_dlp_status_label = ctk.CTkLabel(
            self, text="",
            font=ctk.CTkFont("Consolas", 10), text_color=TEXT2
        )
        self._yt_dlp_status_label.grid(row=row, column=0, padx=14, pady=(0, 6), sticky="w"); row += 1
        self._check_yt_dlp()

        # ---- Boutons ----
        self.start_btn = ctk.CTkButton(
            self, text="⬇  TÉLÉCHARGER",
            fg_color="#1a4a1a", hover_color="#0f3f0f",
            height=42, font=ctk.CTkFont("Consolas", 13, "bold"),
            text_color=GREEN, border_color=GREEN, border_width=1,
            command=self.start
        )
        self.start_btn.grid(row=row, column=0, padx=14, pady=(0, 6), sticky="ew"); row += 1

        self.stop_btn = ctk.CTkButton(
            self, text="⏹  ANNULER",
            fg_color="#3a1010", hover_color="#4a0808",
            height=42, font=ctk.CTkFont("Consolas", 13, "bold"),
            text_color=RED, border_color=RED, border_width=1,
            state="disabled",
            command=self.stop
        )
        self.stop_btn.grid(row=row, column=0, padx=14, pady=(0, 14), sticky="ew")

    # ── Helpers UI ─────────────────────────────────────────────────────────────

    def _label(self, parent, text: str, row: int):
        ctk.CTkLabel(
            parent, text=text,
            font=ctk.CTkFont("Consolas", 10, "bold"),
            text_color=TEXT2, anchor="w"
        ).grid(row=row, column=0, padx=14, pady=(10, 0), sticky="w")

    def _on_type_change(self, *_):
        t = self.type_var.get()
        if t == "audio":
            self.quality_var.set("Audio seulement (MP3)")
            self.quality_menu.configure(state="disabled")
        else:
            if self.quality_var.get() == "Audio seulement (MP3)":
                self.quality_var.set("Meilleure qualité")
            self.quality_menu.configure(state="normal")

    def _browse_folder(self):
        folder = filedialog.askdirectory(title="Dossier de téléchargement")
        if folder:
            self.folder_var.set(folder)

    def _check_yt_dlp(self):
        try:
            import yt_dlp
            self._yt_dlp_status_label.configure(
                text=f"yt-dlp {yt_dlp.version.__version__} disponible",
                text_color=GREEN
            )
        except ImportError:
            self._yt_dlp_status_label.configure(
                text="yt-dlp non installé  —  pip install yt-dlp",
                text_color=RED
            )
            self.start_btn.configure(state="disabled")

    # ── Logique téléchargement ─────────────────────────────────────────────────

    def start(self):
        url = self.url_entry.get().strip()
        if not url:
            self.on_log("URL manquante.", "error")
            return

        try:
            import yt_dlp
        except ImportError:
            self.on_log("yt-dlp non installé. Exécute : pip install yt-dlp", "error")
            return

        dl_type     = self.type_var.get()
        quality_key = self.quality_var.get()
        fmt         = FORMATS.get(quality_key, "bestvideo+bestaudio/best")
        output_dir  = self.folder_var.get().strip() or "downloads"
        os.makedirs(output_dir, exist_ok=True)

        self._cancelled.clear()
        self._dl_count  = 0
        self._err_count = 0

        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.on_running(True)

        self.on_log("─" * 56, "timestamp")
        self.on_log(f"URL     : {url}", "info")
        self.on_log(f"Type    : {dl_type} | Qualité : {quality_key}", "info")
        self.on_log(f"Sortie  : {os.path.abspath(output_dir)}", "info")
        self.on_log("─" * 56, "timestamp")

        self._thread = threading.Thread(
            target=self._run, args=(url, dl_type, fmt, output_dir), daemon=True
        )
        self._thread.start()

    def _run(self, url: str, dl_type: str, fmt: str, output_dir: str):
        try:
            import yt_dlp

            is_audio   = dl_type == "audio"
            is_playlist = dl_type == "playlist"

            if is_playlist:
                outtmpl = os.path.join(output_dir, "%(playlist_title)s", "%(title)s.%(ext)s")
            else:
                outtmpl = os.path.join(output_dir, "%(title)s.%(ext)s")

            ydl_opts = {
                "format"     : "bestaudio/best" if is_audio else fmt,
                "outtmpl"    : outtmpl,
                "noplaylist" : not is_playlist,
                "progress_hooks": [self._progress_hook],
                "quiet"      : True,
                "no_warnings": True,
            }

            if is_audio:
                ydl_opts["postprocessors"] = [{
                    "key"            : "FFmpegExtractAudio",
                    "preferredcodec" : "mp3",
                    "preferredquality": "192",
                }]

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

        except Exception as e:
            if not self._cancelled.is_set():
                self.on_log(f"Erreur : {e}", "error")
                self._err_count += 1
        finally:
            self.after(0, self._on_done)

    def _progress_hook(self, d: dict):
        if self._cancelled.is_set():
            raise Exception("Annulé par l'utilisateur")

        status = d.get("status")
        if status == "downloading":
            pct   = d.get("_percent_str", "?").strip()
            speed = d.get("_speed_str", "?").strip()
            eta   = d.get("_eta_str", "?").strip()
            fname = os.path.basename(d.get("filename", ""))[:40]
            self.on_log(f"{fname}  {pct}  {speed}  ETA {eta}", "info")

        elif status == "finished":
            fname = os.path.basename(d.get("filename", ""))
            self.on_log(f"Terminé : {fname}", "success")
            self._dl_count += 1
            self.on_stats({"files_downloaded": self._dl_count, "failed": self._err_count})

    def _on_done(self):
        self.on_running(False)
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if not self._cancelled.is_set():
            self.on_log(
                f"Téléchargement terminé — {self._dl_count} fichier(s), {self._err_count} erreur(s).",
                "success"
            )
        self.on_log("─" * 56, "timestamp")

    def stop(self):
        self._cancelled.set()
        self.on_log("Annulation en cours…", "warning")
        self.stop_btn.configure(state="disabled")
