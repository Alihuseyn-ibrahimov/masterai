"""Hazır sualların idxalı + kumulyativ quiz endpoint-ləri (2026-12-06)."""

import pytest
from fastapi.testclient import TestClient

from server.app import (
    app,
    get_homework_store,
    get_live_session_store,
    get_question_set_store,
    get_token_secret,
    get_user_store,
)
from server.auth import create_token
from server.homework_store import HomeworkStore
from server.live_session_store import LiveSessionStore
from server.question_set_store import QuestionSetStore
from server.user_store import UserStore

_SECRET = "test-secret-key-32-chars-minimum!!"


@pytest.fixture
def env():
    users = UserStore(":memory:")
    question_sets = QuestionSetStore(":memory:")
    live = LiveSessionStore(":memory:")
    homework = HomeworkStore(":memory:")
    app.dependency_overrides[get_user_store] = lambda: users
    app.dependency_overrides[get_question_set_store] = lambda: question_sets
    app.dependency_overrides[get_live_session_store] = lambda: live
    app.dependency_overrides[get_homework_store] = lambda: homework
    app.dependency_overrides[get_token_secret] = lambda: _SECRET

    teacher = users.create("mentor@quantum.az", "hash", "Mentor")
    users.set_teacher(teacher["id"], True)
    student = users.create("telebe@quantum.az", "hash", "Tələbə")
    yield {
        "client": TestClient(app), "users": users, "question_sets": question_sets,
        "live": live, "homework": homework,
        "teacher": users.get_by_id(teacher["id"]), "student": student,
    }
    app.dependency_overrides.clear()


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_token(user['id'], secret=_SECRET)}"}


def _q(key: str, text: str = "Sual?", difficulty: str = "orta", topic: str = "Dərs 1 · dəyişənlər") -> dict:
    return {
        "external_id": key, "question": text,
        "options": ["1", "2", "3", "4", "5"], "correct_index": 1,
        "explanation": "izah", "difficulty": difficulty, "topic": topic,
    }


def _import(env, questions, **extra):
    body = {"title": "Quantum · Dərs 1", "subject": "informatika", "questions": questions, **extra}
    return env["client"].post("/live/question-sets/import", json=body, headers=_auth(env["teacher"]))


class TestImport:
    def test_requires_teacher(self, env):
        r = env["client"].post(
            "/live/question-sets/import",
            json={"title": "x", "subject": "informatika", "questions": [_q("a")]},
            headers=_auth(env["student"]),
        )
        assert r.status_code == 403

    def test_creates_ready_bank_without_ai(self, env):
        r = _import(env, [_q("a"), _q("b", "İkinci?")], source="https://notion.so/x")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["created"] == 2
        bank = data["question_set"]
        assert bank["status"] == "ready"
        assert bank["material_kind"] == "import"
        assert bank["material_location"] == "https://notion.so/x"
        rows = env["question_sets"].list_questions(bank["id"])
        assert [q["external_id"] for q in rows] == ["a", "b"]
        assert rows[0]["topic"] == "Dərs 1 · dəyişənlər"

    def test_reimport_updates_by_key(self, env):
        bank_id = _import(env, [_q("a"), _q("b")]).json()["question_set"]["id"]
        r = _import(env, [_q("a", "Düzəldilmiş?"), _q("b"), _q("c")], question_set_id=bank_id)
        data = r.json()
        assert (data["created"], data["updated"], data["deleted"]) == (1, 1, 0)
        rows = env["question_sets"].list_questions(bank_id)
        assert [q["question"] for q in rows] == ["Düzəldilmiş?", "Sual?", "Sual?"]

    def test_prune_removes_missing_keys(self, env):
        bank_id = _import(env, [_q("a"), _q("b")]).json()["question_set"]["id"]
        data = _import(env, [_q("b")], question_set_id=bank_id, prune=True).json()
        assert data["deleted"] == 1
        assert [q["external_id"] for q in env["question_sets"].list_questions(bank_id)] == ["b"]

    def test_rejects_ai_bank(self, env):
        qs = env["question_sets"].create(
            subject="informatika", title="AI", material_kind="link",
            material_location="https://x.az", created_by=env["teacher"]["id"],
        )
        assert _import(env, [_q("a")], question_set_id=qs["id"]).status_code == 409

    def test_validation(self, env):
        bad = _q("a")
        bad["options"] = ["1", "1", "2", "3", "4"]
        assert _import(env, [bad]).status_code == 422
        assert _import(env, [_q("a"), _q("a")]).status_code == 422
        r = env["client"].post(
            "/live/question-sets/import",
            json={"title": "x", "subject": "yox", "questions": [_q("a")]},
            headers=_auth(env["teacher"]),
        )
        assert r.status_code == 400

    def test_does_not_count_towards_upload_limit(self, env):
        _import(env, [_q("a")])
        since = "2000-01-01T00:00:00+00:00"
        assert env["question_sets"].count_by_creator_since(env["teacher"]["id"], since) == 0


