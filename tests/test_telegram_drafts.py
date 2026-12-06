"""Notion dərs səhifəsindən AI qaralamaları: link → mətn → suallar → Notion «Qaralama» → Təsdiq/Arxiv."""

import pytest

from pipeline.models import MCQQuestion
from server.notion_sync import NotionConfig, NotionError
from telegram_bot.bot import Bot, BotConfig
from telegram_bot.drafts import (
    DraftError, DraftRequest, DraftService, draft_key, page_id_from_link, page_text, parse_draft_request,
    row_properties, split_code,
)
from tests.test_telegram_bot import FakeTelegram

NBSP = " "
PAGE = "1a2b3c4d5e6f708192a3b4c5d6e7f809"
LINK = f"https://app.notion.com/p/Ders-9-Funksiyalar-{PAGE}?pvs=4"
CONFIG = NotionConfig(token="t", data_source_id="src")


def _q(text, correct=1, topic="funksiyalar"):
    return MCQQuestion(question=text, options=["bir", "iki", "üç", "dörd", "beş"], correct_index=correct,
                       explanation="Çünki belədir.", difficulty="orta", topic=topic)


def _rt(text):
    return [{"plain_text": text}]


def _block(kind, text="", children=False, **extra):
    body = {"rich_text": _rt(text), **extra}
    return {"id": f"b-{kind}-{text[:5]}", "type": kind, kind: body, "has_children": children}


class FakeNotion:
    def __init__(self, blocks, rows=(), writable=True):
        self.blocks, self.rows, self.writable = blocks, list(rows), writable
        self.created, self.statuses = [], []

    def page(self, page_id):
        return {"properties": {"Name": {"type": "title", "title": _rt("Dərs 9 · Funksiyalar")}}}

    def children(self, block_id):
        return self.blocks.get(block_id, [])

    def query_all(self, source):
        return self.rows

    def create_row(self, source, props):
        if not self.writable:
            raise NotionError("Notion xətası 403: restricted")
        self.created.append(props)
        return {"id": f"0000000000000000000000000000{len(self.created):04d}"}

    def set_status(self, page_id, status):
        self.statuses.append((page_id, status))


LONG = "Funksiya def açar sözü ilə yaradılır və return ilə nəticə qaytarır. " * 6
BLOCKS = {
    PAGE: [
        _block("heading_2", "Funksiyalar"),
        _block("paragraph", LONG),
        _block("code", "def kv(x):\n    return x * x", language="python"),
        _block("toggle", "Nümunə", children=True),
        {"id": "child", "type": "child_page", "child_page": {"title": "Mentor hazırlığı"}, "has_children": True},
    ],
    "b-toggle-Nümun": [_block("bulleted_list_item", "parametr və arqument fərqlidir")],
    "child": [_block("paragraph", "GİZLİ CAVAB")],
}


# ---- mesaj → sorğu ------------------------------------------------------


def test_parse_draft_request_reads_link_lesson_and_count():
    req = parse_draft_request(f"{LINK} 9-cu dərs, 12 sual")
    assert req == DraftRequest(PAGE, 9, 12)
    assert parse_draft_request(f"{LINK} dərs 4") == DraftRequest(PAGE, 4, 10)
    assert parse_draft_request(f"{LINK} 9-cu dərs 99 sual").count == 20
    assert parse_draft_request("ilk 3 dərsdən quiz") is None


def test_page_id_from_dashed_link():
    assert page_id_from_link("https://www.notion.so/1a2b3c4d-5e6f-7081-92a3-b4c5d6e7f809") == PAGE


def test_missing_lesson_is_explained():
    service = DraftService(FakeNotion(BLOCKS), CONFIG, generate=lambda *a: [])
    with pytest.raises(DraftError, match="Dərs nömrəsini"):
        service.create(DraftRequest(PAGE, None))


# ---- səhifə → mətn ------------------------------------------------------


def test_page_text_skips_child_pages_and_keeps_code():
    text = page_text(FakeNotion(BLOCKS), PAGE)
    assert "## Funksiyalar" in text and "```python\ndef kv(x):\n    return x * x\n```" in text
    assert "- parametr və arqument fərqlidir" in text
    assert "GİZLİ CAVAB" not in text


# ---- sual → sətir -------------------------------------------------------


def test_split_code_moves_block_and_uses_nbsp():
    text, code = split_code("Nə çap olunur?\n```python\ndef f():\n    return 1\nprint(f())\n```")
    assert text == "Nə çap olunur?"
    assert code == f"def f():\n{NBSP * 4}return 1\nprint(f())"


