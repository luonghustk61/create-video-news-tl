from __future__ import annotations

import asyncio
from array import array
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import unicodedata
import uuid
import webbrowser
import wave
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat
from werkzeug.utils import secure_filename

from article_video.database import Database
from article_video.models import ArticleDocument
from article_video.schemas import Fact, MediaCandidate, ScenePlan
from article_video.security import UnsafeUrlError
from article_video.config import load_config, resolve_project_path
from article_video.services.media.media_pipeline import MediaPipeline
from article_video.services.project_pipeline import ProjectPipeline
from article_video.services.pronunciation_dictionary import PronunciationDictionary
from article_video.services.tts.omnivoice_service import OmniVoiceService
from article_video.services.tts.project_voice import generate_project_voice
from article_video.services.tts.voice_registry import VoiceRegistry
from article_video.services.upload_validator import validate_upload
from article_video.services.render.ffmpeg_renderer import FFmpegRenderer
from article_video.services.render.timeline_builder import build_timeline
from article_video.services.visual_brief_generator import build_search_queries, meaningful_entities


BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
OUTPUT_DIR = BASE_DIR / "outputs"
WORK_DIR = BASE_DIR / ".work"
VOICE_PREVIEW_DIR = WORK_DIR / "voice-previews"
OUTPUT_DIR.mkdir(exist_ok=True)
WORK_DIR.mkdir(exist_ok=True)
VOICE_PREVIEW_DIR.mkdir(exist_ok=True)

WIDTH = 720
HEIGHT = 1280
FPS = 30
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="/static")
jobs: dict[str, dict] = {}
voice_jobs: dict[str, dict] = {}
edge_voice_cache: dict[str, list[dict]] = {}
project_database = Database()

ENGLISH_VOICE_LIMIT = 32
ENGLISH_LOCALE_NAMES = {
    "en-AU": "Úc",
    "en-CA": "Canada",
    "en-GB": "Anh",
    "en-HK": "Hong Kong",
    "en-IE": "Ireland",
    "en-IN": "Ấn Độ",
    "en-KE": "Kenya",
    "en-NG": "Nigeria",
    "en-NZ": "New Zealand",
    "en-PH": "Philippines",
    "en-SG": "Singapore",
    "en-TZ": "Tanzania",
    "en-US": "Mỹ",
    "en-ZA": "Nam Phi",
}

OMNIVOICE_BASE_URL = os.environ.get("OMNIVOICE_BASE_URL", "http://127.0.0.1:3900").rstrip("/")
OMNIVOICE_VI_VOICE = os.environ.get("OMNIVOICE_VI_VOICE", "default")
OMNIVOICE_UK_VOICE = os.environ.get("OMNIVOICE_UK_VOICE", "default")
DEFAULT_OMNIVOICE_STUDIO_DIR = Path(r"H:\MMO View\OmniVoice-Studio")
if not DEFAULT_OMNIVOICE_STUDIO_DIR.exists():
    DEFAULT_OMNIVOICE_STUDIO_DIR = BASE_DIR / "OmniVoice-Studio"
DEFAULT_OMNIVOICE_CACHE_DIR = Path(r"H:\MMO View\.cache")
if not DEFAULT_OMNIVOICE_CACHE_DIR.exists():
    DEFAULT_OMNIVOICE_CACHE_DIR = BASE_DIR / ".cache"

OMNIVOICE_STUDIO_DIR = Path(os.environ.get("OMNIVOICE_STUDIO_DIR", str(DEFAULT_OMNIVOICE_STUDIO_DIR)))
OMNIVOICE_PYTHON = Path(os.environ.get("OMNIVOICE_PYTHON", str(OMNIVOICE_STUDIO_DIR / ".venv" / "Scripts" / "python.exe")))
OMNIVOICE_HELPER = Path(os.environ.get("OMNIVOICE_HELPER", str(BASE_DIR / "tools" / "article_omnivoice_helper.py")))
OMNIVOICE_CACHE_DIR = Path(os.environ.get("OMNIVOICE_CACHE_DIR", str(DEFAULT_OMNIVOICE_CACHE_DIR)))


VI_STOPWORDS = {
    "cua", "của", "la", "là", "va", "và", "voi", "với", "cho", "mot", "một",
    "nhung", "những", "cac", "các", "da", "đã", "se", "sẽ", "trong", "khi",
    "duoc", "được", "tu", "từ", "the", "thể", "khong", "không", "nay", "này",
    "sau", "truoc", "trước", "toi", "tới", "ve", "về", "tai", "tại", "co",
    "có", "bi", "bị", "vao", "vào", "ra", "len", "lên", "anh", "em", "noi",
    "nói", "nhieu", "nhiều", "it", "ít", "do", "đó", "day", "đây", "nhu",
    "như", "thi", "thì", "theo", "de", "để", "và", "của",
}

EN_STOPWORDS = {
    "the", "and", "with", "from", "that", "this", "for", "his", "her", "their",
    "are", "was", "were", "will", "has", "have", "had", "not", "but", "about",
    "into", "after", "before", "over", "under", "more", "than", "its", "it",
    "they", "them", "you", "your", "our", "can", "who", "what", "when", "where",
}


@dataclass
class Article:
    url: str
    title: str
    description: str
    body: str
    image_candidates: list[dict]


def update_job(job_id: str, *, status: str | None = None, stage: str | None = None,
               progress: float | None = None, message: str | None = None,
               output: str | None = None) -> None:
    job = jobs[job_id]
    if status:
        job["status"] = status
    if stage:
        job["stage"] = stage
    if progress is not None:
        job["progress"] = progress
    if message:
        timestamp = time.strftime("%H:%M:%S")
        job["messages"].append(f"[{timestamp}] {message}")
        job["messages"] = job["messages"][-160:]
    if output:
        job["output"] = output


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.replace("đ", "d").replace("Đ", "D")


def safe_filename(text: str) -> str:
    ascii_text = strip_accents(text).encode("ascii", "ignore").decode("ascii")
    ascii_text = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text.strip().lower())
    return ascii_text.strip("-")[:70] or "article-video"


def normalize_text(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def meta_content(soup: BeautifulSoup, *keys: str) -> str:
    for key in keys:
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            return normalize_text(tag["content"])
    return ""


def choose_srcset(srcset: str) -> str:
    best_url = ""
    best_size = -1
    for item in srcset.split(","):
        parts = item.strip().split()
        if not parts:
            continue
        size = 0
        if len(parts) > 1:
            match = re.search(r"(\d+)", parts[1])
            if match:
                size = int(match.group(1))
        if size >= best_size:
            best_url = parts[0]
            best_size = size
    return best_url


def extract_article(url: str) -> Article:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=22)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    for bad in soup(["script", "style", "noscript", "svg", "iframe"]):
        bad.decompose()

    title = (
        meta_content(soup, "og:title", "twitter:title")
        or normalize_text(soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else "")
        or normalize_text(soup.title.string if soup.title else "")
    )
    description = meta_content(soup, "og:description", "twitter:description", "description")

    paragraphs = []
    for tag in soup.find_all(["p", "h2"], limit=120):
        text = normalize_text(tag.get_text(" ", strip=True))
        if len(text) >= 45 and not re.search(r"cookies?|privacy|advertisement|subscribe|đăng nhập|quảng cáo", text, re.I):
            paragraphs.append(text)
    body = normalize_text(" ".join(paragraphs[:34]))

    candidates = []
    seen = set()

    def add_candidate(src: str, alt: str = "", source: str = "article", boost: int = 0) -> None:
        if not src:
            return
        src = urljoin(url, src)
        parsed = urlparse(src)
        if parsed.scheme not in {"http", "https"}:
            return
        if src in seen:
            return
        seen.add(src)
        candidates.append({"url": src, "alt": normalize_text(alt), "source": source, "boost": boost, "referer": url})

    add_candidate(meta_content(soup, "og:image", "twitter:image", "twitter:image:src"), title, "metadata", 80)
    for meta in soup.find_all("meta"):
        prop = (meta.get("property") or meta.get("name") or "").lower()
        if "image" in prop and meta.get("content"):
            add_candidate(meta["content"], title, "metadata", 50)

    for index, img in enumerate(soup.find_all("img")[:200]):
        src = img.get("src") or img.get("data-src") or img.get("data-original") or img.get("data-lazy-src")
        if img.get("srcset"):
            src = choose_srcset(img["srcset"]) or src
        alt = img.get("alt") or img.get("title") or ""
        add_candidate(src, alt, "article", max(0, 34 - index // 2))

    return Article(url=url, title=title, description=description, body=body, image_candidates=candidates)


def extract_keywords(text: str, limit: int = 14) -> list[str]:
    words = re.findall(r"[\wÀ-ỹ]+", (text or "").lower(), flags=re.UNICODE)
    counts: dict[str, int] = {}
    for word in words:
        if len(word) < 3:
            continue
        asciiish = strip_accents(word).lower()
        if word in VI_STOPWORDS or word in EN_STOPWORDS or asciiish in VI_STOPWORDS or asciiish in EN_STOPWORDS:
            continue
        counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], -len(item[0]), item[0]))
    return [word for word, _ in ranked[:limit]]


def split_sentences(text: str) -> list[str]:
    chunks = re.split(r"(?<=[.!?。！？])\s+|\n+", text or "")
    sentences = []
    for chunk in chunks:
        chunk = normalize_text(chunk)
        if len(chunk) < 20:
            continue
        if len(chunk) > 170:
            parts = re.split(r"[,;:]\s+", chunk)
            sentences.extend(normalize_text(part) for part in parts if len(part) >= 24)
        else:
            sentences.append(chunk)
    return sentences


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def shorten(text: str, max_chars: int) -> str:
    text = normalize_text(text)
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0]
    return cut or text[:max_chars]


def translate_for_script(text: str, language: str) -> str:
    return text


def translate_text(text: str, target_language: str) -> str:
    if target_language != "en" or not text:
        return text
    try:
        from deep_translator import GoogleTranslator

        return normalize_text(GoogleTranslator(source="auto", target="en").translate(text))
    except Exception:
        return text


def translate_scenes_to_english(article: Article, scenes: list[dict], job_id: str) -> str:
    update_job(job_id, stage="Đang dịch English", progress=32, message="Dịch headline/caption sang tiếng Anh")
    translated_title = translate_text(article.title, "en")
    if translated_title:
        article.title = translated_title
    for scene in scenes:
        scene["headline"] = shorten(translate_text(scene["headline"].title(), "en"), 42).upper()
        scene["caption"] = shorten(translate_text(scene["caption"], "en"), 78)
        translated_labels = []
        for label_text, label_color in scene["labels"]:
            if re.search(r"[À-ỹ]", label_text):
                translated_labels.append((shorten(translate_text(label_text.title(), "en"), 18).upper(), label_color))
            else:
                translated_labels.append((label_text, label_color))
        scene["labels"] = translated_labels
    return ". ".join(scene["caption"] for scene in scenes)


def make_headline(text: str, keywords: list[str], index: int, language: str) -> str:
    if index == 0:
        return shorten(text, 42).upper()
    tokens = re.findall(r"[\wÀ-ỹ]+", text, flags=re.UNICODE)
    picked = []
    keyset = {k.lower() for k in keywords}
    for token in tokens:
        low = token.lower()
        if low in keyset or re.search(r"\d", token) or len(token) >= 7:
            picked.append(token)
        if len(picked) >= 5:
            break
    if len(picked) < 3:
        picked = tokens[:5]
    fallback = "NEWS UPDATE" if language == "en" else "TIN NÓNG"
    return shorten(" ".join(picked) or fallback, 34).upper()


def make_labels(sentence: str, keywords: list[str], index: int, language: str) -> list[tuple[str, str]]:
    labels = []
    number = re.search(
        r"(?:(?:\d+[.,]?\d*)\s?(?:triệu|tỷ|%|phút|tuổi|m|£|\$|€|km|bàn|trận|năm|million|bn|years?)?)",
        sentence,
        re.I,
    )
    if number and number.group(0).strip():
        labels.append((number.group(0).strip().upper(), "yellow"))
    key_candidates = [k for k in keywords if len(k) >= 4]
    if key_candidates:
        labels.append((key_candidates[index % len(key_candidates)].upper(), "red"))

    if language == "en":
        fallbacks = [("BREAKING", "red"), ("KEY FACT", "cream"), ("WHY NOW?", "yellow"), ("UPDATE", "red")]
    else:
        fallbacks = [("TIN NÓNG", "red"), ("ĐÁNG CHÚ Ý", "cream"), ("BẤT NGỜ?", "yellow"), ("CẬP NHẬT", "red")]
    while len(labels) < 2:
        labels.append(fallbacks[(index + len(labels)) % len(fallbacks)])
    return labels[:2]


def build_scene_shells(article: Article, duration: int, pace: str, headline_override: str, language: str) -> tuple[list[dict], str]:
    text = normalize_text(" ".join([article.description, article.body]))
    sentences = split_sentences(text) or [article.description or article.title]
    keywords = extract_keywords(f"{article.title} {article.description} {article.body}", 18)
    seconds_per_scene = {"quick": 5.2, "balanced": 6.8, "slow": 8.2}.get(pace, 5.8)
    scene_count = int(clamp(round(duration / seconds_per_scene), 5, 14))
    scene_duration = duration / scene_count
    source_title = headline_override or article.title or ("News update" if language == "en" else "Video tin tức")

    scenes = []
    for index in range(scene_count):
        sentence = sentences[index % len(sentences)]
        headline = make_headline(source_title if index == 0 else sentence, keywords, index, language)
        caption = shorten(translate_for_script(sentence, language), 78)
        labels = make_labels(f"{source_title} {sentence}", keywords, index, language)
        scenes.append({
            "duration": scene_duration,
            "headline": headline,
            "caption": caption,
            "labels": labels,
            "image": "",
            "image_query": build_image_query(article, sentence, keywords, index),
            "sticker": choose_sticker(sentence, index),
            "variant": index % 5,
        })

    script_text = ". ".join(scene["caption"] for scene in scenes)
    return scenes, script_text


def build_image_query(article: Article, sentence: str, keywords: list[str], index: int) -> str:
    text = f"{article.title} {sentence}"
    stop_entities = {"Theo", "Tin", "Video", "Đức", "Anh", "Tây", "Ban", "Nha"}
    entities = []
    title_entities = []
    for source_text, bucket in [(article.title, title_entities), (text, entities)]:
        tokens = re.findall(r"\b(?:[A-ZĐ][\wÀ-ỹ']+|[A-Z]{2,})\b", source_text)
        clean_tokens = [token for token in tokens if token not in stop_entities]
        for pos, token in enumerate(clean_tokens):
            if token.isupper() or len(token) > 3:
                bucket.append(token)
            if pos + 1 < len(clean_tokens):
                pair = f"{token} {clean_tokens[pos + 1]}"
                if not token.isupper() and not clean_tokens[pos + 1].isupper():
                    bucket.append(pair)
    expanded = []
    for entity in title_entities + entities:
        if entity.upper() == "MU":
            expanded.append("Manchester United")
        expanded.append(entity)
    sentence_keys = extract_keywords(sentence, 4)
    parts = expanded[:8] + sentence_keys[:3] + keywords[index:index + 2]
    if re.search(r"\bwag\b", text, re.I):
        parts.extend(["Argentina football wives girlfriends"])
    if re.search(r"bóng|football|soccer|arsenal|chelsea|man utd|mu|leipzig|transfer|premier", strip_accents(text).lower()):
        parts.extend(["football", "transfer"])
    seen_keys = set()
    seen = []
    for part in parts:
        low = strip_accents(part).lower()
        if low == "wag":
            continue
        if low not in seen_keys and len(part) > 2:
            seen_keys.add(low)
            seen.append(part)
    return " ".join(seen[:9])


