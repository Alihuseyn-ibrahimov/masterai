"""Quiz axını MasterAI API üzərindən: sinxron → kumulyativ bank → sessiya → hesabat.

Bot məntiqi (Telegram) buradan AYRIDIR: testlər bunu real FastAPI tətbiqinə
qarşı çağırır, Telegram tərəfi isə saxta transportla sınanır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from teacher_mcp.server import MasterAIClient, MasterAIError
from telegram_bot.parse import QuizRequest, lessons_label, resolve_lessons

BAKU_TZ = timezone(timedelta(hours=4))


class BotError(Exception):
    """Müəllimə olduğu kimi göstərilən xəta."""


class BotClient(MasterAIClient):
    """Bot aylarla işləyir, JWT isə köhnəlir: 401-də bir dəfə yenidən daxil olur."""

    def call(self, method: str, path: str, **kwargs):
        try:
            return super().call(method, path, **kwargs)
        except MasterAIError as exc:
            if not str(exc).startswith("401") or not (self._email and self._password):
                raise
            self._token = None
            return super().call(method, path, **kwargs)


@dataclass(frozen=True)
class Result:
    text: str
    flagged: list[dict]
    group_text: str
    has_mistakes: bool = False  # «Səhvlərdən ev tapşırığı» düyməsi yalnız səhv olanda


@dataclass(frozen=True)
class Launch:
    session_id: int
    chat_id: int
    pin: str
    title: str
    lessons: list[int]
    missing: list[int]
    per_source: list[int]
    question_count: int


class QuizService:
    def __init__(self, client: MasterAIClient, *, chat_name: str, site_url: str, now=None) -> None:
        self.client = client
        self.chat_name = chat_name
        self.site_url = site_url.rstrip("/")
        self._now = now or (lambda: datetime.now(timezone.utc))

    # ---- addımlar ----------------------------------------------------

    def sync(self) -> dict:
        try:
            return self.client.call("POST", "/live/notion/sync", json={})
        except MasterAIError as exc:
            raise BotError(f"Notion sinxronu alınmadı: {exc}") from None

    def find_chat(self) -> dict:
        try:
            chats = self.client.call("GET", "/chats")
        except MasterAIError as exc:
            raise BotError(f"Siniflər oxunmadı: {exc}") from None
        groups = [c for c in chats if c.get("kind") == "group"]
        # Ad dəqiq olmaya bilər («AIE - Afina », sonunda boşluq): əvvəl tam ad,
        # sonra adın içində keçən YEGANƏ sinif. İki sinif uyğun gəlsə, təxmin edilmir.
        wanted = " ".join(self.chat_name.split()).casefold()
        names = {c["id"]: " ".join((c.get("name") or "").split()).casefold() for c in groups}
        exact = [c for c in groups if names[c["id"]] == wanted]
        partial = [c for c in groups if wanted and wanted in names[c["id"]]]
        if exact or len(partial) == 1:
            return (exact or partial)[0]
        names = ", ".join(c.get("name") or "?" for c in groups) or "heç biri"
        raise BotError(f"«{self.chat_name}» sinfi tapılmadı. Hesabın sinifləri: {names}. "
                       f"Adı .env-də TELEGRAM_QUIZ_CHAT ilə dəyiş.")

    def launch(self, request: QuizRequest) -> Launch:
        synced = self.sync()
        banks = {row["lesson"]: row["question_set"] for row in synced["lessons"]}
        lessons, missing = resolve_lessons(request, list(banks))
        if not lessons:
            have = ", ".join(map(str, sorted(banks))) or "heç biri"
            raise BotError(f"İstənən dərslər üçün Notion-da «Hazır» sual yoxdur. Sualı olan dərslər: {have}.")
        chat = self.find_chat()
        title = f"Təkrar quiz · {lessons_label(lessons)} · {self._now().astimezone(BAKU_TZ):%d.%m.%Y}"
        try:
            quiz = self.client.call("POST", "/live/question-sets/cumulative", json={
                "title": title,
                "source_question_set_ids": [banks[n]["id"] for n in lessons],
                "question_count": request.question_count,
            })
            session = self.client.call("POST", "/live/sessions", json={
                "question_set_id": quiz["question_set"]["id"], "chat_id": chat["id"]})
        except MasterAIError as exc:
            raise BotError(f"Quiz yaradılmadı: {exc}") from None
        return Launch(session_id=session["id"], chat_id=chat["id"], pin=session.get("pin") or "",
                      title=title, lessons=lessons, missing=missing, per_source=quiz["per_source"],
                      question_count=quiz["question_set"]["question_count"])

    def recent_sessions(self) -> list[dict]:
        """Sinifdəki son sessiyalar (saytdan açılanlar da): botun izləməsi üçün."""
        try:
            return self.client.call("GET", "/live/sessions", params={"limit": 20}) or []
        except MasterAIError as exc:
            raise BotError(f"Sessiya siyahısı oxunmadı: {exc}") from None

    def report(self, session_id: int) -> dict | None:
        """Bitmiş sessiyanın hesabatı; hələ bitməyibsə `None`."""
        try:
            return self.client.call("GET", f"/live/sessions/{session_id}/report")
        except MasterAIError as exc:
            if str(exc).startswith("400"):
                return None
            raise BotError(f"Hesabat oxunmadı: {exc}") from None

    def insights(self, session_id: int) -> dict | None:
        """Mövzu təhlili; alınmasa `None` (nəticə mesajı onsuz da gedir)."""
        try:
            return self.client.call("GET", f"/live/sessions/{session_id}/insights")
        except MasterAIError:
            return None

    def result(self, session_id: int, title: str) -> "Result | None":
        """Bitmiş sessiyanın nəticəsi + mentor təhlili; bitməyibsə `None`."""
        report = self.report(session_id)
        if report is None:
            return None
        text = format_report(title, report)
        insights = self.insights(session_id) if report.get("rankings") else None
        extra = format_insights(insights)
        return Result(text=f"{text}\n\n{extra}" if extra else text,
                      flagged=(insights or {}).get("flagged") or [],
                      group_text=format_group_summary(title, report),
                      has_mistakes=any(t["correct"] < t["answers"] for t in (insights or {}).get("topics") or []))

    def followup(self, session_id: int, count: int = 10, due_days: int = 3) -> str:
        """Quizdəki səhvlərdən sinfə ev tapşırığı; müəllimə gedən mətn."""
        try:
            data = self.client.call("POST", f"/live/sessions/{session_id}/followup",
                                    json={"question_count": count, "due_days": due_days})
        except MasterAIError as exc:
            raise BotError(f"Ev tapşırığı verilmədi: {exc}") from None
        extra = data["question_count"] - min(data["missed_count"], data["question_count"])
        parts = f"{data['question_count'] - extra} səhv olunan sual"
        if extra:
            parts += f" + eyni mövzulardan {extra} yeni sual"
        day = ".".join(reversed(data["due_date"].split("-")))
        return (f"Ev tapşırığı verildi: «{data['title']}» ({parts}), son tarix {day}. "
                "Sinif çatına bildiriş düşdü; nəticəni saytda Hesabatlar → Ev tapşırıqlarında görərsən.")

    def lessons(self) -> list[dict]:
        """Sinfin MasterAI-dəki dərsləri (xatırlatma üçün); alınmasa boş."""
        try:
            chat = self.find_chat()
            return self.client.call("GET", f"/chats/{chat['id']}/lessons")
        except (BotError, MasterAIError):
            return []

    # ---- konspekt + flashcard (Notion dərs səhifəsindən) ------------------

    def start_material(self, title: str, text: str, subject: str) -> int:
        """Mətndən sualsız bank (+ avtomatik konspekt). Bankın ID-si."""
        try:
            bank = self.client.call("POST", "/live/question-sets", data={
                "subject": subject, "title": title[:120], "kind": "text", "text_content": text,
                "skip_questions": "true", "make_summary": "true"})
        except MasterAIError as exc:
            raise BotError(f"Material yüklənmədi: {exc}") from None
        return bank["id"]

    def summary(self, bank_id: int) -> dict | None:
        try:
            return self.client.call("GET", f"/live/question-sets/{bank_id}/summary")
        except MasterAIError as exc:
            if str(exc).startswith("404"):
                return None
            raise BotError(f"Konspekt oxunmadı: {exc}") from None

    def start_cards(self, bank_id: int, count: int = 15) -> None:
        try:
            self.client.call("POST", f"/live/question-sets/{bank_id}/flashcards", json={"count": count})
        except MasterAIError as exc:
            if not str(exc).startswith("409"):  # artıq hazırlanır
                raise BotError(f"Kartlar başlamadı: {exc}") from None

    def cards(self, bank_id: int) -> dict:
        try:
            return self.client.call("GET", f"/live/question-sets/{bank_id}/flashcards")
        except MasterAIError as exc:
            raise BotError(f"Kartlar oxunmadı: {exc}") from None

    def publish_material(self, bank_id: int) -> str:
        """Konspekt və kartları sinfə dərc edir (tutor da konspekti mənbə kimi görür)."""
        chat = self.find_chat()
        done = []
        try:
            summary = self.summary(bank_id)
            if summary and summary.get("status") == "ready":
                self.client.call("POST", f"/live/summaries/{summary['id']}/publish", json={"chat_id": chat["id"]})
                done.append("konspekt")
            cards = self.cards(bank_id)
            if cards.get("items"):
                self.client.call("POST", f"/live/question-sets/{bank_id}/flashcards/publish",
                                 json={"chat_id": chat["id"]})
                done.append(f"{len(cards['items'])} flashcard")
        except MasterAIError as exc:
            raise BotError(f"Dərc olunmadı: {exc}") from None
        if not done:
            raise BotError("Dərc ediləcək heç nə yoxdur (konspekt və kartlar alınmayıb).")
        return (f"{' və '.join(done).capitalize()} «{chat.get('name', '').strip()}» sinfinə dərc olundu. "
                "Tələbələr: Dərslər → Xülasələr / Kartlarım; AI tutor da konspekti mənbə kimi görür.")

    # ---- tələbə hesabları -------------------------------------------

    def invite_text(self) -> str:
        """Tələbələrə göndəriləcək qeydiyyat linki (sinfin dəvət kodu ilə)."""
        chat = self.find_chat()
        code = chat.get("invite_code")
        if not code:
            raise BotError(f"«{chat.get('name')}» sinfinin dəvət kodu görünmür: kodu yalnız sinfi "
                           "yaradan müəllim görür. Bot həmin hesabla işləməlidir (MASTERAI_EMAIL).")
        return (
            "Bunu tələbələrə göndər:\n\n"
            f"MasterAI-da qeydiyyat: {self.site_url}/qeydiyyat.html?code={code}\n"
            f"Kod: {code}\n"
            "Bir dəfə qeydiyyatdan keç, sonra quiz linkini daxil olmuş halda aç: nəticələrin, "
            "XP-n və zəif mövzuların yadda qalacaq.\n\n"
            "Hər yeni qeydiyyat üçün sənə «Təsdiqlə» düyməsi gələcək."
        )

    def pending_requests(self) -> tuple[dict, list[dict]]:
        chat = self.find_chat()
        try:
            rows = self.client.call("GET", f"/chats/{chat['id']}/join-requests")
        except MasterAIError as exc:
            raise BotError(f"Qoşulma istəkləri oxunmadı: {exc}") from None
        return chat, rows

    def decide_request(self, chat_id: int, user_id: int, approve: bool) -> bool:
        try:
            if approve:
                done = self.client.call("POST", f"/chats/{chat_id}/join-requests/approve",
                                        json={"user_ids": [user_id]})
                return user_id in done.get("approved_user_ids", [])
            self.client.call("POST", f"/chats/{chat_id}/join-requests/{user_id}/decline", json={})
            return True
        except MasterAIError as exc:
            if str(exc).startswith("404"):
                return False
            raise BotError(f"İstək dəyişmədi: {exc}") from None

    def set_status(self, key: str, status: str) -> None:
        try:
            self.client.call("POST", f"/live/notion/questions/{key}/status", json={"status": status})
        except MasterAIError as exc:
            raise BotError(f"Notion-da dəyişmədi: {exc}") from None

    # ---- mətnlər -----------------------------------------------------

    def student_link(self, pin: str) -> str:
        return f"{self.site_url}/qosul.html?pin={pin}"

    def console_link(self, launch: Launch) -> str:
        return f"{self.site_url}/sessiyalar.html?sessionId={launch.session_id}&chatId={launch.chat_id}"

    def format_launch(self, launch: Launch) -> str:
        split = ", ".join(f"Dərs {n}: {k}" for n, k in zip(launch.lessons, launch.per_source))
        pin = f"{launch.pin[:3]} {launch.pin[3:]}" if len(launch.pin) == 6 else launch.pin
        lines = [
            f"Quiz hazırdır: {launch.title}",
            f"{launch.question_count} sual ({split})",
            "",
            f"PIN: {pin}",
            f"Tələbə linki: {self.student_link(launch.pin)}",
            f"Proyektor və idarə: {self.console_link(launch)}",
            "",
            "Proyektor linkini aç, tələbələr qoşulandan sonra «Başlat» bas. "
            "Sessiya bitəndə nəticəni bura yazacam.",
        ]
        if launch.missing:
            lines.insert(2, "Notion-da «Hazır» sualı olmayan dərslər atlandı: "
                         + ", ".join(map(str, launch.missing)))
        return "\n".join(lines)


def format_lessons(synced: dict) -> str:
    rows = sorted(synced["lessons"], key=lambda r: r["lesson"])
    if not rows:
        return "Notion-da «Hazır» statuslu sual yoxdur."
    lines = ["Notion-dakı dərslər (Hazır suallar):"]
    lines += [f"Dərs {r['lesson']}: {r['question_set']['question_count']} sual" for r in rows]
    if synced.get("empty_lessons"):
        lines.append("Yalnız qaralama: dərs " + ", ".join(map(str, synced["empty_lessons"])))
    if synced.get("skipped"):
        lines.append(f"Oxunmayan sətir: {len(synced['skipped'])} (Notion-da yoxla)")
    return "\n".join(lines)


def _short(question: str, limit: int = 90) -> str:
    text = re.sub(r"```.*?```", " [kod] ", question, flags=re.S)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def format_report(title: str, report: dict) -> str:
    total = report.get("total_questions") or 0
    rankings = report.get("rankings") or []
    if not rankings:
        return f"Sessiya bitdi ({title}), amma heç kim cavab verməyib."
    lines = [f"Nəticə: {title}", f"İştirakçı: {len(rankings)}"]
    if total:
        avg = round(100 * sum(r["score"] for r in rankings) / (len(rankings) * total))
        lines.append(f"Sinfin ortalaması: {avg}%")
    lines += ["", "İlk üçlük:"]
    lines += [f"{r['rank']}. {r['display_name']} - {r['score']}/{total}" for r in rankings[:3]]
    answered = [q for q in report.get("per_question") or [] if q.get("total_answers")]
    hardest = sorted(answered, key=lambda q: (q["correct_count"] / q["total_answers"], q["index"]))[:3]
    if hardest:
        lines += ["", "Ən çox səhv olunan suallar:"]
        for q in hardest:
            pct = round(100 * q["correct_count"] / q["total_answers"])
            lines.append(f"{q['index'] + 1}) {pct}% düzgün - {_short(q['question'])}")
    return "\n".join(lines)


MAX_STUDENT_LINES = 15


def _topic_label(row: dict) -> str:
    return f"Dərs {row['lesson']} · {row['topic']}" if row.get("lesson") else row["topic"]


def format_insights(insights: dict | None) -> str:
    """Mentor üçün: hansı mövzunu təkrar izah etməli, kim nədə zəifdir."""
    if not insights:
        return ""
    lines = []
    students = insights.get("students") or []
    guests = sum(1 for s in students if not s.get("user_id"))
    if students and guests:
        lines += [f"Hesabla: {len(students) - guests}, qonaq (PIN, nəticəsi yadda qalmır): {guests}. "
                  "Qeydiyyat linki: /devet", ""]
    lines.append("Mentor dərsi üçün:")
    reteach = insights.get("reteach") or []
    if reteach:
        lines.append("Təkrar izah et (sinif 60%-dən az):")
        lines += [f"• {_topic_label(t)} - {t['percent']}% ({t['correct']}/{t['answers']} cavab)"
                  for t in reteach[:5]]
    else:
        lines.append("Bütün mövzular 60%-dən yuxarıdır, təkrar izah lazım deyil.")
    weak = [s for s in insights.get("students") or [] if s.get("weak_topics")]
    if weak:
        lines += ["", "Kim nədə zəifdir:"]
        for s in weak[:MAX_STUDENT_LINES]:
            topics = ", ".join(f"{w['topic']} ({w['correct']}/{w['answers']})" for w in s["weak_topics"][:3])
            lines.append(f"• {s['display_name']}: {topics}")
        if len(weak) > MAX_STUDENT_LINES:
            lines.append(f"…və daha {len(weak) - MAX_STUDENT_LINES} tələbə")
    return "\n".join(lines)


REASONS = {
    "nobody_correct": "heç kim düzgün cavab vermədi - cavab açarını yoxla",
    "distractor_wins": "çoxu səhv variantı seçdi - o variant da doğru ola bilər, ya sual çaşdırır",
}


def format_flag(flag: dict) -> str:
    """Yoxlanmalı sual üçün ayrıca mesaj (altında «Arxiv et» düyməsi)."""
    lines = [f"Yoxla: {flag.get('key') or 'açarsız sual'}", _short(flag["question"], 300),
             f"Səbəb: {REASONS.get(flag['reason'], flag['reason'])}",
             f"Düzgün: {flag.get('correct_letter') or '?'} · {flag['correct']}/{flag['answers']} düzgün"]
    if flag.get("top_wrong_letter"):
        lines.append(f"Ən çox seçilən səhv: {flag['top_wrong_letter']} ({flag['top_wrong_count']} nəfər)")
    return "\n".join(lines)


def format_group_summary(title: str, report: dict) -> str:
    """Tələbə qrupu üçün: yalnız ümumi faiz və ilk üçlük (fərdi səhvlər YOX)."""
    total = report.get("total_questions") or 0
    rankings = [r for r in report.get("rankings") or [] if r.get("score") is not None]
    if not rankings or not total:
        return ""
    avg = round(100 * sum(r["score"] for r in rankings) / (len(rankings) * total))
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"Quiz bitdi: {title}", f"{len(rankings)} nəfər qatıldı, sinfin ortalaması {avg}%.", ""]
    lines += [f"{medals[i]} {r['display_name']} - {r['score']}/{total}" for i, r in enumerate(rankings[:3])]
    lines += ["", "Hamıya təşəkkürlər, növbəti dərsdə görüşərik!"]
    return "\n".join(lines)


def format_material_preview(title: str, summary: dict | None, cards: dict) -> str:
    lines = [f"«{title}» hazırdır."]
    content = (summary or {}).get("content") if (summary or {}).get("status") == "ready" else None
    if content:
        lines.append(f"\nKonspekt: {content.get('title', '')}")
        lines += [f"• {point}" for point in (content.get("key_points") or [])[:5]]
    else:
        lines.append("\nKonspekt alınmadı.")
    items = cards.get("items") or []
    if items:
        lines.append(f"\nFlashcard: {len(items)} ədəd, məsələn:")
        lines += [f"• {c['front']} → {c['back']}" for c in items[:3]]
    else:
        lines.append("\nFlashcard alınmadı.")
    lines.append("\nSaytda redaktə edə bilərsən (Quiz yarat → bank). Dərc edimmi?")
    return "\n".join(lines)
