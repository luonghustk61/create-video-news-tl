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
    for image in soup.find_all("img")[:150]:
        src = image.get("src") or image.get("data-src") or image.get("data-original")
        if not src:
            continue
        absolute = urljoin(url, src)
        if absolute in seen:
            continue
        seen.add(absolute)
        caption_node = image.find_parent("figure")
        caption = ""
        if caption_node and caption_node.find("figcaption"):
            caption = caption_node.find("figcaption").get_text(" ", strip=True)
        images.append(
            {
                "url": absolute,
                "alt": image.get("alt", ""),
                "caption": caption,
                "credit": image.get("data-credit", ""),
            }
        )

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
