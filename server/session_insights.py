"""Canlı sessiyadan sonra mentor üçün təhlil: mövzu üzrə nəticə və hər
tələbənin zəif mövzuları.

Saf funksiyadır (store yoxdur): `GET /live/sessions/{id}/insights` datanı
yığıb bura verir. Mövzu sualın `topic` sahəsidir; Notion idxalında o
«Dərs N · mövzu» formasındadır, ona görə dərs nömrəsi də oradan çıxır.
Mövzusuz sual «Mövzusuz» qrupuna düşür (statistikadan atılmır).
"""

from __future__ import annotations

import re

NO_TOPIC = "Mövzusuz"
# Sinfin bu faizdən az düzgün cavab verdiyi mövzu dərsdə təkrar izah olunmalıdır.
RETEACH_BELOW = 60
# Tələbənin zəif mövzusu: ən azı bir səhv VƏ bu faizdən az düzgün.
STUDENT_WEAK_BELOW = 50

_LESSON = re.compile(r"^\s*Dərs\s+(\d+)\s*·\s*(.*)$")


def split_topic(topic: str | None) -> tuple[int | None, str]:
    """«Dərs 4 · slicing» → (4, «slicing»); başqa mətn → (None, mətn)."""
    text = (topic or "").strip()
    match = _LESSON.match(text)
    if match:
        return int(match.group(1)), match.group(2).strip() or f"Dərs {match.group(1)}"
    return None, text or NO_TOPIC


def _percent(correct: int, total: int) -> int | None:
    return round(100 * correct / total) if total else None


def session_insights(questions: list[dict], participants: list[dict], answers: list[dict]) -> dict:
    """`questions` sessiya bankının sualları (sıra = `question_index`),
    `participants` iştirakçılar (`id`, `display_name`, `user_id`),
    `answers` sessiyanın bütün cavabları."""
    keys = []
    for q in questions:
        lesson, name = split_topic(q.get("topic"))
        keys.append((lesson, name))

    topics: dict[tuple, dict] = {}
    for index, key in enumerate(keys):
        row = topics.setdefault(key, {"lesson": key[0], "topic": key[1], "question_count": 0,
                                      "correct": 0, "answers": 0, "_idx": []})
        row["question_count"] += 1
        row["_idx"].append(index)

    per_student: dict[int, dict[tuple, list[int]]] = {}
    for a in answers:
        i = a["question_index"]
        if not 0 <= i < len(keys):
            continue
        topic = topics[keys[i]]
        topic["answers"] += 1
        topic["correct"] += int(bool(a["is_correct"]))
        stat = per_student.setdefault(a["participant_id"], {}).setdefault(keys[i], [0, 0])
        stat[0] += int(bool(a["is_correct"]))
        stat[1] += 1

    topic_rows = []
    for row in topics.values():
        row.pop("_idx")
        row["percent"] = _percent(row["correct"], row["answers"])
        topic_rows.append(row)
    # Ən zəif əvvəl; cavabsız mövzular sonda.
    topic_rows.sort(key=lambda r: (r["percent"] is None, r["percent"] if r["percent"] is not None else 0,
                                   r["lesson"] or 0, r["topic"]))

    students = []
    for p in participants:
        stats = per_student.get(p["id"], {})
        answered = sum(t for _, t in stats.values())
        correct = sum(c for c, _ in stats.values())
        weak = [
            {"lesson": key[0], "topic": key[1], "correct": c, "answers": t}
            for key, (c, t) in stats.items()
            if c < t and 100 * c / t < STUDENT_WEAK_BELOW
        ]
        weak.sort(key=lambda w: (w["correct"] / w["answers"], -w["answers"], w["lesson"] or 0, w["topic"]))
        students.append({
            "participant_id": p["id"], "user_id": p.get("user_id"), "display_name": p["display_name"],
            "answered": answered, "correct": correct, "percent": _percent(correct, answered),
            "weak_topics": weak,
        })
    students.sort(key=lambda s: (s["percent"] is None, s["percent"] if s["percent"] is not None else 0,
                                 s["display_name"]))

    reteach = [r for r in topic_rows if r["percent"] is not None and r["percent"] < RETEACH_BELOW]
    return {"topics": topic_rows, "students": students, "reteach": reteach,
            "flagged": flag_questions(questions, answers)}


# Bir sessiyada az cavab olur: şübhə yalnız bu qədər cavabdan sonra qaldırılır.
FLAG_MIN_ANSWERS = 3
LETTERS = "ABCDE"


def flag_questions(questions: list[dict], answers: list[dict]) -> list[dict]:
    """Yoxlanmalı suallar: heç kim düzgün cavab verməyib (açar səhv ola bilər)
    və ya bir səhv variantı düzgündən çox və cavabların yarısından çox seçilib
    (variant da doğru ola bilər, ya da sual çaşdırır). Sual SİLİNMİR:
    qərarı mentor verir."""
    by_question: dict[int, list[dict]] = {}
    for a in answers:
        by_question.setdefault(a["question_index"], []).append(a)
    flagged = []
    for index, q in enumerate(questions):
        rows = by_question.get(index) or []
        total = len(rows)
        if total < FLAG_MIN_ANSWERS:
            continue
        correct = sum(1 for a in rows if a["is_correct"])
        picks: dict[int, int] = {}
        for a in rows:
            if not a["is_correct"] and a.get("chosen_index") is not None:
                picks[a["chosen_index"]] = picks.get(a["chosen_index"], 0) + 1
        top, top_count = max(picks.items(), key=lambda kv: (kv[1], -kv[0])) if picks else (None, 0)
        if correct == 0:
            reason = "nobody_correct"
        elif top is not None and top_count > correct and 2 * top_count >= total:
            reason = "distractor_wins"
        else:
            continue
        flagged.append({
            "index": index, "key": q.get("external_id"), "question": q["question"],
            "reason": reason, "correct": correct, "answers": total,
            "correct_letter": LETTERS[q["correct_index"]] if 0 <= q.get("correct_index", -1) < 5 else None,
            "top_wrong_letter": LETTERS[top] if top is not None and 0 <= top < 5 else None,
            "top_wrong_count": top_count,
        })
    return flagged
