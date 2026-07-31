from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class TTSService(ABC):
    @abstractmethod
    def health(self) -> dict:
        raise NotImplementedError

    @abstractmethod
    def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str,
        language: str,
        seed: int = 20260731,
    ) -> dict:
        raise NotImplementedError
