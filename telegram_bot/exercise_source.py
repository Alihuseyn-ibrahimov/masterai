"""Kod tapşırıqlarının mənbəyi: repodakı hazır JSON-lar + Notion «Kod tapşırıqları» bazası (2026-12-07).

Müəllim tapşırığı Notion-da bir dəfə yazır, bot onu hər yoxlamada (60 san keşlə) özü oxuyur:
deploy və ya mənə yazmaq lazım deyil. Notion əlçatmazdırsa hazır tapşırıqlar işləməyə davam edir.

Bazanın sütunları: `Ad` (başlıq), `Funksiya`, `Tapşırıq` (mətn, istəyə bağlı), `Testlər`
(hər sətir `çağırış => gözlənilən`), `Dərs №` (istəyə bağlı), `Status` (yalnız «Hazır»).
Baza `NOTION_CODE_DATA_SOURCE_ID`-dən, yoxdursa «Kod tapşırıqları» adı ilə axtarışla tapılır.
"""

from __future__ import annotations

import logging
import re
import time

from code_checker.exercises import Exercise, ExerciseSpecError, list_exercises, parse_tests_text
from server.notion_sync import READY_STATUS, NotionClient, NotionError, _text

logger = logging.getLogger(__name__)

DB_TITLE = "Kod tapşırıqları"
CACHE_SECONDS = 60


def norm(text: str) -> str:
    """Müqayisə üçün: İ→i, I→ı, artıq boşluq və durğu atılır."""
    text = text.replace("İ", "i").replace("I", "ı").lower()
    return re.sub(r"\s+", " ", re.sub(r"[·,;:]+", " ", text)).strip()


def exercise_from_row(page: dict) -> tuple[Exercise | None, str]:
    """(tapşırıq, xəta). Hazır olmayan sətir `(None, "")`, pozuq sətir `(None, izah)`."""
    props = page.get("properties") or {}
    if _text(props.get("Status")).strip() != READY_STATUS:
        return None, ""
    title = _text(props.get("Ad")).strip()
    function = _text(props.get("Funksiya")).strip()
    if not title or not function:
        return None, f"«{title or '?'}»: Ad və Funksiya doldurulmalıdır"
    try:
        tests = parse_tests_text(_text(props.get("Testlər")), function)
    except ExerciseSpecError as exc:
        return None, f"«{title}»: {exc}"
    lesson = _text(props.get("Dərs №")).strip()
    return Exercise(id=f"n{page.get('id', '')[:8]}", title=title, lesson=f"Dərs {lesson}" if lesson else "",
                    prompt=_text(props.get("Tapşırıq")).strip() or title, function=function, tests=tests), ""


class ExerciseSource:
    def __init__(self, client: NotionClient | None = None, *, source_id: str = "", clock=time.time) -> None:
        self._client, self._source_id, self._clock = client, source_id, clock
        self._cache: tuple[float, list[Exercise], list[str]] | None = None

    def _find_source(self) -> str:
        if self._source_id:
            return self._source_id
        found = self._client._request("POST", "/search", json={
            "query": DB_TITLE, "filter": {"property": "object", "value": "data_source"}})
        for item in found.get("results") or []:
            title = "".join(part.get("plain_text", "") for part in item.get("title") or [])
            if norm(title) == norm(DB_TITLE):
                self._source_id = item["id"]
                return self._source_id
        raise NotionError(f"Notion-da «{DB_TITLE}» bazası tapılmadı (MasterAI integration ilə paylaşın)")

    def _load_notion(self) -> tuple[list[Exercise], list[str]]:
        rows = self._client.query_all(self._find_source())
        exercises, problems = [], []
        for page in rows:
            exercise, problem = exercise_from_row(page)
            if exercise:
                exercises.append(exercise)
            elif problem:
                problems.append(problem)
        return exercises, problems

    def all(self) -> tuple[list[Exercise], list[str]]:
        """(bütün tapşırıqlar, xəbərdarlıqlar). Notion sınsa yalnız hazır tapşırıqlar + izah."""
        now = self._clock()
        if self._cache and now - self._cache[0] < CACHE_SECONDS:
            return self._cache[1], self._cache[2]
        built_in = list_exercises()
        exercises, problems = list(built_in), []
        if self._client is not None:
            try:
                notion_exercises, problems = self._load_notion()
                exercises += notion_exercises
            except NotionError as exc:
                logger.warning("Notion tapşırıqları oxunmadı: %s", exc)
                problems = [f"Notion tapşırıqları oxunmadı: {exc}"]
        self._cache = (now, exercises, problems)
        return exercises, problems

    def resolve(self, text: str) -> tuple[Exercise | None, str]:
        """«Dərs 3 · range(), break Əli Əhmədov» → (tapşırıq, «Əli Əhmədov»). Ad və ya id başlanğıcda;
        «3» / «dərs 3» isə `Dərs №` sütununa uyğun gəlir. Ən uzun uyğunluq qalib gəlir."""
        exercises, _ = self.all()
        words = text.split()
        labels = {}
        for exercise in exercises:
            for label in (exercise.id, exercise.title):
                labels.setdefault(norm(label), exercise)
        best: tuple[int, Exercise] | None = None
        for k in range(1, len(words) + 1):
            exercise = labels.get(norm(" ".join(words[:k])))
            if exercise:
                best = (k, exercise)
        if best is None:
            m = re.match(r"^(?:dərs|ders)?\s*(\d+)\b", norm(text))
            if m:
                matches = [e for e in exercises if e.lesson and re.fullmatch(rf"dərs {m.group(1)}", norm(e.lesson))]
                if len(matches) == 1:
                    consumed = 2 if norm(words[0]) in ("dərs", "ders") and len(words) > 1 else 1
                    return matches[0], " ".join(words[consumed:]).strip()[:60]
            return None, text
        return best[1], " ".join(words[best[0]:]).strip()[:60]
