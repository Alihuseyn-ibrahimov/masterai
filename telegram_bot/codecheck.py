"""Tələbənin `.py` faylını Telegram-dan alıb Docker sandbox-da testlərlə yoxlayır (2026-12-06).

Yalnız müəllim (bot onsuz da yalnız icazəli istifadəçilərə cavab verir) tələbənin
faylını botа göndərir və başlıqda tapşırığın adını yazır. Bal YALNIZ testlərdəndir:
`code_checker.exercises.run_tests` (gün 19). AutoGen agentləri serverə qoyulmur,
buradakı rəy yalnız keçən/kəsilən testlərdir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from code_checker.exercises import CheckReport, Exercise, list_exercises, load_exercise, run_tests
from code_checker.sandbox import docker_available

MAX_FILE_BYTES = 100_000
_CHECK_WORDS = re.compile(r"^\s*(?:yoxla|check)\b\s*(.*)$", re.I | re.S)


class CodeCheckError(Exception):
    """Müəllimə göstərilən aydın xəta."""


@dataclass(frozen=True)
class CheckRequest:
    exercise_id: str
    student: str


def parse_check_request(caption: str) -> CheckRequest | None:
    """«yoxla cut_ededlerin_cemi Əli Vəliyev» → (tapşırıq, tələbə). Başqa mətn → None."""
    m = _CHECK_WORDS.match(caption or "")
    if not m:
        return None
    parts = m.group(1).split(None, 1)
    if not parts:
        return CheckRequest("", "")
    return CheckRequest(parts[0].strip().lower(), (parts[1] if len(parts) > 1 else "").strip()[:60])


def format_exercises() -> str:
    lines = ["Tapşırıqlar:"]
    for ex in list_exercises():
        lines.append(f"• {ex.id} - {ex.title}")
    lines.append("\nFaylı (.py) bota göndər, başlıqda: yoxla <tapşırıq> <tələbənin adı>")
    return "\n".join(lines)


def format_report(exercise: Exercise, report: CheckReport, student: str = "") -> str:
    who = f"{student}: " if student else ""
    head = f"{who}{exercise.title} - {report.passed}/{report.total} ({round(report.score * 100)}%)"
    return head + "\n" + report.summary()


class CodeChecker:
    def __init__(self, *, runner=None, available=docker_available) -> None:
        self._runner = runner
        self._available = available

    def check(self, request: CheckRequest, data: bytes) -> str:
        if not request.exercise_id:
            raise CodeCheckError("Tapşırığın adını yaz: yoxla <tapşırıq> <tələbə>\n\n" + format_exercises())
        try:
            exercise = load_exercise(request.exercise_id)
        except KeyError:
            raise CodeCheckError(f"«{request.exercise_id}» adlı tapşırıq yoxdur.\n\n" + format_exercises()) from None
        if len(data) > MAX_FILE_BYTES:
            raise CodeCheckError("Fayl çox böyükdür (100 KB-dan çox).")
        try:
            code = data.decode("utf-8")
        except UnicodeDecodeError:
            raise CodeCheckError("Fayl UTF-8 mətn deyil.") from None
        if not self._available():
            raise CodeCheckError("Bu serverdə Docker işləmir, kod yoxlanıla bilmir (CODE_CHECKER_ENABLED və deploy).")
        kwargs = {"runner": self._runner} if self._runner else {}
        return format_report(exercise, run_tests(exercise, code, **kwargs), request.student)
