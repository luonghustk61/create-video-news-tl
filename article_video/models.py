from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ArticleDocument:
    url: str
    canonical_url: str
    publisher: str
    title: str
    subtitle: str = ""
    author: str = ""
    published_at: str = ""
    updated_at: str = ""
    headings: list[str] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    images: list[dict] = field(default_factory=list)
    videos: list[dict] = field(default_factory=list)
    outbound_links: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw_html_path: str = ""

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)
