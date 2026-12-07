"""Tələbənin `.py` faylını Telegram-dan alıb Docker sandbox-da testlərlə yoxlayır (2026-12-06).

Yalnız müəllim (bot onsuz da yalnız icazəli istifadəçilərə cavab verir) tələbənin
faylını botа göndərir və başlıqda tapşırığın adını yazır. Bal YALNIZ testlərdəndir:
`code_checker.exercises.run_tests` (gün 19). AutoGen agentləri serverə qoyulmur,
buradakı rəy yalnız keçən/kəsilən testlərdir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from code_checker.exercises import CheckReport, Exercise, run_tests
from code_checker.sandbox import docker_available
from telegram_bot.exercise_source import ExerciseSource

MAX_FILE_BYTES = 100_000
_CHECK_WORDS = re.compile(r"^\s*(?:yoxla|check)\b\s*(.*)$", re.I | re.S)


class CodeCheckError(Exception):
    """Müəllimə göstərilən aydın xəta."""


@dataclass(frozen=True)
class CheckRequest:
    """`text` = «yoxla»-dan sonrakı hissə: tapşırığın adı (və ya id/«dərs N») + tələbənin adı."""

    text: str


def parse_check_request(caption: str) -> CheckRequest | None:
    """«yoxla Dərs 3 · range(), break Əli Vəliyev» → CheckRequest. Başqa mətn → None.
    Tapşırıq/tələbə ayrılığını `ExerciseSource.resolve` edir (ad bir neçə sözdən ibarət ola bilər)."""
    m = _CHECK_WORDS.match(caption or "")
    return CheckRequest(m.group(1).strip()) if m else None


def format_exercises(source: ExerciseSource | None = None) -> str:
    exercises, problems = (source or ExerciseSource()).all()
    lines = ["Tapşırıqlar:"]
    for ex in exercises:
        lines.append(f"• {ex.title}" + (f" ({ex.lesson})" if ex.lesson else ""))
    if not exercises:
        lines.append("(hələ yoxdur)")
    for problem in problems:
        lines.append(f"⚠ {problem}")
    lines.append("\nFaylı (.py) bota göndər, başlıqda: yoxla <tapşırığın adı> <tələbənin adı>")
    lines.append("Tapşırığı Notion-da «Kod tapşırıqları» bazasına yazırsan, bot onu özü tapır.")
    return "\n".join(lines)


def format_report(exercise: Exercise, report: CheckReport, student: str = "") -> str:
    who = f"{student}: " if student else ""
    head = f"{who}{exercise.title} - {report.passed}/{report.total} ({round(report.score * 100)}%)"
    return head + "\n" + report.summary()


class CodeChecker:
    def __init__(self, *, runner=None, available=docker_available, source: ExerciseSource | None = None) -> None:
        self._runner = runner
        self._available = available
        self.source = source or ExerciseSource()

    def check(self, request: CheckRequest, data: bytes) -> str:
        if not request.text:
            raise CodeCheckError("Tapşırığın adını yaz: yoxla <tapşırıq> <tələbə>\n\n" + format_exercises(self.source))
        exercise, student = self.source.resolve(request.text)
        if exercise is None:
            raise CodeCheckError(f"«{request.text[:40]}» adlı tapşırıq tapılmadı.\n\n" + format_exercises(self.source))
        if len(data) > MAX_FILE_BYTES:
            raise CodeCheckError("Fayl çox böyükdür (100 KB-dan çox).")
        try:
            code = data.decode("utf-8")
        except UnicodeDecodeError:
            raise CodeCheckError("Fayl UTF-8 mətn deyil.") from None
        if not self._available():
            raise CodeCheckError("Bu serverdə Docker işləmir, kod yoxlanıla bilmir (CODE_CHECKER_ENABLED və deploy).")
        kwargs = {"runner": self._runner} if self._runner else {}
        return format_report(exercise, run_tests(exercise, code, **kwargs), student)
