"""Notion «Quiz sual bankı» → MasterAI bankları (2026-12-06).

Mentor sualları Notion bazasında saxlayır (hər sətir bir 5 variantlı sual).
Əvvəl hər dəfə JSON hazırlanıb `POST /live/question-sets/import`-a əl ilə
göndərilirdi. İndi server bazanı Notion API ilə ÖZÜ oxuyur və hər dərsin
bankını yeniləyir (`POST /live/notion/sync`; Telegram botu da bunu çağırır).

Bazanın sütunları (adlar sabitdir, `COLUMNS`):
Sual (title), Kod, A-E, Düzgün (A-E), İzah, Çətinlik, Mövzu, Dərs №, Status, Açar.

Qaydalar:
- Yalnız `Status = Hazır` sətirlər gedir. «Qaralama» (AI-ın təsdiqlənməmiş
  sualı) və «Arxiv» bankdan SİLİNİR - sinxron `prune` ilə işləyir.
- `Açar` sualın sabit açarıdır (`external_id`): Notion-da düzəliş eyni suala
  yazılır, statistika itmir. Açarsız sətir atlanır (hər sinxronda təkrar
  yaranardı).
- Notion API mətn xassəsində sətrin əvvəlindəki adi boşluqları SAXLAMIR
  (MCP ilə yazanda itdi, Python kodu girintisiz qalırdı). Ona görə kodda
  girinti NBSP (U+00A0) ilə yazılır və burada adi boşluğa çevrilir.
- Pozuq sətir bütün sinxronu dayandırmır: səbəbi ilə `skipped`-ə düşür.

Bu modul şəbəkədən başqa heç nəyə toxunmur; banka yazmaq `app.py`-dədir.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import httpx
from pydantic import ValidationError

from server.models import ImportedQuestion

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2025-09-03"
READY_STATUS = "Hazır"
LETTERS = "ABCDE"
TOPIC_MAX = 60


@dataclass(frozen=True)
class NotionConfig:
    token: str
    data_source_id: str
    subject: str = "ai_muhendisliyi"


def notion_config(env=os.environ) -> NotionConfig | None:
    """`.env`-dən açarlar. Biri yoxdursa sinxron söndürülmüş sayılır (503)."""
    token = env.get("NOTION_TOKEN", "").strip()
    source = env.get("NOTION_QUIZ_DATA_SOURCE_ID", "").strip()
    if not token or not source:
        return None
    subject = env.get("NOTION_QUIZ_SUBJECT", "").strip() or "ai_muhendisliyi"
    return NotionConfig(token=token, data_source_id=source, subject=subject)


class NotionError(RuntimeError):
    """Notion-a çatmaq olmadı və ya cavab gözlənilən formada deyil."""


# ---- Notion API --------------------------------------------------------


class NotionClient:
    """Notion REST API-nin bizə lazım olan iki çağırışı. `transport` testdə
    saxta serverdir (real şəbəkəyə getmir)."""

    def __init__(self, token: str, transport: httpx.BaseTransport | None = None, timeout: float = 30.0):
        self._http = httpx.Client(
            base_url=NOTION_API,
            headers={"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION},
            transport=transport,
            timeout=timeout,
        )

    def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise NotionError(f"Notion-a qoşulmaq olmadı: {exc}") from exc
        if resp.status_code == 401:
            raise NotionError("Notion tokeni yanlışdır (401)")
        if resp.status_code == 404:
            raise NotionError("Notion-da tapılmadı: səhifəni/bazanı MasterAI integration ilə paylaşın (404)")
        if resp.status_code >= 400:
            raise NotionError(f"Notion xətası {resp.status_code}: {resp.text[:200]}")
        return resp.json()

    def _resolve_data_source(self, source_id: str) -> str:
        """İstifadəçi data source yerinə BAZANIN ID-sini (linkdəkini) yaza bilər:
        bazanın ilk data source-una keçirik."""
        try:
            db = self._request("GET", f"/databases/{source_id}")
        except NotionError:
            return source_id
        sources = db.get("data_sources") or []
        return sources[0]["id"] if sources else source_id

    def query_all(self, source_id: str) -> list[dict]:
        """Data source-un BÜTÜN sətirləri (100-lük səhifələrlə)."""
        rows: list[dict] = []
        cursor: str | None = None
        resolved = source_id
        for attempt in range(2):
            try:
                while True:
                    body: dict = {"page_size": 100}
                    if cursor:
                        body["start_cursor"] = cursor
                    page = self._request("POST", f"/data_sources/{resolved}/query", json=body)
                    rows.extend(page.get("results") or [])
                    if not page.get("has_more"):
                        return rows
                    cursor = page.get("next_cursor")
            except NotionError:
                if attempt or rows:
                    raise
                fallback = self._resolve_data_source(source_id)
                if fallback == resolved:
                    raise
                resolved = fallback
        return rows

    def find_by_key(self, source_id: str, key: str) -> list[dict]:
        """«Açar» sütunu `key` olan sətirlər (adətən biri)."""
        body = {"page_size": 10, "filter": {"property": "Açar", "rich_text": {"equals": key}}}
        return self._request("POST", f"/data_sources/{source_id}/query", json=body).get("results") or []

    def set_status(self, page_id: str, status: str) -> None:
        """Sətrin «Status»unu dəyişir. Integration-da «Update content» icazəsi
        yoxdursa Notion 403 verir - mesaj müəllimə nə edəcəyini deyir."""
        try:
            self._request("PATCH", f"/pages/{page_id}",
                          json={"properties": {"Status": {"select": {"name": status}}}})
        except NotionError as exc:
            if " 403" in str(exc):
                raise NotionError("Notion integration-ın yazma icazəsi yoxdur: Notion → Settings → "
                                  "Integrations → MasterAI → Capabilities → «Update content» aç") from None
            raise

    # ---- AI qaralamaları üçün (Telegram botu) ----------------------------
    # Yazmaq integration-da «Insert content» imkanı tələb edir (yoxsa 403).

    def page(self, page_id: str) -> dict:
        return self._request("GET", f"/pages/{page_id}")

    def children(self, block_id: str) -> list[dict]:
        """Blokun BÜTÜN birbaşa övladları (100-lük səhifələrlə)."""
        blocks: list[dict] = []
        cursor: str | None = None
        while True:
            params: dict = {"page_size": 100}
            if cursor:
                params["start_cursor"] = cursor
            page = self._request("GET", f"/blocks/{block_id}/children", params=params)
            blocks.extend(page.get("results") or [])
            if not page.get("has_more"):
                return blocks
            cursor = page.get("next_cursor")

    def create_row(self, data_source_id: str, properties: dict) -> dict:
        return self._request("POST", "/pages", json={
            "parent": {"type": "data_source_id", "data_source_id": data_source_id},
            "properties": properties,
        })

    def close(self) -> None:
        self._http.close()


# ---- Sətir → sual ------------------------------------------------------


def _text(prop: dict | None) -> str:
    """Notion xassəsinin düz mətni (title, rich_text, select, number)."""
    if not prop:
        return ""
    kind = prop.get("type")
    if kind in ("title", "rich_text"):
        return "".join(part.get("plain_text", "") for part in prop.get(kind) or [])
    if kind in ("select", "status"):
        return ((prop.get(kind) or {}).get("name") or "")
    if kind == "number":
        value = prop.get("number")
        if value is None:
            return ""
        return str(int(value)) if float(value).is_integer() else str(value)
    return ""


def _clean(text: str) -> str:
    """NBSP → boşluq (kod girintisi), sətir sonlarını vahidləşdir."""
    return text.replace(" ", " ").replace("\r\n", "\n").strip("\n").rstrip()


def compose_question(question: str, code: str) -> str:
    """Sual + kod bloku: veb `question-text.js` ```kod``` blokunu göstərir."""
    question = question.strip()
    if code.strip():
        return f"{question}\n```\n{code.rstrip()}\n```"
    return question


@dataclass
class NotionRow:
    key: str
    lesson: int | None
    status: str
    question: ImportedQuestion | None = None
    error: str | None = None


def parse_row(page: dict) -> NotionRow:
    props = page.get("properties") or {}
    key = _text(props.get("Açar")).strip()
    status = _text(props.get("Status")).strip()
    lesson_text = _text(props.get("Dərs №")).strip()
    try:
        lesson = int(float(lesson_text)) if lesson_text else None
    except ValueError:
        lesson = None
    row = NotionRow(key=key, lesson=lesson, status=status)
    if not key:
        row.error = "Açar boşdur"
        return row
    if lesson is None or lesson < 0:
        row.error = "Dərs № yoxdur"
        return row
    correct = _text(props.get("Düzgün")).strip().upper()
    if correct not in LETTERS or not correct:
        row.error = "Düzgün variant (A-E) seçilməyib"
        return row
    topic = _text(props.get("Mövzu")).strip()
    topic_full = f"Dərs {lesson} · {topic}" if topic else f"Dərs {lesson}"
    difficulty = _text(props.get("Çətinlik")).strip().lower() or None
    try:
        row.question = ImportedQuestion(
            external_id=key,
            question=compose_question(_text(props.get("Sual")), _clean(_text(props.get("Kod")))),
            options=[_text(props.get(letter)).replace(" ", " ").strip() for letter in LETTERS],
            correct_index=LETTERS.index(correct),
            explanation=_text(props.get("İzah")).strip(),
            difficulty=difficulty if difficulty in ("asan", "orta", "çətin") else None,
            topic=topic_full[:TOPIC_MAX],
        )
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first.get("loc", ()))
        row.error = f"{where}: {first.get('msg')}" if where else str(first.get("msg"))
    return row


@dataclass
class LessonQuestions:
    lesson: int
    questions: list[ImportedQuestion] = field(default_factory=list)
    # Bankda qalmamalı olan (Qaralama/Arxiv) açarlar - prune onları silir.
    hidden_keys: set[str] = field(default_factory=set)


@dataclass
class ParsedBank:
    lessons: dict[int, LessonQuestions]
    skipped: list[dict]  # {"key", "lesson", "error"}


def group_rows(pages: list[dict]) -> ParsedBank:
    """Sətirləri dərsə görə qruplaşdırır. Təkrar açar: ikincisi atlanır."""
    lessons: dict[int, LessonQuestions] = {}
    skipped: list[dict] = []
    seen: set[str] = set()
    for page in pages:
        row = parse_row(page)
        if row.key and row.key in seen:
            skipped.append({"key": row.key, "lesson": row.lesson, "error": "Açar təkrarlanır"})
            continue
        if row.key:
            seen.add(row.key)
        if row.status != READY_STATUS:
            if row.lesson is not None and row.key:
                lessons.setdefault(row.lesson, LessonQuestions(row.lesson)).hidden_keys.add(row.key)
            continue
        if row.error or row.question is None:
            skipped.append({"key": row.key or None, "lesson": row.lesson, "error": row.error or "Pozuq sətir"})
            continue
        lessons.setdefault(row.lesson, LessonQuestions(row.lesson)).questions.append(row.question)
    return ParsedBank(lessons=dict(sorted(lessons.items())), skipped=skipped)


def bank_location(data_source_id: str, lesson: int) -> str:
    """Bankın `material_location`-u: dərsi və mənbəni sabit tanıyır."""
    return f"notion:{data_source_id.replace('-', '')}#ders={lesson}"


def default_title(lesson: int, questions: list[ImportedQuestion]) -> str:
    """Yeni bankın adı: «Dərs 4 · siyahılar, lüğətlər» (ən çox sual olan 2 mövzu)."""
    counts: dict[str, int] = {}
    for q in questions:
        topic = (q.topic or "").split("·", 1)[-1].strip()
        if topic and not topic.startswith("Dərs "):
            counts[topic] = counts.get(topic, 0) + 1
    top = sorted(counts, key=lambda t: (-counts[t], t))[:2]
    return f"Dərs {lesson} · {', '.join(top)}" if top else f"Dərs {lesson}"
