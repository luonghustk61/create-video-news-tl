from __future__ import annotations

import re


def chunk_subtitle(text: str, maximum_words: int = 7) -> list[str]:
    tokens = text.split()
    if len(tokens) <= maximum_words:
        return [text.strip()] if text.strip() else []
    chunks: list[str] = []
    current: list[str] = []
    for token in tokens:
        current.append(token)
        boundary = bool(re.search(r"[,;:.!?]$", token))
        if len(current) >= maximum_words or (boundary and len(current) >= 4):
            chunks.append(" ".join(current))
            current = []
    if current:
        if len(current) == 1 and chunks:
            chunks[-1] += " " + current[0]
        else:
            chunks.append(" ".join(current))
    return chunks
