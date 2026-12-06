"""Dərsdən əvvəl xatırlatma: cədvəl, MasterAI dərsləri, bir dəfəlik göndəriş, düymə ilə quiz."""

from datetime import datetime, timedelta

from telegram_bot.bot import Bot, BotConfig
from telegram_bot.reminders import BAKU, format_reminder, parse_schedule, upcoming
from tests.test_telegram_bot import FakeTelegram

# 2026-12-07 bazar ertəsidir.
MON_1800 = datetime(2026, 12, 7, 18, 0, tzinfo=BAKU)


def test_parse_schedule():
    assert parse_schedule("2 19:00, 5 19:30 # şərh") == [(1, 19, 0), (4, 19, 30)]
    assert parse_schedule("8 19:00, 2 25:00, x, 3 9:5") == [(2, 9, 5)]
    assert parse_schedule(None) == []


def test_upcoming_from_schedule_and_lessons_dedups_same_minute():
    assert MON_1800.weekday() == 0
    lessons = [
        {"id": 5, "status": "scheduled", "starts_at": "2026-12-07T14:45:00+00:00", "title": "Dərs 9"},  # 18:45 Bakı
        {"id": 6, "status": "ended", "starts_at": "2026-12-07T14:30:00+00:00", "title": "köhnə"},
        {"id": 7, "status": "scheduled", "starts_at": "2026-12-07T18:00:00Z", "title": "uzaq"},
    ]
    items = upcoming(MON_1800, lessons, [(0, 18, 45), (0, 18, 50), (1, 18, 30)], timedelta(minutes=60))
    assert [(i.key, f"{i.starts:%H:%M}", i.title) for i in items] == [
        ("lesson:5", "18:45", "Dərs 9"), ("sched:2026-12-07T18:50", "18:50", "Mentor dərsi")]
    assert "45 dəqiqə sonra" in format_reminder(items[0], MON_1800)


def test_schedule_crosses_midnight():
    late = datetime(2026, 12, 7, 23, 30, tzinfo=BAKU)
    (item,) = upcoming(late, [], [(1, 0, 15)], timedelta(minutes=60))
    assert item.key == "sched:2026-12-08T00:15"


def _bot(tmp_path, **cfg):
    config = BotConfig(token="t", allowed=frozenset({7}), state_path=tmp_path / "bot.json",
                       schedule=((0, 18, 45),), **cfg)
    return Bot(config, FakeTelegram(), service=None, clock=lambda: 0)


def test_reminder_sent_once_with_quiz_buttons_and_group_opt_in(tmp_path):
    bot = _bot(tmp_path, group_chat=-100, group_reminder=True)
    now = MON_1800.timestamp()
    assert bot.check_reminders(now) == 1
    assert bot.check_reminders(now + 60) == 0
    (to_teacher, to_group) = bot.telegram.sent
    assert to_teacher[0] == 7 and "Dərsdən əvvəl quiz" in to_teacher[1]
    assert [d for _, d in bot.telegram.buttons[0][0]] == ["quiz:son 3 dərs", "quiz:bütün dərslər"]
    assert to_group[0] == -100 and "18:45" in to_group[1]

    # Restart-dan sonra da təkrarlanmır, iki gün sonra açar təmizlənir.
    again = _bot(tmp_path)
    assert again.check_reminders(now + 120) == 0
    again.check_reminders(now + 3 * 86400)
    assert "sched:2026-12-07T18:45" not in again.state.reminded


def test_reminders_disabled_and_no_group_by_default(tmp_path):
    assert _bot(tmp_path, remind_minutes=0).check_reminders(MON_1800.timestamp()) == 0
    (tmp_path / "b").mkdir()
    bot = _bot(tmp_path / "b", group_chat=-100)
    bot.check_reminders(MON_1800.timestamp())
    assert [c for c, _ in bot.telegram.sent] == [7]


def test_config_reads_reminder_env():
    config = BotConfig.from_env({"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_LESSON_SCHEDULE": "2 19:00,5 19:00",
                                 "TELEGRAM_REMIND_MINUTES": "45", "TELEGRAM_GROUP_REMINDER": "true"})
    assert config.schedule == ((1, 19, 0), (4, 19, 0)) and config.remind_minutes == 45 and config.group_reminder
    assert BotConfig.from_env({"TELEGRAM_BOT_TOKEN": "t"}).remind_minutes == 60