def test_row_properties_are_draft_with_key():
    props = row_properties(_q("Sual?", correct=3), 9, "ai9-abc")
    assert props["Status"] == {"select": {"name": "Qaralama"}}
    assert props["Düzgün"] == {"select": {"name": "D"}}
    assert props["Dərs №"] == {"number": 9}
    assert props["E"]["rich_text"][0]["text"]["content"] == "beş"
    assert props["Açar"]["rich_text"][0]["text"]["content"] == "ai9-abc"


def test_draft_key_ignores_case_and_spaces():
    assert draft_key(9, "Funksiya  nədir?") == draft_key(9, "funksiya nədir?")
    assert draft_key(9, "a") != draft_key(8, "a")


# ---- xidmət -------------------------------------------------------------


def test_create_writes_new_drafts_and_skips_duplicates():
    existing = {"properties": {"Açar": {"rich_text": _rt("q9-01")}, "Dərs №": {"number": 9},
                               "Sual": {"title": _rt("Funksiya nədir?")}}}
    notion = FakeNotion(BLOCKS, rows=[existing])
    seen = {}

    def generate(text, count, subject):
        seen.update(text=text, count=count, subject=subject)
        return [_q("Funksiya  NƏDİR?"), _q("return nə edir?"), _q("return nə edir?")]

    batch = DraftService(notion, CONFIG, generate=generate).create(DraftRequest(PAGE, 9, 5))
    assert seen["count"] == 5 and seen["subject"] == "ai_muhendisliyi" and "def kv" in seen["text"]
    assert [d.question.question for d in batch.drafts] == ["return nə edir?"]
    assert batch.duplicates == 2 and batch.title == "Dərs 9 · Funksiyalar"
    assert len(notion.created) == 1


def test_short_page_is_rejected_before_ai():
    calls = []
    notion = FakeNotion({PAGE: [_block("paragraph", "qısa")]})
    with pytest.raises(DraftError, match="mətn çox azdır"):
        DraftService(notion, CONFIG, generate=lambda *a: calls.append(a) or []).create(DraftRequest(PAGE, 9))
    assert calls == []


def test_read_only_integration_explains_what_to_enable():
    service = DraftService(FakeNotion(BLOCKS, writable=False), CONFIG, generate=lambda *a: [_q("Sual?")])
    with pytest.raises(DraftError, match="Insert content"):
        service.create(DraftRequest(PAGE, 9))


# ---- bot ----------------------------------------------------------------


def _msg(update_id, text):
    return {"update_id": update_id, "message": {"chat": {"id": 7}, "from": {"id": 7}, "text": text}}


def _bot(tmp_path, updates, drafts):
    config = BotConfig(token="t", allowed=frozenset({7}), state_path=tmp_path / "bot.json")
    return Bot(config, FakeTelegram(updates), service=None, clock=lambda: 0, drafts=drafts)


def test_bot_sends_drafts_with_buttons_and_approves(tmp_path, monkeypatch):
    notion = FakeNotion(BLOCKS)
    drafts = DraftService(notion, CONFIG, generate=lambda *a: [_q("return nə edir?"), _q("def nədir?")])
    bot = _bot(tmp_path, [_msg(1, f"{LINK} 9-cu dərs, 2 sual")], drafts)
    monkeypatch.setattr(bot, "check_watches", lambda: None)
    bot.poll_once()
    texts = [t for _, t in bot.telegram.sent]
    assert texts[0].startswith("Səhifə oxunur")
    assert texts[1].startswith("Sual 1/2 · Dərs 9") and "Düzgün: B" in texts[1]
    assert "2 qaralama Notion-a yazıldı" in texts[-1]
    (row,) = bot.telegram.buttons[1]
    assert [label for label, _ in row] == ["Təsdiq", "Arxiv"]
    approve = row[0][1]

    bot.handle_update({"update_id": 2, "callback_query": {
        "id": "cb", "from": {"id": 7}, "data": approve,
        "message": {"chat": {"id": 7}, "message_id": 55, "text": texts[1]}}})
    assert notion.statuses == [(approve.split(":", 1)[1], "Hazır")]
    assert bot.telegram.answered[-1] == ("cb", "Təsdiqləndi")
    assert bot.telegram.cleared == [(7, 55)]
    assert "quiz bankına əlavə olundu" in bot.telegram.sent[-1][1]


def test_bot_without_notion_config_says_so(tmp_path):
    bot = _bot(tmp_path, [], None)
    assert "NOTION_TOKEN" in bot.reply(7, f"{LINK} 9-cu dərs")
