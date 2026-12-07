"""Notion-dan oxunan kod tapşırıqları və ada görə tapma (2026-12-07)."""

import pytest

from code_checker.exercises import ExerciseSpecError, parse_tests_text
from server.notion_sync import NotionError
from telegram_bot.codecheck import CodeChecker, parse_check_request, format_exercises
from telegram_bot.exercise_source import ExerciseSource, exercise_from_row, norm


def _prop(kind, value):
    if kind == "select":
        return {"type": "select", "select": {"name": value}}
    return {"type": kind, kind: [{"plain_text": value}]}


def _row(title="Dərs 3 · range(), break", function="cem", tests="cem([1, 2]) => 3\ncem([]) => 0\n", status="Hazır",
         lesson="3", pid="abcdef1234567"):
    return {"id": pid, "properties": {
        "Ad": _prop("title", title), "Funksiya": _prop("rich_text", function), "Testlər": _prop("rich_text", tests),
        "Tapşırıq": _prop("rich_text", "Cəmi tap"), "Dərs №": _prop("rich_text", lesson), "Status": _prop("select", status)}}


class FakeNotion:
    def __init__(self, rows, fail=False):
        self.rows, self.fail, self.queries = rows, fail, 0

    def _request(self, method, path, json=None):
        return {"results": [{"id": "SRC", "title": [{"plain_text": "Kod tapşırıqları"}]}]}

    def query_all(self, source_id):
        self.queries += 1
        if self.fail:
            raise NotionError("şəbəkə")
        return self.rows


def test_parse_tests_text():
    cases = parse_tests_text("f(1) => 2\n\nf([1, 2]) => [1]", "f")
    assert [c.call for c in cases] == ["f(1)", "f([1, 2])"]
    assert cases[0].name == "test 1"


@pytest.mark.parametrize("text", ["", "f(1)", "g(1) => 2", "f(1 => 2", "f(1) => abc def"])
def test_parse_tests_text_errors(text):
    with pytest.raises(ExerciseSpecError):
        parse_tests_text(text, "f")


def test_row_conversion():
    ex, problem = exercise_from_row(_row())
    assert ex.function == "cem" and ex.lesson == "Dərs 3" and len(ex.tests) == 2 and not problem
    assert exercise_from_row(_row(status="Qaralama")) == (None, "")
    assert exercise_from_row(_row(tests="pozuq"))[1].startswith("«Dərs 3")


def test_resolve_by_full_title_and_student():
    src = ExerciseSource(FakeNotion([_row()]))
    ex, student = src.resolve("Dərs 3 · range(), break Əli Əhmədov")
    assert ex.function == "cem" and student == "Əli Əhmədov"
    assert src.resolve("dərs 3 Nigar")[0].function == "cem"
    assert src.resolve("3 Nigar")[1] == "Nigar"
    assert src.resolve("cut_ededlerin_cemi Əli")[0].id == "cut_ededlerin_cemi"
    assert src.resolve("yoxdur Əli")[0] is None


def test_cache_and_notion_failure():
    notion = FakeNotion([_row()])
    clock = [0.0]
    src = ExerciseSource(notion, clock=lambda: clock[0])
    src.all(); src.all()
    assert notion.queries == 1
    clock[0] = 100
    src.all()
    assert notion.queries == 2
    bad = ExerciseSource(FakeNotion([], fail=True))
    exercises, problems = bad.all()
    assert exercises and problems  # hazır tapşırıqlar qalır, xəbərdarlıq var
    assert "⚠" in format_exercises(bad)


def test_checker_runs_notion_exercise():
    import json
    from code_checker.sandbox import RunResult

    def run(files, script, timeout=10.0, stdin=""):
        return RunResult(0, json.dumps({"results": [{"name": "t", "ok": True, "expected": "3", "got": "3"}] * 2,
                                        "printed": ""}), "")

    checker = CodeChecker(runner=run, available=lambda: True, source=ExerciseSource(FakeNotion([_row()])))
    text = checker.check(parse_check_request("Yoxla Dərs 3 · range(), break Əli Əhmədov"), b"def cem(x): return 3")
    assert text.startswith("Əli Əhmədov: Dərs 3 · range(), break - 2/2")


def test_norm_azerbaijani():
    assert norm("DƏRS 3 · İ,I") == "dərs 3 i ı"
