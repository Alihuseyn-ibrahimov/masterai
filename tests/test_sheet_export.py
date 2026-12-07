"""Quiz nəticələrinin Google Sheet-ə göndərilməsi (2026-12-07)."""

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from server import sheet_export

ROOT = Path(__file__).resolve().parent.parent
REPORT = {"total_questions": 4, "rankings": [
    {"rank": 1, "participant_id": 1, "display_name": "Leyla Əhmədova", "score": 3},
    {"rank": 2, "participant_id": 2, "display_name": "Fərid", "score": 0}]}


def test_payload_percent_and_baku_date():
    now = datetime(2026, 12, 7, 21, 30, tzinfo=timezone.utc)  # Bakıda artıq 8 dekabr
    p = sheet_export.build_payload(5, "Dərs 3", REPORT, "s", now)
    assert p["date"] == "2026-12-08" and p["session_id"] == 5
    assert [(s["name"], s["percent"]) for s in p["students"]] == [("Leyla Əhmədova", 75), ("Fərid", 0)]


def test_export_needs_url_and_rankings(monkeypatch):
    monkeypatch.delenv("RESULTS_SHEET_WEBHOOK_URL", raising=False)
    assert sheet_export.export_session(1, "t", REPORT) is False
    monkeypatch.setenv("RESULTS_SHEET_WEBHOOK_URL", "https://x.test/exec # şərh")
    assert sheet_export.export_session(1, "t", {"total_questions": 3, "rankings": []}) is False


def test_export_posts_and_survives_errors(monkeypatch):
    monkeypatch.setenv("RESULTS_SHEET_WEBHOOK_URL", "https://x.test/exec")
    monkeypatch.setenv("RESULTS_SHEET_SECRET", "sirr")
    seen = []

    def handler(request):
        seen.append((str(request.url), json.loads(request.content)))
        return httpx.Response(200, json={"ok": True})

    ok = sheet_export.export_session(1, "t", REPORT, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert ok and seen[0][0] == "https://x.test/exec" and seen[0][1]["secret"] == "sirr"
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"ok": False, "error": "forbidden"})))
    assert sheet_export.export_session(1, "t", REPORT, client=bad) is False
    boom = httpx.Client(transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))))
    assert sheet_export.export_session(1, "t", REPORT, client=boom) is False


@pytest.mark.skipif(shutil.which("node") is None, reason="node yoxdur")
def test_apps_script_matching():
    code = """
const m = require(process.argv[1]);
const names = ['Leyla Əhmədova','Rüfət Məmmədov 1','Rüfət Məmmədov 2','İsaq Kərimov','Dərs üzrə orta'];
const out = {
  a: m.matchName('LEYLA ƏHMƏDOVA', names).index,
  b: m.matchName('leyla ehmedova', names).index,
  c: m.matchName('Əhmədova Leyla', names).index,
  d: m.matchName('İsaq Kərimov', names).index,
  e: m.matchName('Isaq Kerimov', names).index,
  f: m.matchName('Rüfət Məmmədov', names),
  g: m.matchName('Rüfət Məmmədov 2', names).index,
  h: m.matchName('Kimsə Yoxdur', names),
};
const p = m.plan({date:'2026-12-07', students:[{name:'Leyla Əhmədova',percent:75},{name:'Rüfət Məmmədov',percent:50}]},
  names, ['Tələbə','2026-12-07'], 'UTC');
out.plan = p;
console.log(JSON.stringify(out));
"""
    result = subprocess.run(["node", "-e", code, str(ROOT / "deploy/sheets/results_webapp.gs")],
                            capture_output=True, text=True, check=True)
    got = json.loads(result.stdout)
    assert (got["a"], got["b"], got["c"], got["d"], got["e"], got["g"]) == (0, 0, 0, 3, 3, 2)
    assert got["f"] == {"index": None, "reason": "eyni adlı bir neçə tələbə"}
    assert got["h"]["index"] is None
    assert got["plan"]["writes"] == [{"row": 0, "col": 1, "percent": 75}]
    assert got["plan"]["unknown"][0]["name"] == "Rüfət Məmmədov"
