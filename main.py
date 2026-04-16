import os
import customtkinter as ctk


LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "logo.png")


class SplashScreen(ctk.CTk):
    """Écran de démarrage avec logo et barre de chargement."""

    def __init__(self):
        super().__init__()
        self.overrideredirect(True)   # Pas de bordure de fenêtre

        W, H = 380, 430
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2}")
        self.configure(fg_color="#000000")
        self.resizable(False, False)

        self._build()
        self.after(50, self._animate, 0.0)

    def _build(self):
        # Logo
        try:
            from PIL import Image
            if os.path.exists(LOGO_PATH):
                img = Image.open(LOGO_PATH).resize((220, 220), Image.LANCZOS)
                self._logo = ctk.CTkImage(img, size=(220, 220))
                ctk.CTkLabel(self, image=self._logo, text="").pack(pady=(30, 8))
            else:
                self._logo_placeholder()
        except ImportError:
            self._logo_placeholder()

        # Titre
        ctk.CTkLabel(
            self, text="VIDO",
            font=ctk.CTkFont("Consolas", 20, "bold"),
            text_color="white"
        ).pack()

        ctk.CTkLabel(
            self, text="SCRAPPEUR",
            font=ctk.CTkFont("Consolas", 24, "bold"),
            text_color="#00e832"
        ).pack()

        ctk.CTkLabel(
            self, text="< CREER >",
            font=ctk.CTkFont("Consolas", 11),
            text_color="#1a5a1a"
        ).pack(pady=(0, 16))

        # Barre de chargement
        self._bar = ctk.CTkProgressBar(
            self, width=260, height=5,
            fg_color="#0a0a0a",
            progress_color="#00e832",
            corner_radius=2,
        )
        self._bar.pack()
        self._bar.set(0)

        self._status = ctk.CTkLabel(
            self, text="Initialisation…",
            font=ctk.CTkFont("Consolas", 10),
            text_color="#1a4a1a"
        )
        self._status.pack(pady=(6, 0))

    def _logo_placeholder(self):
        """Affichage texte si Pillow ou logo manquant."""
        ctk.CTkLabel(
            self, text="VS",
            font=ctk.CTkFont("Consolas", 72, "bold"),
            text_color="#00e832"
        ).pack(pady=(40, 20))

    def _animate(self, val: float):
        self._bar.set(val)
        # Mise à jour du message de statut
        if val < 0.3:
            self._status.configure(text="Chargement des modules…")
        elif val < 0.6:
            self._status.configure(text="Initialisation de l'interface…")
        elif val < 0.9:
            self._status.configure(text="Vérification des dépendances…")
        else:
            self._status.configure(text="Prêt !")

        if val < 1.0:
            self.after(18, self._animate, min(val + 0.018, 1.0))
        else:
            self.after(250, self._launch)

    def _launch(self):
        self.destroy()
        from src.gui.main_window import MainWindow
        app = MainWindow()
        app.mainloop()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")
    SplashScreen().mainloop()