def choose_sticker(sentence: str, index: int) -> str:
    text = strip_accents(sentence).lower()
    if re.search(r"goal|ban thang|bàn thắng|score|win|victory|chien thang", text):
        return "trophy"
    if re.search(r"price|fee|trieu|ty|million|pound|euro|usd|contract|transfer", text):
        return "money"
    if re.search(r"injury|chan thuong|shock|lo lang|problem|risk", text):
        return "alert"
    if re.search(r"quote|noi|said|comment|agent|nguoi dai dien", text):
        return "chat"
    if re.search(r"compare|stat|number|shot|map|data|thong ke", text):
        return "chart"
    return ["megaphone", "bolt", "crown", "scale", "spotlight"][index % 5]


def image_score(candidate: dict, query: str, title: str) -> int:
    haystack = strip_accents(f"{candidate.get('url', '')} {candidate.get('alt', '')}").lower()
    query_words = [strip_accents(w).lower() for w in re.findall(r"[\wÀ-ỹ]+", query)]
    score = int(candidate.get("boost", 0))
    source = candidate.get("source", "")
    if source in {"metadata", "article", "article-hidden", "related-news"}:
        score += 28
    if source in {"google-images", "bing-images"} and not any(len(word) > 3 and word in haystack for word in query_words):
        score -= 24
    for word in query_words:
        if len(word) > 2 and word in haystack:
            score += 20
    for word in re.findall(r"[\wÀ-ỹ]+", strip_accents(title).lower())[:8]:
        if len(word) > 3 and word in haystack:
            score += 10
    if re.search(r"logo|icon|avatar|sprite|tracking|pixel|ads?|banner|placeholder|transparent|blank", haystack, re.I):
        score -= 90
    if "wag" in query.lower() and re.search(r"dog|pet|puppy|food|review|nutrition", haystack, re.I):
        score -= 180
    if re.search(r"\.(svg|gif|webp)(\?|$)", haystack, re.I):
        score -= 40
    return score


def add_candidate(candidates: list[dict], seen: set[str], src: str, alt: str = "", source: str = "web", boost: int = 0, base_url: str = "") -> None:
    if not src:
        return
    src = urljoin(base_url, html.unescape(src))
    parsed = urlparse(src)
    if parsed.scheme not in {"http", "https"}:
        return
    if src in seen:
        return
    seen.add(src)
    candidates.append({"url": src, "alt": normalize_text(alt), "source": source, "boost": boost})


def search_google_images(query: str, limit: int = 10) -> list[dict]:
    url = f"https://www.google.com/search?tbm=isch&q={quote_plus(query)}"
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=18)
        response.raise_for_status()
    except Exception:
        return []
    candidates: list[dict] = []
    seen: set[str] = set()
    for match in re.finditer(r'\["(https?://[^"]+\.(?:jpg|jpeg|png))",\d+,\d+\]', response.text):
        add_candidate(candidates, seen, match.group(1).encode("utf-8").decode("unicode_escape"), "", "google-images", 52)
        if len(candidates) >= limit:
            break
    for match in re.finditer(r'"ou":"(https?://.*?)(?<!\\)"', response.text):
        raw = match.group(1).replace("\\u003d", "=").replace("\\u0026", "&")
        add_candidate(candidates, seen, raw, "", "google-images", 50)
        if len(candidates) >= limit:
            break
    return candidates[:limit]


def search_bing_images(query: str, limit: int = 12) -> list[dict]:
    url = f"https://www.bing.com/images/search?q={quote_plus(query)}&form=HDRSC2&first=1"
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=18)
        response.raise_for_status()
    except Exception:
        return []
    candidates: list[dict] = []
    seen: set[str] = set()
    soup = BeautifulSoup(response.text, "html.parser")
    for anchor in soup.select("a.iusc"):
        raw_meta = anchor.get("m")
        if not raw_meta:
            continue
        try:
            meta = json.loads(html.unescape(raw_meta))
        except Exception:
            continue
        image_url = meta.get("murl") or meta.get("turl")
        alt = meta.get("t") or meta.get("desc") or meta.get("purl") or query
        add_candidate(candidates, seen, image_url, alt, "bing-images", 62)
        if len(candidates) >= limit:
            return candidates[:limit]
    for raw in re.findall(r'murl&quot;:&quot;(.*?)&quot;', response.text):
        add_candidate(candidates, seen, raw, "", "bing-images", 48)
        if len(candidates) >= limit:
            break
    for raw in re.findall(r'"murl":"(.*?)"', response.text):
        add_candidate(candidates, seen, raw, "", "bing-images", 48)
        if len(candidates) >= limit:
            break
    return candidates[:limit]


def search_news_pages(query: str, limit: int = 6) -> list[str]:
    url = f"https://www.bing.com/search?q={quote_plus(query)}&count={limit}"
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=18)
        response.raise_for_status()
    except Exception:
        return []
    links = []
    for match in re.finditer(r'<h2><a href="(https?://[^"]+)"', response.text):
        link = html.unescape(match.group(1))
        if "bing.com" in urlparse(link).netloc:
            continue
        links.append(link)
        if len(links) >= limit:
            break
    return links


def extract_page_images(url: str, query: str, limit: int = 8) -> list[dict]:
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=16)
        response.raise_for_status()
    except Exception:
        return []
    soup = BeautifulSoup(response.text, "html.parser")
    candidates: list[dict] = []
    seen: set[str] = set()
    add_candidate(candidates, seen, meta_content(soup, "og:image", "twitter:image"), query, "related-news", 58, url)
    for index, img in enumerate(soup.find_all("img")[:80]):
        src = img.get("src") or img.get("data-src") or img.get("data-original") or img.get("data-lazy-src")
        if img.get("srcset"):
            src = choose_srcset(img["srcset"]) or src
        alt = img.get("alt") or img.get("title") or query
        add_candidate(candidates, seen, src, alt, "related-news", max(18, 42 - index), url)
        if len(candidates) >= limit:
            break
    return candidates


def search_wikimedia_images(query: str, limit: int = 8) -> list[dict]:
    params = {
        "action": "query",
        "format": "json",
        "origin": "*",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "gsrsearch": query,
        "prop": "imageinfo",
        "iiprop": "url|mime|size",
        "iiurlwidth": "1200",
    }
    try:
        response = requests.get(
            "https://commons.wikimedia.org/w/api.php", params=params,
            headers={"User-Agent": "ArticleVideoTool/1.0"}, timeout=18,
        )
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
    except Exception:
        return []
    items = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        mime = info.get("mime", "")
        if not mime.startswith("image/") or "svg" in mime or "gif" in mime:
            continue
        image_url = info.get("thumburl") or info.get("url")
        if image_url:
            items.append({"url": image_url, "alt": page.get("title", ""), "source": "wikimedia", "boost": 26})
    return items


def download_image(url: str, target: Path, referer: str = "") -> tuple[Path, tuple[int, int], str] | None:
    try:
        headers = {"User-Agent": USER_AGENT}
        if referer:
            headers["Referer"] = referer
        response = requests.get(url, headers=headers, timeout=20)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if "svg" in content_type or "gif" in content_type:
            return None
        image = Image.open(io.BytesIO(response.content)).convert("RGB")
        width, height = image.size
        if min(width, height) < 150 or width * height < 80_000:
            return None
        if max(width, height) / max(1, min(width, height)) > 2.45:
            return None
        stats = ImageStat.Stat(image.resize((64, 64), Image.Resampling.BILINEAR))
        mean = sum(stats.mean) / 3
        deviation = sum(stats.stddev) / 3
        # Loại ảnh trắng, logo, banner/placeholder ít chi tiết như ảnh mặc định 24h.
        if mean > 180 and deviation < 19:
            return None
        image.thumbnail((1700, 1700), Image.Resampling.LANCZOS)
        image.save(target, "JPEG", quality=92)
        with target.open("rb") as file:
            image_hash = hashlib.sha1(file.read()).hexdigest()
        return target, (width, height), image_hash
    except Exception:
        return None


def collect_scene_images(article: Article, scenes: list[dict], job_dir: Path, use_web_search: bool, job_id: str) -> list[dict]:
    image_dir = job_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    global_seen_urls = {candidate["url"] for candidate in article.image_candidates}
    used_hashes: set[str] = set()
    downloaded: list[dict] = []

    related_cache: dict[str, list[dict]] = {}
    for scene_index, scene in enumerate(scenes):
        query = scene["image_query"] or article.title
        candidates = list(article.image_candidates)
        seen = set(global_seen_urls)
        if use_web_search:
            update_job(job_id, stage="Đang tìm ảnh", progress=24 + scene_index, message=f"Cảnh {scene_index + 1}: tìm ảnh theo '{shorten(query, 58)}'")
            for candidate in search_google_images(query, 8):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", ""), candidate.get("source", "google-images"), candidate.get("boost", 0))
            for candidate in search_bing_images(query, 10):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", ""), candidate.get("source", "bing-images"), candidate.get("boost", 0))
            if query not in related_cache:
                related = []
                for page in search_news_pages(query, 4):
                    related.extend(extract_page_images(page, query, 5))
                related_cache[query] = related
            for candidate in related_cache[query]:
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", query), "related-news", candidate.get("boost", 0))
            for candidate in search_wikimedia_images(query, 5):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", query), "wikimedia", candidate.get("boost", 0))

        ranked = sorted(candidates, key=lambda c: image_score(c, query, article.title), reverse=True)
        picked = None
        for candidate in ranked[:42]:
            digest = hashlib.sha1(candidate["url"].encode("utf-8")).hexdigest()[:14]
            target = image_dir / f"scene{scene_index + 1:02d}-{digest}.jpg"
            result = download_image(candidate["url"], target, candidate.get("referer") or article.url)
            if not result:
                continue
            _, original_size, image_hash = result
            if image_hash in used_hashes:
                target.unlink(missing_ok=True)
                continue
            used_hashes.add(image_hash)
            picked = {
                "path": str(target),
                "url": candidate["url"],
                "alt": candidate.get("alt", ""),
                "source": candidate.get("source", "web"),
                "size": original_size,
            }
            downloaded.append(picked)
            break
        if picked:
            scene["image"] = picked["path"]
        else:
            scene["image"] = ""
    return downloaded


def font_path(*names: str) -> str:
    for name in names:
        candidates = [
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name,
            Path("C:/Windows/Fonts") / name,
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
    return ""


FONT_BLACK = font_path("arialbd.ttf", "segoeuib.ttf", "Arial.ttf", "ariblk.ttf")
FONT_BOLD = font_path("arialbd.ttf", "segoeuib.ttf", "Arial.ttf") or FONT_BLACK
FONT_REGULAR = font_path("arial.ttf", "segoeui.ttf") or FONT_BOLD


def get_font(size: int, style: str = "bold") -> ImageFont.FreeTypeFont:
    path = FONT_BLACK if style == "black" else FONT_BOLD if style == "bold" else FONT_REGULAR
    try:
        return ImageFont.truetype(path, size=size)
    except Exception:
        return ImageFont.load_default()


def ease_out_back(x: float) -> float:
    x = clamp(x, 0, 1)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * pow(x - 1, 3) + c1 * pow(x - 1, 2)


def ease_out_cubic(x: float) -> float:
    x = clamp(x, 0, 1)
    return 1 - pow(1 - x, 3)


def ease_in_out(x: float) -> float:
    x = clamp(x, 0, 1)
    return x * x * (3 - 2 * x)


def draw_background(frame_index: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#090b0f")
    draw = ImageDraw.Draw(image)
    drift = int((frame_index * 0.22) % 44)
    for x in range(-44 + drift, WIDTH + 44, 44):
        draw.line((x, 0, x, HEIGHT), fill="#20262d", width=1)
    for y in range(-44 + drift, HEIGHT + 44, 44):
        draw.line((0, y, WIDTH, y), fill="#20262d", width=1)
    for x in range(-176 + drift, WIDTH + 176, 176):
        draw.line((x, 0, x, HEIGHT), fill="#2c343d", width=1)
    for y in range(-176 + drift, HEIGHT + 176, 176):
        draw.line((0, y, WIDTH, y), fill="#2c343d", width=1)

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    pulse = int(28 + 18 * math.sin(frame_index * 0.028))
    od.rounded_rectangle((76, 230, 646, 980), radius=32, outline=(255, 210, 63, pulse), width=4)
    od.rounded_rectangle((38, 160, 682, 1120), radius=48, outline=(78, 216, 216, max(14, pulse - 6)), width=3)
    overlay = overlay.filter(ImageFilter.GaussianBlur(18))
    image = Image.alpha_composite(image.convert("RGBA"), overlay)

    vignette = Image.new("L", (WIDTH, HEIGHT), 0)
    vd = ImageDraw.Draw(vignette)
    vd.ellipse((-260, -160, WIDTH + 260, HEIGHT + 160), fill=150)
    vignette = ImageOps.invert(vignette.filter(ImageFilter.GaussianBlur(78)))
    dark = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    dark.putalpha(vignette.point(lambda value: int(value * 0.68)))
    return Image.alpha_composite(image, dark)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) >= max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    return lines or [text]


def draw_headline(base: Image.Image, headline: str, y: int, color: str, scale: float) -> None:
    draw = ImageDraw.Draw(base)
    size = int(64 * scale)
    while size >= 36:
        font = get_font(size, "black")
        lines = wrap_lines(draw, headline, font, 650, 2)
        if max(draw.textlength(line, font=font) for line in lines) <= 650:
            break
        size -= 3
    font = get_font(size, "black")
    line_height = int(size * 1.02)
    total_h = line_height * len(lines)
    start_y = y - total_h // 2
    for idx, line in enumerate(lines):
        x = WIDTH // 2
        ty = start_y + idx * line_height
        draw.text((x + 5, ty + 8), line, font=font, anchor="mt", fill="#111111", stroke_width=5, stroke_fill="#111111")
        draw.text((x, ty), line, font=font, anchor="mt", fill=color, stroke_width=2, stroke_fill="#171717")


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def cover_image(image: Image.Image, size: tuple[int, int], scene_time: float = 0) -> Image.Image:
    zoom = 1.02 + 0.018 * math.sin(scene_time * 0.8)
    fitted = ImageOps.fit(
        image.convert("RGB"),
        (int(size[0] / zoom), int(size[1] / zoom)),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.35),
    )
    return fitted.resize(size, Image.Resampling.LANCZOS)


