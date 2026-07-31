from __future__ import annotations

from abc import ABC, abstractmethod

import requests

from article_video.schemas import MediaCandidate, ScenePlan


class MediaProvider(ABC):
    name = "base"

    def __init__(self, timeout: int = 12):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "ArticleVideoTool/0.3 local-first"

    @abstractmethod
    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        raise NotImplementedError
