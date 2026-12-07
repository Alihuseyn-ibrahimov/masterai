"""Botun əsas dövrü: long polling + bitən sessiyaların izlənməsi.

`python -m telegram_bot` (systemd: `masterai-bot`). Mühit dəyişənləri
`telegram_bot/README.md`-dədir.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from server.notion_sync import NotionClient, notion_config
from telegram_bot.codecheck import (
    CodeCheckError, CodeChecker, MAX_FILE_BYTES, format_exercises, parse_check_request,
)
from telegram_bot.exercise_source import ExerciseSource
from telegram_bot.drafts import DraftError, DraftService, format_draft, page_text, page_title, parse_draft_request
from telegram_bot.parse import parse_request
from telegram_bot.reminders import format_group_reminder, format_reminder, parse_schedule, upcoming
from telegram_bot.service import (
    BotClient, BotError, QuizService, format_flag, format_lessons, format_material_preview,
)
from telegram_bot.telegram_api import TelegramAPI, TelegramError

logger = logging.getLogger("masterai.bot")

DEFAULT_API = "http://127.0.0.1:8110"  # bot backend ilə eyni maşındadır
DEFAULT_SITE = "https://masterai.prdostu.com"
WATCH_EVERY_SECONDS = 60
WATCH_GIVE_UP_SECONDS = 6 * 3600
MATERIAL_GIVE_UP_SECONDS = 2 * 3600
_MATERIAL_WORDS = re.compile(r"konspekt|kart|flashcard", re.I)
MAX_FLAGS = 5  # bir quizdən ən çox bu qədər «yoxla» mesajı  # açılıb başladılmayan sessiyanı sonsuz izləmə

HELP = (
    "Quiz üçün yaz, məsələn:\n"
    "• ilk 3 dərsdən quiz hazırla\n"
    "• 2-3 dərs, 15 sual\n"
    "• son 2 dərs\n"
    "• bütün dərslər\n\n"
    "Bot Notion-u yeniləyir, quizi yığır, canlı sessiyanı açır və PIN göndərir. "
    "Defolt 12 sual.\n\n"
    "AI sual qaralaması üçün Notion dərs səhifəsinin linkini göndər:\n"
    "• <link> 9-cu dərs, 10 sual\n"
    "Suallar Notion-a «Qaralama» kimi yazılır, hər birini «Təsdiq» / «Arxiv» ilə yoxlayırsan.\n"
    "Konspekt + flashcard üçün: <link> 9-cu dərs konspekt\n\n"
    "Tələbənin kodunu yoxlamaq üçün .py faylını göndər, başlıqda: yoxla <tapşırıq> <tələbənin adı>\n"
    "/tapsiriqlar - kod tapşırıqlarının siyahısı\n\n"
    "/dersler - Notion-da hansı dərslərin sualı var\n"
    "/devet - tələbələr üçün qeydiyyat linki\n"
    "/istekler - təsdiq gözləyən tələbələr\n"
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
    # Tələbə qrupu: quiz bitəndə ümumi faiz + ilk üçlük ora gedir (boşdursa getmir).
    group_chat: int | None = None
    # Dərsdən neçə dəqiqə əvvəl xatırlatsın (0 = söndürülüb) və sabit həftəlik cədvəl.
    remind_minutes: int = 60
    schedule: tuple = ()
    group_reminder: bool = False

    @classmethod
    def from_env(cls, env=os.environ) -> "BotConfig":
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("TELEGRAM_BOT_TOKEN .env-də yoxdur")
        # systemd sətir sonundakı «# şərh»-i dəyərə qatır: ondan sonrasını at.
        raw_ids = env.get("TELEGRAM_ALLOWED_USER_IDS", "").split("#")[0]
        allowed = frozenset(int(x) for x in raw_ids.replace(" ", "").split(",") if x.lstrip("-").isdigit())
        state = env.get("TELEGRAM_BOT_STATE_PATH", "").strip()
        raw_group = env.get("TELEGRAM_GROUP_CHAT_ID", "").split("#")[0].strip()
        group = int(raw_group) if raw_group.lstrip("-").isdigit() else None
        raw_minutes = env.get("TELEGRAM_REMIND_MINUTES", "").split("#")[0].strip()
        reminder = dict(
            remind_minutes=int(raw_minutes) if raw_minutes.isdigit() else 60,
            schedule=tuple(parse_schedule(env.get("TELEGRAM_LESSON_SCHEDULE"))),
            group_reminder=env.get("TELEGRAM_GROUP_REMINDER", "").split("#")[0].strip().lower() in ("1", "true", "yes"),
        )
        return cls(**reminder, group_chat=group, token=token, allowed=allowed, api=env.get("MASTERAI_API") or DEFAULT_API,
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
    # «qrup:istifadəçi» → ad: müəllimə artıq göstərilmiş qoşulma istəkləri.
    notified: dict[str, str] = field(default_factory=dict)
    # Xatırladılmış dərslər: açar → epoch (iki gündən köhnələri silinir).
    reminded: dict[str, float] = field(default_factory=dict)
    # bank_id (str) → {"chat", "title", "stage": summary|cards|review, "since"}: konspekt + kart işləri.
    materials: dict[str, dict] = field(default_factory=dict)
    # Botun artıq gördüyü sessiya id-ləri; None = hələ heç vaxt baxılmayıb (köhnələr xəbərsiz keçilir).
    seen: list[int] | None = None

    @classmethod
    def load(cls, path: Path | None) -> "State":
        if path and path.exists():
            try:
                raw = json.loads(path.read_text("utf-8"))
                return cls(raw.get("offset"), raw.get("watches") or {}, raw.get("last"),
                           raw.get("notified") or {}, raw.get("reminded") or {},
                           raw.get("materials") or {}, raw.get("seen"))
            except (ValueError, OSError):
                logger.warning("bot state oxunmadı, sıfırdan başlayır")
        return cls()

    def save(self, path: Path | None) -> None:
        if path:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"offset": self.offset, "watches": self.watches, "last": self.last,
                                      "notified": self.notified, "reminded": self.reminded,
                                      "materials": self.materials, "seen": self.seen}), "utf-8")
            tmp.replace(path)


class Bot:
    def __init__(self, config: BotConfig, telegram: TelegramAPI, service: QuizService, *, clock=time.time,
                 drafts: DraftService | None = None, checker: CodeChecker | None = None) -> None:
        self.config, self.telegram, self.service, self.clock = config, telegram, service, clock
        self.drafts = drafts
        self.checker = checker
        self.state = State.load(config.state_path)
        self._last_watch = 0.0

    # ---- mesajlar ----------------------------------------------------

    def handle_update(self, update: dict) -> None:
        if update.get("callback_query"):
            self.handle_callback(update["callback_query"])
            return
        message = update.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        user_id = (message.get("from") or {}).get("id")
        document = message.get("document")
        text = (message.get("text") or message.get("caption") or "").strip()
        if chat_id is None or user_id is None or not (text or document):
            return
        if (message.get("chat") or {}).get("type") in ("group", "supergroup"):
            # Qrupda bot yalnız elan edir; əmr qəbul etmir (ID-ni /id ilə deyir).
            if text.split("@")[0] == "/id" and user_id in self.config.allowed:
                self.telegram.send_message(chat_id, f"Bu qrupun ID-si: {chat_id}")
            return
        if user_id not in self.config.allowed:
            # ID-ni demək lazımdır: müəllim onu .env-ə yazacaq. Başqa heç nə yox.
            logger.info("icazəsiz istifadəçi: %s", user_id)
            self.telegram.send_message(chat_id, f"Bu bot şəxsidir. Sənin Telegram ID-n: {user_id}")
            return
        if document:
            self._check_document(chat_id, document, text)
            return
        try:
            answer = self.reply(chat_id, text)
            if answer:
                self.telegram.send_message(chat_id, answer)
        except (BotError, DraftError) as exc:
            self.telegram.send_message(chat_id, str(exc))

    def reply(self, chat_id: int, text: str) -> str:
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if command in ("/start", "/help", "/komek"):
            return HELP
        if command == "/id":
            return f"Telegram ID-n: {chat_id}"
        if command in ("/tapsiriqlar", "/tapşırıqlar"):
            return format_exercises(self.checker.source if self.checker else None)
        if command in ("/dersler", "/ders"):
            return format_lessons(self.service.sync())
        if command in ("/devet", "/dəvət"):
            return self.service.invite_text()
        if command in ("/istekler", "/istəklər"):
            count = self.check_requests(force=True, chat_id=chat_id)
            return "" if count else "Təsdiq gözləyən tələbə yoxdur."
        if command in ("/netice", "/natice"):
            if not self.state.last:
                return "Hələ bot ilə quiz açılmayıb."
            if not self._send_result(chat_id, self.state.last["session_id"], self.state.last["title"],
                                     to_group=False):
                return f"«{self.state.last['title']}» hələ bitməyib."
            return ""
        draft_request = parse_draft_request(text)
        if draft_request is not None:
            if _MATERIAL_WORDS.search(text):
                return self._start_material(chat_id, draft_request)
            return self._make_drafts(chat_id, draft_request)
        request = parse_request(text.removeprefix("/quiz"))
        if request is None:
            return "Başa düşmədim.\n\n" + HELP
        self.telegram.send_message(chat_id, "Notion yenilənir, quiz yığılır…")
        launch = self.service.launch(request)
        self.state.watches[str(launch.session_id)] = {"chat": chat_id, "title": launch.title, "since": self.clock()}
        self.state.last = {"session_id": launch.session_id, "title": launch.title}
        self.state.save(self.config.state_path)
        return self.service.format_launch(launch)

    def _check_document(self, chat_id: int, document: dict, caption: str) -> None:
        """Tələbənin `.py` faylı: Docker sandbox-da tapşırığın testləri ilə yoxlanır."""
        if self.checker is None:
            self.telegram.send_message(chat_id, "Kod yoxlayıcısı söndürülüb (CODE_CHECKER_ENABLED=true lazımdır).")
            return
        request = parse_check_request(caption)
        if request is None:
            self.telegram.send_message(chat_id, "Fayl üçün başlıqda yaz: yoxla <tapşırıq> <tələbənin adı>\n\n"
                                       + format_exercises(self.checker.source))
            return
        if not str(document.get("file_name") or "").lower().endswith(".py"):
            self.telegram.send_message(chat_id, "Yalnız .py faylı qəbul olunur.")
            return
        try:
            data = self.telegram.download_document(document["file_id"], MAX_FILE_BYTES)
            self.telegram.send_message(chat_id, "Kod Docker-də yoxlanır…")
            self.telegram.send_message(chat_id, self.checker.check(request, data))
        except (CodeCheckError, TelegramError) as exc:
            self.telegram.send_message(chat_id, str(exc))

    def _start_material(self, chat_id: int, request) -> str:
        if self.drafts is None:
            return "Notion söndürülüb: serverin .env-ində NOTION_TOKEN və NOTION_QUIZ_DATA_SOURCE_ID yoxdur."
        if request.lesson is None:
            return "Dərs nömrəsini də yaz, məsələn: «<link> 9-cu dərs konspekt»."
        try:
            title = page_title(self.drafts.notion.page(request.page_id)) or "Notion səhifəsi"
            text = page_text(self.drafts.notion, request.page_id)
        except Exception as exc:  # NotionError və şəbəkə
            return f"Səhifə oxunmadı: {exc}"
        if len(text.strip()) < 300:
            return f"«{title}» səhifəsində mətn çox azdır, konspekt çıxmaz."
        name = title if re.match(rf"d[əe]rs\s*{request.lesson}\b", title, re.I) else f"Dərs {request.lesson} · {title}"
        bank_id = self.service.start_material(name, text, self.drafts.config.subject)
        self.state.materials[str(bank_id)] = {"chat": chat_id, "title": name, "stage": "summary",
                                              "since": self.clock()}
        self.state.save(self.config.state_path)
        return f"«{name}»: AI konspekt və flashcard hazırlayır (bir neçə dəqiqə). Hazır olanda yazacağam."

    def check_materials(self, now: float) -> None:
        changed = False
        for key, job in list(self.state.materials.items()):
            if job["stage"] == "review":
                continue
            bank_id = int(key)
            try:
                if job["stage"] == "summary":
                    summary = self.service.summary(bank_id)
                    status = (summary or {}).get("status")
                    if status in ("ready", "failed"):
                        self.service.start_cards(bank_id)
                        job["stage"] = "cards"
                        changed = True
                elif job["stage"] == "cards":
                    cards = self.service.cards(bank_id)
                    if cards.get("status") in ("ready", "failed"):
                        preview = format_material_preview(job["title"], self.service.summary(bank_id), cards)
                        self._send_safe(job["chat"], preview,
                                        [[("Sinfə dərc et", f"pub:{bank_id}"), ("Hələ yox", f"nopub:{bank_id}")]])
                        job["stage"] = "review"
                        changed = True
            except BotError as exc:
                logger.warning("material %s: %s", key, exc)
            if job["stage"] != "review" and now - job["since"] > MATERIAL_GIVE_UP_SECONDS:
                self._send_safe(job["chat"], f"«{job['title']}»: konspekt/kart 2 saatda hazır olmadı, saytda yoxla.")
                del self.state.materials[key]
                changed = True
        if changed:
            self.state.save(self.config.state_path)

    def _make_drafts(self, chat_id: int, request) -> str:
        if self.drafts is None:
            return "AI qaralamaları söndürülüb: serverin .env-ində NOTION_TOKEN və NOTION_QUIZ_DATA_SOURCE_ID yoxdur."
        self.telegram.send_message(chat_id, "Səhifə oxunur, AI suallar hazırlayır (1-2 dəqiqə)…")
        batch = self.drafts.create(request)
        total = len(batch.drafts)
        for index, draft in enumerate(batch.drafts, 1):
            buttons = [[("Təsdiq", f"dok:{draft.page_id}"), ("Arxiv", f"drx:{draft.page_id}")]]
            self._send_safe(chat_id, format_draft(draft, index, total, batch.lesson), buttons)
        tail = f" {batch.duplicates} sual bankda artıq olduğu üçün atıldı." if batch.duplicates else ""
        if not total:
            return f"«{batch.title}»: yeni sual alınmadı.{tail}"
        return (f"«{batch.title}» → Dərs {batch.lesson}: {total} qaralama Notion-a yazıldı.{tail}\n"
                "Quizə yalnız «Təsdiq» basdıqların düşür (Notion-da Status = Hazır).")

    def _send_result(self, chat_id: int, session_id: int, title: str, *, to_group: bool) -> bool:
        """Nəticə + mentor təhlili + yoxlanmalı suallar (düymə ilə). Bitməyibsə False."""
        result = self.service.result(session_id, title)
        if result is None:
            return False
        self._send_safe(chat_id, result.text)
        for flag in result.flagged[:MAX_FLAGS]:
            buttons = [[("Arxiv et", f"arx:{flag['key']}"), ("Saxla", f"keep:{flag['key']}")]] if flag.get("key") else None
            self._send_safe(chat_id, format_flag(flag), buttons)
        if result.has_mistakes:
            self._send_safe(chat_id, "Səhv olunan suallardan sinfə ev tapşırığı verimmi? (10 sual, 3 gün)",
                            [[("Ev tapşırığı ver", f"hw:{session_id}")]])
        if to_group and self.config.group_chat and result.group_text:
            self._send_safe(self.config.group_chat, result.group_text)
        return True

    # ---- düymələr ----------------------------------------------------

    def handle_callback(self, query: dict) -> None:
        user_id = (query.get("from") or {}).get("id")
        message = query.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        action, _, key = (query.get("data") or "").partition(":")
        if user_id not in self.config.allowed or chat_id is None or not key:
            self._answer_safe(query.get("id"), "")
            return
        if action in ("ok", "no"):
            self._decide(query, chat_id, key, approve=action == "ok")
            return
        if action == "quiz":
            self._answer_safe(query["id"], "Hazırlanır")
            try:
                self.telegram.clear_buttons(chat_id, message["message_id"])
            except (TelegramError, KeyError):
                pass
            try:
                answer = self.reply(chat_id, key)
            except BotError as exc:
                answer = str(exc)
            if answer:
                self._send_safe(chat_id, answer)
            return
        if action in ("pub", "nopub"):
            self.state.materials.pop(key, None)
            self.state.save(self.config.state_path)
            try:
                text = self.service.publish_material(int(key)) if action == "pub" else \
                    "Dərc olunmadı. Saytda bankın «Xülasə» və «Kartlar» səhifəsindən sonra dərc edə bilərsən."
            except (BotError, ValueError) as exc:
                text = str(exc)
            self._answer_safe(query["id"], "Oldu")
            try:
                self.telegram.clear_buttons(chat_id, message["message_id"])
            except (TelegramError, KeyError):
                pass
            self._send_safe(chat_id, text)
            return
        if action == "hw":
            self._followup(query, chat_id, key)
            return
        if action in ("dok", "drx"):
            self._review_draft(query, chat_id, key, approve=action == "dok")
            return
        if action == "keep":
            self._answer_safe(query["id"], "Saxlanıldı")
            reply = f"{key} saxlanıldı."
        elif action == "arx":
            try:
                self.service.set_status(key, "Arxiv")
            except BotError as exc:
                self._answer_safe(query["id"], "Alınmadı")
                self._send_safe(chat_id, str(exc))
                return
            self._answer_safe(query["id"], "Arxiv edildi")
            reply = f"{key} Notion-da «Arxiv» edildi, növbəti quizdə olmayacaq."
        else:
            self._answer_safe(query.get("id"), "")
            return
        try:
            self.telegram.clear_buttons(chat_id, message["message_id"])
        except (TelegramError, KeyError):
            pass
        self._send_safe(chat_id, reply)

    def _followup(self, query: dict, chat_id: int, session_id: str) -> None:
        if not session_id.isdigit():
            self._answer_safe(query["id"], "")
            return
        try:
            text = self.service.followup(int(session_id))
        except BotError as exc:
            self._answer_safe(query["id"], "Alınmadı")
            self._send_safe(chat_id, str(exc))
            return
        self._answer_safe(query["id"], "Verildi")
        try:
            self.telegram.clear_buttons(chat_id, query["message"]["message_id"])
        except (TelegramError, KeyError):
            pass
        self._send_safe(chat_id, text)

    def _review_draft(self, query: dict, chat_id: int, page_id: str, *, approve: bool) -> None:
        status = "Hazır" if approve else "Arxiv"
        if self.drafts is None:
            self._answer_safe(query["id"], "Söndürülüb")
            return
        try:
            self.drafts.set_status(page_id, status)
        except DraftError as exc:
            self._answer_safe(query["id"], "Alınmadı")
            self._send_safe(chat_id, str(exc))
            return
        self._answer_safe(query["id"], "Təsdiqləndi" if approve else "Arxiv edildi")
        try:
            self.telegram.clear_buttons(chat_id, query["message"]["message_id"])
        except (TelegramError, KeyError):
            pass
        first = ((query.get("message") or {}).get("text") or "").split("\n", 1)[0]
        self._send_safe(chat_id, f"{first}: {'quiz bankına əlavə olundu' if approve else 'arxivə getdi'}.")

    def _decide(self, query: dict, chat_id: int, key: str, *, approve: bool) -> None:
        group_id, _, uid = key.partition(":")
        if not (group_id.isdigit() and uid.isdigit()):
            self._answer_safe(query["id"], "")
            return
        try:
            done = self.service.decide_request(int(group_id), int(uid), approve)
        except BotError as exc:
            self._answer_safe(query["id"], "Alınmadı")
            self._send_safe(chat_id, str(exc))
            return
        self._answer_safe(query["id"], "Təsdiqləndi" if approve else "Rədd edildi")
        try:
            self.telegram.clear_buttons(chat_id, query["message"]["message_id"])
        except (TelegramError, KeyError):
            pass
        name = self.state.notified.pop(key, None) or "Tələbə"
        self.state.save(self.config.state_path)
        if not done:
            self._send_safe(chat_id, f"{name}: istək artıq yoxdur (saytda həll olunub).")
        else:
            self._send_safe(chat_id, f"{name} sinfə əlavə olundu." if approve else f"{name} rədd edildi.")

    # ---- qoşulma istəkləri --------------------------------------------

    def check_requests(self, *, force: bool = False, chat_id: int | None = None) -> int:
        """Yeni qoşulma istəklərini müəllimə düymə ilə göndərir. Bir istək bir dəfə.
        Dövrdə `check_watches` ilə eyni ritmdə (dəqiqədə bir) çağırılır."""
        targets = [chat_id] if chat_id is not None else sorted(self.config.allowed)
        if not targets:
            return 0
        try:
            group, rows = self.service.pending_requests()
        except BotError as exc:
            if force:
                raise
            logger.warning("qoşulma istəkləri: %s", exc)
            return 0
        sent = 0
        for row in rows:
            key = f"{group['id']}:{row['user_id']}"
            if key in self.state.notified and not force:
                continue
            self.state.notified[key] = row["display_name"]
            buttons = [[("Təsdiqlə", f"ok:{key}"), ("Rədd et", f"no:{key}")]]
            for target in targets:
                self._send_safe(target, f"Yeni tələbə «{group.get('name')}» sinfinə qoşulmaq istəyir: "
                                        f"{row['display_name']}", buttons)
            sent += 1
        if sent:
            self.state.save(self.config.state_path)
        return sent

    def _answer_safe(self, callback_id, text: str) -> None:
        if callback_id is None:
            return
        try:
            self.telegram.answer_callback(callback_id, text)
        except TelegramError as exc:
            logger.warning("callback cavablanmadı: %s", exc)

    # ---- izləmə ------------------------------------------------------

    def check_watches(self) -> None:
        now = self.clock()
        if now - self._last_watch < WATCH_EVERY_SECONDS:
            return
        self._last_watch = now
        self.check_requests()
        self.check_reminders(now)
        self.check_materials(now)
        changed = self.adopt_site_sessions(now)
        for sid, watch in list(self.state.watches.items()):
            try:
                done = self._send_result(watch["chat"], int(sid), watch["title"], to_group=True)
            except BotError as exc:
                logger.warning("sessiya %s: %s", sid, exc)
                done, give_up = False, True
            else:
                give_up = now - watch["since"] > WATCH_GIVE_UP_SECONDS
            if done or give_up:
                del self.state.watches[sid]
                changed = True
        if changed:
            self.state.save(self.config.state_path)

    def adopt_site_sessions(self, now: float) -> bool:
        """Saytdan açılan sessiyanı da izləməyə götürür: bitəndə nəticə müəllimə gəlir.

        İlk baxışda mövcud sessiyalar «görülmüş» sayılır, köhnə nəticələr yağmasın."""
        try:
            rows = self.service.recent_sessions()
        except BotError as exc:
            logger.warning("%s", exc)
            return False
        ids = [int(r["id"]) for r in rows]
        first = self.state.seen is None
        seen = set(self.state.seen or [])
        targets = sorted(self.config.allowed)
        changed = first
        for row in rows:
            sid = int(row["id"])
            if sid in seen:
                continue
            seen.add(sid)
            changed = True
            if first or str(sid) in self.state.watches or row.get("status") == "finished" or not targets:
                continue
            self.state.watches[str(sid)] = {"chat": targets[0], "title": row.get("title") or "Canlı sessiya",
                                            "since": now}
        self.state.seen = sorted(seen | set(ids))[-200:]
        return changed

    def check_reminders(self, now: float) -> int:
        """Yaxınlaşan dərs üçün müəllimə (və istəsə qrupa) bir dəfə xatırlatma."""
        if self.config.remind_minutes <= 0:
            return 0
        moment = datetime.fromtimestamp(now, timezone.utc)
        lessons = self.service.lessons() if self.service else []
        items = [u for u in upcoming(moment, lessons, list(self.config.schedule),
                                     timedelta(minutes=self.config.remind_minutes))
                 if u.key not in self.state.reminded]
        for item in items:
            buttons = [[("Son 3 dərsdən quiz", "quiz:son 3 dərs"), ("Bütün dərslərdən", "quiz:bütün dərslər")]]
            for user_id in sorted(self.config.allowed):
                self._send_safe(user_id, format_reminder(item, moment), buttons)
            if self.config.group_reminder and self.config.group_chat:
                self._send_safe(self.config.group_chat, format_group_reminder(item, self.config.site))
            self.state.reminded[item.key] = now
        old = [key for key, at in self.state.reminded.items() if now - at > 2 * 86400]
        for key in old:
            del self.state.reminded[key]
        if items or old:
            self.state.save(self.config.state_path)
        return len(items)

    def _send_safe(self, chat_id: int, text: str, buttons=None) -> None:
        try:
            if buttons:
                self.telegram.send_message(chat_id, text, buttons)
            else:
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
    notion = notion_config()
    drafts = DraftService(NotionClient(notion.token), notion) if notion else None
    enabled = os.environ.get("CODE_CHECKER_ENABLED", "").split("#")[0].strip().lower() in ("1", "true", "yes")
    code_source = ExerciseSource(NotionClient(notion.token), source_id=os.environ.get("NOTION_CODE_DATA_SOURCE_ID", "").split("#")[0].strip()) if notion else ExerciseSource()
    checker = CodeChecker(source=code_source) if enabled else None
    Bot(config, TelegramAPI(config.token), service, drafts=drafts, checker=checker).run_forever()
