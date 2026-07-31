from __future__ import annotations


READING_RATES = {
    "vi": {"slow": 130, "natural": 150, "fast": 170},
    "en": {"slow": 135, "natural": 155, "fast": 175},
}


def auto_duration(fact_count: int) -> int:
    if fact_count <= 4:
        return 40
    if fact_count <= 9:
        return 60
    if fact_count <= 14:
        return 100
    return 150


def word_budget(duration_seconds: float, language: str, pace: str = "natural") -> int:
    lang = "vi" if language.startswith("vi") else "en"
    rate = READING_RATES[lang].get(pace, READING_RATES[lang]["natural"])
    return max(20, round(duration_seconds * rate / 60))


def estimate_duration(text: str, language: str, pace: str = "natural") -> float:
    words = len(text.split())
    lang = "vi" if language.startswith("vi") else "en"
    rate = READING_RATES[lang].get(pace, READING_RATES[lang]["natural"])
    return words * 60 / rate
