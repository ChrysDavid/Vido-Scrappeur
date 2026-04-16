# Vido Scrappeur

Application desktop Python (CustomTkinter) pour:
- le web scraping (Requests/BeautifulSoup ou Selenium)
- le telechargement YouTube via yt-dlp

![Logo](assets/logo.png)

## Fonctionnalites

- Interface moderne avec panneau lateral multi-mode
- Mode Web Scraping:
  - URL cible
  - moteur Requests ou Selenium
  - nombre de threads
  - timeout et profondeur max
- Mode YouTube:
  - video, playlist, audio MP3
  - selection de qualite
- Console en temps reel + statistiques
- Barre de progression et statut d execution

## Structure du projet

```text
ScraperApp/
|- assets/
|  |- logo.png
|- output/
|- src/
|  |- gui/
|  |  |- main_window.py
|  |  |- panels/
|  |     |- web_scraper_panel.py
|  |     |- youtube_panel.py
|  |- scrapers/
|     |- base.py
|     |- requests_scraper.py
|     |- selenium_scraper.py
|- main.py
|- requirements.txt
```

## Installation

### 1) Creer et activer un environnement virtuel

Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2) Installer les dependances

```powershell
pip install -r requirements.txt
```

## Lancement

```powershell
python main.py
```

## Notes

- Selenium necessite un navigateur installe (Chrome/Edge) compatible avec le webdriver.
- Pour l audio MP3 (yt-dlp), FFmpeg peut etre requis selon votre configuration.
- Les sorties de scraping sont creees dans `output/` (ou le dossier choisi dans l interface).

## Roadmap

- Ajout de nouveaux modes (ex: TikTok)
- Export des resultats en formats additionnels
- Parametres avances par site

## Licence

Projet personnel. Ajoutez ici votre licence si vous souhaitez une publication open-source (ex: MIT).
