"""Botda tələbə kodunun yoxlanması (2026-12-06). Docker yoxdur: runner saxtadır,
grader/sandbox özü `tests/test_code_checker.py`-da sınanır."""

import json

import pytest

from code_checker.sandbox import RunResult
from telegram_bot.bot import Bot, BotConfig
from telegram_bot.codecheck import CodeCheckError, CodeChecker, parse_check_request


def _runner(ok_count, total=5):
    def run(files, script, timeout=10.0, stdin=""):
        rows = [{"name": f"t{i}", "ok": i < ok_count, "expected": "1", "got": "2"} for i in range(total)]
        return RunResult(0, json.dumps({"results": rows, "printed": ""}), "")
    return run


def test_parse_check_request():
    r = parse_check_request("Yoxla CUT_EDEDLERIN_CEMI Əli Vəliyev")
    assert (r.exercise_id, r.student) == ("cut_ededlerin_cemi", "Əli Vəliyev")
    assert parse_check_request("yoxla").exercise_id == ""
    assert parse_check_request("salam") is None


def test_check_reports_score_and_failures():
    checker = CodeChecker(runner=_runner(3), available=lambda: True)
    text = checker.check(parse_check_request("yoxla cut_ededlerin_cemi Əli"), b"def cut_cem(x): return 1")
    assert text.startswith("Əli: Cüt ədədlərin cəmi - 3/5 (60%)")
    assert "gözlənilən 1, alınan 2" in text


@pytest.mark.parametrize("caption,data,available,message", [
    ("yoxla", b"x", True, "Tapşırığın adını yaz"),
    ("yoxla yoxdur_bele", b"x", True, "adlı tapşırıq yoxdur"),
    ("yoxla cut_ededlerin_cemi", b"x" * 200_000, True, "çox böyükdür"),
    ("yoxla cut_ededlerin_cemi", b"\xff\xfe", True, "UTF-8"),
    ("yoxla cut_ededlerin_cemi", b"x", False, "Docker işləmir"),
])
def test_check_errors(caption, data, available, message):
    checker = CodeChecker(runner=_runner(0), available=lambda: available)
    with pytest.raises(CodeCheckError, match=message):
        checker.check(parse_check_request(caption), data)


class FakeTelegram:
    def __init__(self):
        self.sent, self.downloads = [], []

    def send_message(self, chat_id, text, buttons=None):
        self.sent.append(text)

    def download_document(self, file_id, limit):
        self.downloads.append((file_id, limit))
        return b"def cut_cem(x): return 1"


def _bot(checker, allowed=frozenset({7})):
    tg = FakeTelegram()
    return Bot(BotConfig(token="t", allowed=allowed), tg, service=None, checker=checker), tg


def _doc(name="telebe.py", caption="yoxla cut_ededlerin_cemi Nigar", user=7):
    return {"update_id": 1, "message": {"chat": {"id": user}, "from": {"id": user}, "caption": caption,
                                          "document": {"file_id": "F1", "file_name": name}}}


def test_bot_checks_document():
    bot, tg = _bot(CodeChecker(runner=_runner(5), available=lambda: True))
    bot.handle_update(_doc())
    assert tg.downloads == [("F1", 100_000)]
    assert tg.sent[-1].startswith("Nigar: Cüt ədədlərin cəmi - 5/5 (100%)")


def test_bot_rejects_non_py_and_missing_caption_and_disabled():
    bot, tg = _bot(CodeChecker(runner=_runner(5), available=lambda: True))
    bot.handle_update(_doc(name="telebe.txt"))
    assert "Yalnız .py" in tg.sent[-1] and not tg.downloads
    bot.handle_update(_doc(caption="salam"))
    assert "yoxla <tapşırıq>" in tg.sent[-1]
    off, tg2 = _bot(None)
    off.handle_update(_doc())
    assert "söndürülüb" in tg2.sent[-1]


def test_bot_ignores_documents_from_strangers():
    bot, tg = _bot(CodeChecker(runner=_runner(5), available=lambda: True), allowed=frozenset({1}))
    bot.handle_update(_doc())
    assert not tg.downloads and "Telegram ID-n" in tg.sent[-1]


def test_download_document_uses_getfile_then_file_url_and_hides_token():
    import httpx
    from telegram_bot.telegram_api import TelegramAPI, TelegramError

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path.endswith("/getFile"):
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "docs/a.py", "file_size": 20}})
        return httpx.Response(200, content=b"print(1)")

    api = TelegramAPI("TOKEN123", transport=httpx.MockTransport(handler))
    assert api.download_document("F", 1000) == b"print(1)"
    assert seen[1] == "https://api.telegram.org/file/botTOKEN123/docs/a.py"

    def big(request):
        return httpx.Response(200, json={"ok": True, "result": {"file_path": "x", "file_size": 5000}})

    with pytest.raises(TelegramError, match="çox böyük"):
        TelegramAPI("TOKEN123", transport=httpx.MockTransport(big)).download_document("F", 1000)
