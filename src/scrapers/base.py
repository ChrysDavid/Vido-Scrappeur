import os
import json
import time
import requests
from abc import ABC, abstractmethod
from threading import Lock, Event
from urllib.parse import urlparse, urldefrag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import certifi


class BaseScraper(ABC):
    """Classe de base commune aux deux moteurs de scraping."""

    def __init__(
        self,
        output_folder: str,
        max_workers: int = 20,
        timeout: int = 15,
        max_depth: int | None = None,
        log_callback=None,
        stats_callback=None,
    ):
        self.output_folder = output_folder
        self.max_workers = max_workers
        self.timeout = timeout
        self.max_depth = max_depth
        self.log_callback = log_callback
        self.stats_callback = stats_callback

        self.visited_urls: set = set()
        self.downloaded_files: set = set()
        self.failed_urls: set = set()

        self.cache_lock = Lock()
        self.stop_event = Event()

        self.stats = {
            "pages_visited": 0,
            "files_downloaded": 0,
            "failed": 0,
            "start_time": None,
        }

        self._cache_dir = os.path.join(output_folder, ".cache")
        self._cache_file = os.path.join(self._cache_dir, "downloaded.json")
        self._failed_file = os.path.join(self._cache_dir, "failed.json")

        os.makedirs(output_folder, exist_ok=True)
        os.makedirs(self._cache_dir, exist_ok=True)

        self._load_cache()
        self.session = self._create_session()

    # ------------------------------------------------------------------
    # Logging & callbacks
    # ------------------------------------------------------------------

    def log(self, message: str, level: str = "info") -> None:
        if self.log_callback:
            self.log_callback(message, level)

    def update_stats(self) -> None:
        if self.stats_callback:
            self.stats_callback(self.stats.copy())

    # ------------------------------------------------------------------
    # Stop signal
    # ------------------------------------------------------------------

    def stop(self) -> None:
        self.stop_event.set()

    # ------------------------------------------------------------------
    # Session HTTP
    # ------------------------------------------------------------------

    def _create_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"],
        )
        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=self.max_workers,
            pool_maxsize=self.max_workers,
        )
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "*/*",
                "Accept-Encoding": "gzip, deflate",
                "Connection": "keep-alive",
            }
        )
        session.verify = certifi.where()
        return session

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------

    def _load_cache(self) -> None:
        for attr, path in [
            ("downloaded_files", self._cache_file),
            ("failed_urls", self._failed_file),
        ]:
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        setattr(self, attr, set(json.load(f)))
                except Exception:
                    pass

    def save_cache(self) -> None:
        with self.cache_lock:
            try:
                with open(self._cache_file, "w", encoding="utf-8") as f:
                    json.dump(list(self.downloaded_files), f, indent=2)
                with open(self._failed_file, "w", encoding="utf-8") as f:
                    json.dump(list(self.failed_urls), f, indent=2)
            except Exception:
                pass

    def clear_cache(self) -> None:
        with self.cache_lock:
            self.downloaded_files.clear()
            self.failed_urls.clear()
            self.visited_urls.clear()
        self.save_cache()

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def is_internal_link(self, url: str, base_url: str) -> bool:
        url = urldefrag(url)[0]
        return urlparse(url).netloc == urlparse(base_url).netloc

    def download_file(self, url: str, folder: str | None = None) -> bool:
        """Télécharge un fichier en préservant la structure de l'URL."""
        if folder is None:
            folder = self.output_folder

        try:
            url = urldefrag(url)[0]

            if not url or url.startswith(
                ("javascript:", "mailto:", "#", "data:")
            ):
                return False

            with self.cache_lock:
                if url in self.downloaded_files:
                    return True
                if url in self.failed_urls:
                    return False

            parsed = urlparse(url)
            file_path = parsed.path.lstrip("/")

            if not file_path:
                return False

            local_path = os.path.join(folder, file_path)

            # Déjà présent sur disque
            if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
                with self.cache_lock:
                    self.downloaded_files.add(url)
                return True

            parent = os.path.dirname(local_path)
            if parent:
                os.makedirs(parent, exist_ok=True)

            response = self.session.get(url, timeout=self.timeout, stream=True)

            if response.status_code == 200:
                with open(local_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)

                with self.cache_lock:
                    self.downloaded_files.add(url)
                    self.stats["files_downloaded"] += 1

                self.update_stats()
                return True

            if response.status_code == 404:
                with self.cache_lock:
                    self.failed_urls.add(url)
                    self.stats["failed"] += 1
                self.update_stats()
                return False

        except Exception:
            pass

        return False

    # ------------------------------------------------------------------
    # Entrypoints
    # ------------------------------------------------------------------

    @abstractmethod
    def scrape(self, url: str, depth: int = 0) -> None:
        """Scrape une page et ses ressources (implémenté par les sous-classes)."""

    def start(self, url: str) -> None:
        self.stop_event.clear()
        self.stats.update(
            {
                "start_time": time.time(),
                "pages_visited": 0,
                "files_downloaded": 0,
                "failed": 0,
            }
        )
        self.visited_urls.clear()

        self.log(
            f"Fichiers en cache : {len(self.downloaded_files)} | "
            f"URLs 404 ignorées : {len(self.failed_urls)}",
            "info",
        )

        try:
            self.scrape(url)
        except Exception as e:
            self.log(f"Erreur critique : {e}", "error")
        finally:
            self.save_cache()
            elapsed = time.time() - self.stats["start_time"]
            self.log(
                f"Terminé en {elapsed:.1f}s — "
                f"{self.stats['files_downloaded']} fichiers, "
                f"{self.stats['pages_visited']} pages",
                "success",
            )

    def cleanup(self) -> None:
        """Libère les ressources (override dans SeleniumScraper)."""
