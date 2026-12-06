"""Botun əsas dövrü: long polling + bitən sessiyaların izlənməsi.

`python -m telegram_bot` (systemd: `masterai-bot`). Mühit dəyişənləri
`telegram_bot/README.md`-dədir.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from telegram_bot.parse import parse_request
from telegram_bot.service import BotClient, BotError, QuizService, format_lessons, format_report
from telegram_bot.telegram_api import TelegramAPI, TelegramError

logger = logging.getLogger("masterai.bot")

DEFAULT_API = "http://127.0.0.1:8110"  # bot backend ilə eyni maşındadır
DEFAULT_SITE = "https://masterai.prdostu.com"
WATCH_EVERY_SECONDS = 60
WATCH_GIVE_UP_SECONDS = 6 * 3600  # açılıb başladılmayan sessiyanı sonsuz izləmə

HELP = (
    "Quiz üçün yaz, məsələn:\n"
    "• ilk 3 dərsdən quiz hazırla\n"
    "• 2-3 dərs, 15 sual\n"
    "• son 2 dərs\n"
    "• bütün dərslər\n\n"
    "Bot Notion-u yeniləyir, quizi yığır, canlı sessiyanı açır və PIN göndərir. "
    "Defolt 12 sual.\n\n"
    "/dersler - Notion-da hansı dərslərin sualı var\n"
    "/netice - son quizin nəticəsi\n"
    "/id - Telegram ID-n"
)


@dataclass
class BotConfig:
    token: str
    allowed: frozenset[int]
    api: str = DEFAULT_API
    site: str = DEFAULT_SITE
    chat_name: str = "Afina"
    email: str | None = None
    password: str | None = None
    state_path: Path | None = None

    @classmethod
    def from_env(cls, env=os.environ) -> "BotConfig":
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("TELEGRAM_BOT_TOKEN .env-də yoxdur")
        # systemd sətir sonundakı «# şərh»-i dəyərə qatır: ondan sonrasını at.
        raw_ids = env.get("TELEGRAM_ALLOWED_USER_IDS", "").split("#")[0]
        allowed = frozenset(int(x) for x in raw_ids.replace(" ", "").split(",") if x.lstrip("-").isdigit())
        state = env.get("TELEGRAM_BOT_STATE_PATH", "").strip()
        return cls(token=token, allowed=allowed, api=env.get("MASTERAI_API") or DEFAULT_API,
                   site=(env.get("SITE_URL") or DEFAULT_SITE), chat_name=env.get("TELEGRAM_QUIZ_CHAT") or "Afina",
                   email=env.get("MASTERAI_EMAIL"), password=env.get("MASTERAI_PASSWORD"),
                   state_path=Path(state) if state else None)


@dataclass
class State:
    """Restart-dan sağ çıxan hissə: izlənən sessiyalar və son quiz."""

    offset: int | None = None
    # session_id (str, JSON açarı) → {"chat": telegram çatı, "title": ..., "since": epoch}
    watches: dict[str, dict] = field(default_factory=dict)
    last: dict | None = None

    @classmethod
    def load(cls, path: Path | None) -> "State":
        if path and path.exists():
            try:
                raw = json.loads(path.read_text("utf-8"))
                return cls(raw.get("offset"), raw.get("watches") or {}, raw.get("last"))
            except (ValueError, OSError):
                logger.warning("bot state oxunmadı, sıfırdan başlayır")
        return cls()

    def save(self, path: Path | None) -> None:
        if path:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"offset": self.offset, "watches": self.watches, "last": self.last}), "utf-8")
            tmp.replace(path)


class Bot:
    def __init__(self, config: BotConfig, telegram: TelegramAPI, service: QuizService, *, clock=time.time) -> None:
        self.config, self.telegram, self.service, self.clock = config, telegram, service, clock
        self.state = State.load(config.state_path)
        self._last_watch = 0.0

    # ---- mesajlar ----------------------------------------------------

    def handle_update(self, update: dict) -> None:
        message = update.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        user_id = (message.get("from") or {}).get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None or user_id is None or not text:
            return
        if user_id not in self.config.allowed:
            # ID-ni demək lazımdır: müəllim onu .env-ə yazacaq. Başqa heç nə yox.
            logger.info("icazəsiz istifadəçi: %s", user_id)
            self.telegram.send_message(chat_id, f"Bu bot şəxsidir. Sənin Telegram ID-n: {user_id}")
            return
        try:
            self.telegram.send_message(chat_id, self.reply(chat_id, text))
        except BotError as exc:
            self.telegram.send_message(chat_id, str(exc))

    def reply(self, chat_id: int, text: str) -> str:
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if command in ("/start", "/help", "/komek"):
            return HELP
        if command == "/id":
            return f"Telegram ID-n: {chat_id}"
        if command in ("/dersler", "/ders"):
            return format_lessons(self.service.sync())
        if command in ("/netice", "/natice"):
            return self._last_result()
        request = parse_request(text.removeprefix("/quiz"))
        if request is None:
            return "Başa düşmədim.\n\n" + HELP
        self.telegram.send_message(chat_id, "Notion yenilənir, quiz yığılır…")
        launch = self.service.launch(request)
        self.state.watches[str(launch.session_id)] = {"chat": chat_id, "title": launch.title, "since": self.clock()}
        self.state.last = {"session_id": launch.session_id, "title": launch.title}
        self.state.save(self.config.state_path)
        return self.service.format_launch(launch)

    def _last_result(self) -> str:
        if not self.state.last:
            return "Hələ bot ilə quiz açılmayıb."
        report = self.service.report(self.state.last["session_id"])
        if report is None:
            return f"«{self.state.last['title']}» hələ bitməyib."
        return format_report(self.state.last["title"], report)

    # ---- izləmə ------------------------------------------------------

    def check_watches(self) -> None:
        now = self.clock()
        if now - self._last_watch < WATCH_EVERY_SECONDS:
            return
        self._last_watch = now
        changed = False
        for sid, watch in list(self.state.watches.items()):
            try:
                report = self.service.report(int(sid))
            except BotError as exc:
                logger.warning("sessiya %s: %s", sid, exc)
                report, give_up = None, True
            else:
                give_up = now - watch["since"] > WATCH_GIVE_UP_SECONDS
            if report is not None:
                self._send_safe(watch["chat"], format_report(watch["title"], report))
            if report is not None or give_up:
                del self.state.watches[sid]
                changed = True
        if changed:
            self.state.save(self.config.state_path)

    def _send_safe(self, chat_id: int, text: str) -> None:
        try:
            self.telegram.send_message(chat_id, text)
        except TelegramError as exc:
            logger.warning("mesaj göndərilmədi: %s", exc)

    # ---- dövr --------------------------------------------------------

    def poll_once(self, timeout: int = 25) -> None:
        updates = self.telegram.get_updates(self.state.offset, timeout=timeout)
        for update in updates:
            self.state.offset = update["update_id"] + 1
            try:
                self.handle_update(update)
            except Exception:  # bir pozuq mesaj botu dayandırmamalıdır
                logger.exception("mesaj emal olunmadı")
        if updates:
            self.state.save(self.config.state_path)
        self.check_watches()

    def run_forever(self) -> None:
        logger.info("bot başladı, icazəli istifadəçi sayı: %d", len(self.config.allowed))
        while True:
            try:
                self.poll_once()
            except TelegramError as exc:
                logger.warning("%s", exc)
                time.sleep(5)


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx hər sorğunu INFO-da URL ilə yazır, URL-də isə bot tokeni var.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def main() -> None:
    configure_logging()
    config = BotConfig.from_env()
    if not config.allowed:
        logger.warning("TELEGRAM_ALLOWED_USER_IDS boşdur: bot hər kəsə yalnız ID-sini deyəcək")
    client = BotClient(config.api, email=config.email, password=config.password)
    service = QuizService(client, chat_name=config.chat_name, site_url=config.site)
    Bot(config, TelegramAPI(config.token), service).run_forever()
