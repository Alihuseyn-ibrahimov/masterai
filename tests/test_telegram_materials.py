"""Notion dərsindən konspekt + flashcard → bot önizləmə → «Sinfə dərc et» (bənd 8)."""

import time

import pytest
from fastapi.testclient import TestClient

from pipeline.flashcards import Flashcard
from pipeline.summary import LessonSummary
from server.app import (
    app, get_chat_store, get_connection_manager, get_flashcard_generator, get_material_generator,
    get_question_set_store, get_summarizer, get_summary_store, get_token_secret, get_upload_dir, get_user_store,
)
from server.auth import hash_password
from server.chat_store import ChatStore
from server.connection_manager import ConnectionManager
from server.notion_sync import NotionConfig
from server.question_set_store import QuestionSetStore
from server.summary_store import SummaryStore
from server.user_store import UserStore
from telegram_bot.bot import Bot, BotConfig
from telegram_bot.drafts import DraftService
from telegram_bot.service import BotClient, QuizService
from tests.test_telegram_bot import FakeTelegram, _callback
from tests.test_telegram_drafts import BLOCKS, LINK, FakeNotion

_SECRET = "test-secret-key-32-chars-minimum!!"
SUMMARY = LessonSummary(title="Funksiyalar", intro="def və return.", key_points=["def funksiya yaradır.",
                        "return nəticə qaytarır."], terms=[], facts=[], self_check=[])


def _no_questions(*a, **k):
    raise AssertionError("skip_questions: sual generatoru çağırılmamalıdır")


@pytest.fixture
def world(tmp_path):
    users, chats, banks, summaries = UserStore(":memory:"), ChatStore(":memory:"), QuestionSetStore(":memory:"), \
        SummaryStore(":memory:")
    seen = {}

    def summarize(source):
        seen["material"] = open(source.location, encoding="utf-8").read()
        return SUMMARY

    def cards(source, count=10, subject=None):
        seen["count"] = count
        return [Flashcard(front="def", back="funksiya yaradır"), Flashcard(front="return", back="nəticə qaytarır")]

    for dep, value in {
        get_user_store: users, get_chat_store: chats, get_question_set_store: banks, get_summary_store: summaries,
        get_summarizer: summarize, get_flashcard_generator: cards, get_material_generator: _no_questions,
        get_upload_dir: str(tmp_path), get_token_secret: _SECRET, get_connection_manager: ConnectionManager(),
    }.items():
        app.dependency_overrides[dep] = (lambda v: lambda: v)(value)
    teacher = users.create("mentor@x.az", hash_password("sirr-12345"), "Mentor")
    users.set_teacher(teacher["id"], True)
    chat = chats.create(kind="group", created_by=teacher["id"], name="AIE - Afina ")
    chats.add_member(chat["id"], teacher["id"])
    with TestClient(app) as http:
        client = BotClient("http://testserver", email="mentor@x.az", password="sirr-12345", http=http)
        service = QuizService(client, chat_name="afina", site_url="https://x")
        drafts = DraftService(FakeNotion(BLOCKS), NotionConfig("t", "src"), generate=lambda *a: [])
        config = BotConfig(token="t", allowed=frozenset({7}), state_path=tmp_path / "bot.json", remind_minutes=0)
        bot = Bot(config, FakeTelegram(), service, clock=lambda: 0, drafts=drafts)
        yield {"bot": bot, "banks": banks, "summaries": summaries, "chat": chat, "seen": seen}
    app.dependency_overrides.clear()


def _until(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while not predicate() and time.time() < deadline:
        time.sleep(0.02)
    assert predicate()


def test_notion_lesson_to_published_summary_and_cards(world):
    bot = world["bot"]
    answer = bot.reply(7, f"{LINK} 9-cu dərs konspekt")
    assert "konspekt və flashcard hazırlayır" in answer
    (bank_id,) = bot.state.materials
    assert world["banks"].get(int(bank_id))["title"] == "Dərs 9 · Funksiyalar"  # başlıqda dərs nömrəsi təkrarlanmır

    _until(lambda: (world["summaries"].get_for_question_set(int(bank_id)) or {}).get("status") == "ready")
    assert "def kv(x)" in world["seen"]["material"] and "GİZLİ CAVAB" not in world["seen"]["material"]
    bot.check_materials(0)  # konspekt hazır → kartlar başlayır
    assert bot.state.materials[bank_id]["stage"] == "cards"
    _until(lambda: world["banks"].list_flashcards(int(bank_id)))
    _until(lambda: (bot.check_materials(0), bot.state.materials[bank_id]["stage"])[1] == "review")
    preview = bot.telegram.sent[-1][1]
    assert "• def funksiya yaradır." in preview and "Flashcard: 2 ədəd" in preview
    assert world["seen"]["count"] == 15
    assert bot.telegram.buttons[-1][0][0] == ("Sinfə dərc et", f"pub:{bank_id}")

    bot.handle_update(_callback(5, f"pub:{bank_id}"))
    assert bot.telegram.sent[-1][1].startswith("Konspekt və 2 flashcard «AIE - Afina» sinfinə dərc olundu")
    assert world["summaries"].get_for_question_set(int(bank_id))["chat_id"] == world["chat"]["id"]
    assert world["banks"].get_flashcard_publication(int(bank_id))["chat_id"] == world["chat"]["id"]
    assert bot.state.materials == {}


def test_not_now_keeps_material_unpublished(world):
    bot = world["bot"]
    bot.reply(7, f"{LINK} dərs 9 kart")
    (bank_id,) = bot.state.materials
    bot.state.materials[bank_id]["stage"] = "review"
    bot.handle_update(_callback(6, f"nopub:{bank_id}"))
    assert bot.telegram.sent[-1][1].startswith("Dərc olunmadı")
    assert bot.state.materials == {}


def test_material_job_gives_up_after_two_hours(world):
    bot = world["bot"]
    bot.state.materials["999"] = {"chat": 7, "title": "X", "stage": "summary", "since": 0}
    bot.check_materials(3 * 3600)
    assert "2 saatda hazır olmadı" in bot.telegram.sent[-1][1] and bot.state.materials == {}