def fallback_visual(text: str, size: tuple[int, int]) -> Image.Image:
    image = Image.new("RGB", size, "#132334")
    draw = ImageDraw.Draw(image)
    for i in range(0, size[0], 38):
        draw.rectangle((i, 0, i + 20, size[1]), fill="#1e4770" if i % 76 else "#245b8d")
    draw.rectangle((0, int(size[1] * .60), size[0], size[1]), fill="#10151a")
    font = get_font(48, "black")
    lines = wrap_lines(draw, shorten(text, 48).upper(), font, size[0] - 70, 3)
    y = int(size[1] * .16)
    for line in lines:
        draw.text((size[0] // 2, y), line, font=font, anchor="mt", fill="#ffd23f", stroke_width=3, stroke_fill="#111")
        y += 54
    return image


def make_photo_card(scene: dict, image_cache: dict[str, Image.Image], scale: float, rotation: float, scene_time: float) -> Image.Image:
    if scene["variant"] == 2:
        card_w, card_h = int(610 * scale), int(555 * scale)
    elif scene["variant"] == 4:
        card_w, card_h = int(560 * scale), int(680 * scale)
    else:
        card_w, card_h = int(600 * scale), int(640 * scale)
    border = max(7, int(11 * scale))
    radius = max(18, int(24 * scale))
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=radius, fill="#f8f8f4", outline="#111111", width=max(2, int(3 * scale)))

    inner = (card_w - 2 * border, card_h - 2 * border)
    path = scene.get("image") or ""
    source = image_cache.get(path)
    if source is None:
        source = fallback_visual(scene["headline"], inner)
    photo = cover_image(source, inner, scene_time)
    mask = rounded_mask(inner, max(12, radius - border))
    card.paste(photo.convert("RGBA"), (border, border), mask)
    return card.rotate(rotation, expand=True, resample=Image.Resampling.BICUBIC)


def paste_with_glow(base: Image.Image, item: Image.Image, center: tuple[int, int], glow=(78, 216, 216, 78)) -> None:
    x = int(center[0] - item.width / 2)
    y = int(center[1] - item.height / 2)
    alpha = item.getchannel("A")
    glow_mask = alpha.filter(ImageFilter.GaussianBlur(18))
    glow_layer = Image.new("RGBA", item.size, (0, 0, 0, 0))
    glow_color = Image.new("RGBA", item.size, glow)
    glow_layer.paste(glow_color, (0, 0), glow_mask)
    base.alpha_composite(glow_layer, (x, y))

    shadow_mask = alpha.filter(ImageFilter.GaussianBlur(12))
    shadow = Image.new("RGBA", item.size, (0, 0, 0, 0))
    shadow.paste(Image.new("RGBA", item.size, (0, 0, 0, 125)), (0, 0), shadow_mask)
    base.alpha_composite(shadow, (x, y + 18))
    base.alpha_composite(item, (x, y))


def make_label(text: str, color_name: str, scale: float, angle: float, shape: str = "box") -> Image.Image:
    palette = {"yellow": "#ffd23f", "red": "#ff4057", "cream": "#fff5dc", "cyan": "#4ed8d8"}
    fill = palette.get(color_name, "#ffd23f")
    font = get_font(max(22, int(33 * scale)), "black")
    text = shorten(text.upper(), 18)
    dummy = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=1)
    w = int(bbox[2] - bbox[0] + 42 * scale)
    h = int(bbox[3] - bbox[1] + 26 * scale)
    label = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(label)
    if shape == "pill":
        d.rounded_rectangle((8, 8, w + 12, h + 12), radius=h // 2, fill=fill, outline="#0b0d10", width=max(3, int(4 * scale)))
    else:
        d.rounded_rectangle((8, 8, w + 12, h + 12), radius=int(8 * scale), fill=fill, outline="#0b0d10", width=max(3, int(4 * scale)))
    d.text(((w + 20) // 2, (h + 20) // 2 + 1), text, font=font, anchor="mm", fill="#0b0d10")
    return label.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)


def make_sticker(kind: str, scale: float) -> Image.Image:
    size = max(60, int(152 * scale))
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    pad = int(size * .08)
    draw.ellipse((pad, pad, size - pad, size - pad), fill="#151920", outline="#ffffff", width=max(4, int(size * .04)))
    sw = max(3, int(size * .025))
    if kind == "trophy":
        draw.rounded_rectangle((size * .29, size * .25, size * .71, size * .48), radius=int(size * .07), fill="#ffd23f", outline="#111", width=sw)
        draw.arc((size * .15, size * .25, size * .42, size * .55), 90, 260, fill="#ffd23f", width=sw * 2)
        draw.arc((size * .58, size * .25, size * .85, size * .55), -80, 90, fill="#ffd23f", width=sw * 2)
        draw.rectangle((size * .43, size * .48, size * .57, size * .70), fill="#ffb703", outline="#111", width=sw)
        draw.rectangle((size * .32, size * .70, size * .68, size * .80), fill="#ffd23f", outline="#111", width=sw)
    elif kind == "money":
        draw.rounded_rectangle((size * .20, size * .33, size * .82, size * .67), radius=int(size * .06), fill="#22c55e", outline="#111", width=sw)
        draw.ellipse((size * .43, size * .38, size * .61, size * .62), fill="#dcfce7", outline="#111", width=sw)
        draw.text((size * .52, size * .50), "$", font=get_font(int(size * .24), "black"), anchor="mm", fill="#111")
    elif kind == "alert":
        draw.polygon([(size * .50, size * .20), (size * .82, size * .75), (size * .18, size * .75)], fill="#ff4057", outline="#111")
        draw.line((size * .50, size * .38, size * .50, size * .58), fill="#fff", width=sw * 2)
        draw.ellipse((size * .47, size * .64, size * .53, size * .70), fill="#fff")
    elif kind == "chat":
        draw.rounded_rectangle((size * .22, size * .28, size * .78, size * .62), radius=int(size * .09), fill="#7c3aed", outline="#fff", width=sw)
        draw.polygon([(size * .44, size * .61), (size * .58, size * .61), (size * .48, size * .76)], fill="#7c3aed", outline="#fff")
        for x in (.37, .50, .63):
            draw.ellipse((size * x - sw, size * .45 - sw, size * x + sw, size * .45 + sw), fill="#ffd23f")
    elif kind == "chart":
        for i, h in enumerate([.25, .42, .58]):
            x0 = size * (.28 + i * .16)
            draw.rectangle((x0, size * (0.75 - h), x0 + size * .09, size * .75), fill=["#4ed8d8", "#ffd23f", "#ff4057"][i], outline="#111", width=sw)
        draw.line((size * .22, size * .75, size * .82, size * .75), fill="#fff", width=sw)
    elif kind == "bolt":
        draw.polygon([(size * .56, size * .18), (size * .25, size * .56), (size * .48, size * .56), (size * .38, size * .84), (size * .78, size * .42), (size * .56, size * .42)], fill="#ffd23f", outline="#111")
    elif kind == "crown":
        draw.polygon([(size * .21, size * .66), (size * .29, size * .32), (size * .43, size * .54), (size * .50, size * .24), (size * .58, size * .54), (size * .72, size * .32), (size * .80, size * .66)], fill="#ffd23f", outline="#111")
        draw.rectangle((size * .25, size * .64, size * .77, size * .75), fill="#ff9f1c", outline="#111", width=sw)
    elif kind == "scale":
        draw.line((size * .5, size * .22, size * .5, size * .78), fill="#ffd23f", width=sw * 2)
        draw.line((size * .25, size * .35, size * .75, size * .35), fill="#ffd23f", width=sw * 2)
        draw.arc((size * .17, size * .43, size * .39, size * .72), 0, 180, fill="#fff", width=sw * 2)
        draw.arc((size * .61, size * .43, size * .83, size * .72), 0, 180, fill="#fff", width=sw * 2)
    elif kind == "spotlight":
        draw.polygon([(size * .30, size * .34), (size * .72, size * .20), (size * .76, size * .72), (size * .32, size * .60)], fill="#4ed8d8", outline="#111")
        draw.ellipse((size * .22, size * .38, size * .42, size * .58), fill="#ffd23f", outline="#111", width=sw)
    else:
        draw.polygon([(size * .24, size * .42), (size * .54, size * .30), (size * .74, size * .24), (size * .74, size * .74), (size * .53, size * .67), (size * .24, size * .58)], fill="#ff4057", outline="#111")
        draw.rectangle((size * .17, size * .45, size * .31, size * .60), fill="#ffd23f", outline="#111", width=sw)
    return image


def draw_caption(base: Image.Image, text: str, keywords: list[str], y: int) -> None:
    draw = ImageDraw.Draw(base)
    font = get_font(38, "black")
    words = shorten(text, 68).split()
    if not words:
        return
    keyset = {strip_accents(k.lower()) for k in keywords}
    highlight_index = 0
    for i, word in enumerate(words):
        cleaned = strip_accents(re.sub(r"\W+", "", word.lower(), flags=re.UNICODE))
        if cleaned in keyset or len(cleaned) >= 7:
            highlight_index = i
            break
    while True:
        widths = [draw.textlength(word + (" " if i < len(words) - 1 else ""), font=font) for i, word in enumerate(words)]
        total_w = sum(widths)
        if total_w <= 584:
            break
        if len(words) > 4:
            words.pop()
            highlight_index = min(highlight_index, len(words) - 1)
            continue
        if font.size > 22:
            font = get_font(font.size - 2, "black")
            continue
        break
    box_w = int(min(650, total_w + 50))
    box_h = int(font.size * 1.48)
    x0 = (WIDTH - box_w) // 2
    y0 = y - box_h // 2
    draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=9, fill="#101010", outline="#f6f6f6", width=2)
    x = WIDTH // 2 - total_w / 2
    for i, word in enumerate(words):
        fill = "#ff9f1c" if i == highlight_index else "#f8f4e6"
        draw.text((x, y + 1), word, font=font, anchor="lm", fill=fill, stroke_width=1, stroke_fill="#111")
        x += widths[i]


def render_frame(scene: dict, scene_time: float, frame_index: int, image_cache: dict[str, Image.Image], keywords: list[str]) -> Image.Image:
    base = draw_background(frame_index)
    duration = scene["duration"]
    motion = int(scene.get("motion", scene.get("variant", 0))) % 8
    enter = ease_out_back(scene_time / 0.52)
    exit_fade = clamp((duration - scene_time) / 0.35, 0, 1)
    alpha = int(255 * min(1, exit_fade))
    headline_color = "#ffd23f" if scene["variant"] in {0, 2, 4} else "#fff5dc"

    title_scale = 0.90 + 0.10 * ease_in_out(scene_time / (0.42 + 0.04 * (motion % 3)))
    title_x_shift = int((1 - enter) * (70 if motion in {1, 4} else -70 if motion in {2, 6} else 0))
    title_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw_headline(title_layer, scene["headline"], int(120 - (1 - enter) * 54), headline_color, title_scale)
    base.alpha_composite(title_layer, (title_x_shift, 0))

    pulse = [0.010, 0.016, 0.008, 0.020][motion % 4]
    card_scale = 0.82 + 0.17 * enter + pulse * math.sin(scene_time * (2.2 + motion * 0.18))
    rotation_base = [-4.5, 3.4, -2.0, 2.6, -3.0][scene["variant"]]
    rotation = rotation_base + (0.45 + motion * 0.09) * math.sin(scene_time * (1.8 + motion * 0.12))
    card = make_photo_card(scene, image_cache, card_scale, rotation, scene_time)
    card_y = int(595 + (1 - enter) * (135 if motion in {0, 3, 7} else 70) + 7 * math.sin(scene_time * 2.0))
    card_x = WIDTH // 2 + int((1 - enter) * (-170 if motion in {1, 5} else 170 if motion in {2, 6} else 0))
    paste_with_glow(base, card, (card_x, card_y))

    label_scale = ease_out_back((scene_time - 0.25) / 0.44)
    if label_scale > 0.05:
        positions = [
            [(-2, 828, -3.5, "box"), (398, 842, 4.3, "box")],
            [(68, 785, -2.5, "pill"), (386, 888, 5.0, "box")],
            [(46, 810, -4.2, "box"), (372, 842, 3.4, "pill")],
            [(76, 785, -3.0, "box"), (382, 882, 4.0, "box")],
            [(34, 838, -2.8, "pill"), (378, 832, 4.4, "box")],
        ][scene["variant"]]
        for (label_text, label_color), (x, y, angle, shape) in zip(scene["labels"], positions):
            label = make_label(label_text, label_color, label_scale, angle, shape)
            base.alpha_composite(label, (int(x), int(y)))

        sticker = make_sticker(scene["sticker"], 0.92 * label_scale)
        sticker_positions = [(532, 724), (532, 732), (532, 726), (532, 724), (532, 724)]
        sx, sy = sticker_positions[scene["variant"]]
        base.alpha_composite(sticker, (int(sx), int(sy)))

    caption_y = int(1112 + (1 - ease_out_cubic(scene_time / 0.45)) * 64)
    draw_caption(base, scene["caption"], keywords, caption_y)

    if alpha < 255:
        fade = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 255 - alpha))
        base = Image.alpha_composite(base, fade)
    return base.convert("RGB")


