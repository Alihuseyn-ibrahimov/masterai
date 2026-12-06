"""Sərbəst mətndən quiz sorğusu: «ilk 3 dərsdən 12 sual», «2-3», «son 2 dərs».

Saf funksiyalardır (şəbəkə yoxdur). Dərs nömrələri Notion-dakı `Dərs №`-dir;
hansının mövcud olduğunu `resolve_lessons` sinxron nəticəsi ilə yoxlayır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_QUESTION_COUNT = 12
MIN_QUESTIONS, MAX_QUESTIONS = 3, 30  # `CumulativeQuizRequest` ilə eyni
MAX_LESSON = 200

_COUNT = re.compile(r"(\d+)\s*(?:sual|ədəd|eded|suallıq|suallik)")
_FIRST = re.compile(r"(?:ilk|birinci)\s+(\d+)")
_LAST = re.compile(r"(?:son|axırıncı|axirinci)\s+(\d+)")
_UNTIL = re.compile(r"(\d+)\s*-?\s*(?:cü|ci|cu|cı|ü|i|u|ı)?\s*dərsə\s+(?:qədər|kimi)")
_RANGE = re.compile(r"(\d+)\s*(?:-|–|—|\.\.)\s*(\d+)")
_FROM_TO = re.compile(r"(\d+)\s*-?\s*(?:dən|dan|tən|tan|den)\s+(\d+)")
_ALL = re.compile(r"\b(?:bütün|hamısı|hamisi|butun)\b")
_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True)
class QuizRequest:
    # Dəqiq dərslər; `None` + `last_n` = «son N», `None` + `last_n=None` = hamısı.
    lessons: tuple[int, ...] | None
    last_n: int | None
    question_count: int


def _lower(text: str) -> str:
    # Python «İ».lower() «i̇» verir (nöqtəli i + birləşdirici işarə).
    return text.replace("İ", "i").replace("I", "ı").lower()


def parse_request(text: str) -> QuizRequest | None:
    """Mətn quiz istəmirsə `None`. Sual sayı 3..30 aralığına sıxılır."""
    t = _lower(text)
    count = DEFAULT_QUESTION_COUNT
    m = _COUNT.search(t)
    if m:
        count = max(MIN_QUESTIONS, min(MAX_QUESTIONS, int(m.group(1))))
        t = t[:m.start()] + " " + t[m.end():]

    if m := _FIRST.search(t):
        return _span(1, int(m.group(1)), count)
    if m := _UNTIL.search(t):
        return _span(1, int(m.group(1)), count)
    if m := _LAST.search(t):
        n = int(m.group(1))
        return QuizRequest(None, n, count) if n > 0 else None
    for pattern in (_FROM_TO, _RANGE):
        if m := pattern.search(t):
            a, b = int(m.group(1)), int(m.group(2))
            return _span(min(a, b), max(a, b), count)
    if _ALL.search(t):
        return QuizRequest(None, None, count)
    numbers = sorted({int(n) for n in _NUMBER.findall(t) if 0 < int(n) <= MAX_LESSON})
    if numbers and re.search(r"dərs|ders|quiz|test", t):
        return QuizRequest(tuple(numbers), None, count)
    return None


def _span(a: int, b: int, count: int) -> QuizRequest | None:
    if a < 1 or b > MAX_LESSON or a > b:
        return None
    return QuizRequest(tuple(range(a, b + 1)), None, count)


def resolve_lessons(request: QuizRequest, available: list[int]) -> tuple[list[int], list[int]]:
    """(istifadə olunacaq dərslər artan sıra ilə, istənib amma sualı olmayanlar)."""
    have = sorted(set(available))
    if request.lessons is None:
        return (have[-request.last_n:] if request.last_n else have), []
    wanted = sorted(set(request.lessons))
    return [n for n in wanted if n in have], [n for n in wanted if n not in have]


def lessons_label(lessons: list[int]) -> str:
    """[2, 3, 4] → «Dərs 2–4», [2, 5] → «Dərs 2, 5»."""
    if not lessons:
        return "Dərs -"
    if len(lessons) > 1 and lessons == list(range(lessons[0], lessons[-1] + 1)):
        return f"Dərs {lessons[0]}–{lessons[-1]}"
    return "Dərs " + ", ".join(map(str, lessons))
