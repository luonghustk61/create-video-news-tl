from __future__ import annotations

import re

from .pronunciation_dictionary import PronunciationDictionary


SMALL = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number_to_en(number: int) -> str:
    if number < 20:
        return SMALL[number]
    if number < 100:
        tens, one = divmod(number, 10)
        return TENS[tens] + (f" {SMALL[one]}" if one else "")
    if number < 1000:
        hundreds, rest = divmod(number, 100)
        return f"{SMALL[hundreds]} hundred" + (f" {number_to_en(rest)}" if rest else "")
    if number < 1_000_000:
        thousands, rest = divmod(number, 1000)
        return f"{number_to_en(thousands)} thousand" + (f" {number_to_en(rest)}" if rest else "")
    return str(number)


def normalize_en(text: str, dictionary: PronunciationDictionary | None = None) -> str:
    result = (dictionary or PronunciationDictionary("en")).apply(text)
    currencies = {"£": "million pounds", "€": "million euros", "$": "million dollars"}
    result = re.sub(
        r"([£€$])\s?(\d+)\s?[mM]\b",
        lambda m: f"{number_to_en(int(m.group(2)))} {currencies[m.group(1)]}",
        result,
    )
    result = re.sub(
        r"\b(\d{4})/(\d{2})\b",
        lambda m: f"the {number_to_en(int(m.group(1)))} {number_to_en(int(m.group(2)))} season",
        result,
    )
    result = re.sub(
        r"\b(\d+)\s*[-–]\s*(\d+)\b",
        lambda m: f"{number_to_en(int(m.group(1)))} nil {number_to_en(int(m.group(2)))}",
        result,
    )
    result = re.sub(r"\b(\d+)%", lambda m: f"{number_to_en(int(m.group(1)))} percent", result)
    result = re.sub(r"\b\d+\b", lambda m: number_to_en(int(m.group(0))), result)
    return " ".join(result.split())
