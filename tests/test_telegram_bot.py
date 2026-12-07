"""Telegram quiz botu: mətn → sorğu, real FastAPI-yə qarşı axın, bot dövrü."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from server.app import (
    app, get_chat_join_request_store, get_chat_store, get_homework_store, get_live_session_store, get_notion_client_factory, get_notion_config,
    get_question_set_store, get_token_secret, get_user_store,
)
from server.auth import hash_password
from server.chat_join_request_store import ChatJoinRequestStore
from server.chat_store import ChatStore
from server.homework_store import HomeworkStore
from server.live_session_store import LiveSessionStore
from server.notion_sync import NotionClient, NotionConfig
from server.question_set_store import QuestionSetStore
from server.user_store import UserStore
import logging

from telegram_bot.bot import Bot, BotConfig, State, configure_logging
from telegram_bot.parse import QuizRequest, lessons_label, parse_request, resolve_lessons
from telegram_bot.service import BotClient, BotError, QuizService, format_lessons, format_report
from telegram_bot.telegram_api import TelegramAPI, TelegramError
from tests.server.test_notion_sync import _SOURCE, _page, _transport

_SECRET = "test-secret-key-32-chars-minimum!!"
_SITE = "https://masterai.prdostu.com"


# ---- Mətn → sorğu --------------------------------------------------------


@pytest.mark.parametrize("text, lessons, count", [
    ("ilk 3 dərsdən quiz hazırla", (1, 2, 3), 12),
    ("İlk 3 dərsdən 15 sual", (1, 2, 3), 15),
    ("ilk 3 dərsdən 12 suallıq quiz", (1, 2, 3), 12),
    ("2-3 dərs", (2, 3), 12),
    ("2–4", (2, 3, 4), 12),
    ("2-dən 4-ə qədər dərslər", (2, 3, 4), 12),
    ("3-cü dərsə qədər quiz", (1, 2, 3), 12),
    ("2 və 5-ci dərsdən quiz", (2, 5), 12),
    ("/quiz 2, 3 dərs 40 sual", (2, 3), 30),
    ("1 dərs 2 sual", (1,), 3),
])
def test_parse_lesson_lists(text, lessons, count):
    assert parse_request(text) == QuizRequest(lessons, None, count)


def test_parse_last_and_all():
    assert parse_request("son 2 dərs") == QuizRequest(None, 2, 12)
    assert parse_request("bütün dərslərdən 20 sual") == QuizRequest(None, None, 20)


@pytest.mark.parametrize("text", ["salam", "necəsən?", "12 sual", "dərs"])
def test_parse_rejects_non_requests(text):
    assert parse_request(text) is None


def test_resolve_lessons_reports_missing():
    assert resolve_lessons(QuizRequest((1, 2, 3), None, 12), [3, 2, 5]) == ([2, 3], [1])
    assert resolve_lessons(QuizRequest(None, 2, 12), [2, 3, 5]) == ([3, 5], [])
    assert resolve_lessons(QuizRequest(None, None, 12), [5, 2]) == ([2, 5], [])


def test_lessons_label():
    assert lessons_label([2, 3, 4]) == "Dərs 2–4"
    assert lessons_label([2, 5]) == "Dərs 2, 5"
    assert lessons_label([3]) == "Dərs 3"


# ---- Real FastAPI-yə qarşı axın -----------------------------------------


@pytest.fixture
def env():
    users, chats, banks, sessions = UserStore(":memory:"), ChatStore(":memory:"), QuestionSetStore(":memory:"), \
        LiveSessionStore(":memory:")
    requests = ChatJoinRequestStore(":memory:")
    homework = HomeworkStore(":memory:")
    pages = [_page(f"q2-{i:02d}", lesson=2) for i in range(1, 9)] + \
            [_page(f"q3-{i:02d}", lesson=3) for i in range(1, 13)] + \
            [_page("q4-01", lesson=4, status="Qaralama")]
    for dep, value in {
        get_user_store: users, get_chat_store: chats, get_question_set_store: banks,
        get_live_session_store: sessions, get_token_secret: _SECRET,
        get_chat_join_request_store: requests, get_homework_store: homework,
        get_notion_config: NotionConfig("tok", _SOURCE, "informatika"),
        get_notion_client_factory: lambda token: NotionClient(token, transport=_transport(pages, page_size=100)),
    }.items():
        app.dependency_overrides[dep] = (lambda v: lambda: v)(value)
    teacher = users.create("mentor@x.az", hash_password("sirr-12345"), "Mentor")
    users.set_teacher(teacher["id"], True)
    chat = chats.create(kind="group", created_by=teacher["id"], name="Afina")
    chats.add_member(chat["id"], teacher["id"])
    other = chats.create(kind="group", created_by=teacher["id"], name="Başqa sinif")
    chats.add_member(other["id"], teacher["id"])
    http = TestClient(app)
    client = BotClient("http://testserver", email="mentor@x.az", password="sirr-12345", http=http)
    service = QuizService(client, chat_name="afina", site_url=_SITE)
    yield {"service": service, "chat": chat, "sessions": sessions, "banks": banks, "client": client,
           "users": users, "chats": chats, "requests": requests, "homework": homework}
    app.dependency_overrides.clear()


def test_launch_builds_quiz_and_session(env):
    launch = env["service"].launch(QuizRequest((1, 2, 3), None, 10))
    assert launch.lessons == [2, 3] and launch.missing == [1]
    assert launch.question_count == 10 and sum(launch.per_source) == 10
    assert launch.chat_id == env["chat"]["id"]
    session = env["sessions"].get(launch.session_id)
    assert session["status"] == "waiting" and session["pin"] == launch.pin and len(launch.pin) == 6
    assert launch.title.startswith("Təkrar quiz · Dərs 2–3 · ")

    text = env["service"].format_launch(launch)
    assert f"{_SITE}/qosul.html?pin={launch.pin}" in text
    assert f"sessiyalar.html?sessionId={launch.session_id}&chatId={launch.chat_id}" in text
    assert "atlandı: 1" in text


def test_launch_explains_missing_lessons(env):
    with pytest.raises(BotError, match="Sualı olan dərslər: 2, 3"):
        env["service"].launch(QuizRequest((4, 5), None, 12))


def test_launch_explains_missing_chat(env):
    env["service"].chat_name = "Yoxdur"
    with pytest.raises(BotError, match="Afina, Başqa sinif"):
        env["service"].launch(QuizRequest((2,), None, 5))


def test_report_is_none_until_finished(env):
    launch = env["service"].launch(QuizRequest((2, 3), None, 5))
    assert env["service"].report(launch.session_id) is None
    sessions = env["sessions"]
    p = sessions.add_guest_participant(launch.session_id, "Aysel", "k1")
    for i in range(5):
        sessions.record_answer(launch.session_id, p["id"], i, 0, i < 3)
    sessions.set_status(launch.session_id, "finished")
    report = env["service"].report(launch.session_id)
    assert report["rankings"][0]["display_name"] == "Aysel" and report["rankings"][0]["score"] == 3


def test_lessons_listing(env):
    text = format_lessons(env["service"].sync())
    assert "Dərs 2: 8 sual" in text and "Dərs 3: 12 sual" in text
    assert "qaralama: dərs 4" in text


def test_client_logs_in_again_when_token_expires(env):
    client = env["client"]
    client.call("GET", "/chats")
    client._token = "expired-token"
    assert isinstance(client.call("GET", "/chats"), list)


def test_format_report_summarises():
    report = {"total_questions": 4, "rankings": [
        {"rank": 1, "display_name": "Aysel", "score": 4, "participant_id": 1},
        {"rank": 2, "display_name": "Murad", "score": 2, "participant_id": 2},
    ], "per_question": [
        {"index": 0, "question": "Asan?", "correct_count": 2, "total_answers": 2},
        {"index": 1, "question": "Nə çap edir?\n```\nprint(1)\n```", "correct_count": 0, "total_answers": 2},
        {"index": 2, "question": "Heç kim", "correct_count": 0, "total_answers": 0},
    ]}
    text = format_report("Təkrar", report)
    assert "İştirakçı: 2" in text and "ortalaması: 75%" in text
    assert "1. Aysel - 4/4" in text
    assert "2) 0% düzgün - Nə çap edir? [kod]" in text
    assert "Heç kim" not in text


def test_format_report_without_participants():
    assert "heç kim" in format_report("Təkrar", {"total_questions": 3, "rankings": [], "per_question": []})


# ---- Bot dövrü ------------------------------------------------------------


class FakeTelegram:
    def __init__(self, updates=()):
        self.updates, self.sent, self.buttons, self.answered, self.cleared = list(updates), [], [], [], []

    def get_updates(self, offset, timeout=25):
        batch, self.updates = self.updates, []
        return batch

    def send_message(self, chat_id, text, buttons=None):
        self.sent.append((chat_id, text))
        self.buttons.append(buttons)

    def answer_callback(self, callback_id, text=""):
        self.answered.append((callback_id, text))

    def clear_buttons(self, chat_id, message_id):
        self.cleared.append((chat_id, message_id))


def _msg(update_id, text, user=7):
    return {"update_id": update_id, "message": {"chat": {"id": user}, "from": {"id": user}, "text": text}}


def _bot(env, tmp_path, updates, clock=None, group=None):
    config = BotConfig(token="t", allowed=frozenset({7}), state_path=tmp_path / "bot.json", group_chat=group)
    times = clock or iter(range(0, 10**6, 100))
    return Bot(config, FakeTelegram(updates), env["service"], clock=lambda: next(times))


def test_unknown_user_only_gets_their_id(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "ilk 3 dərs", user=99)])
    bot.poll_once()
    assert bot.telegram.sent == [(99, "Bu bot şəxsidir. Sənin Telegram ID-n: 99")]
    assert bot.state.watches == {}


def test_quiz_flow_then_result_is_pushed(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "/help"), _msg(2, "2-3 dərsdən 5 sual")])
    bot.poll_once()
    assert "ilk 3 dərsdən" in bot.telegram.sent[0][1]
    assert bot.telegram.sent[1][1].startswith("Notion yenilənir")
    assert "PIN:" in bot.telegram.sent[2][1]
    (sid,) = bot.state.watches
    saved = json.loads((tmp_path / "bot.json").read_text("utf-8"))
    assert saved["offset"] == 3 and sid in saved["watches"]

    # Restart: izlənən sessiya fayldan qayıdır.
    bot2 = _bot(env, tmp_path, [], clock=iter(range(10**4, 10**6, 100)))
    assert sid in bot2.state.watches
    env["sessions"].set_status(int(sid), "finished")
    bot2.poll_once()
    assert bot2.telegram.sent[-1][1].startswith("Sessiya bitdi") or "Nəticə" in bot2.telegram.sent[-1][1]
    assert bot2.state.watches == {}


def test_unfinished_session_is_dropped_after_give_up(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "2 dərs 3 sual")], clock=iter([0, 0, 10**5, 10**5]))
    bot.poll_once()
    assert len(bot.state.watches) == 1
    bot.poll_once()
    assert bot.state.watches == {}


def test_bot_errors_are_sent_as_text(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "7-ci dərsdən quiz"), _msg(2, "salam"), _msg(3, "/netice")])
    bot.poll_once()
    texts = [t for _, t in bot.telegram.sent]
    assert any("Sualı olan dərslər: 2, 3" in t for t in texts)
    assert any(t.startswith("Başa düşmədim") for t in texts)
    assert texts[-1] == "Hələ bot ilə quiz açılmayıb."


def test_config_from_env():
    cfg = BotConfig.from_env({"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_ALLOWED_USER_IDS": "1, 22,abc  # 333"})
    assert cfg.allowed == frozenset({1, 22}) and cfg.api == "http://127.0.0.1:8110" and cfg.chat_name == "Afina"
    with pytest.raises(SystemExit):
        BotConfig.from_env({})


def test_state_survives_corrupt_file(tmp_path):
    path = tmp_path / "bot.json"
    path.write_text("{pozuq", "utf-8")
    assert State.load(path).watches == {}


# ---- Telegram API ---------------------------------------------------------


def test_telegram_api_calls_and_hides_token():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/getUpdates"):
            return httpx.Response(200, json={"ok": True, "result": [{"update_id": 5}]})
        return httpx.Response(403, json={"ok": False, "description": "Forbidden: bot was blocked"})

    api = TelegramAPI("123:SIRR", transport=httpx.MockTransport(handler))
    assert api.get_updates(4) == [{"update_id": 5}]
    assert json.loads(seen[0].content)["offset"] == 4
    with pytest.raises(TelegramError) as info:
        api.send_message(1, "salam")
    assert "SIRR" not in str(info.value) and "403" in str(info.value)


def test_logging_never_prints_request_urls_with_token():
    configure_logging()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


def test_chat_found_by_part_of_name(env):
    env["service"].chat_name = "afina"
    store = app.dependency_overrides[get_chat_store]()
    store._conn.execute("UPDATE chats SET name = 'AIE - Afina ' WHERE id = ?", (env["chat"]["id"],))
    store._conn.commit()
    assert env["service"].find_chat()["id"] == env["chat"]["id"]
    other = store.create(kind="group", created_by=1, name="Afina 2")
    store.add_member(other["id"], 1)
    with pytest.raises(BotError, match="tapılmadı"):
        env["service"].find_chat()


# ---- Mentor təhlili --------------------------------------------------------


def _finish_with_answers(env, launch, rows):
    sessions = env["sessions"]
    for name, results in rows:
        p = sessions.add_guest_participant(launch.session_id, name, f"k-{name}")
        for i, ok in enumerate(results):
            sessions.record_answer(launch.session_id, p["id"], i, 0, ok)
    sessions.set_status(launch.session_id, "finished")


def test_insights_endpoint_and_result_text(env):
    launch = env["service"].launch(QuizRequest((2, 3), None, 4))
    assert env["service"].result(launch.session_id, launch.title) is None
    _finish_with_answers(env, launch, [("Aysel", [False, False, False, True]), ("Murad", [True, False, True, True])])

    insights = env["client"].call("GET", f"/live/sessions/{launch.session_id}/insights")
    assert {t["topic"] for t in insights["topics"]} == {"dəyişənlər"}
    assert {t["lesson"] for t in insights["topics"]} <= {2, 3}
    aysel = next(s for s in insights["students"] if s["display_name"] == "Aysel")
    assert aysel["correct"] == 1 and aysel["answered"] == 4

    text = env["service"].result(launch.session_id, launch.title).text
    assert text.startswith("Nəticə:") and "Mentor dərsi üçün:" in text
    assert "• Aysel:" in text and "Murad:" not in text.split("Kim nədə zəifdir:")[1]


def test_insights_endpoint_refuses_unfinished_session(env):
    launch = env["service"].launch(QuizRequest((2,), None, 3))
    with pytest.raises(Exception, match="400"):
        env["client"].call("GET", f"/live/sessions/{launch.session_id}/insights")


def test_format_insights_texts():
    from telegram_bot.service import format_insights
    assert format_insights(None) == ""
    ok = format_insights({"reteach": [], "students": [{"display_name": "A", "weak_topics": []}]})
    assert "təkrar izah lazım deyil" in ok and "Kim nədə" not in ok
    students = [{"display_name": f"T{i}", "weak_topics": [{"topic": "dict", "correct": 0, "answers": 2}]}
                for i in range(17)]
    text = format_insights({"reteach": [{"lesson": 5, "topic": "dict", "percent": 20, "correct": 2, "answers": 10}],
                            "students": students})
    assert "• Dərs 5 · dict - 20% (2/10 cavab)" in text
    assert "• T0: dict (0/2)" in text and "…və daha 2 tələbə" in text


def _callback(update_id, data, user=7, message_id=50):
    return {"update_id": update_id, "callback_query": {
        "id": f"cb{update_id}", "from": {"id": user}, "data": data,
        "message": {"message_id": message_id, "chat": {"id": user}}}}


def test_finished_quiz_sends_flags_with_buttons_and_group_summary(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "2 dərs 3 sual")], group=-100)
    bot.poll_once()
    (sid,) = bot.state.watches
    sessions = env["sessions"]
    for name in ("A", "B", "C"):  # hamı birinci sualı səhv cavablayır
        p = sessions.add_guest_participant(int(sid), name, f"k{name}")
        for i in range(3):
            sessions.record_answer(int(sid), p["id"], i, 0 if i else 4, i > 0)
    sessions.set_status(int(sid), "finished")
    bot._last_watch = -10**9
    bot.check_watches()
    texts = [t for _, t in bot.telegram.sent]
    flag_i = next(i for i, t in enumerate(texts) if t.startswith("Yoxla: q2-"))
    assert "heç kim düzgün cavab vermədi" in texts[flag_i]
    assert bot.telegram.buttons[flag_i][0][0][0] == "Arxiv et"
    group = [t for c, t in bot.telegram.sent if c == -100]
    assert len(group) == 1 and "sinfin ortalaması 67%" in group[0] and "Yoxla" not in group[0]


def test_archive_button_changes_notion_status(env, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(env["service"], "set_status", lambda key, status: calls.append((key, status)))
    bot = _bot(env, tmp_path, [_callback(1, "arx:q2-05"), _callback(2, "keep:q2-06"),
                               _callback(3, "arx:q2-07", user=99)])
    bot.poll_once()
    assert calls == [("q2-05", "Arxiv")]
    assert [t for _, t in bot.telegram.sent] == [
        "q2-05 Notion-da «Arxiv» edildi, növbəti quizdə olmayacaq.", "q2-06 saxlanıldı."]
    assert bot.telegram.cleared == [(7, 50), (7, 50)]
    assert [a[0] for a in bot.telegram.answered] == ["cb1", "cb2", "cb3"]


def test_archive_button_reports_notion_error(env, tmp_path, monkeypatch):
    def fail(key, status):
        raise BotError("Notion-da dəyişmədi: 502 yazma icazəsi yoxdur")
    monkeypatch.setattr(env["service"], "set_status", fail)
    bot = _bot(env, tmp_path, [_callback(1, "arx:q2-05")])
    bot.poll_once()
    assert bot.telegram.sent == [(7, "Notion-da dəyişmədi: 502 yazma icazəsi yoxdur")]
    assert bot.telegram.cleared == []


def test_group_messages_are_ignored_except_id(env, tmp_path):
    group_msg = lambda uid, text, user=7: {"update_id": uid, "message": {  # noqa: E731
        "chat": {"id": -100, "type": "supergroup"}, "from": {"id": user}, "text": text}}
    bot = _bot(env, tmp_path, [group_msg(1, "ilk 3 dərs"), group_msg(2, "/id"), group_msg(3, "/id", user=99)])
    bot.poll_once()
    assert bot.telegram.sent == [(-100, "Bu qrupun ID-si: -100")]


def test_group_summary_text():
    from telegram_bot.service import format_group_summary
    report = {"total_questions": 4, "rankings": [
        {"display_name": "Aysel", "score": 4}, {"display_name": "Murad", "score": 2}]}
    text = format_group_summary("Təkrar", report)
    assert "2 nəfər qatıldı, sinfin ortalaması 75%" in text and "🥇 Aysel - 4/4" in text
    assert format_group_summary("x", {"total_questions": 4, "rankings": []}) == ""


def test_config_reads_group_chat():
    cfg = BotConfig.from_env({"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_GROUP_CHAT_ID": "-1001234 # qrup"})
    assert cfg.group_chat == -1001234
    assert BotConfig.from_env({"TELEGRAM_BOT_TOKEN": "t"}).group_chat is None


def test_telegram_api_sends_inline_buttons():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        result = [] if request.url.path.endswith("/getUpdates") else True
        return httpx.Response(200, json={"ok": True, "result": result})

    api = TelegramAPI("1:X", transport=httpx.MockTransport(handler))
    api.send_message(5, "Yoxla", [[("Arxiv et", "arx:q2-01")]])
    api.answer_callback("cb", "ok")
    api.get_updates(None)
    assert seen[0]["reply_markup"] == {"inline_keyboard": [[{"text": "Arxiv et", "callback_data": "arx:q2-01"}]]}
    assert seen[1] == {"callback_query_id": "cb", "text": "ok"}
    assert "callback_query" in seen[2]["allowed_updates"]


# ---- Tələbə hesabları ------------------------------------------------------


def test_invite_text_has_registration_link(env):
    text = env["service"].invite_text()
    code = env["chats"].get(env["chat"]["id"])["invite_code"]
    assert f"{_SITE}/qeydiyyat.html?code={code}" in text and code


def _student(env, name, email):
    student = env["users"].create_student(email, hash_password("sirr-12345"), name,
                                          course_id=env["users"].get_by_id(1)["course_id"])
    env["requests"].request(chat_id=env["chat"]["id"], user_id=student["id"])
    return student


def test_join_requests_are_pushed_once_and_approved_by_button(env, tmp_path):
    aysel = _student(env, "Aysel", "aysel@x.az")
    murad = _student(env, "Murad", "murad@x.az")
    bot = _bot(env, tmp_path, [])
    assert bot.check_requests() == 2
    texts = [t for _, t in bot.telegram.sent]
    assert any("Aysel" in t for t in texts) and bot.telegram.buttons[0][0][0][0] == "Təsdiqlə"
    assert bot.check_requests() == 0  # ikinci dəfə göndərilmir

    key_a, key_m = f"{env['chat']['id']}:{aysel['id']}", f"{env['chat']['id']}:{murad['id']}"
    bot.telegram.updates = [_callback(1, f"ok:{key_a}"), _callback(2, f"no:{key_m}"), _callback(3, f"ok:{key_a}")]
    bot.poll_once()
    assert aysel["id"] in env["chats"].list_member_ids(env["chat"]["id"])
    assert murad["id"] not in env["chats"].list_member_ids(env["chat"]["id"])
    sent = [t for _, t in bot.telegram.sent[2:]]
    assert sent[:2] == ["Aysel sinfə əlavə olundu.", "Murad rədd edildi."]
    assert "istək artıq yoxdur" in sent[2]
    saved = json.loads((tmp_path / "bot.json").read_text("utf-8"))
    assert saved["notified"] == {}


def test_requests_command(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "/istekler")])
    bot.poll_once()
    assert bot.telegram.sent[-1][1] == "Təsdiq gözləyən tələbə yoxdur."
    _student(env, "Leyla", "leyla@x.az")
    bot.telegram.updates = [_msg(2, "/istekler"), _msg(3, "/istekler")]
    bot.poll_once()
    assert sum("Leyla" in t for _, t in bot.telegram.sent) == 2  # əl ilə soruşanda yenə göstərilir


def test_insights_show_guest_count():
    from telegram_bot.service import format_insights
    text = format_insights({"reteach": [], "students": [
        {"display_name": "A", "user_id": 5, "weak_topics": []},
        {"display_name": "B", "user_id": None, "weak_topics": []}]})
    assert text.startswith("Hesabla: 1, qonaq (PIN, nəticəsi yadda qalmır): 1")


# ---- səhvlərdən ev tapşırığı (bənd 5) ------------------------------------


def test_followup_button_creates_homework_from_mistakes(env, tmp_path):
    bot = _bot(env, tmp_path, [_msg(1, "3-cü dərs, 5 sual")])
    bot.poll_once()
    sid = int(next(iter(bot.state.watches)))
    launch = type("L", (), {"session_id": sid})
    _finish_with_answers(env, launch, [("Aysel", [False, False, True, True, True]),
                                       ("Murad", [False, True, True, True, False])])
    bot.poll_once()
    i = next(i for i, b in enumerate(bot.telegram.buttons) if b and b[0][0][1].startswith("hw:"))
    assert "ev tapşırığı verimmi" in bot.telegram.sent[i][1]

    bot.handle_update(_callback(9, f"hw:{sid}"))
    assert bot.telegram.answered[-1] == ("cb9", "Verildi")
    text = bot.telegram.sent[-1][1]
    assert text.startswith("Ev tapşırığı verildi") and "3 səhv olunan sual" in text
    (assignment,) = env["homework"].list_assignments_for_chat(env["chat"]["id"])
    bank = env["banks"].get(assignment["question_set_id"])
    assert bank["material_kind"] == "followup"
    questions = env["banks"].list_questions(bank["id"])
    assert len(questions) >= 3 and len({q["external_id"] for q in questions}) == len(questions)


def test_followup_refuses_when_no_mistakes(env, tmp_path):
    launch = env["service"].launch(QuizRequest((3,), None, 3))
    _finish_with_answers(env, launch, [("Aysel", [True, True, True])])
    assert not env["service"].result(launch.session_id, launch.title).has_mistakes
    with pytest.raises(BotError, match="ən az 3 sual"):
        env["service"].followup(launch.session_id)


def test_reminder_quiz_button_launches_quiz(env, tmp_path):
    bot = _bot(env, tmp_path, [_callback(1, "quiz:son 2 dərs")])
    bot.poll_once()
    assert bot.telegram.answered[0] == ("cb1", "Hazırlanır")
    assert any("PIN:" in t for _, t in bot.telegram.sent)
    assert len(bot.state.watches) == 1


def test_site_session_is_adopted_and_result_pushed(env, tmp_path):
    bot = _bot(env, tmp_path, [])
    # İlk baxış: köhnə sessiyalar xəbərsiz keçilir.
    old = env["service"].launch(QuizRequest((2,), None, 3))
    bot._last_watch = -10**9
    bot.check_watches()
    assert bot.state.watches == {} and old.session_id in bot.state.seen

    # Sayt sonradan yeni sessiya açır (bot.launch əvəzinə birbaşa servis, watch qoymadan).
    launch = env["service"].launch(QuizRequest((2, 3), None, 5))
    bot._last_watch = -10**9
    bot.check_watches()
    assert str(launch.session_id) in bot.state.watches
    assert bot.state.watches[str(launch.session_id)]["chat"] == 7

    env["sessions"].set_status(launch.session_id, "finished")
    bot._last_watch = -10**9
    bot.check_watches()
    assert bot.state.watches == {}
    assert any("Sessiya bitdi" in t or "Nəticə" in t for _, t in bot.telegram.sent)


def test_recent_sessions_endpoint_lists_class_sessions(env):
    launch = env["service"].launch(QuizRequest((2, 3), None, 5))
    rows = env["service"].recent_sessions()
    assert [r["id"] for r in rows] == [launch.session_id]
    assert rows[0]["title"] == launch.title and rows[0]["status"] == "waiting"