def create_sound_effect_track(scenes: list[dict], output_path: Path) -> Path:
    sample_rate = 44100
    total_duration = sum(float(scene.get("duration", 0)) for scene in scenes) + 0.5
    samples = array("f", [0.0]) * int(total_duration * sample_rate)

    def add_swoosh(start: float) -> None:
        length = int(0.34 * sample_rate)
        start_index = int(start * sample_rate)
        for i in range(length):
            t = i / sample_rate
            progress = i / max(1, length - 1)
            envelope = math.sin(math.pi * progress) ** 1.7
            # Quét tần từ thấp lên cao, trộn pseudo-noise để tạo cảm giác chuyển động.
            frequency = 170 + 980 * progress * progress
            noise = math.sin(i * 12.9898) * math.sin(i * 0.071)
            value = (0.55 * math.sin(2 * math.pi * frequency * t) + 0.45 * noise) * envelope * 0.24
            if start_index + i < len(samples):
                samples[start_index + i] += value

    def add_ting(start: float) -> None:
        length = int(0.46 * sample_rate)
        start_index = int(start * sample_rate)
        for i in range(length):
            t = i / sample_rate
            envelope = math.exp(-7.2 * t)
            value = (
                math.sin(2 * math.pi * 1320 * t)
                + 0.48 * math.sin(2 * math.pi * 1980 * t)
            ) * envelope * 0.16
            if start_index + i < len(samples):
                samples[start_index + i] += value

    cursor = 0.0
    for index, scene in enumerate(scenes):
        add_swoosh(cursor + 0.05)
        if index % 2 == 0:
            add_ting(cursor + 0.38)
        cursor += float(scene.get("duration", 0))

    pcm = array("h", (int(clamp(value, -1.0, 1.0) * 32767) for value in samples))
    with wave.open(str(output_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return output_path


def render_video(job_id: str, scenes: list[dict], article: Article, output_path: Path, audio_path: Path | None) -> None:
    image_cache: dict[str, Image.Image] = {}
    for scene in scenes:
        path = scene.get("image")
        if path and path not in image_cache:
            try:
                image_cache[path] = Image.open(path).convert("RGB")
            except Exception:
                image_cache[path] = fallback_visual(scene["headline"], (600, 650))

    keywords = extract_keywords(f"{article.title} {article.description} {article.body}", 18)
    total_frames = int(sum(scene["duration"] for scene in scenes) * FPS)
    temp_video = output_path.with_suffix(".video.mp4")
    video_encoder = os.environ.get("VIDEO_ENCODER", "h264_nvenc").strip().lower()
    encoder_args = (
        ["-c:v", "h264_nvenc", "-preset", os.environ.get("NVENC_PRESET", "p4"),
         "-tune", "hq", "-rc", "vbr", "-cq", os.environ.get("NVENC_CQ", "23"),
         "-b:v", "0"]
        if video_encoder == "h264_nvenc"
        else ["-c:v", "libx264", "-preset", os.environ.get("X264_PRESET", "veryfast"),
              "-crf", os.environ.get("X264_CRF", "23")]
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(FPS),
        "-i", "-",
        "-an",
        *encoder_args,
        "-pix_fmt", "yuv420p",
        str(temp_video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    frame_no = 0
    for scene_index, scene in enumerate(scenes):
        frames = int(scene["duration"] * FPS)
        for local_frame in range(frames):
            frame = render_frame(scene, local_frame / FPS, frame_no, image_cache, keywords)
            proc.stdin.write(frame.tobytes())
            frame_no += 1
            if frame_no % 30 == 0:
                render_progress = 46 + (frame_no / max(1, total_frames)) * 44
                update_job(job_id, stage=f"Đang render cảnh {scene_index + 1}/{len(scenes)}", progress=render_progress)

    proc.stdin.close()
    _, stderr = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode("utf-8", errors="ignore")[-1400:])

    sfx_path = create_sound_effect_track(scenes, output_path.with_suffix(".sfx.wav"))
    if audio_path and audio_path.exists() and audio_path.stat().st_size > 1000:
        mux_cmd = [
            "ffmpeg", "-y",
            "-i", str(temp_video),
            "-i", str(audio_path),
            "-i", str(sfx_path),
            "-filter_complex", "[1:a]volume=1.0[narr];[2:a]volume=0.42[sfx];[narr][sfx]amix=inputs=2:duration=first:normalize=0[a]",
            "-map", "0:v:0",
            "-map", "[a]",
            "-shortest",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "128k",
            str(output_path),
        ]
        subprocess.run(mux_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        temp_video.unlink(missing_ok=True)
        sfx_path.unlink(missing_ok=True)
    else:
        mux_cmd = [
            "ffmpeg", "-y", "-i", str(temp_video), "-i", str(sfx_path),
            "-map", "0:v:0", "-map", "1:a:0", "-shortest", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k", str(output_path),
        ]
        subprocess.run(mux_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        temp_video.unlink(missing_ok=True)
        sfx_path.unlink(missing_ok=True)


def choose_article_root_precise(soup: BeautifulSoup):
    selectors = [
        "article",
        "main",
        "[class*='article']",
        "[class*='detail']",
        "[class*='content']",
        "[id*='article']",
        "[id*='detail']",
        "[id*='content']",
    ]
    candidates = []
    for selector in selectors:
        candidates.extend(soup.select(selector))
    if not candidates:
        return soup.body or soup

    def score(node) -> int:
        text = normalize_text(node.get_text(" ", strip=True))
        p_count = len(node.find_all("p"))
        img_count = len(node.find_all("img"))
        attrs = " ".join(
            " ".join(value) if isinstance(value, list) else str(value)
            for key, value in safe_attr_items(node)
            if key in {"class", "id", "role", "aria-label"}
        )
        penalty = 3500 if re.search(r"menu|nav|footer|sidebar|comment|related|recommend|author", attrs, re.I) else 0
        return len(text) + p_count * 260 + img_count * 55 - penalty

    return max(candidates, key=score)


def safe_attr_items(node):
    attrs = getattr(node, "attrs", None) or {}
    return attrs.items()


def clean_article_root_precise(root) -> None:
    bad_pattern = re.compile(
        r"author|byline|source|credit|date|time|share|social|tag|topic|related|recommend|"
        r"popular|latest|comment|newsletter|subscribe|breadcrumb|ads?|banner|poll",
        re.I,
    )
    for node in list(root.find_all(True)):
        attrs = " ".join(
            " ".join(value) if isinstance(value, list) else str(value)
            for key, value in safe_attr_items(node)
            if key in {"class", "id", "role", "aria-label"}
        )
        if bad_pattern.search(attrs):
            node.decompose()


def is_boilerplate_text_precise(text: str) -> bool:
    clean = strip_accents(text).lower()
    return bool(re.search(
        r"cookies?|privacy|advertisement|subscribe|dang nhap|quang cao|theo doi|"
        r"chia se|binh luan|doc tiep|xem them|tin lien quan|tin moi nhat|"
        r"nguon:|tac gia|bien tap|copyright|lien he|hotline",
        clean,
    ))


def extract_article(url: str) -> Article:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=24)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    for bad in soup(["script", "style", "noscript", "svg", "iframe"]):
        bad.decompose()

    title = (
        meta_content(soup, "og:title", "twitter:title")
        or normalize_text(soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else "")
        or normalize_text(soup.title.string if soup.title else "")
    )
    description = meta_content(soup, "og:description", "twitter:description", "description")
    article_root = choose_article_root_precise(soup)
    clean_article_root_precise(article_root)

    paragraphs = []
    for tag in article_root.find_all(["p", "h2"], limit=150):
        attrs = " ".join(
            " ".join(value) if isinstance(value, list) else str(value)
            for key, value in safe_attr_items(tag)
            if key in {"class", "id", "role", "aria-label"}
        )
        text = normalize_text(tag.get_text(" ", strip=True))
        if re.search(r"author|byline|source|related|recommend|tag|comment|ads?|caption", attrs, re.I):
            continue
        if len(text) >= 45 and not is_boilerplate_text_precise(text):
            paragraphs.append(text)
    body = normalize_text(" ".join(paragraphs[:34]))

    candidates = []
    seen = set()

    def add_article_candidate(src: str, alt: str = "", source: str = "article", boost: int = 0) -> None:
        if not src:
            return
        src = urljoin(url, src)
        parsed = urlparse(src)
        if parsed.scheme not in {"http", "https"} or src in seen:
            return
        seen.add(src)
        candidates.append({"url": src, "alt": normalize_text(alt), "source": source, "boost": boost, "referer": url})

    add_article_candidate(meta_content(soup, "og:image", "twitter:image", "twitter:image:src"), title, "metadata", 90)
    for meta in soup.find_all("meta"):
        prop = (meta.get("property") or meta.get("name") or "").lower()
        if "image" in prop and meta.get("content"):
            add_article_candidate(meta["content"], title, "metadata", 55)

    for index, img in enumerate(article_root.find_all("img")[:120]):
        src = img.get("src") or img.get("data-src") or img.get("data-original") or img.get("data-lazy-src")
        if img.get("srcset"):
            src = choose_srcset(img["srcset"]) or src
        alt = img.get("alt") or img.get("title") or title
        if is_boilerplate_text_precise(alt):
            continue
        add_article_candidate(src, alt, "article", max(10, 44 - index // 2))

    raw_image_urls = sorted(set(re.findall(r"https?://[^\"'<>\\\s]+?\.(?:jpg|jpeg|png)", response.text, flags=re.I)))
    title_key = strip_accents(title).lower()
    for raw_url in raw_image_urls:
        clean_url = html.unescape(raw_url)
        clean_key = strip_accents(clean_url).lower()
        if re.search(r"logo|sprite|icon|footer|bookmarks|covid|audio|gif|width40height|width112height|255x170", clean_key):
            continue
        boost = 24
        if "hoi-wags" in clean_key or "wag" in clean_key:
            boost = 72
        if any(word in clean_key for word in extract_keywords(title_key, 8)):
            boost += 18
        add_article_candidate(clean_url, title, "article-hidden", boost)

    return Article(url=url, title=title, description=description, body=body, image_candidates=candidates)


def make_labels(sentence: str, keywords: list[str], index: int, language: str) -> list[tuple[str, str]]:
    text = strip_accents(sentence).lower()
    number = re.search(
        r"(?:\d+[.,]?\d*)\s?(?:triệu|tỷ|%|phút|tuổi|m|km|bàn|trận|năm|million|bn|years?|goals?|matches?)?",
        sentence,
        re.I,
    )
    labels: list[tuple[str, str]] = []
    if number and number.group(0).strip():
        labels.append((shorten(number.group(0).strip().upper(), 14), "yellow"))

    if language == "en":
        if re.search(r"wag|love|relationship|girlfriend|wife|teacher|dancer", text):
            context = "STORY"
        elif re.search(r"transfer|contract|fee|sign|club", text):
            context = "TRANSFER"
        elif re.search(r"goal|score|win|minute", text):
            context = "MATCH FACT"
        elif re.search(r"injury|risk|shock|problem", text):
            context = "ALERT"
        elif re.search(r"agent|said|quote|claim", text):
            context = "QUOTE"
        else:
            context = "KEY FACT"
    else:
        if re.search(r"chuyen nhuong|chieu mo|hop dong|gia|phi|transfer|contract", text):
            context = "CHUYỂN NHƯỢNG"
        elif re.search(r"ban thang|ghi ban|phut|chien thang|tran dau|goal", text):
            context = "TRẬN ĐẤU"
        elif re.search(r"chan thuong|rui ro|soc|lo ngai|problem|risk", text):
            context = "CẢNH BÁO"
        elif re.search(r"nguoi dai dien|phat bieu|noi rang|tiet lo|said|quote", text):
            context = "PHÁT BIỂU"
        else:
            context = "ĐÁNG CHÚ Ý"

    labels.append((context, "red"))
    if len(labels) < 2:
        labels.insert(0, ("UPDATE" if language == "en" else "CẬP NHẬT", "yellow"))
    return labels[:2]


def collect_scene_images(article: Article, scenes: list[dict], job_dir: Path, use_web_search: bool, job_id: str) -> list[dict]:
    image_dir = job_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    used_hashes: set[str] = set()
    downloaded: list[dict] = []

    for scene_index, scene in enumerate(scenes):
        query = scene["image_query"] or article.title
        candidates = list(article.image_candidates)
        seen = {candidate["url"] for candidate in candidates}
        if use_web_search:
            update_job(job_id, stage="Đang tìm ảnh", progress=24 + scene_index, message=f"Cảnh {scene_index + 1}: tìm ảnh theo nội dung cảnh")
            for candidate in search_google_images(query, 6):
                add_candidate(candidates, seen, candidate["url"], "", candidate.get("source", "google-images"), candidate.get("boost", 0))
            for candidate in search_bing_images(query, 8):
                add_candidate(candidates, seen, candidate["url"], "", candidate.get("source", "bing-images"), candidate.get("boost", 0))
            for candidate in search_wikimedia_images(query, 4):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", ""), "wikimedia", candidate.get("boost", 0))

        ranked = sorted(candidates, key=lambda c: image_score(c, query, article.title), reverse=True)
        picked = None
        for candidate in ranked[:44]:
            digest = hashlib.sha1(candidate["url"].encode("utf-8")).hexdigest()[:14]
            target = image_dir / f"scene{scene_index + 1:02d}-{digest}.jpg"
            result = download_image(candidate["url"], target, candidate.get("referer") or article.url)
            if not result:
                continue
            _, original_size, image_hash = result
            if image_hash in used_hashes:
                target.unlink(missing_ok=True)
                continue
            used_hashes.add(image_hash)
            picked = {
                "path": str(target),
                "url": candidate["url"],
                "alt": candidate.get("alt", ""),
                "source": candidate.get("source", "web"),
                "size": original_size,
            }
            downloaded.append(picked)
            break
        scene["image"] = picked["path"] if picked else ""
    return downloaded


def make_labels(sentence: str, keywords: list[str], index: int, language: str) -> list[tuple[str, str]]:
    text = strip_accents(sentence).lower()
    number = re.search(
        r"(?:\d+[.,]?\d*)\s?(?:triệu|tỷ|%|phút|tuổi|m|km|bàn|trận|năm|million|bn|years?|goals?|matches?)?",
        sentence,
        re.I,
    )
    labels: list[tuple[str, str]] = []
    if number and number.group(0).strip():
        labels.append((shorten(number.group(0).strip().upper(), 14), "yellow"))

    if language == "en":
        if re.search(r"transfer|contract|fee|sign|club", text):
            context = "TRANSFER"
        elif re.search(r"goal|score|win|minute", text):
            context = "MATCH FACT"
        elif re.search(r"injury|risk|shock|problem", text):
            context = "ALERT"
        elif re.search(r"agent|said|quote|claim", text):
            context = "STORY"
        else:
            context = "KEY FACT"
    else:
        if re.search(r"wag|tinh yeu|chuyen tinh|hen ho|ket hon|vo|ban gai|co giao|goi cam|vu cong", text):
            context = "CHUY\u1ec6N T\u00ccNH"
        elif re.search(r"chuyen nhuong|chieu mo|hop dong|muc gia|gia tri|phi chuyen nhuong|transfer|contract", text):
            context = "CHUY\u1ec2N NH\u01af\u1ee2NG"
        elif re.search(r"ban thang|ghi ban|phut|chien thang|tran dau|goal", text):
            context = "TR\u1eacN \u0110\u1ea4U"
        elif re.search(r"chan thuong|rui ro|soc|lo ngai|problem|risk", text):
            context = "C\u1ea2NH B\u00c1O"
        elif re.search(r"nguoi dai dien|phat bieu|noi rang|tiet lo|said|quote", text):
            context = "PH\u00c1T BI\u1ec2U"
        else:
            context = "\u0110\u00c1NG CH\u00da \u00dd"

    labels.append((context, "red"))
    if len(labels) < 2:
        labels.insert(0, ("UPDATE" if language == "en" else "C\u1eacP NH\u1eacT", "yellow"))
    return labels[:2]


async def create_edge_voice(text: str, output_path: Path, language: str) -> None:
    import edge_tts

    voice = "en-GB-RyanNeural" if language == "en" else "vi-VN-NamMinhNeural"
    communicate = edge_tts.Communicate(text, voice=voice)
    await communicate.save(str(output_path))


async def create_edge_voice_with_id(text: str, output_path: Path, voice_id: str) -> None:
    import edge_tts
    await edge_tts.Communicate(
        text, voice=voice_id, connect_timeout=8, receive_timeout=22
    ).save(str(output_path))


def clean_tts_text(text: str) -> str:
    text = normalize_text(text)
    text = re.sub(r"https?://\S+", "", text)
    text = text.replace("…", "...").replace("–", "-").replace("—", "-")
    text = re.sub(r"[^\w\sÀ-ỹ.,!?;:'\"%+\-/()]", " ", text, flags=re.UNICODE)
    return normalize_text(text).strip(" ,;:-")


def split_tts_request(text: str, max_chars: int = 360) -> list[str]:
    sentences = re.split(r"(?<=[.!?;:])\s+", clean_tts_text(text))
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        words = sentence.split()
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) > max_chars and current:
                chunks.append(current)
                current = word
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks or ["Tin tức mới nhất."]


def create_edge_audio_robust(text: str, output_path: Path, voice_id: str,
                             job_id: str = "", scene_number: int = 0) -> None:
    output_path = output_path.resolve()
    chunks = split_tts_request(text)
    parts: list[Path] = []
    for chunk_index, chunk in enumerate(chunks):
        part = output_path.with_name(f"{output_path.stem}-part{chunk_index + 1:02d}.mp3")
        last_error = ""
        for attempt in range(1, 5):
            part.unlink(missing_ok=True)
            try:
                asyncio.run(create_edge_voice_with_id(chunk, part, voice_id))
                if part.exists() and part.stat().st_size > 1000 and probe_media_duration(part):
                    last_error = ""
                    break
                last_error = "dịch vụ trả file audio rỗng"
            except Exception as exc:
                last_error = str(exc)
            if job_id:
                update_job(
                    job_id,
                    message=f"Voice cảnh {scene_number}: thử lại {attempt}/4 vì dịch vụ TTS chưa trả audio",
                )
            time.sleep(1.2 * attempt)
        if last_error:
            raise RuntimeError(
                f"Voice cảnh {scene_number} vẫn lỗi sau 4 lần thử: {shorten(last_error, 160)}"
            )
        parts.append(part)

    if len(parts) == 1:
        shutil.move(str(parts[0]), str(output_path))
        return
    concat_file = output_path.with_suffix(".parts.txt")
    concat_file.write_text("\n".join(f"file '{part.as_posix()}'" for part in parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c:a", "libmp3lame", "-q:a", "2", str(output_path),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for part in parts:
        part.unlink(missing_ok=True)
    concat_file.unlink(missing_ok=True)


def edge_voices_for_locale(locale: str) -> list[dict]:
    locale = locale if re.match(r"^[a-z]{2}-[A-Z]{2}$", locale or "") else "vi-VN"
    if locale in edge_voice_cache:
        return edge_voice_cache[locale]
    import edge_tts
    voices = asyncio.run(edge_tts.list_voices())
    items = []
    for voice in voices:
        voice_locale = str(voice.get("Locale") or "")
        if locale.startswith("en-"):
            if not voice_locale.startswith("en-"):
                continue
        elif voice_locale != locale:
            continue
        short_name = voice.get("ShortName") or voice.get("Name")
        if not short_name:
            continue
        items.append({
            "id": short_name,
            "name": short_name.replace(f"{voice_locale}-", "").replace("Neural", ""),
            "gender": voice.get("Gender", ""),
            "locale": voice_locale,
            "region": ENGLISH_LOCALE_NAMES.get(voice_locale, voice_locale),
            "engine": "edge",
            "natural": True,
        })
    if locale.startswith("en-"):
        locale_order = [
            locale, "en-GB", "en-US", "en-AU", "en-CA", "en-NZ", "en-IE",
            "en-SG", "en-IN", "en-ZA", "en-HK", "en-PH", "en-NG", "en-KE", "en-TZ",
        ]
        rank = {item_locale: index for index, item_locale in enumerate(dict.fromkeys(locale_order))}
        items.sort(key=lambda item: (rank.get(item["locale"], 999), item["gender"] != "Female", item["name"]))
        items = items[:ENGLISH_VOICE_LIMIT]
    edge_voice_cache[locale] = items
    return items


def validated_voice_id(value: object) -> str:
    """Keep the engine namespace while rejecting values that cannot be a known voice ID."""
    voice_id = normalize_text(str(value or ""))[:96]
    if re.fullmatch(r"omnivoice:[A-Za-z0-9_.-]{1,80}", voice_id):
        return voice_id
    if re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+(?:Multilingual)?Neural", voice_id):
        return voice_id
    return ""


def search_wikipedia_entity_images(query: str, limit: int = 8) -> list[dict]:
    params = {
        "action": "query",
        "format": "json",
        "origin": "*",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "0",
        "gsrlimit": str(max(limit, 8)),
        "prop": "pageimages",
        "piprop": "thumbnail|original",
        "pithumbsize": "1200",
    }
    try:
        response = requests.get(
            "https://en.wikipedia.org/w/api.php", params=params,
            headers={"User-Agent": "ArticleVideoTool/1.0"}, timeout=18,
        )
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
    except Exception:
        return []
    items = []
    for page in sorted(pages.values(), key=lambda item: int(item.get("index", 9999))):
        image = page.get("thumbnail") or page.get("original") or {}
        image_url = image.get("source")
        if not image_url:
            continue
        title = page.get("title", query)
        items.append({"url": image_url, "alt": title, "source": "wikipedia", "boost": 88})
        if len(items) >= limit:
            break
    return items


def create_edge_scene_voice_audio(scenes: list[dict], output_path: Path,
                                  voice_id: str, job_id: str) -> bool:
    segment_dir = output_path.parent / "voice-segments"
    segment_dir.mkdir(exist_ok=True)
    segment_paths: list[Path] = []
    durations: list[float] = []
    for index, scene in enumerate(scenes):
        segment_path = segment_dir / f"scene-{index + 1:02d}.mp3"
        create_edge_audio_robust(scene["voice_text"], segment_path, voice_id, job_id, index + 1)
        duration = probe_media_duration(segment_path) or estimated_speech_duration(scene["voice_text"], "vi" if voice_id.startswith("vi-") else "en")
        durations.append(duration)
        segment_paths.append(segment_path)
    concat_file = segment_dir / "concat.txt"
    concat_file.write_text("\n".join(f"file '{path.as_posix()}'" for path in segment_paths), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c:a", "pcm_s16le", str(output_path),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for scene, duration in zip(scenes, durations):
        scene["duration"] = max(1.8, duration)
    update_job(job_id, message=f"Đã dùng cố định voice {voice_id} và đồng bộ {len(scenes)} cảnh theo audio")
    return True


def create_gtts_voice(text: str, output_path: Path, language: str) -> None:
    from gtts import gTTS

    if language == "en":
        tts = gTTS(text=text, lang="en", tld="co.uk", slow=False)
    else:
        tts = gTTS(text=text, lang="vi", slow=False)
    tts.save(str(output_path))


def create_omnivoice_audio(text: str, output_path: Path, language: str) -> bool:
    voice = OMNIVOICE_UK_VOICE if language == "en" else OMNIVOICE_VI_VOICE
    payload = {
        "model": "tts-1",
        "input": text,
        "voice": voice,
        "response_format": "mp3",
    }
    try:
        response = requests.post(
            f"{OMNIVOICE_BASE_URL}/v1/audio/speech",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=180,
        )
        response.raise_for_status()
        output_path.write_bytes(response.content)
        return output_path.exists() and output_path.stat().st_size > 1000
    except Exception:
        return False


def create_voice_audio(text: str, output_path: Path, language: str, job_id: str) -> bool:
    text = shorten(text, 4200)
    if create_omnivoice_audio(text, output_path, language):
        update_job(job_id, message="Voice: OmniVoice Studio")
        return True
    update_job(job_id, message="OmniVoice chưa chạy hoặc chưa sẵn sàng, dùng fallback TTS")
    try:
        create_gtts_voice(text, output_path, language)
        update_job(job_id, message="Voice: Google TTS fallback")
        return True
    except Exception as exc:
        update_job(job_id, message=f"Google TTS lỗi, chuyển sang Edge TTS: {exc}")
    try:
        asyncio.run(create_edge_voice(text, output_path, language))
        return True
    except Exception as exc:
        update_job(job_id, message=f"TTS lỗi, video sẽ không có voice: {exc}")
        return False


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", strip_accents(text or ""), flags=re.UNICODE))


def significant_terms(text: str, limit: int = 18) -> list[str]:
    stopwords = VI_STOPWORDS | EN_STOPWORDS | {
        "video", "tin", "news", "update", "article", "hinh", "anh", "photo", "image",
        "bong", "football", "soccer", "cau", "thu", "doi", "tuyen", "club",
    }
    terms: list[str] = []
    seen: set[str] = set()
    for token in re.findall(r"\w+", strip_accents(text or "").lower(), flags=re.UNICODE):
        if len(token) < 4 or token in stopwords:
            continue
        if token not in seen:
            seen.add(token)
            terms.append(token)
        if len(terms) >= limit:
            break
    return terms


def selected_sentences_for_duration(sentences: list[str], duration: int, pace: str, language: str) -> list[str]:
    words_per_second = 2.15 if language == "vi" else 2.45
    pace_factor = {"quick": 1.12, "balanced": 1.0, "slow": 0.88}.get(pace, 1.0)
    budget = int(duration * words_per_second * pace_factor)
    budget = int(clamp(budget, 55, 310))

    picked: list[str] = []
    total = 0
    for sentence in sentences:
        clean = normalize_text(sentence)
        if not clean:
            continue
        count = max(1, word_count(clean))
        if picked and total + count > budget:
            break
        picked.append(clean)
        total += count
        if total >= budget * 0.88:
            break
    return picked or sentences[:1]


def chunk_sentences_for_scenes(sentences: list[str], duration: int, pace: str) -> list[str]:
    total_words = max(1, sum(word_count(sentence) for sentence in sentences))
    words_per_scene = {"quick": 15, "balanced": 19, "slow": 23}.get(pace, 17)
    target_count = int(clamp(math.ceil(total_words / words_per_scene), 3, 16))
    target_count = min(target_count, max(1, len(sentences)))
    target_words = max(8, math.ceil(total_words / target_count))

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    for sentence in sentences:
        count = max(1, word_count(sentence))
        if current and current_words + count > target_words * 1.28 and len(chunks) < target_count - 1:
            chunks.append(normalize_text(" ".join(current)))
            current = [sentence]
            current_words = count
        else:
            current.append(sentence)
            current_words += count
    if current:
        chunks.append(normalize_text(" ".join(current)))

    while len(chunks) > target_count:
        chunks[-2] = normalize_text(f"{chunks[-2]} {chunks[-1]}")
        chunks.pop()
    return chunks


def estimated_speech_duration(text: str, language: str) -> float:
    words_per_second = 2.15 if language == "vi" else 2.45
    return max(18.0, word_count(text) / words_per_second)


def apply_scene_timing(scenes: list[dict], total_duration: float) -> None:
    total_duration = float(clamp(total_duration, 18.0, 150.0))
    weights = [max(3, word_count(scene.get("voice_text") or scene.get("caption") or "")) for scene in scenes]
    weight_total = sum(weights) or len(scenes) or 1
    raw = [total_duration * weight / weight_total for weight in weights]
    softened = [max(2.4, value) for value in raw]
    scale = total_duration / max(0.1, sum(softened))
    for scene, value in zip(scenes, softened):
        scene["duration"] = max(2.1, value * scale)


def build_scene_shells(article: Article, duration: int, pace: str, headline_override: str, language: str) -> tuple[list[dict], str]:
    source_text = normalize_text(" ".join([article.description, article.body]))
    sentences = split_sentences(source_text) or [article.description or article.title]
    picked = selected_sentences_for_duration(sentences, duration, pace, language)
    chunks = chunk_sentences_for_scenes(picked, duration, pace)
    keywords = extract_keywords(f"{article.title} {article.description} {article.body}", 18)
    source_title = headline_override or article.title or ("News update" if language == "en" else "Video tin tức")

    scenes: list[dict] = []
    for index, chunk in enumerate(chunks):
        headline = make_headline(source_title if index == 0 else chunk, keywords, index, language)
        caption = shorten(translate_for_script(chunk, language), 92)
        labels = make_labels(f"{source_title} {chunk}", keywords, index, language)
        scenes.append({
            "duration": 4.0,
            "headline": headline,
            "caption": caption,
            "voice_text": chunk,
            "labels": labels,
            "image": "",
            "image_query": build_image_query(article, chunk, keywords, index),
            "sticker": choose_sticker(chunk, index),
            "variant": index % 5,
        })

    script_text = ". ".join(scene["voice_text"] for scene in scenes)
    apply_scene_timing(scenes, estimated_speech_duration(script_text, language))
    return scenes, script_text


def translate_scenes_to_english(article: Article, scenes: list[dict], job_id: str) -> str:
    update_job(job_id, stage="Dịch English", progress=32, message="Dịch kịch bản sang English UK")
    translated_title = translate_text(article.title, "en")
    if translated_title:
        article.title = translated_title
    for scene in scenes:
        voice_text = translate_text(scene.get("voice_text") or scene.get("caption", ""), "en")
        scene["voice_text"] = normalize_text(voice_text)
        scene["headline"] = shorten(translate_text(scene["headline"].title(), "en"), 42).upper()
        scene["caption"] = shorten(scene["voice_text"], 92)
        translated_labels = []
        for label_text, label_color in scene["labels"]:
            if re.search(r"[^\x00-\x7F]", label_text):
                translated_labels.append((shorten(translate_text(label_text.title(), "en"), 18).upper(), label_color))
            else:
                translated_labels.append((label_text, label_color))
        scene["labels"] = translated_labels
    script_text = ". ".join(scene.get("voice_text", scene.get("caption", "")) for scene in scenes)
    apply_scene_timing(scenes, estimated_speech_duration(script_text, "en"))
    return script_text


def flatten_omnivoice_items(data) -> list[dict]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in ("voices", "data", "items", "profiles", "results"):
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def omnivoice_item_id(item: dict) -> str:
    for key in ("id", "voice_id", "name", "slug", "value"):
        value = item.get(key)
        if value:
            return str(value)
    return ""


def choose_omnivoice_voice(language: str, items: list[dict]) -> str:
    configured = OMNIVOICE_UK_VOICE if language == "en" else OMNIVOICE_VI_VOICE
    if configured and configured != "default":
        return configured
    pattern = r"british|uk|en-gb|english" if language == "en" else r"vietnam|vietnamese|vi-vn|\bvi\b"
    for item in items:
        blob = strip_accents(str(item)).lower()
        if re.search(pattern, blob):
            voice_id = omnivoice_item_id(item)
            if voice_id:
                return voice_id
    return configured or "default"


def omnivoice_available_engines(data) -> set[str]:
    if not isinstance(data, dict):
        return set()
    engines = set()
    for item in data.get("engines", []):
        if isinstance(item, dict) and item.get("available"):
            engine_id = item.get("id")
            if engine_id:
                engines.add(str(engine_id))
    return engines


def omnivoice_voice_description(language: str) -> str:
    if language == "en":
        return (
            "British English news narrator, natural human voice, clear UK "
            "pronunciation, confident but not dramatic, medium pace."
        )
    return (
        "Vietnamese male news narrator, natural human voice, clear "
        "pronunciation, medium pace, professional tone."
    )


def create_omnivoice_direct_audio(text: str, output_path: Path, language: str,
                                  segments: list[str] | None = None,
                                  reference_audio: Path | None = None) -> tuple[bool, str, dict]:
    output_path = output_path.resolve()
    if not OMNIVOICE_PYTHON.exists():
        return False, f"khong tim thay Python OmniVoice: {OMNIVOICE_PYTHON}", {}
    if not OMNIVOICE_HELPER.exists():
        return False, f"khong tim thay helper OmniVoice: {OMNIVOICE_HELPER}", {}

    payload = {
        "text": text,
        "output": str(output_path),
        "language": language,
        "segments": segments or None,
        "reference_audio": str(reference_audio) if reference_audio and reference_audio.exists() else None,
    }
    env = os.environ.copy()
    env.update({
        "PYTHONIOENCODING": "utf-8",
        "HF_HOME": str(OMNIVOICE_CACHE_DIR / "huggingface"),
        "TRANSFORMERS_CACHE": str(OMNIVOICE_CACHE_DIR / "huggingface" / "transformers"),
        "TORCH_HOME": str(OMNIVOICE_CACHE_DIR / "torch"),
        "XDG_CACHE_HOME": str(OMNIVOICE_CACHE_DIR),
        "OMNIVOICE_VOXCPM_DEVICE": env.get("OMNIVOICE_VOXCPM_DEVICE", "cuda"),
        "OMNIVOICE_VOXCPM_STEPS": env.get("OMNIVOICE_VOXCPM_STEPS", "8"),
        "OMNIVOICE_UK_VOICE": env.get("OMNIVOICE_UK_VOICE", "expr-voice-2-m"),
    })
    timeout = int(clamp(240 + len(text) * 1.8, 600, 3600))
    last_detail = ""
    attempts = 2 if language == "vi" else 1
    for attempt in range(1, attempts + 1):
        try:
            result = subprocess.run(
                [str(OMNIVOICE_PYTHON), str(OMNIVOICE_HELPER)],
                input=json.dumps(payload, ensure_ascii=False),
                cwd=str(OMNIVOICE_STUDIO_DIR),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            last_detail = f"OmniVoice direct qua thoi gian {timeout}s"
            continue
        except Exception as exc:
            last_detail = str(exc)
            continue

        raw_detail = (result.stdout or result.stderr or "").strip()
        metadata = {}
        try:
            metadata = json.loads(raw_detail.splitlines()[-1]) if raw_detail else {}
        except Exception:
            metadata = {}
        detail = shorten(raw_detail, 260)
        if result.returncode == 0 and output_path.exists() and output_path.stat().st_size > 1000:
            retry_note = f", retry={attempt}" if attempt > 1 else ""
            return True, (detail or f"direct helper={OMNIVOICE_HELPER}") + retry_note, metadata
        last_detail = detail or f"OmniVoice direct exit code {result.returncode}"
        if attempt < attempts:
            time.sleep(3)
    return False, last_detail or "OmniVoice direct khong tao duoc file audio hop le", {}


def create_omnivoice_audio(text: str, output_path: Path, language: str) -> tuple[bool, str]:
    direct_ok, direct_detail, _ = create_omnivoice_direct_audio(text, output_path, language)
    if direct_ok:
        return True, direct_detail
    if language == "vi":
        return False, direct_detail

    items: list[dict] = []
    engines: set[str] = set()
    try:
        response = requests.get(f"{OMNIVOICE_BASE_URL}/v1/audio/voices", timeout=8)
        if response.ok:
            data = response.json()
            items = flatten_omnivoice_items(data)
            engines = omnivoice_available_engines(data)
    except Exception:
        items = []

    voice = choose_omnivoice_voice(language, items)
    last_error = ""
    models = []
    if language == "en" and "kittentts" in engines:
        models.append("kittentts")
    if not models:
        return False, direct_detail

    for model in models:
        payload = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": "wav",
            "speed": 1.0,
            "language": language,
        }
        if model == "voxcpm2":
            payload.update({
                "description": omnivoice_voice_description(language),
                "num_step": 8,
                "guidance_scale": 2.0,
            })
        try:
            response = requests.post(
                f"{OMNIVOICE_BASE_URL}/v1/audio/speech",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=1200,
            )
            if not response.ok:
                last_error = f"HTTP {response.status_code}: {shorten(response.text, 220)}"
                continue
            output_path.write_bytes(response.content)
            if output_path.exists() and output_path.stat().st_size > 1000:
                return True, f"voice={voice}, model={model}"
            last_error = "OmniVoice trả về file audio rỗng hoặc quá nhỏ"
        except Exception as exc:
            last_error = str(exc)
    return False, last_error or f"không kết nối được {OMNIVOICE_BASE_URL}"


def create_voice_audio(text: str, output_path: Path, language: str, job_id: str) -> bool:
    text = shorten(text, 5200)
    ok, detail = create_omnivoice_audio(text, output_path, language)
    if ok:
        update_job(job_id, message=f"Voice: OmniVoice Studio ({detail})")
        return True
    raise RuntimeError(
        "OmniVoice chưa tạo được voice tự nhiên. "
        f"Hãy mở OmniVoice Studio tại {OMNIVOICE_BASE_URL} rồi tạo lại preview. Chi tiết: {detail}"
    )


def create_scene_voice_audio(scenes: list[dict], output_path: Path, language: str,
                             job_id: str, voice_preview_id: str = "") -> bool:
    segments = [normalize_text(scene.get("voice_text", "")) for scene in scenes]
    text = ". ".join(item for item in segments if item)
    reference = VOICE_PREVIEW_DIR / f"{voice_preview_id}.wav" if voice_preview_id else None
    ok, detail, metadata = create_omnivoice_direct_audio(
        text, output_path, language, segments=segments, reference_audio=reference
    )
    if not ok:
        raise RuntimeError(f"Không tạo được voice đồng nhất. Chi tiết: {detail}")
    durations = metadata.get("durations") if isinstance(metadata, dict) else None
    if isinstance(durations, list) and len(durations) == len(scenes):
        for scene, duration in zip(scenes, durations):
            scene["duration"] = max(1.8, float(duration))
        update_job(job_id, message="Đã khóa một giọng và đồng bộ thời gian chính xác cho từng cảnh")
    else:
        measured = probe_media_duration(output_path)
        if measured:
            apply_scene_timing(scenes, measured)
    update_job(job_id, message=f"Voice đồng nhất: {detail}")
    return True


def create_selected_scene_voice_audio(scenes: list[dict], output_path: Path,
                                      language: str, job_id: str, voice_id: str,
                                      voice_preview_id: str = "") -> bool:
    """Route namespaced OmniVoice IDs and Edge IDs to their matching engine."""
    if voice_id.startswith("omnivoice:"):
        return create_scene_voice_audio(
            scenes, output_path, language, job_id, voice_preview_id
        )
    if voice_id:
        return create_edge_scene_voice_audio(scenes, output_path, voice_id, job_id)
    return create_scene_voice_audio(
        scenes, output_path, language, job_id, voice_preview_id
    )


def probe_media_duration(path: Path) -> float | None:
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return float(result.stdout.strip())
    except Exception:
        return None


def candidate_source(candidate: dict) -> str:
    return str(candidate.get("source", ""))


def trusted_article_image(candidate: dict) -> bool:
    return candidate_source(candidate) in {"metadata", "article", "article-hidden"}


def generic_image_candidate(candidate: dict) -> bool:
    blob = strip_accents(f"{candidate.get('url', '')} {candidate.get('alt', '')}").lower()
    return bool(re.search(
        r"(?:^|[/_.-])(logo|icon|sprite|placeholder|default|no[-_]?image|blank|avatar|favicon|loading)(?:[/_.-]|$)",
        blob,
    ))


def strict_web_match(candidate: dict, query: str, title: str) -> bool:
    haystack = strip_accents(f"{candidate.get('url', '')} {candidate.get('alt', '')}").lower()
    terms = significant_terms(f"{query} {title}", 20)
    hits = sum(1 for term in terms if term in haystack)
    if hits >= 2:
        return True
    title_terms = significant_terms(title, 8)
    return bool(title_terms and any(term in haystack for term in title_terms) and hits >= 1)


def specific_entity_query(query: str) -> bool:
    plain = strip_accents(query or "").lower()
    if re.search(r"lionel messi|antonela|roccuzzo|cristiano|ronaldo|neymar|mbappe|haaland", plain):
        return True
    return any(len(phrase.split()) >= 2 for phrase in named_phrases(query, 5))


def entity_candidate_match(candidate: dict, query: str) -> bool:
    haystack = strip_accents(f"{candidate.get('url', '')} {candidate.get('alt', '')}").lower()
    plain = strip_accents(query or "").lower()
    if re.search(r"map|political-map|blank-map|stock-photo-map|worldatlas|alamy", haystack):
        return False
    lead_terms = significant_terms(" ".join((query or "").split()[:2]), 2)
    if len(lead_terms) >= 2:
        return all(term in haystack for term in lead_terms)
    required: list[str] = []
    if "messi" in plain:
        required.append("messi")
    if "antonela" in plain or "roccuzzo" in plain:
        required.extend(["antonela", "roccuzzo"])
    if not required:
        for phrase in named_phrases(query, 6):
            terms = significant_terms(phrase, 4)
            if terms:
                required.append(terms[-1])
    required = [term for term in dict.fromkeys(required) if len(term) >= 4]
    if not required:
        return True
    return any(term in haystack for term in required)


def sorted_candidates_for_scene(candidates: list[dict], query: str, title: str, allow_web: bool) -> list[dict]:
    trusted = []
    web = []
    specific = specific_entity_query(query)
    for order, candidate in enumerate(candidates):
        enriched = dict(candidate)
        enriched["_order"] = order
        if generic_image_candidate(enriched):
            continue
        if trusted_article_image(enriched):
            trusted.append(enriched)
        elif allow_web and strict_web_match(enriched, query, title) and (not specific or entity_candidate_match(enriched, query)):
            web.append(enriched)

    def scene_score(candidate: dict) -> int:
        score = image_score(candidate, query, title)
        if specific:
            if candidate in web:
                score += 38
            elif not strict_web_match(candidate, query, title):
                score -= 34
        return score

    if specific and web:
        # Khi câu có tên người/CLB/địa danh, ảnh web đã khớp entity phải đứng
        # trước ảnh chung của bài báo để tránh logo hoặc ảnh minh họa sai cảnh.
        web.sort(key=scene_score, reverse=True)
        trusted.sort(key=lambda c: (scene_score(c), -int(c.get("_order", 0))), reverse=True)
        lead_terms = significant_terms(" ".join(query.split()[:2]), 2)
        exact_entity = [
            candidate for candidate in web
            if len(lead_terms) >= 2 and all(
                term in strip_accents(f"{candidate.get('url', '')} {candidate.get('alt', '')}").lower()
                for term in lead_terms
            )
        ]
        if exact_entity:
            exact_ids = {candidate.get("url") for candidate in exact_entity}
            return exact_entity + [candidate for candidate in web if candidate.get("url") not in exact_ids] + trusted
        return web + trusted
    trusted.sort(key=lambda c: (scene_score(c), -int(c.get("_order", 0))), reverse=True)
    web.sort(key=scene_score, reverse=True)
    return trusted + web


def collect_scene_images(article: Article, scenes: list[dict], job_dir: Path, use_web_search: bool, job_id: str) -> list[dict]:
    image_dir = job_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    used_hashes: set[str] = set()
    used_urls: set[str] = set()
    downloaded: list[dict] = []
    article_pool = list(article.image_candidates)
    for scene_index, scene in enumerate(scenes):
        query = scene.get("image_query") or scene.get("voice_text") or article.title
        candidates = list(article_pool)
        seen = {candidate["url"] for candidate in candidates if candidate.get("url")}
        allow_web = bool(use_web_search)
        update_job(
            job_id,
            stage="Đang chọn ảnh",
            progress=24 + scene_index,
            message=f"Cảnh {scene_index + 1}: chọn ảnh khớp '{shorten(query, 58)}'",
        )
        if allow_web:
            for candidate in search_wikipedia_entity_images(query, 8):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", query), "wikipedia", candidate.get("boost", 0))
            for candidate in search_google_images(query, 10):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", ""), candidate.get("source", "google-images"), candidate.get("boost", 0))
            for candidate in search_bing_images(query, 14):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", ""), candidate.get("source", "bing-images"), candidate.get("boost", 0))
            for candidate in search_wikimedia_images(query, 6):
                add_candidate(candidates, seen, candidate["url"], candidate.get("alt", query), "wikimedia", candidate.get("boost", 0))

        picked = None
        for candidate in sorted_candidates_for_scene(candidates, query, article.title, allow_web)[:52]:
            url = candidate.get("url", "")
            if not url or url in used_urls:
                continue
            digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:14]
            target = image_dir / f"scene{scene_index + 1:02d}-{digest}.jpg"
            result = download_image(url, target, candidate.get("referer") or article.url)
            if not result:
                continue
            _, original_size, image_hash = result
            if image_hash in used_hashes:
                target.unlink(missing_ok=True)
                continue
            used_hashes.add(image_hash)
            used_urls.add(url)
            picked = {
                "path": str(target),
                "url": url,
                "alt": candidate.get("alt", ""),
                "source": candidate.get("source", "web"),
                "size": original_size,
            }
            downloaded.append(picked)
            break
        scene["image"] = picked["path"] if picked else ""
        if picked:
            update_job(job_id, message=f"Cảnh {scene_index + 1}: dùng ảnh từ {picked['source']}")
        else:
            update_job(job_id, message=f"Cảnh {scene_index + 1}: không có ảnh đủ khớp, dùng nền tự tạo")
    manifest = [
        {
            "scene": index + 1,
            "voice_text": scene.get("voice_text", ""),
            "query": scene.get("image_query", ""),
            "image": next((item for item in downloaded if item["path"] == scene.get("image")), None),
        }
        for index, scene in enumerate(scenes)
    ]
    (job_dir / "image-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return downloaded


def process_job(job_id: str, payload: dict) -> None:
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(exist_ok=True)
    try:
        url = payload.get("url", "").strip()
        duration_value = payload.get("duration", "auto")
        duration = 60 if str(duration_value) == "auto" else int(clamp(float(duration_value), 30, 150))
        pace = payload.get("pace", "quick")
        headline = normalize_text(payload.get("headline", ""))
        locale = payload.get("locale", "vi-VN")
        language = "vi" if locale.startswith("vi-") else "en"
        use_voice = bool(payload.get("voice", True))
        use_web_search = bool(payload.get("websearch", True))
        style = payload.get("style", "engaging") if payload.get("style") in {"faithful", "engaging", "fun"} else "engaging"
        voice_preview_id = re.sub(r"[^a-f0-9]", "", str(payload.get("voice_preview_id", "")))[:32]
        voice_id = validated_voice_id(payload.get("voice_id", ""))

        update_job(job_id, status="running", stage="Đang đọc bài báo", progress=6, message="Bắt đầu lấy nội dung bài báo")
        article = extract_article(url)
        if headline:
            article.title = headline
        update_job(job_id, progress=18, message=f"Tiêu đề: {shorten(article.title, 90)}")

        if str(duration_value) == "auto":
            duration = auto_duration_for_article(article, pace)
        scenes, script_text = build_scene_shells(article, duration, pace, headline, language, style)
        update_job(job_id, stage="Đang dựng kịch bản", progress=22, message=f"Tạo {len(scenes)} cảnh cho video {duration} giây")

        images = collect_scene_images(article, scenes, job_dir, use_web_search, job_id)
        update_job(job_id, progress=38, message=f"Dùng {len(images)} ảnh không trùng để dựng video")

        if language == "en":
            script_text = translate_scenes_to_english(article, scenes, job_id)

        audio_path = None
        if use_voice:
            audio_path = job_dir / "voice.wav"
            voice_label = "giọng UK" if language == "en" else "giọng tiếng Việt"
            update_job(job_id, stage="Đang tạo giọng đọc", progress=42, message=f"Tạo {voice_label}")
            if not create_voice_audio(script_text, audio_path, language, job_id):
                audio_path = None

        slug = safe_filename(article.title)
        preview_path = job_dir / f"{slug}-{language}-preview.mp4"
        jobs[job_id]["slug"] = slug
        jobs[job_id]["language"] = language
        jobs[job_id]["preview_path"] = str(preview_path)
        update_job(job_id, stage="Đang render preview", progress=46, message="Bắt đầu render preview MP4 dọc 720x1280")
        render_video(job_id, scenes, article, preview_path, audio_path)

        update_job(job_id, status="preview", stage="Preview sẵn sàng", progress=100, output=preview_path.name, message="Preview đã sẵn sàng, hãy xem trước rồi bấm Save nếu ưng")
    except Exception as exc:
        update_job(job_id, status="error", stage="Có lỗi", progress=100, message=str(exc))


def process_job(job_id: str, payload: dict) -> None:
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(exist_ok=True)
    try:
        url = payload.get("url", "").strip()
        duration_value = payload.get("duration", "auto")
        duration = 60 if str(duration_value) == "auto" else int(clamp(float(duration_value), 30, 150))
        pace = payload.get("pace", "quick")
        headline = normalize_text(payload.get("headline", ""))
        locale = payload.get("locale", "vi-VN")
        language = "vi" if locale.startswith("vi-") else "en"
        use_voice = bool(payload.get("voice", True))
        use_web_search = bool(payload.get("websearch", True))
        style = payload.get("style", "engaging") if payload.get("style") in {"faithful", "engaging", "fun"} else "engaging"
        voice_preview_id = re.sub(r"[^a-f0-9]", "", str(payload.get("voice_preview_id", "")))[:32]
        voice_id = validated_voice_id(payload.get("voice_id", ""))

        update_job(job_id, status="running", stage="Đang đọc bài báo", progress=6, message="Bắt đầu lấy nội dung bài báo")
        article = extract_article(url)
        if headline:
            article.title = headline
        update_job(job_id, progress=18, message=f"Tiêu đề: {shorten(article.title, 90)}")

        if str(duration_value) == "auto":
            duration = auto_duration_for_article(article, pace)
        scenes, script_text = build_scene_shells(article, duration, pace, headline, language, style)
        update_job(
            job_id,
            stage="Đang dựng kịch bản",
            progress=22,
            message=f"Tạo {len(scenes)} cảnh theo mục tiêu {duration} giây, không lặp câu",
        )

        if language == "en":
            script_text = translate_scenes_to_english(article, scenes, job_id)

        audio_path = None
        if use_voice:
            audio_path = job_dir / "voice.wav"
            voice_label = "giọng UK English" if language == "en" else "giọng tiếng Việt"
            voice_engine = "OmniVoice" if voice_id.startswith("omnivoice:") else "Edge Neural"
            update_job(job_id, stage="Đang tạo giọng đọc", progress=34, message=f"Tạo {voice_label} bằng {voice_engine}")
            create_selected_scene_voice_audio(
                scenes, audio_path, language, job_id, voice_id, voice_preview_id
            )
            script_text = ". ".join(scene["voice_text"] for scene in scenes)
            measured_duration = None
            if measured_duration:
                apply_scene_timing(scenes, measured_duration)
                update_job(
                    job_id,
                    progress=38,
                    message=f"Độ dài voice thực tế {measured_duration:.1f}s, đã cân lại thời lượng từng cảnh",
                )
        else:
            estimated_duration = estimated_speech_duration(script_text, language)
            apply_scene_timing(scenes, estimated_duration)
            update_job(job_id, progress=34, message=f"Không tạo voice, dùng nhịp kịch bản ước tính {estimated_duration:.1f}s")

        images = collect_scene_images(article, scenes, job_dir, use_web_search, job_id)
        update_job(job_id, progress=42, message=f"Dùng {len(images)} ảnh không trùng để dựng video")

        slug = safe_filename(article.title)
        preview_path = job_dir / f"{slug}-{language}-preview.mp4"
        jobs[job_id]["slug"] = slug
        jobs[job_id]["language"] = language
        jobs[job_id]["preview_path"] = str(preview_path)
        actual_duration = sum(scene["duration"] for scene in scenes)
        update_job(job_id, stage="Đang render preview", progress=46, message=f"Bắt đầu render preview MP4 dọc 720x1280, dài khoảng {actual_duration:.1f}s")
        render_video(job_id, scenes, article, preview_path, audio_path)

        update_job(job_id, status="preview", stage="Preview sẵn sàng", progress=100, output=preview_path.name, message="Preview đã sẵn sàng, hãy xem trước rồi bấm Save nếu ưng")
    except Exception as exc:
        update_job(job_id, status="error", stage="Có lỗi", progress=100, message=str(exc))


def clean_sentence_key(text: str) -> str:
    return re.sub(r"\W+", " ", strip_accents(text or "").lower(), flags=re.UNICODE).strip()


def selected_sentences_for_duration(sentences: list[str], duration: int, pace: str, language: str) -> list[str]:
    words_per_second = 2.15 if language == "vi" else 2.45
    pace_factor = {"quick": 1.12, "balanced": 1.0, "slow": 0.88}.get(pace, 1.0)
    budget = int(clamp(duration * words_per_second * pace_factor, 55, 310))

    picked: list[str] = []
    seen: set[str] = set()
    total = 0
    for sentence in sentences:
        clean = normalize_text(sentence)
        key = clean_sentence_key(clean)
        if not clean or len(key) < 18 or key in seen:
            continue
        if any(key in old or old in key for old in seen if min(len(key), len(old)) > 40):
            continue
        count = max(1, word_count(clean))
        if picked and total + count > budget and len(picked) >= 3:
            break
        picked.append(clean)
        seen.add(key)
        total += count
        if total >= budget * 0.88 and len(picked) >= 3:
            break
    return picked or sentences[:1]


def named_phrases(text: str, limit: int = 8) -> list[str]:
    stop = {
        "Dan", "Tu", "Nhung", "Dang", "Sau", "Thanh", "Cong", "Cua", "Nam",
        "Nguoi", "Mot", "Theo", "Video", "Tin", "Anh", "Nguon", "Bai",
    }
    tokens = re.findall(r"\b(?:[A-ZĐ][\wÀ-ỹ']+|[A-Z]{2,})\b", text or "", flags=re.UNICODE)
    clean_tokens = [token for token in tokens if strip_accents(token) not in stop]
    phrases: list[str] = []
    for index, token in enumerate(clean_tokens):
        if token.isupper() or len(token) > 3:
            phrases.append(token)
        if index + 1 < len(clean_tokens):
            first = clean_tokens[index]
            second = clean_tokens[index + 1]
            if not first.isupper() and not second.isupper():
                phrases.append(f"{first} {second}")
        if index + 2 < len(clean_tokens):
            trio = clean_tokens[index:index + 3]
            if all(not item.isupper() for item in trio):
                phrases.append(" ".join(trio))

    deduped: list[str] = []
    seen: set[str] = set()
    for phrase in phrases:
        key = strip_accents(phrase).lower()
        if key not in seen and len(key) >= 3:
            seen.add(key)
            deduped.append(phrase)
        if len(deduped) >= limit:
            break
    return deduped


def make_headline(text: str, keywords: list[str], index: int, language: str) -> str:
    if index == 0:
        return shorten(text, 46).upper()
    names = [phrase for phrase in named_phrases(text, 4) if strip_accents(phrase).lower() not in {"argentina", "wag"}]
    if names:
        return shorten(" ".join(names[:2]), 36).upper()
    keys = [word for word in significant_terms(text, 8) if word not in {"argentina", "football"}]
    if keys:
        return shorten(" ".join(keys[:5]), 34).upper()
    return "NEWS UPDATE" if language == "en" else "TIN CHÍNH"


def build_image_query(article: Article, sentence: str, keywords: list[str], index: int) -> str:
    text = f"{article.title} {sentence}"
    parts: list[str] = []
    phrases = named_phrases(text, 10)
    for phrase in phrases:
        clean = strip_accents(phrase).lower()
        if clean in {"dan", "tu", "nhung", "dang", "sau"}:
            continue
        if phrase.upper() == "MU":
            parts.append("Manchester United")
        parts.append(phrase)

    if re.search(r"\bwag\b|vo|ban gai|chuyen tinh|girlfriend|wife", strip_accents(text).lower(), re.I):
        parts.extend(["Argentina WAG", "football wives girlfriends"])
    if re.search(r"messi|antonela", strip_accents(text).lower(), re.I):
        parts.extend(["Lionel Messi", "Antonela Roccuzzo"])

    parts.extend(significant_terms(sentence, 6))
    parts.extend(significant_terms(article.title, 5))

    deduped: list[str] = []
    seen: set[str] = set()
    for part in parts:
        part = normalize_text(part)
        key = strip_accents(part).lower()
        if len(key) < 3 or key in seen:
            continue
        seen.add(key)
        deduped.append(part)
        if len(deduped) >= 10:
            break
    return " ".join(deduped) or article.title


def named_phrases(text: str, limit: int = 8) -> list[str]:
    stop = {
        "Dan", "Tu", "Nhung", "Dang", "Sau", "Thanh", "Cong", "Cua", "Nam",
        "Nguoi", "Mot", "Theo", "Video", "Tin", "Anh", "Nguon", "Bai", "Cap",
    }
    tokens = re.findall(r"\b(?:[A-ZĐ][\wÀ-ỹ']+|[A-Z]{2,})\b", text or "", flags=re.UNICODE)
    tokens = [token for token in tokens if strip_accents(token) not in stop]
    candidates: list[tuple[int, int, str]] = []
    for index, token in enumerate(tokens):
        if index + 2 < len(tokens) and all(not item.isupper() for item in tokens[index:index + 3]):
            candidates.append((index, 3, " ".join(tokens[index:index + 3])))
        if index + 1 < len(tokens) and not token.isupper() and not tokens[index + 1].isupper():
            candidates.append((index, 2, f"{token} {tokens[index + 1]}"))
        if token.isupper() or len(token) > 3:
            candidates.append((index, 1, token))

    candidates.sort(key=lambda item: (-item[1], item[0]))
    picked: list[str] = []
    seen: set[str] = set()
    for _, _, phrase in candidates:
        key = strip_accents(phrase).lower()
        if len(key) < 3 or key in seen:
            continue
        if any(key in old or old in key for old in seen):
            continue
        seen.add(key)
        picked.append(phrase)
        if len(picked) >= limit:
            break
    picked.sort(key=lambda phrase: text.find(phrase) if phrase in text else 9999)
    return picked[:limit]


def make_headline(text: str, keywords: list[str], index: int, language: str) -> str:
    if index == 0:
        return shorten(text, 46).upper()
    plain = strip_accents(text).lower()
    if "messi" in plain and "antonela" in plain:
        return "MESSI & ANTONELA"
    if "rosario" in plain and ("2017" in plain or "5 tuoi" in plain):
        return "MESSI & ANTONELA"
    names = [
        phrase for phrase in named_phrases(text, 4)
        if strip_accents(phrase).lower() not in {"argentina", "wag"}
    ]
    if names:
        return shorten(" ".join(names[:2]), 36).upper()
    keys = [word for word in significant_terms(text, 8) if word not in {"argentina", "football"}]
    if keys:
        return shorten(" ".join(keys[:5]), 34).upper()
    return "NEWS UPDATE" if language == "en" else "TIN CHÍNH"


def build_image_query(article: Article, sentence: str, keywords: list[str], index: int) -> str:
    plain = strip_accents(f"{article.title} {sentence}").lower()
    if "rosario" in plain and ("2017" in plain or "5 tuoi" in plain):
        return "Lionel Messi Antonela Roccuzzo wedding Rosario 2017"
    if re.search(r"messi|antonela|roccuzzo", plain, re.I):
        return "Lionel Messi Antonela Roccuzzo Argentina WAG"
    parts: list[str] = []
    covered: set[str] = set()
    seen_phrases: set[str] = set()

    def add_part(part: str) -> None:
        part = normalize_text(part)
        key = strip_accents(part).lower()
        words = significant_terms(part, 8) or [key]
        if len(key) < 3 or key in seen_phrases:
            return
        if all(word in covered for word in words):
            return
        seen_phrases.add(key)
        covered.update(words)
        parts.append(part)

    if re.search(r"\bwag\b|vo|ban gai|chuyen tinh|girlfriend|wife", plain, re.I):
        add_part("Argentina WAG")
        add_part("football wives girlfriends")
    if re.search(r"messi|antonela", plain, re.I):
        add_part("Lionel Messi")
        add_part("Antonela Roccuzzo")
    if "rosario" in plain and ("2017" in plain or "5 tuoi" in plain):
        add_part("Lionel Messi")
        add_part("Antonela Roccuzzo")

    for phrase in named_phrases(sentence, 8):
        clean = strip_accents(phrase).lower()
        if clean in {"argentina", "wag"}:
            continue
        add_part(phrase)
    for term in significant_terms(sentence, 8):
        add_part(term)
    for term in significant_terms(article.title, 5):
        add_part(term)
    return " ".join(parts[:10]) or article.title


def merge_continuation_chunks(chunks: list[str]) -> list[str]:
    merged: list[str] = []
    for chunk in chunks:
        plain = strip_accents(chunk).lower()
        if (
            merged
            and "rosario" in plain
            and ("2017" in plain or "5 tuoi" in plain)
            and re.search(r"messi|antonela|roccuzzo", strip_accents(merged[-1]).lower())
        ):
            merged[-1] = normalize_text(f"{merged[-1]} {chunk}")
            continue
        merged.append(chunk)
    return merged


def auto_duration_for_article(article: Article, pace: str) -> int:
    words = word_count(normalize_text(f"{article.description} {article.body}"))
    pace_factor = {"quick": 0.88, "balanced": 1.0, "slow": 1.12}.get(pace, 1.0)
    # Bài ngắn không bị kéo lê; bài dài có thêm thời gian nhưng vẫn phù hợp video dọc.
    return int(clamp((32 + words * 0.16) * pace_factor, 35, 150))


def engaging_script_text(text: str, index: int, total: int, language: str, style: str) -> str:
    clean = normalize_text(text)
    if style == "faithful" or not clean:
        return clean
    if language == "en":
        hooks = ["Here is the twist:", "Now, this gets interesting:", "But wait:", "The key detail is:"]
        endings = ["That is worth watching.", "Quite a turn, isn't it?", "And that changes the picture."]
    else:
        hooks = ["Điểm đáng chú ý là:", "Chuyện bắt đầu thú vị đây:", "Nhưng khoan, còn chi tiết này:", "Mấu chốt nằm ở đây:"]
        endings = ["Nghe là thấy có chuyện rồi!", "Khúc này mới thật sự đáng chú ý.", "Và thế là câu chuyện đổi chiều."]
    if index == 0:
        prefix = "Tin này đang khiến nhiều người chú ý: " if language == "vi" else "This story has everyone talking: "
    else:
        prefix = hooks[index % len(hooks)] + " "
    result = prefix + clean[0].lower() + clean[1:] if len(clean) > 1 else prefix + clean
    if style == "fun" and (index == total - 1 or index % 3 == 2):
        result = f"{result} {endings[index % len(endings)]}"
    return normalize_text(result)


def build_scene_shells(article: Article, duration: int, pace: str, headline_override: str,
                       language: str, style: str = "engaging") -> tuple[list[dict], str]:
    source_text = normalize_text(" ".join([article.description, article.body]))
    sentences = split_sentences(source_text) or [article.description or article.title]
    picked = selected_sentences_for_duration(sentences, duration, pace, language)
    chunks = merge_continuation_chunks(chunk_sentences_for_scenes(picked, duration, pace))
    keywords = extract_keywords(f"{article.title} {article.description} {article.body}", 18)
    source_title = headline_override or article.title or ("News update" if language == "en" else "Video tin tức")

    scenes: list[dict] = []
    for index, chunk in enumerate(chunks):
        voice_text = engaging_script_text(chunk, index, len(chunks), language, style)
        headline = make_headline(source_title if index == 0 else chunk, keywords, index, language)
        caption = shorten(translate_for_script(voice_text, language), 92)
        labels = make_labels(f"{source_title} {chunk}", keywords, index, language)
        scenes.append({
            "duration": 4.0,
            "headline": headline,
            "caption": caption,
            "voice_text": voice_text,
            "source_text": chunk,
            "labels": labels,
            "image": "",
            "image_query": build_image_query(article, chunk, keywords, index),
            "sticker": choose_sticker(chunk, index),
            "variant": index % 5,
            "motion": index % 8,
        })

    script_text = ". ".join(scene["voice_text"] for scene in scenes)
    apply_scene_timing(scenes, estimated_speech_duration(script_text, language))
    return scenes, script_text


@app.route("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/api/projects")
def list_saved_projects():
    return jsonify({"projects": project_database.list_projects()})


@app.get("/api/projects/<project_id>")
def saved_project(project_id: str):
    bundle = project_database.project_bundle(project_id)
    if bundle is None:
        return jsonify({"error": "Không tìm thấy dự án"}), 404
    return jsonify(bundle)


@app.post("/api/projects/analyze")
def analyze_project():
    payload = request.get_json(force=True, silent=True) or {}
    locale = str(payload.get("language") or "vi")
    language = "vi" if locale.startswith("vi") else "en"
    raw_duration = payload.get("duration")
    duration = int(raw_duration) if str(raw_duration).isdigit() else None
    pace_map = {"quick": "fast", "balanced": "natural", "slow": "slow"}
    try:
        result = ProjectPipeline(database=project_database).analyze(
            url=str(payload.get("url") or ""),
            language=language,
            duration=duration,
            pace=pace_map.get(str(payload.get("pace")), "natural"),
            mode=str(payload.get("mode") or "auto_safe"),
        )
        return jsonify(result)
    except UnsafeUrlError as exc:
        return jsonify({"error": str(exc)}), 400
    except requests.RequestException as exc:
        return jsonify({"error": f"Không tải được bài báo: {shorten(str(exc), 240)}"}), 502
    except Exception as exc:
        return jsonify({"error": f"Không phân tích được bài báo: {shorten(str(exc), 240)}"}), 500


@app.get("/api/pronunciations")
def pronunciation_list():
    language = "vi" if request.args.get("language", "vi").startswith("vi") else "en"
    return jsonify(
        {"language": language, "entries": project_database.list_pronunciations(language)}
    )


@app.post("/api/pronunciations")
def pronunciation_save():
    payload = request.get_json(force=True, silent=True) or {}
    language = "vi" if str(payload.get("language", "vi")).startswith("vi") else "en"
    try:
        dictionary = PronunciationDictionary(language, project_database)
        dictionary.save(str(payload.get("display_text", "")), str(payload.get("speech_text", "")))
        return jsonify({"saved": True, "entries": dictionary.entries})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


def _scene_model(scene_row: dict) -> ScenePlan:
    scene_metadata = json.loads(scene_row.get("metadata_json") or "{}")
    entities = meaningful_entities(
        [
            scene_metadata.get("main_entity", ""),
            *scene_metadata.get("secondary_entities", []),
        ]
    )
    scene_metadata["main_entity"] = entities[0] if entities else ""
    scene_metadata["secondary_entities"] = entities[1:]
    search_queries = json.loads(scene_row.get("search_queries_json") or "[]")
    if entities:
        search_queries = build_search_queries(entities[0], scene_row.get("visual_brief", ""))
    return ScenePlan(
        **{
            **scene_metadata,
            **{key: scene_row[key] for key in (
                "id", "order_index", "start_time", "end_time", "duration", "voice_text",
                "speech_text", "subtitle_text", "overlay_label", "overlay_headline",
                "visual_brief", "status",
            )},
            "fact_ids": json.loads(scene_row.get("fact_ids_json") or "[]"),
            "search_queries": search_queries,
        }
    )


def _bundle_models(project_id: str, scene_id: str):
    bundle = project_database.project_bundle(project_id)
    if not bundle:
        raise ValueError("Không tìm thấy dự án")
    scene_row = next((item for item in bundle["scenes"] if item["id"] == scene_id), None)
    if not scene_row:
        raise ValueError("Không tìm thấy cảnh")
    scene = _scene_model(scene_row)
    article_row = bundle["article"]
    article_metadata = json.loads(article_row.get("metadata_json") or "{}")
    article = ArticleDocument(
        url=bundle["project"]["source_url"],
        canonical_url=article_row["canonical_url"],
        publisher=article_row["publisher"],
        title=article_row["title"],
        subtitle=article_row["subtitle"],
        author=article_row["author"],
        published_at=article_row["published_at"],
        updated_at=article_row["updated_at"],
        paragraphs=[part for part in (article_row["body"] or "").split("\n\n") if part],
        warnings=json.loads(article_row.get("warnings_json") or "[]"),
        **article_metadata,
    )
    facts = [
        Fact(
            id=item["id"],
            claim=item["claim"],
            source_quote=item["source_quote"],
            source_url=item["source_url"],
            source_name=item["source_name"],
            source_type=item["source_type"],
            paragraph_index=item["paragraph_index"],
            entities=json.loads(item.get("entities_json") or "[]"),
            confidence=item["confidence"],
            verification_status=item["verification_status"],
        )
        for item in bundle["facts"]
    ]
    return bundle, scene, article, facts


@app.post("/api/projects/<project_id>/scenes/<scene_id>/media/search")
def search_scene_media(project_id: str, scene_id: str):
    try:
        _, scene, article, facts = _bundle_models(project_id, scene_id)
        config = load_config()
        project_root = (
            resolve_project_path(config, config["app"]["projects_dir"]) / project_id
        )
        candidates, approved = MediaPipeline(
            config["media"]["auto_accept_score"],
            config["media"]["manual_review_score"],
        ).select_or_graphic(
            scene,
            article,
            facts,
            project_root / "media" / "graphics",
            include_external=True,
        )
        project_database.replace_media_candidates(scene_id, candidates, approved)
        return jsonify(
            {
                "selected_id": approved.id,
                "candidates": [item.model_dump() for item in candidates],
            }
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    except Exception as exc:
        return jsonify({"error": f"Không tìm lại được media: {shorten(str(exc), 220)}"}), 500


@app.post("/api/projects/<project_id>/scenes/<scene_id>/media/upload")
def upload_scene_media(project_id: str, scene_id: str):
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return jsonify({"error": "Chưa chọn file"}), 400
    try:
        _bundle_models(project_id, scene_id)
        config = load_config()
        upload_dir = (
            resolve_project_path(config, config["app"]["projects_dir"])
            / project_id / "media" / "uploads"
        )
        upload_dir.mkdir(parents=True, exist_ok=True)
        filename = secure_filename(upload.filename)
        suffix = Path(filename).suffix.lower()
        path = upload_dir / f"{uuid.uuid4().hex}{suffix}"
        upload.save(path)
        media_type = validate_upload(path)
        item = MediaCandidate(
            id=uuid.uuid4().hex,
            scene_id=scene_id,
            media_type=media_type,
            local_path=str(path),
            source_domain="local-upload",
            title=filename,
            license_name="User supplied",
            final_score=100,
            approved=True,
            manually_selected=True,
            validation_notes="Uploaded and manually selected by user.",
        )
        project_database.replace_media_candidates(scene_id, [item], item)
        return jsonify(item.model_dump())
    except ValueError as exc:
        if "path" in locals():
            path.unlink(missing_ok=True)
        return jsonify({"error": str(exc)}), 400


@app.post("/api/scenes/<scene_id>/media/<candidate_id>/select")
def select_scene_media(scene_id: str, candidate_id: str):
    if not project_database.select_media(scene_id, candidate_id):
        return jsonify({"error": "Không tìm thấy media cho cảnh"}), 404
    return jsonify({"selected": True, "scene_id": scene_id, "candidate_id": candidate_id})


@app.get("/project-media/<candidate_id>")
def project_media_file(candidate_id: str):
    item = project_database.media_candidate(candidate_id)
    if not item or not item.get("local_path"):
        return jsonify({"error": "Không tìm thấy file media"}), 404
    config = load_config()
    storage_root = Path(config["storage"]["root"]).resolve()
    path = Path(item["local_path"]).resolve()
    if storage_root not in path.parents or not path.exists():
        return jsonify({"error": "Đường dẫn media không hợp lệ"}), 404
    return send_from_directory(path.parent, path.name, as_attachment=False)


@app.get("/api/voices")
def voice_list():
    locale = request.args.get("locale", "vi-VN")
    try:
        voices = edge_voices_for_locale(locale)
    except Exception as exc:
        return jsonify({"error": f"Không tải được danh sách voice: {shorten(str(exc), 180)}"}), 500
    omnivoice_profiles = []
    for profile in VoiceRegistry().list_profiles():
        profile_language = str(profile.get("language", "")).lower()
        if profile_language not in {"", "multilingual"}:
            if locale.startswith("vi") and not profile_language.startswith(("vi", "vietnam")):
                continue
            if locale.startswith("en") and not profile_language.startswith(("en", "english")):
                continue
        omnivoice_profiles.append(
            {
                "id": f"omnivoice:{profile['id']}",
                "name": f"OmniVoice — {profile['name']}",
                "gender": "AI local",
                "engine": "omnivoice",
                "natural": True,
            }
        )
    combined = omnivoice_profiles + voices
    return jsonify({
        "locale": locale,
        "voices": combined,
        "edge_voice_count": len(voices),
        "message": (
            f"Có {len(voices)} giọng English Neural để nghe thử."
            if locale.startswith("en-") else f"Có {len(combined)} giọng để nghe thử."
        ),
    })


@app.get("/api/omnivoice/health")
def omnivoice_health():
    return jsonify(OmniVoiceService().health())


def _run_voice_job(job_id: str, project_id: str, voice_id: str):
    job = voice_jobs[job_id]
    try:
        bundle = project_database.project_bundle(project_id)
        if not bundle:
            raise ValueError("Không tìm thấy dự án")
        scenes = [_scene_model(row) for row in bundle["scenes"]]
        config = load_config()
        project_root = (
            resolve_project_path(config, config["app"]["projects_dir"]) / project_id
        )

        def report(progress: int, stage: str):
            job.update(progress=progress, stage=stage)

        result = generate_project_voice(
            project_id,
            scenes,
            voice_id.removeprefix("omnivoice:") or "default",
            bundle["project"]["language"],
            project_root,
            project_database,
            report,
        )
        job.update(status="done", progress=100, stage="Voice đã sẵn sàng", result=result)
    except Exception as exc:
        job.update(status="error", stage="Tạo voice thất bại", error=shorten(str(exc), 800))


@app.post("/api/projects/<project_id>/voice")
def create_project_voice(project_id: str):
    payload = request.get_json(force=True, silent=True) or {}
    voice_id = str(payload.get("voice_id") or "omnivoice:default")
    if not voice_id.startswith("omnivoice:"):
        return jsonify(
            {"error": "Storyboard mới dùng OmniVoice. Hãy chọn một giọng có nhãn OmniVoice."}
        ), 400
    job_id = uuid.uuid4().hex
    voice_jobs[job_id] = {
        "id": job_id,
        "project_id": project_id,
        "status": "running",
        "stage": "Khởi động OmniVoice",
        "progress": 0,
    }
    threading.Thread(
        target=_run_voice_job,
        args=(job_id, project_id, voice_id),
        daemon=True,
    ).start()
    return jsonify({"voice_job_id": job_id})


@app.get("/api/voice-jobs/<job_id>")
def project_voice_status(job_id: str):
    job = voice_jobs.get(job_id)
    if not job:
        return jsonify({"error": "Không tìm thấy voice job"}), 404
    return jsonify(job)


def _run_project_render(job_id: str, project_id: str):
    try:
        bundle = project_database.project_bundle(project_id)
        if not bundle:
            raise ValueError("Không tìm thấy dự án")
        unsupported = [
            item for item in bundle["script"] if item["audit_status"] != "verified"
        ]
        if unsupported:
            raise ValueError("Kịch bản còn câu chưa vượt qua audit")
        timeline = build_timeline(bundle)
        config = load_config()
        project_root = (
            resolve_project_path(config, config["app"]["projects_dir"]) / project_id
        )
        ass_path = project_root / "subtitles" / "subtitles.ass"
        if not ass_path.exists():
            raise ValueError("Chưa có subtitle ASS; hãy tạo voice trước")
        output = project_root / "renders" / f"{project_id}.mp4"

        def report(progress: int, stage: str):
            project_database.update_render_job(job_id, "running", progress)

        result = FFmpegRenderer(
            int(config["render"]["width"]),
            int(config["render"]["height"]),
            int(config["render"]["fps"]),
        ).render(
            timeline,
            ass_path,
            output,
            project_root / "render_work" / job_id,
            report,
        )
        project_database.update_render_job(
            job_id,
            "done",
            100,
            result["output_path"],
            result["commands"],
            result["validation"],
        )
    except Exception as exc:
        project_database.update_render_job(
            job_id, "error", 0, error_message=shorten(str(exc), 1800)
        )


@app.post("/api/projects/<project_id>/render")
def start_project_render(project_id: str):
    if not project_database.project_bundle(project_id):
        return jsonify({"error": "Không tìm thấy dự án"}), 404
    job_id = project_database.create_render_job(project_id)
    threading.Thread(
        target=_run_project_render,
        args=(job_id, project_id),
        daemon=True,
    ).start()
    return jsonify({"render_job_id": job_id})


@app.get("/api/render-jobs/<job_id>")
def render_project_status(job_id: str):
    job = project_database.render_job(job_id)
    if not job:
        return jsonify({"error": "Không tìm thấy render job"}), 404
    if job["status"] == "done":
        job["download_url"] = f"/project-renders/{job_id}"
    return jsonify(job)


@app.get("/project-renders/<job_id>")
def project_render_file(job_id: str):
    job = project_database.render_job(job_id)
    if not job or job["status"] != "done":
        return jsonify({"error": "Video chưa sẵn sàng"}), 404
    config = load_config()
    storage_root = Path(config["storage"]["root"]).resolve()
    path = Path(job["output_path"]).resolve()
    if storage_root not in path.parents or not path.exists():
        return jsonify({"error": "Đường dẫn video không hợp lệ"}), 404
    return send_from_directory(path.parent, path.name, as_attachment=True)


@app.post("/api/voice-preview")
def voice_preview():
    payload = request.get_json(force=True, silent=True) or {}
    locale = payload.get("locale", "vi-VN")
    voice_id = validated_voice_id(payload.get("voice_id", ""))
    if not voice_id:
        return jsonify({"error": "Voice ID không hợp lệ; hãy tải lại danh sách và chọn một giọng."}), 400
    if voice_id.startswith("omnivoice:"):
        language = "vi" if locale.startswith("vi-") else "en"
        default_text = (
            "Xin chào! Đây là giọng đọc sẽ được giữ cố định xuyên suốt video của bạn."
            if language == "vi" else
            "Hello! This voice will stay consistent throughout your video."
        )
        sample_text = shorten(normalize_text(payload.get("text", "")) or default_text, 180)
        preview_id = uuid.uuid4().hex
        output_path = VOICE_PREVIEW_DIR / f"{preview_id}.wav"
        try:
            OmniVoiceService().synthesize(
                sample_text,
                output_path,
                voice_id.removeprefix("omnivoice:") or "default",
                language,
            )
        except Exception as exc:
            return jsonify({"error": f"OmniVoice không tạo được audio: {shorten(str(exc), 300)}"}), 500
        return jsonify(
            {
                "voice_preview_id": preview_id,
                "voice_id": voice_id,
                "audio_url": f"/voice-previews/{preview_id}.wav",
                "message": f"Đã khóa {voice_id} cho toàn bộ video",
            }
        )
    allowed = {item["id"] for item in edge_voices_for_locale(locale)}
    if voice_id not in allowed:
        return jsonify({"error": "Voice không thuộc quốc gia/ngôn ngữ đã chọn"}), 400
    language = "vi" if locale.startswith("vi-") else "en"
    default_text = (
        "Xin chào! Đây là giọng đọc sẽ được giữ cố định xuyên suốt video của bạn."
        if language == "vi" else
        "Hello! This is the voice that will stay consistent throughout your video."
    )
    sample_text = shorten(normalize_text(payload.get("text", "")) or default_text, 180)
    preview_id = uuid.uuid4().hex
    output_path = VOICE_PREVIEW_DIR / f"{preview_id}.mp3"
    try:
        create_edge_audio_robust(sample_text, output_path, voice_id)
    except Exception as exc:
        return jsonify({"error": f"Không tạo được voice nghe thử: {shorten(str(exc), 180)}"}), 500
    return jsonify({
        "voice_preview_id": preview_id,
        "voice_id": voice_id,
        "audio_url": f"/voice-previews/{preview_id}.mp3",
        "message": f"Đã chọn {voice_id} cho toàn bộ video",
    })


@app.get("/voice-previews/<preview_id>.mp3")
def voice_preview_file(preview_id: str):
    safe_id = re.sub(r"[^a-f0-9]", "", preview_id)[:32]
    path = VOICE_PREVIEW_DIR / f"{safe_id}.mp3"
    if not safe_id or not path.exists():
        return jsonify({"error": "Không tìm thấy voice nghe thử"}), 404
    return send_from_directory(VOICE_PREVIEW_DIR, path.name, as_attachment=False)


@app.get("/voice-previews/<preview_id>.wav")
def omnivoice_preview_file(preview_id: str):
    safe_id = re.sub(r"[^a-f0-9]", "", preview_id)[:32]
    path = VOICE_PREVIEW_DIR / f"{safe_id}.wav"
    if not safe_id or not path.exists():
        return jsonify({"error": "Không tìm thấy voice nghe thử"}), 404
    return send_from_directory(VOICE_PREVIEW_DIR, path.name, as_attachment=False)


@app.post("/api/generate")
def generate():
    payload = request.get_json(force=True, silent=True) or {}
    url = payload.get("url", "").strip()
    if not re.match(r"^https?://", url):
        return jsonify({"error": "Link bài báo phải bắt đầu bằng http:// hoặc https://"}), 400
    job_id = uuid.uuid4().hex
    jobs[job_id] = {
        "id": job_id,
        "status": "queued",
        "stage": "Đang xếp hàng",
        "progress": 0,
        "messages": [],
        "output": "",
        "preview_path": "",
        "saved_path": "",
        "slug": "",
        "language": "",
    }
    thread = threading.Thread(target=process_job, args=(job_id, payload), daemon=True)
    thread.start()
    return jsonify({"job_id": job_id})


@app.get("/api/jobs/<job_id>")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Không tìm thấy job"}), 404
    data = dict(job)
    if job.get("preview_path"):
        data["preview_url"] = f"/previews/{job_id}"
    if job.get("saved_path"):
        data["saved_path"] = job["saved_path"]
        data["download_url"] = f"/outputs/{Path(job['saved_path']).name}"
    return jsonify(data)


@app.get("/previews/<job_id>")
def preview_file(job_id: str):
    job = jobs.get(job_id)
    if not job or not job.get("preview_path"):
        return jsonify({"error": "Không tìm thấy preview"}), 404
    path = Path(job["preview_path"])
    return send_from_directory(path.parent, path.name, as_attachment=False)


@app.post("/api/jobs/<job_id>/save")
def save_job(job_id: str):
    job = jobs.get(job_id)
    if not job or not job.get("preview_path"):
        return jsonify({"error": "Không tìm thấy preview để lưu"}), 404
    preview_path = Path(job["preview_path"])
    if not preview_path.exists():
        return jsonify({"error": "File preview không còn tồn tại"}), 404
    slug = job.get("slug") or safe_filename(preview_path.stem)
    language = job.get("language") or "vi"
    saved_path = OUTPUT_DIR / f"{slug}-{language}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    shutil.copy2(preview_path, saved_path)
    job["saved_path"] = str(saved_path.resolve())
    update_job(job_id, status="saved", stage="Đã lưu", progress=100, message=f"Đã lưu: {saved_path.resolve()}")
    return jsonify({
        "saved_path": job["saved_path"],
        "download_url": f"/outputs/{saved_path.name}",
    })


@app.get("/outputs/<path:filename>")
def output_file(filename: str):
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


def find_port(preferred: int = 7860) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


if __name__ == "__main__":
    port = find_port(7860)
    url = f"http://127.0.0.1:{port}"
    print(f"Article Video Tool: {url}")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
