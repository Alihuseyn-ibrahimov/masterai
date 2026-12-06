"""Dərsdən əvvəl xatırlatma (2026-12-06).

İki mənbə:
1. MasterAI-də sinfə planlanmış dərslər (`GET /chats/{id}/lessons`, status
   `scheduled`, vaxt UTC).
2. `.env`-də sabit həftəlik cədvəl: `TELEGRAM_LESSON_SCHEDULE=2 19:00,5 19:00`
   (1 = bazar ertəsi ... 7 = bazar, Bakı vaxtı). Dərslər MasterAI-də
   planlanmayanda da xatırlatma gəlsin deyə.

Eyni vaxta düşən iki mənbə bir dəfə xatırladılır (dəqiqəyə görə).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

BAKU = timezone(timedelta(hours=4))


@dataclass(frozen=True)
class Upcoming:
    key: str  # state-də təkrarı saxlamaq üçün
    starts: datetime  # Bakı vaxtı
    title: str


def parse_schedule(raw: str | None) -> list[tuple[int, int, int]]:
    """«2 19:00, 5 19:30» → [(1, 19, 0), (4, 19, 30)] (Python weekday). Pozuq hissə atılır."""
    items: list[tuple[int, int, int]] = []
    for part in (raw or "").split("#")[0].split(","):
        bits = part.split()
        if len(bits) != 2 or not bits[0].isdigit() or ":" not in bits[1]:
            continue
        day = int(bits[0])
        hour, _, minute = bits[1].partition(":")
        if not (1 <= day <= 7 and hour.isdigit() and minute.isdigit()):
            continue
        if int(hour) < 24 and int(minute) < 60:
            items.append((day - 1, int(hour), int(minute)))
    return items


def _parse_utc(value: str) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def upcoming(now: datetime, lessons: list[dict], schedule: list[tuple[int, int, int]],
             window: timedelta) -> list[Upcoming]:
    """`now`-dan sonra `window` ərzində başlayan dərslər."""
    found: dict[str, Upcoming] = {}
    end = now + window
    for lesson in lessons:
        if lesson.get("status") != "scheduled":
            continue
        start = _parse_utc(lesson.get("starts_at") or "")
        if start and now < start <= end:
            local = start.astimezone(BAKU)
            found[local.strftime("%Y-%m-%dT%H:%M")] = Upcoming(f"lesson:{lesson['id']}", local,
                                                               lesson.get("title") or "Dərs")
    local_now = now.astimezone(BAKU)
    for day in range(2):
        date = (local_now + timedelta(days=day)).date()
        for weekday, hour, minute in schedule:
            if date.weekday() != weekday:
                continue
            start = datetime(date.year, date.month, date.day, hour, minute, tzinfo=BAKU)
            slot = start.strftime("%Y-%m-%dT%H:%M")
            if now < start <= end and slot not in found:
                found[slot] = Upcoming(f"sched:{slot}", start, "Mentor dərsi")
    return sorted(found.values(), key=lambda u: u.starts)


def format_reminder(item: Upcoming, now: datetime) -> str:
    minutes = max(1, round((item.starts - now).total_seconds() / 60))
    return (f"«{item.title}» {minutes} dəqiqə sonra başlayır ({item.starts:%H:%M}). "
            "Dərsdən əvvəl quiz hazırlayımmı?")


def format_group_reminder(item: Upcoming, site: str) -> str:
    return (f"Bu gün {item.starts:%H:%M}-da dərs var: «{item.title}». "
            f"Dərsin əvvəlində qısa quiz olacaq, telefonun hazır olsun. Hesabın: {site}/bugun.html")
