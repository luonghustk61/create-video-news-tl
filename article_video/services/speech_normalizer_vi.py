from __future__ import annotations

import re

from .pronunciation_dictionary import PronunciationDictionary


ONES = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _under_thousand(number: int) -> str:
    parts: list[str] = []
    hundreds, remainder = divmod(number, 100)
    tens, one = divmod(remainder, 10)
    if hundreds:
        parts.extend([ONES[hundreds], "trăm"])
        if remainder and tens == 0:
            parts.append("lẻ")
    if tens > 1:
        parts.extend([ONES[tens], "mươi"])
        if one == 1:
            parts.append("mốt")
        elif one == 5:
            parts.append("lăm")
        elif one:
            parts.append(ONES[one])
    elif tens == 1:
        parts.append("mười")
        parts.append("lăm" if one == 5 else ONES[one] if one else "")
    elif one:
        parts.append(ONES[one])
    return " ".join(part for part in parts if part)


def number_to_vi(number: int) -> str:
    if number == 0:
        return ONES[0]
    if number < 0:
        return "âm " + number_to_vi(-number)
    groups = []
    units = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ"]
    index = 0
    while number:
        number, group = divmod(number, 1000)
        if group:
            groups.append((_under_thousand(group), units[index]))
        index += 1
    return " ".join(f"{words} {unit}".strip() for words, unit in reversed(groups))


def normalize_vi(text: str, dictionary: PronunciationDictionary | None = None) -> str:
    result = (dictionary or PronunciationDictionary("vi")).apply(text)
    result = re.sub(
        r"£\s?(\d+(?:[.,]\d+)?)\s?[mM]\b",
        lambda m: f"{number_to_vi(int(float(m.group(1).replace(',', '.'))))} triệu bảng",
        result,
    )
    result = re.sub(
        r"€\s?(\d+(?:[.,]\d+)?)\s?[mM]\b",
        lambda m: f"{number_to_vi(int(float(m.group(1).replace(',', '.'))))} triệu euro",
        result,
    )
    result = re.sub(
        r"\$\s?(\d+(?:[.,]\d+)?)\s?[mM]\b",
        lambda m: f"{number_to_vi(int(float(m.group(1).replace(',', '.'))))} triệu đô la",
        result,
    )
    result = re.sub(
        r"(?:\bmùa(?: giải)?\s+)?(\d{4})/(\d{2})\b",
        lambda m: f"mùa giải {number_to_vi(int(m.group(1)))} {number_to_vi(int(m.group(2)))}",
        result,
    )
    result = re.sub(
        r"\b(\d+)\s*[-–]\s*(\d+)\b",
        lambda m: f"{number_to_vi(int(m.group(1)))} không {number_to_vi(int(m.group(2)))}",
        result,
    )
    result = re.sub(r"\b(\d+)%", lambda m: f"{number_to_vi(int(m.group(1)))} phần trăm", result)
    result = re.sub(r"\b\d+\b", lambda m: number_to_vi(int(m.group(0))), result)
    return " ".join(result.split())
