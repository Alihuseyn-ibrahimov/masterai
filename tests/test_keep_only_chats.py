"""deploy/keep_only_chats.py: yalnız seçilmiş qrup qalır, qalanı və ona bağlı data silinir."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from deploy import keep_only_chats as k
from server.chat_store import ChatStore
from server.homework_store import HomeworkStore
from server.lesson_store import LessonStore
from server.live_session_store import LiveSessionStore
from server.message_store import MessageStore
from server.payment_store import PaymentStore
from server.question_set_store import QuestionSetStore
from server.summary_store import SummaryStore

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def data(tmp_path: Path) -> dict:
    d = tmp_path / "data"
    d.mkdir()
    chats = ChatStore(str(d / "chats.db"))
    afina = chats.create("group", 1, name="Afina")
    law = chats.create("group", 1, name="Qanunvericilik")
    smoke = chats.create("group", 1, name="[Yoxlama] Smoke sinfi")
    direct = chats.create("direct", 1)
    for c in (afina, law, smoke):
        chats.add_member(c["id"], 1)
        chats.add_member(c["id"], 2)

    msgs = MessageStore(str(d / "messages.db"))
    for c in (afina, law):
        msgs.create(c["id"], 1, "text", "salam")

    qs = QuestionSetStore(str(d / "question_sets.db"))
    bank_afina = qs.create("İnformatika", "Dərs 1", "import", "notion:x#ders=1", 1)
    bank_law = qs.create("Qanunvericilik", "Konstitusiya", "text", "a.txt", 1)
    bank_shared = qs.create("İnformatika", "Ortaq", "text", "b.txt", 1)
    bank_free = qs.create("Qanunvericilik", "Heç yerdə", "text", "c.txt", 1)
    qs.publish_flashcards(bank_law["id"], law["id"], 1)

    lessons = LessonStore(str(d / "lessons.db"))
    common = dict(course_id=1, created_by=1, description="", starts_at="2026-12-01T10:00:00+00:00",
                  duration_min=60, mode="online")
    l_afina = lessons.create(afina["id"], title="A", **common)
    l_smoke = lessons.create(smoke["id"], title="S", **common)
    lessons.mark_attendance(l_afina["id"], 2, "manual")
    lessons.mark_attendance(l_smoke["id"], 2, "manual")

    hw = HomeworkStore(str(d / "homework.db"))
    a_law = hw.create_assignment(law["id"], bank_law["id"], "2026-12-30", 1)
    hw.create_assignment(law["id"], bank_shared["id"], "2026-12-30", 1)
    hw.create_assignment(afina["id"], bank_shared["id"], "2026-12-30", 1)
    hw.get_or_create_attempt(a_law["id"], 2)

    live = LiveSessionStore(str(d / "live_sessions.db"))
    s_law = live.create_session(bank_law["id"], chat_id=law["id"], created_by=1)
    p = live.add_participant(s_law["id"], "Tələbə", 2)
    live.record_answer(s_law["id"], p["id"], 0, 1, True)
    live.create_session(bank_afina["id"], chat_id=afina["id"], created_by=1)

    pay = PaymentStore(str(d / "payments.db"))
    pay.set_fee(law["id"], 2, 50)
    pay.mark_paid(law["id"], 2, "2026-12", 50, 1)
    pay.set_fee(afina["id"], 2, 50)

    sm = SummaryStore(str(d / "summaries.db"))
    s = sm.start(bank_law["id"], created_by=1, course_id=1)
    sm.publish(s["id"], law["id"])

    return {
        "dir": d, "afina": afina["id"], "law": law["id"], "smoke": smoke["id"], "direct": direct["id"],
        "bank_afina": bank_afina["id"], "bank_law": bank_law["id"], "bank_shared": bank_shared["id"],
        "bank_free": bank_free["id"],
    }


def run(data: dict, *extra: str) -> int:
    return k.main(["--env-file", str(data["dir"] / "none.env"), "--data-dir", str(data["dir"]),
                   "--backup-dir", str(data["dir"].parent / "bk"), *extra])


def q(data: dict, db: str, sql: str) -> list:
    with sqlite3.connect(data["dir"] / db) as c:
        return c.execute(sql).fetchall()


def test_dry_run_changes_nothing(data, capsys):
    assert run(data, "--keep", "afina") == 0
    out = capsys.readouterr().out
    assert "SİLİNİR" in out and "Qanunvericilik" in out
    assert len(q(data, "chats.db", "SELECT id FROM chats")) == 4
    assert not (data["dir"].parent / "bk").exists()


def test_ambiguous_or_missing_name_stops(data, capsys):
    assert run(data, "--keep", "i", "--apply") == 2  # hər üç adda «i» var
    assert run(data, "--keep", "Yoxdur", "--apply") == 2
    assert len(q(data, "chats.db", "SELECT id FROM chats")) == 4


def test_apply_keeps_only_afina(data):
    assert run(data, "--keep", "Afina", "--apply") == 0
    ids = {r[0] for r in q(data, "chats.db", "SELECT id FROM chats")}
    assert ids == {data["afina"], data["direct"]}
    assert {r[0] for r in q(data, "chats.db", "SELECT DISTINCT chat_id FROM chat_members")} == {data["afina"]}
    assert {r[0] for r in q(data, "messages.db", "SELECT chat_id FROM messages")} == {data["afina"]}
    assert {r[0] for r in q(data, "lessons.db", "SELECT chat_id FROM lessons")} == {data["afina"]}
    assert len(q(data, "lessons.db", "SELECT * FROM lesson_attendance")) == 1
    assert {r[0] for r in q(data, "homework.db", "SELECT chat_id FROM homework_assignments")} == {data["afina"]}
    assert q(data, "homework.db", "SELECT * FROM homework_attempts") == []
    assert {r[0] for r in q(data, "live_sessions.db", "SELECT chat_id FROM live_sessions")} == {data["afina"]}
    assert q(data, "live_sessions.db", "SELECT * FROM live_answers") == []
    assert {r[0] for r in q(data, "payments.db", "SELECT chat_id FROM payment_fees")} == {data["afina"]}
    assert q(data, "payments.db", "SELECT * FROM payment_records") == []
    assert q(data, "question_sets.db", "SELECT * FROM flashcard_publications") == []
    # konspekt qalır, dərcdən çıxır; banklar bayraqsız silinmir
    assert q(data, "summaries.db", "SELECT chat_id, published_at FROM summaries") == [(None, None)]
    assert len(q(data, "question_sets.db", "SELECT id FROM question_sets")) == 4
    # backup silmədən ƏVVƏL alınıb
    bk = data["dir"].parent / "bk" / "chats.db"
    with sqlite3.connect(bk) as c:
        assert c.execute("SELECT COUNT(*) FROM chats").fetchone()[0] == 4


def test_delete_banks_only_those_not_used_by_kept_group(data):
    assert run(data, "--keep", "Afina", "--apply", "--delete-banks") == 0
    left = {r[0] for r in q(data, "question_sets.db", "SELECT id FROM question_sets")}
    assert left == {data["bank_afina"], data["bank_shared"], data["bank_free"]}
    assert q(data, "summaries.db", "SELECT * FROM summaries") == []


def test_explicit_bank_ids_and_guard(data):
    assert run(data, "--keep", "Afina", "--apply", "--delete-bank-ids", str(data["bank_shared"])) == 2
    assert run(data, "--keep", "Afina", "--apply", "--delete-bank-ids", str(data["bank_free"])) == 0
    left = {r[0] for r in q(data, "question_sets.db", "SELECT id FROM question_sets")}
    assert data["bank_free"] not in left and data["bank_law"] in left


def test_cli_runs_as_script(data):
    """Birbaşa icra (`python deploy/keep_only_chats.py`) - server idxalı yoxdur, sys.path tələsi yoxdur."""
    r = subprocess.run(
        [sys.executable, str(ROOT / "deploy" / "keep_only_chats.py"), "--keep", "Afina",
         "--env-file", str(data["dir"] / "none.env"), "--data-dir", str(data["dir"])],
        capture_output=True, text=True, cwd=data["dir"],
    )
    assert r.returncode == 0, r.stderr
    assert "Heç nə silinmədi" in r.stdout


def test_env_file_paths_and_comments(tmp_path):
    env = tmp_path / ".env"
    env.write_text("CHATS_DB_PATH=/x/chats.db\nHOMEWORK_DB_PATH=/x/hw.db   # şərh\n", encoding="utf-8")
    paths = k.resolve_paths(k.read_env_file(env), tmp_path)
    assert paths["chats"] == Path("/x/chats.db")
    assert paths["homework"] == Path("/x/hw.db")
    assert paths["lessons"] == tmp_path / "lessons.db"
