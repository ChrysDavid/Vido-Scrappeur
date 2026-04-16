import os
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urldefrag, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

from .base import BaseScraper


class RequestsScraper(BaseScraper):
    """
    Scraper basé sur requests + BeautifulSoup.
    Rapide et léger. Ne rend pas le JavaScript.
    Télécharge toutes les ressources et réécrit le HTML avec des chemins locaux relatifs.
    """

    def scrape(self, url: str, depth: int = 0) -> None:
        if self.stop_event.is_set():
            return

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
            response = self.session.get(url, timeout=self.timeout)
        except Exception as e:
            self.log(f"Connexion échouée : {url} — {e}", "error")
            return

        if response.status_code != 200:
            self.log(f"HTTP {response.status_code} : {url}", "warning")
            with self.cache_lock:
                self.failed_urls.add(url)
                self.stats["failed"] += 1
            self.update_stats()
            return

        self.visited_urls.add(url)
        self.stats["pages_visited"] += 1
        self.update_stats()

        soup = BeautifulSoup(response.text, "html.parser")

        # Télécharger les ressources et mettre à jour les chemins dans le soup
        self._process_resources(soup, url)

        # Sauvegarder le HTML modifié avec les chemins locaux
        self._save_html(url, soup)

        # Scraping récursif des pages internes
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
    # Traitement des ressources
    # ------------------------------------------------------------------

    def _process_resources(self, soup: BeautifulSoup, base_url: str) -> None:
        """Télécharge toutes les ressources et met à jour les attributs du soup."""
        tasks: list[tuple] = []  # (attr_name, element, resource_url)

        # CSS et polices
        for link in soup.find_all("link", href=True):
            href = link.get("href", "")
            if any(ext in href for ext in [".css", ".woff", ".woff2", ".ttf", ".eot", ".otf"]):
                res_url = urldefrag(urljoin(base_url, href))[0]
                if res_url:
                    tasks.append(("href", link, res_url))

        # Scripts JS
        for script in soup.find_all("script", src=True):
            res_url = urldefrag(urljoin(base_url, script["src"]))[0]
            if res_url and ".js" in res_url:
                tasks.append(("src", script, res_url))

        # Images, vidéos, sources
        for tag in soup.find_all(["img", "source", "video", "audio"], src=True):
            res_url = urldefrag(urljoin(base_url, tag["src"]))[0]
            if res_url and not res_url.startswith("data:"):
                tasks.append(("src", tag, res_url))

        # data-src (lazy loading)
        for tag in soup.find_all(attrs={"data-src": True}):
            res_url = urldefrag(urljoin(base_url, tag["data-src"]))[0]
            if res_url and not res_url.startswith("data:"):
                tasks.append(("data-src", tag, res_url))

        if not tasks:
            return

        self.log(f"  {len(tasks)} ressources à télécharger…", "info")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._download_and_relpath, res_url, base_url): (attr, element)
                for attr, element, res_url in tasks
                if not self.stop_event.is_set()
            }
            for future in as_completed(futures):
                if self.stop_event.is_set():
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                try:
                    rel_path = future.result()
                    attr, element = futures[future]
                    if rel_path:
                        element[attr] = rel_path
                except Exception:
                    pass

        # Gérer srcset après le téléchargement parallèle
        for tag in soup.find_all(attrs={"srcset": True}):
            self._rewrite_srcset(tag, base_url)

    def _download_and_relpath(self, resource_url: str, html_url: str) -> str | None:
        """Télécharge une ressource et retourne le chemin relatif depuis le HTML."""
        if not self.download_file(resource_url):
            return None
        return self._compute_relpath(resource_url, html_url)

    def _compute_relpath(self, resource_url: str, html_url: str) -> str | None:
        """Calcule le chemin relatif entre la ressource locale et le HTML local."""
        res_path = urlparse(resource_url).path.lstrip("/")
        html_path = urlparse(html_url).path.lstrip("/")
        if not res_path:
            return None
        res_local = os.path.join(self.output_folder, res_path)
        html_local = os.path.join(self.output_folder, html_path)
        rel = os.path.relpath(res_local, os.path.dirname(html_local))
        return rel.replace("\\", "/")

    def _rewrite_srcset(self, tag, base_url: str) -> None:
        """Télécharge les images du srcset et réécrit l'attribut avec les chemins locaux."""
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
                self.download_file(res_url)
                rel = self._compute_relpath(res_url, base_url)
                if rel:
                    src = rel
            new_parts.append(f"{src} {descriptor}".strip())
        tag["srcset"] = ", ".join(new_parts)

    # ------------------------------------------------------------------
    # Sauvegarde HTML
    # ------------------------------------------------------------------

    def _save_html(self, url: str, soup: BeautifulSoup) -> None:
        try:
            parsed = urlparse(url)
            file_path = parsed.path.lstrip("/")

            if not file_path or file_path.endswith("/"):
                file_path = (file_path.rstrip("/") + "/index.html").lstrip("/")
            elif "." not in os.path.basename(file_path):
                file_path = file_path.rstrip("/") + "/index.html"

            local_path = os.path.join(self.output_folder, file_path)
            parent = os.path.dirname(local_path)
            if parent:
                os.makedirs(parent, exist_ok=True)

            with open(local_path, "w", encoding="utf-8") as f:
                f.write(soup.prettify())

            with self.cache_lock:
                self.downloaded_files.add(url)
                self.stats["files_downloaded"] += 1

            self.update_stats()
            self.log(f"  HTML sauvegardé : {file_path}", "success")

        except Exception as e:
            self.log(f"  Erreur sauvegarde HTML : {e}", "error")
