"""Notion dərs səhifəsindən AI sualları → «Quiz sual bankı»na Qaralama (2026-12-06).

Müəllim bota dərs səhifəsinin linkini yazır («<link> 4-cü dərs, 10 sual»).
Bot səhifənin mətnini Notion API ilə oxuyur, MÖVCUD sual pipeline-ından
(`pipeline.generate_quiz`, `kind="text"`, fənn qeydi, 30/50/20 çətinlik,
keyfiyyət filtri) keçirir və hər sualı bazaya `Status = Qaralama` ilə yazır.
Sinxron Qaralamanı banka BURAXMIR (`server.notion_sync`): sual quizə yalnız
müəllim Telegram-da «Təsdiq» basandan (Status → Hazır) sonra düşür.

Qaydalar:
- Alt səhifələr (`child_page`, məs. «Mentor hazırlığı») oxunmur: orada
  tapşırıqların cavabları ola bilər, sual isə dərsin özündən çıxmalıdır.
- Eyni dərsdə eyni mətnli sual artıq varsa (hər statusda) yazılmır. Açar
  mətndən törəyir (`ai4-1a2b3c4d`): təkrar işlətmək dublikat yaratmır.
- Koddakı girinti NBSP ilə yazılır (Notion adi boşluğu silir, sinxron geri
  çevirir) - bax `server/notion_sync.py`.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pipeline.models import MaterialSource, MCQQuestion
from server.notion_sync import LETTERS, NotionClient, NotionConfig, NotionError

DRAFT_STATUS = "Qaralama"
APPROVED_STATUS = "Hazır"
REJECTED_STATUS = "Arxiv"
DEFAULT_COUNT = 10
MIN_COUNT, MAX_COUNT = 3, 20
MIN_CHARS = 300  # bundan qısa səhifədən sual çıxmır (dərs mətni ilə eyni hədd)
MAX_CHARS = 40_000
MAX_DEPTH = 4
RICH_TEXT_LIMIT = 2000
DIFFICULTY_MIX = (30, 50, 20)

_SKIP_BLOCKS = {"child_page", "child_database", "link_to_page", "image", "video", "file", "pdf",
                "embed", "bookmark", "table_of_contents", "breadcrumb", "unsupported"}
_LINK = re.compile(r"https?://\S*notion\.(?:so|site|com)\S*", re.I)
_ID32 = re.compile(r"([0-9a-f]{32})(?![0-9a-f])", re.I)
_UUID = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I)
_LESSON = re.compile(r"(?:dərs|ders)\s*(?:№|#|n)?\s*(\d{1,3})|(\d{1,3})\s*-?\s*(?:ci|cı|cu|cü)?\s*(?:dərs|ders)",
                     re.I)
_COUNT = re.compile(r"(\d{1,3})\s*(?:sual|ədəd)", re.I)
_FENCE = re.compile(r"```[\w+-]*\n?(.*?)```", re.S)


class DraftError(Exception):
    """Müəllimə olduğu kimi göstərilən xəta."""


# ---- Mesaj → sorğu -------------------------------------------------------


@dataclass(frozen=True)
class DraftRequest:
    page_id: str  # 32 hex, tiresiz
    lesson: int | None
    count: int = DEFAULT_COUNT


def page_id_from_link(link: str) -> str | None:
    path = link.split("?", 1)[0].split("#", 1)[0]
    match = _UUID.search(path)
    if match:
        return match.group(1).replace("-", "").lower()
    found = _ID32.findall(path)
    return found[-1].lower() if found else None


def parse_draft_request(text: str) -> DraftRequest | None:
    """Mesajda Notion linki yoxdursa None (adi quiz sorğusudur)."""
    link = _LINK.search(text)
    if not link:
        return None
    page_id = page_id_from_link(link.group(0))
    if not page_id:
        raise DraftError("Linkdə Notion səhifəsinin ID-si tapılmadı. Səhifəni açıb «Copy link» ilə göndər.")
    rest = _LINK.sub(" ", text)
    lesson_match = _LESSON.search(rest)
    lesson = int(lesson_match.group(1) or lesson_match.group(2)) if lesson_match else None
    count_match = _COUNT.search(rest)
    count = int(count_match.group(1)) if count_match else DEFAULT_COUNT
    return DraftRequest(page_id, lesson, max(MIN_COUNT, min(MAX_COUNT, count)))


# ---- Notion səhifəsi → mətn ---------------------------------------------


def _plain(rich: list[dict] | None) -> str:
    return "".join(part.get("plain_text", "") for part in rich or [])


def _block_line(block: dict) -> str | None:
    kind = block.get("type", "")
    body = block.get(kind) or {}
    if kind == "code":
        return f"```{body.get('language') or ''}\n{_plain(body.get('rich_text'))}\n```"
    if kind == "table_row":
        return " | ".join(_plain(cell) for cell in body.get("cells") or [])
    if kind == "equation":
        return body.get("expression") or None
    text = _plain(body.get("rich_text"))
    if not text.strip():
        return None
    prefix = {"heading_1": "# ", "heading_2": "## ", "heading_3": "### ", "bulleted_list_item": "- ",
              "numbered_list_item": "- ", "to_do": "- ", "quote": "> "}.get(kind, "")
    return prefix + text


def page_title(page: dict) -> str:
    for prop in (page.get("properties") or {}).values():
        if prop.get("type") == "title":
            return _plain(prop.get("title")).strip()
    return ""


def page_text(notion: NotionClient, page_id: str) -> str:
    lines: list[str] = []
    size = 0

    def walk(block_id: str, depth: int) -> None:
        nonlocal size
        for block in notion.children(block_id):
            if size > MAX_CHARS:
                return
            kind = block.get("type", "")
            if kind in _SKIP_BLOCKS:
                continue
            line = _block_line(block)
            if line:
                lines.append(line)
                size += len(line)
            if block.get("has_children") and depth < MAX_DEPTH:
                walk(block["id"], depth + 1)

    walk(page_id, 0)
    return "\n".join(lines)[:MAX_CHARS]


# ---- Sual → Notion sətri ------------------------------------------------


def _norm(text: str) -> str:
    # Python «İ».lower() → «i̇» (nöqtəli birləşmə) verir: Azərbaycan qaydası ilə kiçilt.
    return " ".join(text.replace("İ", "i").replace("I", "ı").lower().split())


def draft_key(lesson: int, question: str) -> str:
    digest = hashlib.sha1(_norm(question).encode("utf-8")).hexdigest()[:8]
    return f"ai{lesson}-{digest}"


def split_code(question: str) -> tuple[str, str]:
    """```kod``` blokunu `Kod` sütununa ayırır, girinti NBSP olur."""
    match = _FENCE.search(question)
    if not match:
        return question.strip(), ""
    code = match.group(1).strip("\n")
    code = "\n".join(re.sub(r"^ +", lambda m: " " * len(m.group(0)), line) for line in code.split("\n"))
    text = (question[:match.start()] + question[match.end():]).strip()
    return text, code


def _rich(text: str) -> dict:
    parts = [text[i:i + RICH_TEXT_LIMIT] for i in range(0, len(text), RICH_TEXT_LIMIT)]
    return {"rich_text": [{"type": "text", "text": {"content": part}} for part in parts]}


def row_properties(question: MCQQuestion, lesson: int, key: str) -> dict:
    text, code = split_code(question.question)
    props = {
        "Sual": {"title": [{"type": "text", "text": {"content": text[:RICH_TEXT_LIMIT]}}]},
        "Kod": _rich(code),
        "Düzgün": {"select": {"name": LETTERS[question.correct_index]}},
        "İzah": _rich(question.explanation.strip()),
        "Mövzu": _rich((question.topic or "").strip()),
        "Dərs №": {"number": lesson},
        "Status": {"select": {"name": DRAFT_STATUS}},
        "Açar": _rich(key),
    }
    if question.difficulty:
        props["Çətinlik"] = {"select": {"name": question.difficulty}}
    for letter, option in zip(LETTERS, question.options):
        props[letter] = _rich(option.strip())
    return props


# ---- Xidmət ------------------------------------------------------------


Generator = Callable[[str, int, str], list[MCQQuestion]]  # (mətn, say, fənn) -> suallar


def pipeline_generator(text: str, count: int, subject: str) -> list[MCQQuestion]:
    """Saytdakı material yükləməsi ilə EYNİ yol: mətn faylı → generate_quiz."""
    from pipeline.pipeline import PipelineError, generate_quiz

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "notion-ders.txt"
        path.write_text(text, encoding="utf-8")
        try:
            result = generate_quiz(MaterialSource(kind="text", location=str(path), label="notion"),
                                   target_question_count=count, difficulty_mix=DIFFICULTY_MIX, subject=subject)
        except PipelineError as exc:
            raise DraftError(f"AI kifayət qədər sual çıxara bilmədi: {exc}") from None
    return result.questions


@dataclass
class Draft:
    page_id: str
    key: str
    question: MCQQuestion


@dataclass
class DraftBatch:
    title: str
    lesson: int
    drafts: list[Draft] = field(default_factory=list)
    duplicates: int = 0


class DraftService:
    def __init__(self, notion: NotionClient, config: NotionConfig, generate: Generator = pipeline_generator) -> None:
        self.notion, self.config, self.generate = notion, config, generate

    def create(self, request: DraftRequest) -> DraftBatch:
        if request.lesson is None:
            raise DraftError("Dərs nömrəsini də yaz, məsələn: «<link> 4-cü dərs, 10 sual».")
        try:
            title = page_title(self.notion.page(request.page_id)) or "Notion səhifəsi"
            text = page_text(self.notion, request.page_id)
        except NotionError as exc:
            raise DraftError(f"Səhifə oxunmadı: {exc}") from None
        if len(text.strip()) < MIN_CHARS:
            raise DraftError(f"«{title}» səhifəsində mətn çox azdır ({len(text.strip())} simvol), sual çıxmaz.")

        existing_keys, existing_text = self._existing(request.lesson)
        questions = self.generate(text, request.count, self.config.subject)
        batch = DraftBatch(title=title, lesson=request.lesson)
        for question in questions:
            key = draft_key(request.lesson, question.question)
            if key in existing_keys or _norm(question.question) in existing_text:
                batch.duplicates += 1
                continue
            try:
                page = self.notion.create_row(self.config.data_source_id,
                                              row_properties(question, request.lesson, key))
            except NotionError as exc:
                if batch.drafts:  # yazılanlar itməsin: hissəvi nəticəni qaytar
                    break
                raise DraftError(f"Notion-a yazılmadı: {exc}. Notion → Settings → Integrations → MasterAI → "
                                 "Capabilities → «Insert content» açıq olmalıdır.") from None
            existing_keys.add(key)
            existing_text.add(_norm(question.question))
            batch.drafts.append(Draft(page["id"].replace("-", ""), key, question))
        return batch

    def _existing(self, lesson: int) -> tuple[set[str], set[str]]:
        keys: set[str] = set()
        texts: set[str] = set()
        try:
            rows = self.notion.query_all(self.config.data_source_id)
        except NotionError as exc:
            raise DraftError(f"Sual bankı oxunmadı: {exc}") from None
        for row in rows:
            props = row.get("properties") or {}
            keys.add(_plain((props.get("Açar") or {}).get("rich_text")).strip())
            if (props.get("Dərs №") or {}).get("number") == lesson:
                texts.add(_norm(_plain((props.get("Sual") or {}).get("title"))))
        return keys, texts

    def set_status(self, page_id: str, status: str) -> None:
        try:
            self.notion.set_status(page_id, status)
        except NotionError as exc:
            raise DraftError(f"Notion-da status dəyişmədi: {exc}") from None


def format_draft(draft: Draft, index: int, total: int, lesson: int) -> str:
    q = draft.question
    head = " · ".join(x for x in (f"Sual {index}/{total}", f"Dərs {lesson}", q.difficulty, q.topic) if x)
    options = "\n".join(f"{letter}) {option}" for letter, option in zip(LETTERS, q.options))
    return (f"{head}\n\n{q.question.strip()}\n\n{options}\n\n"
            f"Düzgün: {LETTERS[q.correct_index]}\nİzah: {q.explanation.strip()}")
