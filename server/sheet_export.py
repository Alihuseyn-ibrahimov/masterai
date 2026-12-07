"""Quiz nəticələrini Google Sheet-ə göndərir (2026-12-07).

Sessiya bitəndə (`live_session_runner._finish_session_if_ready`) hesabat Google Apps Script
veb-tətbiqinə POST olunur (`deploy/sheets/results_webapp.gs`). Google açarı serverdə SAXLANMIR:
yalnız veb-tətbiqin ünvanı və ortaq sirr (`RESULTS_SHEET_WEBHOOK_URL`, `RESULTS_SHEET_SECRET`).
Ünvan yoxdursa heç nə göndərilmir. Xəta sessiyanın bitməsinə mane olmur (yalnız jurnal).
Tələbə-sətir uyğunlaşdırması skriptdədir: orada ad siyahısı var.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

logger = logging.getLogger(__name__)

_BAKU = timezone(timedelta(hours=4))


def build_payload(session_id: int, title: str, report: dict, secret: str, now: datetime | None = None) -> dict:
    """Hesabatdan skriptə gedən məlumat. Faiz = düzgün cavab / sualların sayı."""
    total = report.get("total_questions") or 0
    moment = (now or datetime.now(timezone.utc)).astimezone(_BAKU)
    students = [
        {"name": r["display_name"], "score": r["score"], "total": total,
         "percent": round(100 * r["score"] / total) if total else None}
        for r in report.get("rankings") or []
    ]
    return {"secret": secret, "session_id": session_id, "title": title,
            "date": moment.date().isoformat(), "total_questions": total, "students": students}


def send_payload(url: str, payload: dict, *, client: httpx.Client | None = None) -> bool:
    """Apps Script 302 ilə yönləndirir: izləmək lazımdır. Uğursuzluq `False` + jurnal."""
    own = client is None
    client = client or httpx.Client(timeout=30.0, follow_redirects=True)
    try:
        response = client.post(url, json=payload)
        if response.status_code >= 400:
            logger.warning("sheet_export: HTTP %s", response.status_code)
            return False
        body = response.json() if response.content else {}
        if isinstance(body, dict) and body.get("ok") is False:
            logger.warning("sheet_export: skript rədd etdi (%s)", body.get("error"))
            return False
        return True
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("sheet_export: göndərilmədi (%s)", type(exc).__name__)  # URL/sirr jurnala düşmür
        return False
    finally:
        if own:
            client.close()


def export_session(session_id: int, title: str, report: dict, *, client: httpx.Client | None = None) -> bool:
    url = os.environ.get("RESULTS_SHEET_WEBHOOK_URL", "").split("#")[0].strip()
    if not url or not (report.get("rankings") or []):
        return False
    secret = os.environ.get("RESULTS_SHEET_SECRET", "").split("#")[0].strip()
    return send_payload(url, build_payload(session_id, title, report, secret), client=client)
