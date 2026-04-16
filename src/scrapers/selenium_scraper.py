import os
import hashlib
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urldefrag, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

from .base import BaseScraper


class SeleniumScraper(BaseScraper):
    """
    Scraper basé sur Selenium (Chrome headless).
    Rend le JavaScript avant d'extraire le contenu.
    Organise les ressources dans des sous-dossiers css/, js/, images/, fonts/.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.driver = None
        self._css_folder = os.path.join(self.output_folder, "css")
        self._js_folder = os.path.join(self.output_folder, "js")
        self._img_folder = os.path.join(self.output_folder, "images")
        self._fonts_folder = os.path.join(self.output_folder, "fonts")

    # ------------------------------------------------------------------
    # Initialisation du navigateur (lazy)
    # ------------------------------------------------------------------

    def _init_driver(self) -> None:
        self.log("Initialisation du navigateur Chrome…", "info")
        options = Options()
        options.add_argument("--headless")
        options.add_argument("--ignore-certificate-errors")
        options.add_argument("--ignore-ssl-errors")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--log-level=3")
        # Ne pas attendre toutes les ressources réseau — le DOM suffit
        options.page_load_strategy = "eager"

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)
        self.log("Chrome prêt.", "success")

    # ------------------------------------------------------------------
    # Scraping principal
    # ------------------------------------------------------------------

    def scrape(self, url: str, depth: int = 0) -> None:
        if self.stop_event.is_set():
            return

        if self.driver is None:
            self._init_driver()

        url = urldefrag(url)[0]

        if url in self.visited_urls:
            return

        if self.max_depth is not None and depth > self.max_depth:
            return

        with self.cache_lock:
            if url in self.failed_urls:
                return

        self.log(f"[{depth}] Scraping : {url}", "info")

        try:
            self.driver.set_page_load_timeout(self.timeout)
            self.driver.get(url)
        except Exception:
            # Timeout partiel : le DOM est souvent déjà disponible malgré l'erreur
            pass

        try:
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
        except Exception as e:
            self.log(f"Erreur chargement : {url} — {e}", "error")
            with self.cache_lock:
                self.failed_urls.add(url)
                self.stats["failed"] += 1
            self.update_stats()
            return

        self.visited_urls.add(url)
        self.stats["pages_visited"] += 1
        self.update_stats()

        soup = BeautifulSoup(self.driver.page_source, "html.parser")

        # Extraire les styles/scripts inline dans des fichiers séparés
        self._extract_inline_styles(soup)
        self._extract_inline_scripts(soup)

        # Télécharger les ressources externes et mettre à jour le soup
        self._process_resources(soup, url)

        # Sauvegarder le HTML modifié
        self._save_html(url, soup)

        # Scraping récursif
        for a_tag in soup.find_all("a", href=True):
            if self.stop_event.is_set():
                break

            next_url = urldefrag(urljoin(url, a_tag["href"]))[0]
            parsed_next = urlparse(next_url)

            if (
                self.is_internal_link(next_url, url)
                and next_url not in self.visited_urls
                and (
                    parsed_next.path.endswith(".html")
                    or parsed_next.path in ("", "/")
                    or parsed_next.path.endswith("/")
                )
            ):
                self.scrape(next_url, depth + 1)

        self.save_cache()

    # ------------------------------------------------------------------
    # Extraction inline
    # ------------------------------------------------------------------

    def _extract_inline_styles(self, soup: BeautifulSoup) -> None:
        os.makedirs(self._css_folder, exist_ok=True)
        for style_tag in soup.find_all("style"):
            if style_tag.string:
                fname = self._hash_name(style_tag.string, ".css")
                path = os.path.join(self._css_folder, fname)
                if not os.path.exists(path):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(style_tag.string)
                new_link = soup.new_tag("link", rel="stylesheet", href=f"css/{fname}")
                style_tag.replace_with(new_link)

    def _extract_inline_scripts(self, soup: BeautifulSoup) -> None:
        os.makedirs(self._js_folder, exist_ok=True)
        for script_tag in soup.find_all("script", string=True):
            if script_tag.string and not script_tag.get("src"):
                fname = self._hash_name(script_tag.string, ".js")
                path = os.path.join(self._js_folder, fname)
                if not os.path.exists(path):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(script_tag.string)
                new_script = soup.new_tag("script", src=f"js/{fname}")
                script_tag.replace_with(new_script)

    # ------------------------------------------------------------------
    # Ressources externes
    # ------------------------------------------------------------------

    def _process_resources(self, soup: BeautifulSoup, base_url: str) -> None:
        tasks: list[tuple] = []  # (tag_type, element, url, folder)

        # CSS
        for link in soup.find_all("link", href=True):
            href = link.get("href", "")
            url = urldefrag(urljoin(base_url, href))[0]
            if ".css" in href:
                tasks.append(("link", link, url, self._css_folder))
            elif any(ext in href for ext in [".woff", ".woff2", ".ttf", ".eot", ".otf"]):
                tasks.append(("link", link, url, self._fonts_folder))

        # JavaScript
        for script in soup.find_all("script", src=True):
            url = urldefrag(urljoin(base_url, script["src"]))[0]
            if url and ".js" in url:
                tasks.append(("script", script, url, self._js_folder))

        # Images (<img src>)
        for img in soup.find_all("img", src=True):
            url = urldefrag(urljoin(base_url, img["src"]))[0]
            if url and not url.startswith("data:"):
                tasks.append(("img", img, url, self._img_folder))

        # <source> tags (picture, video, audio)
        for source in soup.find_all("source", src=True):
            url = urldefrag(urljoin(base_url, source["src"]))[0]
            if url and not url.startswith("data:"):
                tasks.append(("source", source, url, self._img_folder))

        # data-src (lazy loading)
        for tag in soup.find_all(attrs={"data-src": True}):
            url = urldefrag(urljoin(base_url, tag["data-src"]))[0]
            if url and not url.startswith("data:"):
                tasks.append(("data-src", tag, url, self._img_folder))

        if not tasks:
            return

        # Créer les dossiers cibles
        for folder in {t[3] for t in tasks}:
            os.makedirs(folder, exist_ok=True)

        self.log(f"  {len(tasks)} ressources à télécharger…", "info")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._download_to_folder, url, folder): (tag_type, element, url)
                for tag_type, element, url, folder in tasks
                if not self.stop_event.is_set()
            }

            for future in as_completed(futures):
                if self.stop_event.is_set():
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                try:
                    local_path = future.result()
                    tag_type, element, _ = futures[future]
                    if local_path:
                        if tag_type == "link":
                            element["href"] = local_path
                        elif tag_type in ("script", "img", "source"):
                            element["src"] = local_path
                        elif tag_type == "data-src":
                            element["data-src"] = local_path
                            element["src"] = local_path
                except Exception:
                    pass

        # Gérer srcset après le téléchargement parallèle
        for tag in soup.find_all(attrs={"srcset": True}):
            self._rewrite_srcset(tag, base_url)

    def _download_to_folder(self, url: str, folder: str) -> str | None:
        """Télécharge un fichier dans un dossier spécifique."""
        try:
            url = urldefrag(url)[0]
            if not url or url.startswith(("javascript:", "mailto:", "data:")):
                return None

            with self.cache_lock:
                if url in self.failed_urls:
                    return None

            parsed = urlparse(url)
            file_name = os.path.basename(parsed.path)

            # Si pas d'extension, détecter via HEAD
            if not file_name or "." not in file_name:
                file_name = self._detect_filename_from_head(url)
                if not file_name:
                    return None

            local_path = os.path.join(folder, file_name)

            if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
                with self.cache_lock:
                    self.downloaded_files.add(url)
                return os.path.relpath(local_path, self.output_folder).replace("\\", "/")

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
                return os.path.relpath(local_path, self.output_folder).replace("\\", "/")

            if response.status_code == 404:
                with self.cache_lock:
                    self.failed_urls.add(url)
                    self.stats["failed"] += 1
                self.update_stats()

        except Exception:
            pass

        return None

    def _detect_filename_from_head(self, url: str) -> str | None:
        """Détecte le nom de fichier via Content-Type pour les URLs sans extension."""
        _EXT_MAP = {
            "text/css": ".css",
            "application/javascript": ".js",
            "text/javascript": ".js",
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/gif": ".gif",
            "image/svg+xml": ".svg",
            "image/webp": ".webp",
            "image/x-icon": ".ico",
            "font/woff": ".woff",
            "font/woff2": ".woff2",
            "font/ttf": ".ttf",
        }
        try:
            resp = self.session.head(url, timeout=5, allow_redirects=True)
            ct = resp.headers.get("content-type", "").lower().split(";")[0].strip()
            ext = _EXT_MAP.get(ct)
            if ext:
                return hashlib.md5(url.encode()).hexdigest()[:8] + ext
        except Exception:
            pass
        return None

    def _rewrite_srcset(self, tag, base_url: str) -> None:
        """Télécharge les images du srcset et réécrit l'attribut avec les chemins locaux."""
        os.makedirs(self._img_folder, exist_ok=True)
        new_parts = []
        for item in tag["srcset"].split(","):
            item = item.strip()
            if not item:
                continue
            pieces = item.split()
            src = pieces[0]
            descriptor = " ".join(pieces[1:])
            res_url = urldefrag(urljoin(base_url, src))[0]
            if res_url and not res_url.startswith("data:"):
                local_path = self._download_to_folder(res_url, self._img_folder)
                if local_path:
                    src = local_path
            new_parts.append(f"{src} {descriptor}".strip())
        tag["srcset"] = ", ".join(new_parts)

    # ------------------------------------------------------------------
    # Sauvegarde HTML
    # ------------------------------------------------------------------

    def _save_html(self, url: str, soup: BeautifulSoup) -> None:
        try:
            parsed = urlparse(url)
            path = parsed.path.strip("/")

            if not path:
                page_name = "index.html"
            else:
                page_name = path.replace("/", "_")
                if not page_name.endswith(".html"):
                    page_name += ".html"

            html_path = os.path.join(self.output_folder, page_name)

            with open(html_path, "w", encoding="utf-8") as f:
                f.write(soup.prettify())

            with self.cache_lock:
                self.downloaded_files.add(url)
                self.stats["files_downloaded"] += 1

            self.update_stats()
            self.log(f"  HTML sauvegardé : {page_name}", "success")

        except Exception as e:
            self.log(f"  Erreur sauvegarde HTML : {e}", "error")

    # ------------------------------------------------------------------
    # Utilitaires
    # ------------------------------------------------------------------

    @staticmethod
    def _hash_name(content: str, extension: str) -> str:
        if isinstance(content, str):
            content = content.encode()
        return hashlib.md5(content).hexdigest()[:10] + extension

    def cleanup(self) -> None:
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
            self.log("Navigateur fermé.", "info")
