"""Telegram Bot API-nin bizə lazım olan iki metodu (long polling).

Kitabxana yoxdur: httpx kifayətdir və `transport` testdə saxta serverdir.
Token URL-in içindədir - ona görə xəta mətnlərində URL ÇAP OLUNMUR.
"""

from __future__ import annotations

import httpx

API = "https://api.telegram.org"


class TelegramError(Exception):
    pass


class TelegramAPI:
    def __init__(self, token: str, *, transport: httpx.BaseTransport | None = None) -> None:
        # Long polling 25 san gözləyir: oxuma vaxtı ondan uzun olmalıdır.
        self._http = httpx.Client(base_url=f"{API}/bot{token}", timeout=httpx.Timeout(40, connect=10),
                                  transport=transport)

    def _call(self, method: str, payload: dict) -> object:
        try:
            r = self._http.post(f"/{method}", json=payload)
        except httpx.HTTPError as exc:
            raise TelegramError(f"{method}: şəbəkə xətası ({type(exc).__name__})") from None
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code != 200 or not data.get("ok"):
            raise TelegramError(f"{method}: {r.status_code} {data.get('description', '')}".strip())
        return data["result"]

    def get_updates(self, offset: int | None, timeout: int = 25) -> list[dict]:
        payload: dict = {"timeout": timeout, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        return list(self._call("getUpdates", payload))

    def send_message(self, chat_id: int, text: str) -> None:
        # Düz mətn: parse_mode yoxdur, ona görə sual mətnindəki `<`, `*` qırılmır.
        self._call("sendMessage", {"chat_id": chat_id, "text": text[:4000],
                                   "disable_web_page_preview": True})

    def close(self) -> None:
        self._http.close()
