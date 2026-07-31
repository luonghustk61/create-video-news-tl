from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup

from article_video.models import ArticleDocument


USER_AGENT = "ArticleVideoTool/0.2 (+local-first; contact=local-user)"


def _best_srcset(value: str) -> str:
    best_url = ""
    best_width = -1
    for item in (value or "").split(","):
        parts = item.strip().split()
        if not parts:
            continue
        match = re.search(r"(\d+)", parts[1] if len(parts) > 1 else "")
        width = int(match.group(1)) if match else 0
        if width >= best_width:
            best_url, best_width = parts[0], width
    return best_url


def _looks_like_content_image(url: str, width: int = 0, height: int = 0) -> bool:
    value = url.lower()
    if not url or value.startswith("data:") or value.endswith(".svg"):
        return False
    if width and height and (width < 480 or height < 270):
        return False
    return not re.search(
        r"(?:^|[/_.-])(logo|icon|sprite|avatar|tracking|pixel|banner|ads?)(?:[/_.?-]|$)"
        r"|(?:width|w)(?:35|40|85|112)(?:height|h)",
        value,
    )


def _fetch_with_browser(url: str, timeout: int) -> tuple[str, str] | None:
    """Optional fallback. Browser binaries are never installed implicitly."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=USER_AGENT)
            page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            return page.content(), page.url
        finally:
            browser.close()


def _meta(soup: BeautifulSoup, *names: str) -> str:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return " ".join(str(tag["content"]).split())
    return ""


def extract_article_html(html: str, url: str, raw_html_path: Path | None = None) -> ArticleDocument:
    soup = BeautifulSoup(html, "html.parser")
    canonical_tag = soup.find("link", rel=lambda value: value and "canonical" in value)
    canonical = urljoin(url, canonical_tag.get("href")) if canonical_tag and canonical_tag.get("href") else url
    publisher = _meta(soup, "og:site_name") or urlparse(url).netloc
    title = _meta(soup, "og:title", "twitter:title") or (
        soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else ""
    )
    subtitle = _meta(soup, "og:description", "description")
    author = _meta(soup, "author", "article:author")
    published = _meta(soup, "article:published_time", "datePublished")
    updated = _meta(soup, "article:modified_time", "dateModified")

    extracted = trafilatura.extract(
        html,
        url=url,
        output_format="json",
        with_metadata=True,
        include_links=False,
        include_images=False,
        favor_precision=True,
    )
    paragraphs: list[str] = []
    warnings: list[str] = []
    if extracted:
        data = json.loads(extracted)
        text = str(data.get("text") or "")
        paragraphs = [part.strip() for part in re.split(r"\n+", text) if len(part.strip()) >= 30]
        title = title or str(data.get("title") or "")
        author = author or str(data.get("author") or "")
        published = published or str(data.get("date") or "")
    if len(" ".join(paragraphs)) < 300:
        warnings.append("Trafilatura extraction was short; BeautifulSoup fallback was used.")
        paragraphs = []
        for node in soup.select("article p, main p, [class*='article'] p, [class*='content'] p"):
            text = " ".join(node.get_text(" ", strip=True).split())
            if len(text) >= 35 and text not in paragraphs:
                paragraphs.append(text)
    if len(" ".join(paragraphs)) < 180:
        warnings.append("Article content may be incomplete, blocked or paywalled.")

    images = []
    seen = set()

    def add_image(src: str, alt: str = "", caption: str = "", credit: str = "", priority: int = 0) -> None:
        if not src:
            return
        absolute = urljoin(url, src)
        if absolute in seen or not _looks_like_content_image(absolute):
            return
        seen.add(absolute)
        images.append(
            {
                "url": absolute,
                "alt": " ".join(alt.split()),
                "caption": " ".join(caption.split()),
                "credit": credit,
                "priority": priority,
            }
        )

    add_image(
        _meta(soup, "og:image", "twitter:image", "twitter:image:src"),
        title,
        subtitle,
        priority=100,
    )
    content_images = soup.select(
        "article figure img, article img, main figure img, "
        "[class*='article'] figure img, [class*='detail'] figure img, "
        "[class*='content'] figure img"
    )
    all_images = list(dict.fromkeys([*content_images, *soup.find_all("img")[:200]]))
    for image in all_images:
        src = (
            _best_srcset(image.get("srcset") or image.get("data-srcset") or "")
            or image.get("data-original")
            or image.get("data-src")
            or image.get("data-lazy-src")
            or image.get("src")
        )
        if not src:
            continue
        try:
            width = int(re.sub(r"\D", "", str(image.get("width") or "0")) or 0)
            height = int(re.sub(r"\D", "", str(image.get("height") or "0")) or 0)
        except ValueError:
            width = height = 0
        absolute = urljoin(url, src)
        if not _looks_like_content_image(absolute, width, height):
            continue
        caption_node = image.find_parent("figure")
        caption = ""
        if caption_node and caption_node.find("figcaption"):
            caption = caption_node.find("figcaption").get_text(" ", strip=True)
        add_image(
            src,
            image.get("alt", ""),
            caption,
            image.get("data-credit", ""),
            priority=80 if image in content_images else 20,
        )
    images.sort(key=lambda item: item.get("priority", 0), reverse=True)

    videos = []
    for node in soup.select("video, iframe[src]"):
        src = node.get("src")
        if src:
            videos.append({"url": urljoin(url, src), "embedded": True, "manual_review": True})

    outbound = []
    for anchor in soup.find_all("a", href=True):
        absolute = urljoin(url, anchor["href"])
        if urlparse(absolute).scheme in {"http", "https"} and urlparse(absolute).netloc != urlparse(url).netloc:
            outbound.append(absolute)

    if raw_html_path:
        raw_html_path.parent.mkdir(parents=True, exist_ok=True)
        raw_html_path.write_text(html, encoding="utf-8")
    return ArticleDocument(
        url=url,
        canonical_url=canonical,
        publisher=publisher,
        title=title,
        subtitle=subtitle,
        author=author,
        published_at=published,
        updated_at=updated,
        headings=[node.get_text(" ", strip=True) for node in soup.find_all(["h2", "h3"])],
        paragraphs=paragraphs,
        quotes=[node.get_text(" ", strip=True) for node in soup.find_all("blockquote")],
        images=images,
        videos=videos,
        outbound_links=list(dict.fromkeys(outbound))[:100],
        warnings=warnings,
        raw_html_path=str(raw_html_path) if raw_html_path else "",
    )


def extract_article(url: str, raw_html_path: Path | None = None, timeout: int = 25) -> ArticleDocument:
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        allow_redirects=True,
    )
    response.raise_for_status()
    article = extract_article_html(response.text, response.url, raw_html_path)
    if len(article.text) < 300:
        browser_result = _fetch_with_browser(response.url, timeout)
        if browser_result:
            html, final_url = browser_result
            article = extract_article_html(html, final_url, raw_html_path)
            article.warnings.append("Đã dùng trình duyệt Chromium vì nội dung HTTP quá ngắn.")
        else:
            article.warnings.append(
                "Không có Playwright Chromium; chưa thể thử fallback trình duyệt."
            )
    return article