def _lesson_bank(env, lesson: int, n: int = 10) -> int:
    questions = [
        _q(f"L{lesson}-{i}", f"Dərs {lesson} sual {i}", ("asan", "orta", "çətin")[i % 3], f"Dərs {lesson}")
        for i in range(n)
    ]
    body = {"title": f"Dərs {lesson}", "subject": "informatika", "questions": questions}
    r = env["client"].post("/live/question-sets/import", json=body, headers=_auth(env["teacher"]))
    return r.json()["question_set"]["id"]


def _build(env, sources, **extra):
    body = {"title": "Dərs 4-dən əvvəl təkrar", "source_question_set_ids": sources, **extra}
    return env["client"].post("/live/question-sets/cumulative", json=body, headers=_auth(env["teacher"]))


class TestCumulative:
    def test_builds_bank_from_previous_lessons(self, env):
        sources = [_lesson_bank(env, n) for n in (1, 2, 3)]
        r = _build(env, sources, question_count=10)
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["per_source"][-1] == 4
        assert sum(data["per_source"]) == 10
        bank = data["question_set"]
        assert bank["material_kind"] == "cumulative"
        assert bank["question_count"] == 10
        rows = env["question_sets"].list_questions(bank["id"])
        assert all(q["external_id"].startswith("L") for q in rows)
        assert {q["topic"] for q in rows} == {"Dərs 1", "Dərs 2", "Dərs 3"}

    def test_sources_unchanged(self, env):
        src = _lesson_bank(env, 1)
        _build(env, [src], question_count=5)
        assert env["question_sets"].count_questions(src) == 10

    def test_other_course_bank_is_404(self, env):
        qs = env["question_sets"].create(
            subject="informatika", title="Yad", material_kind="import", material_location="x",
            created_by=1, course_id=999,
        )
        env["question_sets"].mark_ready(qs["id"])
        assert _build(env, [qs["id"]]).status_code == 404

    def test_mix_must_sum_to_100(self, env):
        src = _lesson_bank(env, 1)
        assert _build(env, [src], easy_percent=50).status_code == 422

    def test_excludes_questions_of_last_used_quiz(self, env):
        src = _lesson_bank(env, 1, n=10)
        first = _build(env, [src], question_count=5).json()["question_set"]["id"]
        first_keys = {q["external_id"] for q in env["question_sets"].list_questions(first)}
        # Quiz sinifdə keçirilib: canlı sessiyada cavab var.
        session = env["live"].create_session(first)
        participant = env["live"].add_participant(session["id"], "Tələbə", env["student"]["id"])
        env["live"].record_answer(session["id"], participant["id"], 0, 1, True)
        second = _build(env, [src], question_count=5).json()["question_set"]["id"]
        second_keys = {q["external_id"] for q in env["question_sets"].list_questions(second)}
        assert not (first_keys & second_keys)

    def test_unused_quiz_is_not_excluded(self, env):
        src = _lesson_bank(env, 1, n=5)
        _build(env, [src], question_count=5)
        second = _build(env, [src], question_count=5).json()["question_set"]
        assert second["question_count"] == 5

    def test_stats_follow_question_across_copies(self, env):
        from server.app import _question_stats_by_key

        src = _lesson_bank(env, 1, n=3)
        quiz = _build(env, [src], question_count=3).json()["question_set"]["id"]
        rows = env["question_sets"].list_questions(quiz)
        session = env["live"].create_session(quiz)
        p = env["live"].add_participant(session["id"], "Tələbə", env["student"]["id"])
        env["live"].record_answer(session["id"], p["id"], 0, 2, False)
        stats = _question_stats_by_key([quiz], env["question_sets"], env["live"], env["homework"])
        assert stats == {rows[0]["external_id"]: (0, 1)}
