"""Notion «Quiz sual bankı» → MasterAI sinxronu (2026-12-06).

Notion API saxta `httpx.MockTransport` ilə verilir - real şəbəkəyə getmir.
Sətirlərin forması Notion API-nin real cavabıdır (title/rich_text/select/number).
"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from server.app import (
    app,
    get_notion_client_factory,
    get_notion_config,
    get_question_set_store,
    get_token_secret,
    get_user_store,
)
from server.auth import create_token
from server.models import ImportedQuestion
from server.notion_sync import (
    NotionClient,
    NotionConfig,
    NotionError,
    bank_location,
    compose_question,
    default_title,
    group_rows,
    notion_config,
    parse_row,
)
from server.question_set_store import QuestionSetStore
from server.user_store import UserStore

_SECRET = "test-secret-key-32-chars-minimum!!"
_SOURCE = "42ecc6f0-6bba-8141-9bb1-000b9cafcb97"


def _rt(text):
    return {"type": "rich_text", "rich_text": [{"plain_text": text}] if text else []}


def _page(key, lesson=2, status="Hazır", sual="Sual?", kod="", correct="B", topic="dəyişənlər",
          difficulty="orta", options=("1", "2", "3", "4", "5"), explanation="izah"):
    props = {
        "Sual": {"type": "title", "title": [{"plain_text": sual}]},
        "Kod": _rt(kod),
        "Düzgün": {"type": "select", "select": {"name": correct} if correct else None},
        "İzah": _rt(explanation),
        "Çətinlik": {"type": "select", "select": {"name": difficulty} if difficulty else None},
        "Mövzu": _rt(topic),
        "Dərs №": {"type": "number", "number": lesson},
        "Status": {"type": "select", "select": {"name": status} if status else None},
        "Açar": _rt(key),
        "MasterAI bankı": _rt(""),
    }
    for letter, text in zip("ABCDE", options):
        props[letter] = _rt(text)
    return {"object": "page", "id": f"page-{key}", "properties": props}


# ---- Sətir oxuma --------------------------------------------------------


def test_parse_row_builds_imported_question():
    row = parse_row(_page("q2-01", kod="if x:\n\u00a0\u00a0\u00a0\u00a0print(x)", sual="Nə çap edir?"))
    assert row.error is None
    q = row.question
    assert q.external_id == "q2-01"
    # NBSP girintisi adi boşluğa çevrilir: kod Python kimi oxunmalıdır.
    assert q.question == "Nə çap edir?\n```\nif x:\n    print(x)\n```"
    assert q.correct_index == 1
    assert q.difficulty == "orta"
    assert q.topic == "Dərs 2 · dəyişənlər"


def test_compose_question_without_code_is_plain():
    assert compose_question("  Sual?  ", "") == "Sual?"


@pytest.mark.parametrize("override, error", [
    ({"key": ""}, "Açar boşdur"),
    ({"correct": None}, "Düzgün variant"),
    ({"lesson": None}, "Dərs №"),
])
def test_parse_row_reports_broken_rows(override, error):
    args = {"key": "q1"} | override
    key = args.pop("key")
    assert error in parse_row(_page(key, **args)).error


def test_parse_row_rejects_duplicate_options():
    row = parse_row(_page("q1", options=("1", "1", "3", "4", "5")))
    assert row.question is None and "təkrarlanmamalıdır" in row.error


def test_unknown_difficulty_becomes_none_and_number_lesson_is_int():
    row = parse_row(_page("q1", difficulty="super", lesson=3.0))
    assert row.question.difficulty is None and row.lesson == 3


def test_group_rows_only_ready_by_lesson():
    parsed = group_rows([
        _page("a", lesson=2), _page("b", lesson=3), _page("c", lesson=3, status="Qaralama"),
        _page("d", lesson=4, status="Arxiv"), _page("a", lesson=2), _page("e", lesson=2, correct=None),
    ])
    assert list(parsed.lessons) == [2, 3, 4]
    assert [q.external_id for q in parsed.lessons[2].questions] == ["a"]
    assert [q.external_id for q in parsed.lessons[3].questions] == ["b"]
    assert parsed.lessons[3].hidden_keys == {"c"}
    assert parsed.lessons[4].questions == []
    assert {(s["key"], s["error"]) for s in parsed.skipped} == {
        ("a", "Açar təkrarlanır"), ("e", "Düzgün variant (A-E) seçilməyib"),
    }


def test_default_title_uses_top_topics():
    qs = [ImportedQuestion(external_id=k, question="?", options=list("abcde"), correct_index=0, topic=t)
          for k, t in [("1", "Dərs 4 · siyahı"), ("2", "Dərs 4 · siyahı"), ("3", "Dərs 4 · lüğət"), ("4", "Dərs 4")]]
    assert default_title(4, qs) == "Dərs 4 · siyahı, lüğət"
    assert default_title(5, []) == "Dərs 5"


def test_notion_config_requires_both_keys():
    assert notion_config({"NOTION_TOKEN": "x"}) is None
    cfg = notion_config({"NOTION_TOKEN": "x", "NOTION_QUIZ_DATA_SOURCE_ID": "y"})
    assert cfg == NotionConfig("x", "y", "ai_muhendisliyi")


# ---- Notion klienti ------------------------------------------------------


def _transport(pages, page_size=2, seen=None, database_id=None, writable=True):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        assert request.headers["Authorization"] == "Bearer tok"
        assert request.headers["Notion-Version"] == "2025-09-03"
        path = request.url.path
        if database_id and path == f"/v1/databases/{database_id}":
            return httpx.Response(200, json={"data_sources": [{"id": _SOURCE, "name": "x"}]})
        if request.method == "PATCH" and path.startswith("/v1/pages/"):
            if not writable:
                return httpx.Response(403, json={"message": "Insufficient permissions"})
            page = next(p for p in pages if p["id"] == path.rsplit("/", 1)[1])
            page["properties"]["Status"]["select"] = json.loads(request.content)["properties"]["Status"]["select"]
            return httpx.Response(200, json=page)
        if path != f"/v1/data_sources/{_SOURCE}/query":
            return httpx.Response(404, json={"message": "not found"})
        body = json.loads(request.content)
        wanted = ((body.get("filter") or {}).get("rich_text") or {}).get("equals")
        if wanted is not None:
            hits = [p for p in pages if _text_of(p["properties"]["Açar"]) == wanted]
            return httpx.Response(200, json={"results": hits, "has_more": False, "next_cursor": None})
        start = int(body.get("start_cursor") or 0)
        chunk = pages[start:start + page_size]
        more = start + page_size < len(pages)
        return httpx.Response(200, json={"results": chunk, "has_more": more,
                                         "next_cursor": str(start + page_size) if more else None})
    return httpx.MockTransport(handler)


def _text_of(prop):
    return "".join(part["plain_text"] for part in prop["rich_text"])


def test_client_pages_through_all_rows():
    pages = [_page(f"q{i}") for i in range(5)]
    seen = []
    rows = NotionClient("tok", transport=_transport(pages, seen=seen)).query_all(_SOURCE)
    assert [r["id"] for r in rows] == [p["id"] for p in pages]
    assert len(seen) == 3


def test_client_accepts_database_id_from_link():
    pages = [_page("q1")]
    client = NotionClient("tok", transport=_transport(pages, database_id="dbid"))
    assert len(client.query_all("dbid")) == 1


def test_client_explains_401():
    transport = httpx.MockTransport(lambda r: httpx.Response(401, json={}))
    with pytest.raises(NotionError, match="token"):
        NotionClient("tok", transport=transport).query_all(_SOURCE)


# ---- Endpoint ------------------------------------------------------------


@pytest.fixture
def env():
    users = UserStore(":memory:")
    question_sets = QuestionSetStore(":memory:")
    state = {"pages": [], "config": NotionConfig("tok", _SOURCE, "ai_muhendisliyi")}
    app.dependency_overrides[get_user_store] = lambda: users
    app.dependency_overrides[get_question_set_store] = lambda: question_sets
    app.dependency_overrides[get_token_secret] = lambda: _SECRET
    app.dependency_overrides[get_notion_config] = lambda: state["config"]
    app.dependency_overrides[get_notion_client_factory] = lambda: (
        lambda token: NotionClient(token, transport=_transport(state["pages"], page_size=100))
    )
    teacher = users.create("mentor@quantum.az", "hash", "Mentor")
    users.set_teacher(teacher["id"], True)
    student = users.create("telebe@quantum.az", "hash", "Tələbə")
    yield {"client": TestClient(app), "users": users, "question_sets": question_sets, "state": state,
           "teacher": users.get_by_id(teacher["id"]), "student": student}
    app.dependency_overrides.clear()


def _auth(user):
    return {"Authorization": f"Bearer {create_token(user['id'], secret=_SECRET)}"}


def _sync(env, user=None, **body):
    return env["client"].post("/live/notion/sync", json=body or None, headers=_auth(user or env["teacher"]))


def test_sync_creates_bank_per_lesson(env):
    env["state"]["pages"] = [_page("q2-01", lesson=2, topic="data tipləri"), _page("q2-02", lesson=2),
                             _page("q3-01", lesson=3, topic="dövrlər"), _page("q3-02", lesson=3, status="Qaralama")]
    resp = _sync(env)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert [(l["lesson"], l["created"], l["new_bank"]) for l in data["lessons"]] == [(2, 2, True), (3, 1, True)]
    bank3 = data["lessons"][1]["question_set"]
    assert bank3["title"] == "Dərs 3 · dövrlər"
    assert bank3["status"] == "ready" and bank3["question_count"] == 1
    assert bank3["material_kind"] == "import"
    assert bank3["material_location"] == bank_location(_SOURCE, 3)


def test_second_sync_updates_and_prunes_same_bank(env):
    env["state"]["pages"] = [_page("a", sual="Köhnə?"), _page("b"), _page("c")]
    first = _sync(env).json()["lessons"][0]
    env["state"]["pages"] = [_page("a", sual="Yeni?"), _page("b"), _page("c", status="Arxiv")]
    second = _sync(env).json()["lessons"][0]
    assert second["question_set"]["id"] == first["question_set"]["id"]
    assert (second["new_bank"], second["created"], second["updated"], second["deleted"]) == (False, 0, 1, 1)
    questions = env["question_sets"].list_questions(first["question_set"]["id"])
    assert [q["question"] for q in questions] == ["Yeni?", "Sual?"]
    # Heç nə dəyişməyibsə heç nə yazılmır.
    third = _sync(env).json()["lessons"][0]
    assert (third["created"], third["updated"], third["deleted"]) == (0, 0, 0)


def test_sync_adopts_bank_imported_by_hand(env):
    """2026-12-06-da JSON ilə yüklənmiş bank ikinci dəfə yaranmamalıdır."""
    body = {"title": "Dərs 1–2 · Python əsasları", "subject": "informatika",
            "questions": [{"external_id": "q2-01", "question": "?", "options": list("abcde"),
                           "correct_index": 0}]}
    manual = env["client"].post("/live/question-sets/import", json=body, headers=_auth(env["teacher"])).json()
    env["state"]["pages"] = [_page("q2-01"), _page("q2-02")]
    lesson = _sync(env).json()["lessons"][0]
    assert lesson["question_set"]["id"] == manual["question_set"]["id"]
    assert lesson["question_set"]["title"] == "Dərs 1–2 · Python əsasları"  # ad saxlanır
    assert (lesson["new_bank"], lesson["created"], lesson["updated"]) == (False, 1, 1)
    assert lesson["question_set"]["material_location"] == bank_location(_SOURCE, 2)
    # Köhnə bankın fənni sinxron zamanı konfiqurasiyadakı fənnə düzəlir.
    assert env["question_sets"].get(manual["question_set"]["id"])["subject"] == env["state"]["config"].subject


def test_sync_only_requested_lessons(env):
    env["state"]["pages"] = [_page("a", lesson=2), _page("b", lesson=3), _page("bad", lesson=2, correct=None)]
    data = _sync(env, lessons=[3]).json()
    assert [l["lesson"] for l in data["lessons"]] == [3]
    assert data["skipped"] == []


def test_lesson_with_only_drafts_is_left_alone(env):
    env["state"]["pages"] = [_page("a", lesson=2)]
    bank_id = _sync(env).json()["lessons"][0]["question_set"]["id"]
    env["state"]["pages"] = [_page("a", lesson=2, status="Qaralama")]
    data = _sync(env).json()
    assert data["lessons"] == [] and data["empty_lessons"] == [2]
    assert env["question_sets"].count_questions(bank_id) == 1


def test_sync_reports_skipped_rows(env):
    env["state"]["pages"] = [_page("a"), _page("b", correct=None)]
    data = _sync(env).json()
    assert data["lessons"][0]["created"] == 1
    assert data["skipped"] == [{"key": "b", "lesson": 2, "error": "Düzgün variant (A-E) seçilməyib"}]


def test_sync_503_without_config(env):
    env["state"]["config"] = None
    assert _sync(env).status_code == 503


def test_sync_502_when_notion_fails(env):
    app.dependency_overrides[get_notion_client_factory] = lambda: (
        lambda token: NotionClient(token, transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    )
    resp = _sync(env)
    assert resp.status_code == 502 and "token" in resp.json()["detail"]


def test_sync_is_teacher_only(env):
    assert _sync(env, user=env["student"]).status_code == 403


# ---- Status dəyişmə (bot «Arxiv et») --------------------------------------


def test_status_endpoint_archives_row_and_next_sync_drops_it(env):
    env["state"]["pages"] = [_page("q2-01"), _page("q2-02"), _page("q2-03")]
    bank = _sync(env).json()["lessons"][0]["question_set"]
    resp = env["client"].post("/live/notion/questions/q2-02/status", json={"status": "Arxiv"},
                              headers=_auth(env["teacher"]))
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"key": "q2-02", "status": "Arxiv", "updated": 1}
    assert env["state"]["pages"][1]["properties"]["Status"]["select"] == {"name": "Arxiv"}
    _sync(env)
    assert len(env["question_sets"].list_questions(bank["id"])) == 2


def test_status_endpoint_errors(env):
    env["state"]["pages"] = [_page("q2-01")]
    post = lambda key, user=None, body=None: env["client"].post(  # noqa: E731
        f"/live/notion/questions/{key}/status", json=body or {"status": "Arxiv"},
        headers=_auth(user or env["teacher"]))
    assert post("yoxdur").status_code == 404
    assert post("q2-01", body={"status": "Sil"}).status_code == 422
    assert post("q2-01", user=env["student"]).status_code == 403
    env["state"]["config"] = None
    assert post("q2-01").status_code == 503


def test_status_endpoint_explains_missing_write_permission(env):
    env["state"]["pages"] = [_page("q2-01")]
    app.dependency_overrides[get_notion_client_factory] = lambda: (
        lambda token: NotionClient(token, transport=_transport(env["state"]["pages"], writable=False)))
    resp = env["client"].post("/live/notion/questions/q2-01/status", json={"status": "Arxiv"},
                              headers=_auth(env["teacher"]))
    assert resp.status_code == 502 and "Update content" in resp.json()["detail"]
