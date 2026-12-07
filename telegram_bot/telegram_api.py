"""Telegram Bot API-nin bizə lazım olan metodları (long polling + inline düymələr).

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
        self._token = token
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
        payload: dict = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        return list(self._call("getUpdates", payload))

    def send_message(self, chat_id: int, text: str, buttons: list[list[tuple[str, str]]] | None = None) -> None:
        # Düz mətn: parse_mode yoxdur, ona görə sual mətnindəki `<`, `*` qırılmır.
        payload: dict = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": [
                [{"text": label, "callback_data": data[:64]} for label, data in row] for row in buttons]}
        self._call("sendMessage", payload)

    def answer_callback(self, callback_id: str, text: str = "") -> None:
        self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200]})

    def download_document(self, file_id: str, limit: int) -> bytes:
        """Telegram faylını yükləyir (`limit` baytdan böyükdürsə xəta). Token URL-dədir -
        xəta mətninə URL qoyulmur."""
        info = self._call("getFile", {"file_id": file_id})
        path = info.get("file_path") if isinstance(info, dict) else None
        if not path:
            raise TelegramError("getFile: fayl yolu yoxdur")
        if int(info.get("file_size") or 0) > limit:
            raise TelegramError("fayl çox böyükdür")
        try:
            r = self._http.get(f"{API}/file/bot{self._token}/{path}")
        except httpx.HTTPError as exc:
            raise TelegramError(f"fayl yüklənmədi ({type(exc).__name__})") from None
        if r.status_code != 200:
            raise TelegramError(f"fayl yüklənmədi ({r.status_code})")
        return r.content[: limit + 1]

    def clear_buttons(self, chat_id: int, message_id: int) -> None:
        """Düymə bir dəfə basılsın: basılandan sonra mesajdan silinir."""
        self._call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                              "reply_markup": {"inline_keyboard": []}})

    def close(self) -> None:
        self._http.close()
